#!/usr/bin/env python3
"""Offline tests of catalog.py: python3 catalog/test_catalog.py

Each test works on a temporary copy of this repository. Needs git, Docker Compose and sh; no daemon, no network and
nothing of macOS.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import catalog as c  # noqa: E402

BASE, RECIPE = "ubuntu-26.04-arm64-r1", "apps/ubuntu/llama.cpp/b13499-r1"
CLOUD_INIT = "base-image/ubuntu/26.04/r1/cloud-init.yaml"
MAC, MAC_SOURCES, BUILD_TOML = "macos-27-arm64-r1", "base-image/macos/sources", "base-image/macos/27/r1/build.toml"
LLAMA, MLX = "apps/macos/llama.cpp/b13526-r1", "apps/macos/mlx-lm/0.32.2-r1"
RECIPE2, LLAMA2, MLX2 = "apps/ubuntu/llama.cpp/b13499-r2", "apps/macos/llama.cpp/b13526-r2", "apps/macos/mlx-lm/0.32.2-r2"
GUIDE = "apps/ubuntu/llama.cpp/README.md"
ZIP = f"https://github.com/romancone/utm-recipes/releases/download/{BASE}/{BASE}-utm.zip"


class Copy(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name).resolve()
        self.root, self.repo = self.tmp / "repo", c.Repo(self.tmp / "repo")
        shutil.copytree(HERE.parent, self.root, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.git("init", "-q", "-b", "main")
        self.commit()

    def git(self, *args):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
        return subprocess.run(["git", "-C", str(self.root), *identity, *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "test")
        return self.git("rev-parse", "HEAD")

    def edit(self, path, old, new):
        text = (self.root / path).read_text()
        self.assertIn(old, text)
        (self.root / path).write_text(text.replace(old, new, 1))

    def untested(self, name):
        """Removes the records of an application or a base: what a test changes is not what was run."""
        blocks = (self.root / c.TESTED).read_text().split("\n[[tested]]\n")
        (self.root / c.TESTED).write_text("\n[[tested]]\n".join(b for b in blocks if f'= "{name}"\n' not in b))

    def fails(self, text, call, *args, **kwargs):
        with self.assertRaises(c.CatalogError) as raised:
            call(*args, **kwargs)
        self.assertIn(text, str(raised.exception))

    def build(self, **manifest):
        """A release folder with a small stand-in archive and the public manifest of the committed recipe."""
        base, assets = self.repo.bases()[0], self.tmp / "assets"
        assets.mkdir()
        (assets / f"{BASE}-utm.zip").write_bytes(b"archive")
        (assets / f"{BASE}.manifest.json").write_text(json.dumps({
            "os": "ubuntu", "release": "26.04", "arch": "arm64", "revision": "r1", "built_utc": "2026-12-22T22:25:27Z",
            "sha256": hashlib.sha256(b"archive").hexdigest(),
            "recipe": {"commit": self.git("rev-parse", "HEAD"), "source_sha256": base["source"]["sha256"], "cloud_init_sha256": base["cloud_init"]["sha256"]},
            "builder": {"commit": re.search(r"[0-9a-f]{40}", (self.root / "docs/build.md").read_text())[0]},
            **manifest}))
        return assets

    def files(self, assets=None):
        return self.repo.site(lambda tag: c.local(tag, assets) if assets else None)

    def site(self, assets=None):
        files, problems = self.files(assets)
        return files["index.html"], problems


class Recipes(Copy):
    def test_committed_recipes(self):
        bases, apps, tags = self.repo.check()
        self.assertEqual(([b["id"] for b in bases], [a["path"] for a in apps], tags), ([BASE, MAC], [LLAMA2, LLAMA, MLX2, MLX, RECIPE2, RECIPE], []))

    def test_missing_or_broken_pins(self):
        sources = self.root / "base-image/ubuntu/sources"
        line = sources.read_text()
        for broken, message in ((line.replace("sha256:", "sha256:zz"), "expected"), (line.replace("20261212 ", "20261213 "), "not the one of serial"),
                                (line.replace("cloud-images.ubuntu.com", "example.com"), "not a Canonical"), (line + line, "pinned twice"), ("", "no pin for 26.04")):
            sources.write_text(broken)
            self.fails(message, self.repo.check)
        sources.write_text(line + line.replace("-r1=", "-r2="))
        self.fails("no recipe folder for ubuntu-26.04-arm64-r2", self.repo.check)

    def test_container_image_without_digest(self):
        image = "ghcr.io/ggml-org/llama.cpp"
        self.edit(f"{RECIPE}/compose.yaml", f"image: {image}@sha256:", f"image: {image}:server-vulkan # ")
        self.fails("pinned by digest", self.repo.check)

    def test_port_outside_loopback(self):
        self.edit(f"{RECIPE}/compose.yaml", "- 127.0.0.1:${LLAMA_PORT:-8080}:8080", "- ${LLAMA_PORT:-8080}:8080")
        self.fails("outside loopback", self.repo.check)

    def test_extra_recipe_files(self):
        for path in (f"{RECIPE}/run.sh", f"{RECIPE}/.hidden", f"{RECIPE}/nested/file", "base-image/ubuntu/26.04/r1/user-data", "base-image/ubuntu/notes",
                     f"{LLAMA}/run.sh", f"{LLAMA}/.env", f"{LLAMA}/uv.lock", f"{MLX}/nested/file", "base-image/macos/27/r1/sources", "base-image/macos/notes"):
            target = self.root / path
            target.parent.mkdir(exist_ok=True)
            target.write_text("x")
            self.fails("extra file", self.repo.check)
            target.unlink()
        (self.root / RECIPE / "link").symlink_to("compose.yaml")
        self.fails("symlinks", self.repo.check)

    def test_released_files_stay_as_released(self):
        self.git("tag", BASE)
        self.assertEqual(self.repo.check()[2], [BASE])
        self.edit(f"{RECIPE}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.fails("changed since it was released", self.repo.check)
        self.git("checkout", "-q", "--", ".")
        self.edit("base-image/ubuntu/sources", "sha256:7", "sha256:8")
        self.fails("a pin released", self.repo.check)

    def test_empty_model_path(self):
        self.fails("LLAMA_MODEL", self.repo.compose, self.root / RECIPE, LLAMA_MODEL="")

    def test_context_size_keeps_the_model(self):
        before = self.repo.compose(self.root / RECIPE, LLAMA_MODEL="/models/a.gguf")["services"]["llama"]
        after = self.repo.compose(self.root / RECIPE, LLAMA_MODEL="/models/a.gguf", CONTEXT_SIZE="8192")["services"]["llama"]
        self.assertEqual((before["environment"].pop("LLAMA_ARG_CTX_SIZE"), after["environment"].pop("LLAMA_ARG_CTX_SIZE")), ("4096", "8192"))
        self.assertEqual(before, after)
        self.assertEqual(after["environment"]["LLAMA_ARG_MODEL"], "/models/a.gguf")


class Page(Copy):
    def test_matching_release(self):
        page, problems = self.site(self.build())
        self.assertEqual(problems, [])
        opened = re.search(r'href="utm://downloadVM\?url=([^"]+)"', page)[1]
        self.assertEqual((urllib.parse.unquote(opened), "%25" in opened, "/" in opened), (ZIP, False, False))
        for address in (ZIP, ZIP.replace("-utm.zip", ".manifest.json")):
            self.assertIn(f'href="{address}"', page)
        self.assertIn(f"git -C utm-recipes checkout --detach {self.git('rev-parse', 'HEAD')}</code>", page)
        self.assertIn(hashlib.sha256(b"archive").hexdigest(), page)
        self.assertEqual(self.site(self.tmp / "assets")[0], page)

    def test_without_a_release(self):
        page, problems = self.site()
        self.assertEqual((problems, "utm://" in page, "releases/download" in page), ([], False, False))
        for text in ("Ubuntu 26.04 ARM64 r1", "serial 20261212", c.sha256(self.root / CLOUD_INIT), "docs/build.md", f"docs/results/{BASE}.md",
                     f"git -C utm-recipes checkout --detach {self.git('rev-parse', 'HEAD')}</code>",
                     "llama.cpp b13499-r1", ", tested on this VM", "@sha256:", "No verified download"):
            self.assertIn(text, page)

    def test_mismatched_release(self):
        good = json.loads((self.build() / f"{BASE}.manifest.json").read_text())
        shutil.rmtree(self.tmp / "assets")
        builds = {"cloud-init document": {"recipe": {**good["recipe"], "cloud_init_sha256": "0" * 64}},
                  "source image": {"recipe": {**good["recipe"], "source_sha256": "0" * 64}},
                  "recipe commit": {"recipe": {**good["recipe"], "commit": "0" * 40}},
                  "archive SHA-256": {"sha256": "0" * 64}, "name": {"revision": "r2"}, "builder named": {"builder": {"commit": "0" * 40}},
                  "public fields": {"packages": {}}, "exactly the public fields": {"builder": {"commit": "0" * 40, "version": "0.3.0"}},
                  "the public fields;": {"sha256": 7}}
        for what, manifest in builds.items():
            page, problems = self.site(self.build(**manifest))
            self.assertIn(what, problems[0])
            self.assertNotIn("utm://", page)
            self.assertNotIn("releases/download", page)
            shutil.rmtree(self.tmp / "assets")
        assets = self.build()
        (assets / "SHA256SUMS").write_text("x")
        self.assertIn("exactly", self.site(assets)[1][0])
        (assets / "SHA256SUMS").unlink()
        (assets / f"{BASE}-utm.zip").unlink()
        self.assertIn("exactly", self.site(assets)[1][0])
        (assets / f"{BASE}.manifest.json").write_text("not JSON")
        (assets / f"{BASE}-utm.zip").write_bytes(b"archive")
        self.assertIn("public fields", self.site(assets)[1][0])

    def test_recipe_changed_after_the_build(self):
        assets = self.build()
        self.edit(CLOUD_INIT, "package_upgrade: false", "package_upgrade: true")
        self.untested(BASE)
        self.commit()
        page, problems = self.site(assets)
        self.assertIn("cloud-init document", problems[0])
        self.assertNotIn("utm://", page)

    def test_app_change_keeps_the_base(self):
        assets, before = self.build(), self.repo.bases()
        self.edit(f"{RECIPE}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.untested("llama.cpp/b13499-r1")
        self.commit()
        self.assertEqual(self.repo.bases(), before)
        page, problems = self.site(assets)
        self.assertEqual((problems, f'href="{ZIP}"' in page), ([], True))

    def test_another_revision_gets_no_download(self):
        assets = self.build()
        shutil.copytree(self.root / "base-image/ubuntu/26.04/r1", self.root / "base-image/ubuntu/26.04/r2")
        sources = self.root / "base-image/ubuntu/sources"
        sources.write_text(sources.read_text() + sources.read_text().replace("-r1=", "-r2="))
        self.commit()
        page, problems = self.site(assets)
        newer, older = page.split('<h2 id="ubuntu-26.04-arm64-r1">')
        older = older.split('<h2 id="macos-')[0]
        self.assertEqual((problems, "utm://" in newer, "No verified download" in newer, "Not tested yet" in newer, "utm://" in older), ([], False, True, True, True))

    def test_published_release(self):
        asset = {"name": "a.zip", "browser_download_url": "https://example.com/a.zip", "size": 3, "digest": "sha256:" + "a" * 64}
        answers = {None: None, "draft": json.dumps({"draft": True, "assets": [asset]}), "public": json.dumps({"draft": False, "assets": [asset, {**asset, "name": "old", "digest": None}]})}
        self.assertEqual([c.published(BASE, lambda address: answers[key]) for key in (None, "draft")], [None, None])
        self.assertEqual(c.published(BASE, lambda address: answers["public"]),
                         {"a.zip": {"url": "https://example.com/a.zip", "size": 3, "sha256": "a" * 64}, "old": {"url": "https://example.com/a.zip", "size": 3, "sha256": ""}})


class MacOS(Copy):
    def start(self, recipe, **values):
        return c.start_command(self.root / recipe, **values)

    def test_missing_conflicting_or_mismatched_source_pins(self):
        sources = self.root / MAC_SOURCES
        text = sources.read_text()
        for broken, message in ((text.replace('build = "26C62"\n', ""), "expected exactly"), (text.replace('sha256 = "4', 'sha256 = "z'), "64 hex"),
                                (text.replace('build = "26C62"', 'build = "26C91"'), "not Apple's restore image of macOS 27.3 (26C91)"),
                                (text.replace('version = "27.3"', 'version = "26.3"'), "not a macOS 27 version"),
                                (text.replace("updates.cdn-apple.com", "example.com"), "not Apple's restore image"),
                                (text.replace('builder_commit = "52786ea0', 'builder_commit = "main'), "full commit"),
                                (text.replace("romancone/utm-cli", "example/utm-cli"), "the builder must be"),
                                (text + 'build = "26C63"\n', "base-image/macos/sources"), (text + text[text.index("[27-"):], "base-image/macos/sources"),
                                (text + 'notes = "x"\n', "expected exactly"), ("", "no pin"), (text.replace("[27-arm64-r1]", "[27-arm64-r2]"), "no pin for 27-arm64-r1")):
            sources.write_text(broken)
            self.fails(message, self.repo.check)
        sources.write_text(text + text[text.index("[27-"):].replace("-r1]", "-r2]"))
        self.fails("no recipe folder for macos-27-arm64-r2", self.repo.check)

    def test_build_toml_holds_the_builder_pins_and_nothing_else(self):
        build = self.root / BUILD_TOML
        text = build.read_text()
        for broken, message in ((text.replace('archive_binary = "mise/bin/mise"\n', ""), "expected exactly"), (text + '[restore]\nbuild = "26C62"\n', "expected exactly"),
                                (text + '[builder]\ncommit = "x"\n', "expected exactly"), (text.replace('"mise/bin/mise"', '"/mise/bin/mise"'), "relative path"),
                                (text.replace('"mise/bin/mise"', '"../mise"'), "relative path"), (text.replace('version = "0.14.0"', 'version = "0.14.1"'), "version 0.14.1"),
                                (text.replace('sha256 = "9f', 'sha256 = "9g'), "64 hex"), (text.replace('commit = "043f13c29d', 'commit = "main'), "full commit"),
                                (text + text, BUILD_TOML)):
            build.write_text(broken)
            self.fails(message, self.repo.check)

    def test_application_pins(self):
        for path, old, new, message in ((f"{LLAMA}/mise.toml", 'version = "13526"', 'version = "13527"', "macOS ARM64 asset of b13527"),
                                        (f"{LLAMA}/mise.toml", 'checksum = "sha256:', 'checksum = "md5:', "sha256 checksum"),
                                        (f"{LLAMA}/mise.toml", "arm64.tar.gz", "x64.tar.gz", "macOS ARM64 asset"),
                                        (f"{MLX}/mise.toml", "mlx-lm==0.32.2", "mlx-lm==0.32.1", "nothing pins the upstream release 0.32.2"),
                                        (f"{MLX}/mise.toml", 'UV_EXCLUDE_NEWER = "2026-12-25T00:00:00Z"', 'UV_EXCLUDE_NEWER = "yesterday"', "UV_EXCLUDE_NEWER"),
                                        (f"{LLAMA}/mise.toml", "--host 127.0.0.1", "--host 0.0.0.0", "127.0.0.1 only"),
                                        (f"{MLX}/mise.toml", "[tasks.install]\nrun = 'uv", "[tasks.install]\nrun = 'curl -O https://example.com/model && uv", "download no model"),
                                        (f"{LLAMA}/.env.example", "MODEL_PATH=/Users/vmuser/models/model.gguf", "MODEL_PATH=", "does not start the application with the example values"),
                                        (f"{LLAMA}/.env.example", "MODEL_PATH=/Users/vmuser/models/model.gguf", "MODEL=x", "MODEL_PATH is missing"),
                                        (f"{LLAMA}/.env.example", "PORT=8080", "LISTEN_PORT=8080", "LISTEN_PORT is not read"),
                                        (f"{LLAMA}/mise.toml", "${METAL_SHIM:-on}", "${METAL_SHIM:-off}", "disagree about the default of METAL_SHIM"),
                                        (f"{LLAMA}/.env.example", "METAL_SHIM=on", "METAL_SHIM=off", "disagree about the default of METAL_SHIM")):
            self.edit(path, old, new)
            self.fails(message, self.repo.check)
            self.git("checkout", "-q", "--", ".")
        (self.root / LLAMA / ".env.example").unlink()
        self.fails(".env.example is missing", self.repo.check)
        (self.root / MLX / ".env.example").unlink()
        self.git("checkout", "-q", "--", LLAMA)
        self.fails("points to .env.example, which is missing", self.repo.check)
        self.edit(f"{MLX}/mise.toml", "; see .env.example", "")
        self.untested("mlx-lm/0.32.2-r1")
        self.assertEqual([a["files"] for a in self.repo.check()[1] if a["path"] == MLX], [["mise.toml"]])

    def test_llama_model_path_context_size_and_backend(self):
        model = "@/model.gguf"
        status, said, command = self.start(LLAMA, MODEL_PATH=model)
        self.assertEqual((status, command[:3], said), (0, ["utm-metal-shim", "run", "bin/llama-server"], ["llama.cpp: starting through the Metal capability shim (METAL_SHIM=on)"]))
        larger = self.start(LLAMA, MODEL_PATH=model, CONTEXT_SIZE="8192")[2]
        at = command.index("--ctx-size") + 1
        self.assertEqual((command[at], larger[at], command[:at], command[at + 1:]), ("4096", "8192", larger[:at], larger[at + 1:]))
        self.assertEqual(command[command.index("--model") + 1], "model.gguf")
        status, said, stock = self.start(LLAMA, MODEL_PATH=model, METAL_SHIM="off")
        self.assertEqual((status, stock, said), (0, ["llama-server", *command[3:]], ["llama.cpp: stock Metal, no capability shim (METAL_SHIM=off)"]))
        for values, message in (({"MODEL_PATH": ""}, "set MODEL_PATH"), ({"MODEL_PATH": "@/none.gguf"}, "MODEL_PATH is not a file"), ({"MODEL_PATH": "@/model"}, "MODEL_PATH is not a file"),
                                ({"MODEL_PATH": model, "METAL_SHIM": "auto"}, "METAL_SHIM must be on or off")):
            status, said, command = self.start(LLAMA, **values)
            self.assertEqual((status != 0, command), (True, None))
            self.assertIn(message, " ".join(said))

    def test_mlx_starts_without_the_shim_unless_asked(self):
        status, said, command = self.start(MLX, MODEL_PATH="@/model")
        self.assertEqual((status, command, said), (0, ["mlx_lm.server", "--host", "127.0.0.1", "--port", "8080", "--model", "model"], ["mlx-lm: stock Metal, no capability shim (METAL_SHIM=off)"]))
        self.assertEqual(self.start(MLX, MODEL_PATH="@/model", METAL_SHIM="on")[2][:2], ["utm-metal-shim", "run"])
        for values, message in (({"MODEL_PATH": ""}, "set MODEL_PATH"), ({"MODEL_PATH": "@/model.gguf"}, "not an MLX model folder")):
            status, said, command = self.start(MLX, **values)
            self.assertEqual((status != 0, command), (True, None))
            self.assertIn(message, " ".join(said))

    def test_frozen_revisions_against_the_target_branch(self):
        self.git("branch", "target")
        self.repo.check("target")
        for change, message in ((lambda: self.edit(f"{LLAMA}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192"), f"{LLAMA}: this revision exists in target and was changed"),
                                (lambda: self.edit(BUILD_TOML, "# The Metal", "# the Metal"), "base-image/macos/27/r1: this revision exists in target and was changed"),
                                (lambda: self.edit(CLOUD_INIT, "package_upgrade: false", "package_upgrade: true"), "base-image/ubuntu/26.04/r1: this revision exists in target and was changed"),
                                (lambda: (self.root / MLX / ".hidden").write_text("x"), f"{MLX}: this revision exists in target and was changed"),
                                (lambda: shutil.rmtree(self.root / MLX), f"{MLX}: this revision exists in target and was removed or renamed"),
                                (lambda: (self.root / MLX).rename(self.root / "apps/macos/mlx-lm/0.32.2-r9"), f"{MLX}: this revision exists in target and was removed or renamed"),
                                (lambda: self.edit(MAC_SOURCES, 'sha256 = "4', 'sha256 = "5'), "the pin macos-27-arm64-r1 exists in target and was changed"),
                                (lambda: self.edit("base-image/ubuntu/sources", "sha256:7", "sha256:8"), "the pin 26.04-arm64-r1 exists in target and was changed")):
            change()
            self.commit()
            self.fails(message, self.repo.frozen, "target")
            self.git("reset", "-q", "--hard", "target")
        self.edit(f"{LLAMA}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.fails("commit the changes", self.repo.check, "target")
        self.fails("no such commit", self.repo.check, "absent")

    def test_a_new_revision_and_an_application_update_leave_the_rest_as_it_was(self):
        self.git("branch", "target")
        bases = self.repo.bases()
        shutil.copytree(self.root / LLAMA, self.root / "apps/macos/llama.cpp/b13526-r3")
        self.edit("apps/macos/llama.cpp/b13526-r3/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        shutil.copytree(self.root / "base-image/macos/27/r1", self.root / "base-image/macos/27/r2")
        sources = self.root / MAC_SOURCES
        sources.write_text(sources.read_text() + sources.read_text()[sources.read_text().index("[27-"):].replace("-r1]", "-r2]"))
        self.commit()
        new_bases, apps, _ = self.repo.check("target")
        self.assertEqual(([b["id"] for b in new_bases], [b for b in new_bases if b["id"] != "macos-27-arm64-r2"]), ([BASE, "macos-27-arm64-r2", MAC], bases))
        self.assertEqual([a["path"] for a in apps if a["name"] == "llama.cpp" and a["os"] == "macos"], ["apps/macos/llama.cpp/b13526-r3", LLAMA2, LLAMA])

    def test_page_offers_no_macos_download(self):
        page, problems = self.site(self.build())
        ubuntu, macos = page.split(f'<h2 id="{MAC}">')
        ubuntu = ubuntu[ubuntu.index(f'<h2 id="{BASE}">'):]                                            # after the list of applications
        self.assertEqual((problems, "utm://" in ubuntu, f'href="{ZIP}"' in ubuntu), ([], True, True))
        for absent in ("utm://", "releases/download", ".ipsw", "updates.cdn-apple.com", "Open in UTM"):
            self.assertNotIn(absent, macos)
        for text in ("macOS 27 ARM64 r1", "build <code>26C62</code>", "4a7db30fe135832b8955753c21722894324640f6cf772a5cb7522cda31d9cb87", "docs/build-macos.md",
                     "utm-cli/tree/52786ea08f57c7ccd033ceca11d1064a44101781", c.sha256(self.root / BUILD_TOML), f"git -C utm-recipes checkout --detach {self.git('rev-parse', 'HEAD')}</code>",
                     "llama.cpp b13526-r1", "mlx-lm 0.32.2-r1", "sha256:4e5908c1dcbea76e7465485be630e2799a56dab5015f1fbed447546a7f7c40d5", "mlx-lm==0.32.2",
                     "capability shim by default", "without the capability shim by default"):
            self.assertIn(text, macos)
        self.assertNotIn("b13526", ubuntu)
        self.assertNotIn("b13499", macos)


class ReadyToUse(Copy):
    """The revisions whose defaults start a working application: the application fetches its own model."""

    def start(self, recipe, **values):
        return c.start_command(self.root / recipe, **values)

    def test_compose_downloads_by_default_and_takes_a_file_on_request(self):
        folder = self.root / RECIPE2
        services = self.repo.compose(folder)["services"]
        self.assertEqual(list(services), ["llama"])
        llama = services["llama"]
        self.assertTrue(llama["environment"]["LLAMA_ARG_MODEL_URL"].startswith("https://huggingface.co/"))
        self.assertRegex(llama["environment"]["LLAMA_ARG_MODEL_URL"], r"/resolve/[0-9a-f]{40}/")      # pinned to one commit
        self.assertEqual((llama["restart"], llama["devices"][0]["source"], [v["type"] for v in llama["volumes"]]), ("unless-stopped", "/dev/dri/renderD128", ["volume"]))
        own = self.repo.compose(folder, COMPOSE_PROFILES="file", LLAMA_MODEL="/models/a.gguf")["services"]
        self.assertEqual(list(own), ["llama-file"])
        mount = own["llama-file"]["volumes"][0]
        self.assertEqual((mount["type"], mount["source"], mount["read_only"], mount["bind"]["create_host_path"]), ("bind", "/srv/models", True, False))
        self.assertEqual((own["llama-file"]["environment"]["LLAMA_ARG_MODEL"], "LLAMA_ARG_MODEL_URL" in own["llama-file"]["environment"]), ("/models/a.gguf", False))
        # Both services are the same image on the same port and GPU; only one profile runs.
        both = self.repo.compose(folder, profiles=True)["services"]
        self.assertEqual({(v["image"], v["ports"][0]["host_ip"], v["ports"][0]["published"]) for v in both.values()}, {(llama["image"], "127.0.0.1", "8080")})

    def test_compose_refuses_an_empty_model_and_keeps_the_model_when_the_context_changes(self):
        folder = self.root / RECIPE2
        self.fails("LLAMA_MODEL", self.repo.compose, folder, COMPOSE_PROFILES="file", LLAMA_MODEL="")
        self.fails("MODEL_URL", self.repo.compose, folder, MODEL_URL="")
        before, after = self.repo.compose(folder)["services"]["llama"], self.repo.compose(folder, CONTEXT_SIZE="8192")["services"]["llama"]
        self.assertEqual((before["environment"].pop("LLAMA_ARG_CTX_SIZE"), after["environment"].pop("LLAMA_ARG_CTX_SIZE")), ("4096", "8192"))
        self.assertEqual(before, after)
        moved = self.repo.compose(folder, LLAMA_PORT="9090")["services"]["llama"]["ports"][0]
        self.assertEqual((moved["published"], moved["host_ip"], moved["target"]), ("9090", "127.0.0.1", 8080))

    def test_compose_rules_hold_for_every_profile(self):
        for old, new, message in (("    profiles: [file]\n", "    profiles: [file]\n    privileged: true\n", "must not be privileged"),
                                  ("    profiles: [file]\n", "    profiles: [file]\n    build: .\n", "pinned by digest"),
                                  ("        read_only: true\n", "        read_only: false\n", "read-only"),
                                  ("          create_host_path: false\n", "          create_host_path: true\n", "never create it"),
                                  ("    - 127.0.0.1:${LLAMA_PORT:-8080}:8080", "    - ${LLAMA_PORT:-8080}:8080", "outside loopback")):
            self.edit(f"{RECIPE2}/compose.yaml", old, new)
            self.fails(message, self.repo.check)
            self.git("checkout", "-q", "--", ".")
        self.edit(f"{RECIPE2}/.env.example", "LOG_VERBOSITY=3", "LOG_VERBOSITY=3\nUNUSED=1")
        self.fails("UNUSED is not read by compose.yaml", self.repo.check)

    def test_macos_llama_downloads_by_default_and_takes_a_file_on_request(self):
        status, said, command = self.start(LLAMA2)
        url = c.env_example((self.root / LLAMA2 / ".env.example").read_text(), "x")["MODEL_URL"]
        self.assertEqual((status, command[:3], command[command.index("--model-url") + 1], "--model" in command), (0, ["utm-metal-shim", "run", "bin/llama-server"], url, False))
        self.assertRegex(url, r"^https://huggingface\.co/.+/resolve/[0-9a-f]{40}/.+\.gguf$")
        own = self.start(LLAMA2, MODEL_PATH="@/model.gguf")[2]
        self.assertEqual((own[own.index("--model") + 1], "--model-url" in own), ("model.gguf", False))
        larger = self.start(LLAMA2, CONTEXT_SIZE="8192")[2]
        at = command.index("--ctx-size") + 1
        self.assertEqual((command[at], larger[at], command[:at], command[at + 1:]), ("4096", "8192", larger[:at], larger[at + 1:]))
        self.assertEqual(self.start(LLAMA2, METAL_SHIM="off")[2][0], "llama-server")
        for values, message in (({"MODEL_PATH": "@/none.gguf"}, "MODEL_PATH is not a file"), ({"MODEL_URL": ""}, "set MODEL_URL"), ({"METAL_SHIM": "auto"}, "METAL_SHIM must be on or off")):
            status, said, command = self.start(LLAMA2, **values)
            self.assertEqual((status != 0, command), (True, None))
            self.assertIn(message, " ".join(said))

    def test_mlx_downloads_by_default_and_takes_a_folder_on_request(self):
        status, said, command = self.start(MLX2)
        self.assertEqual((status, command), (0, ["mlx_lm.server", "--host", "127.0.0.1", "--port", "8080", "--model", "mlx-community/Qwen3.5-2B-4bit"]))
        self.assertEqual(self.start(MLX2, MODEL_PATH="@/model")[2][-1], "model")
        self.assertEqual(self.start(MLX2, METAL_SHIM="on")[2][:2], ["utm-metal-shim", "run"])
        for values, message in (({"MODEL_PATH": "@/model.gguf"}, "not an MLX model folder"), ({"MODEL": ""}, "set MODEL")):
            status, said, command = self.start(MLX2, **values)
            self.assertEqual((status != 0, command), (True, None))
            self.assertIn(message, " ".join(said))

    def test_interface_declarations(self):
        example = self.root / RECIPE2 / ".env.example"
        self.assertEqual([(i["name"], i["scheme"], i["port_variable"], i["path"], i["default_port"]) for i in c.interfaces(c.env_example(example.read_text(), "x"), "x")],
                         [("API", "http", "LLAMA_PORT", "/v1", 8080), ("WEB_UI", "http", "LLAMA_PORT", "/", 8080)])
        ok = {"P": "8080", "Q": "9000"}
        self.assertEqual([(i["scheme"], i["path"]) for i in c.interfaces({**ok, "UTM_VAR_A": "{P}/a", "UTM_VAR_B": "wss://{P}/b", "UTM_VAR_C": "tcp://{Q}", "UTM_VAR_D": "https://{Q}"}, "x")],
                         [("http", "/a"), ("wss", "/b"), ("tcp", ""), ("https", "")])
        self.assertEqual(c.interfaces(ok, "x"), [])                                                   # a recipe without interfaces
        for value, message in (("8080/v1", "is not [scheme://]"), ("ftp://{P}/", "scheme ftp"), ("udp://{P}", "scheme udp"), ("tcp://{P}/x", "no path"), ("{MISSING}/", "does not set"),
                               ("{UTM_VAR_A}/", "does not set"), ("{P}/a b", "is not [scheme://]")):
            self.fails(message, c.interfaces, {**ok, "UTM_VAR_A": value}, "x")
        for port in ("0", "65536", "http", ""):
            self.fails("is not a port", c.interfaces, {"P": port, "UTM_VAR_A": "{P}/"}, "x")
        # A comment is never read as a declaration, and metadata is not a setting.
        text = example.read_text()
        self.assertNotIn("UTM_VAR_API", c.settings(c.env_example(text, "x")))
        self.assertEqual(c.interfaces(c.env_example(text.replace("UTM_VAR_", "# UTM_VAR_"), "x"), "x"), [])


class Guides(Copy):
    def test_every_application_needs_a_guide_that_is_not_empty(self):
        guide = self.root / GUIDE
        text = guide.read_text()
        guide.unlink()
        self.fails("apps/ubuntu/llama.cpp: the application guide README.md is missing", self.repo.check)
        guide.write_text(" \n")
        self.fails("the application guide is empty", self.repo.check)
        guide.write_text(text)
        self.repo.check()
        (self.root / "apps/macos/notes.txt").write_text("x")
        self.fails("extra file; an application is a folder", self.repo.check)

    def test_a_guide_changes_freely_and_is_not_one_of_the_three_files(self):
        self.git("branch", "target")
        self.edit(GUIDE, "# llama.cpp on Ubuntu", "# llama.cpp on Ubuntu, reworded")
        self.commit()
        self.repo.check("target")                                                                     # a guide-only edit freezes nothing
        self.git("tag", BASE, "target")                                                               # nor does a release tag that holds the guide
        self.assertEqual(self.repo.check()[2], [BASE])
        self.git("tag", "-d", BASE)
        apps = {a["path"]: a["files"] for a in self.repo.check()[1]}
        self.assertEqual((apps[RECIPE2], apps[MLX2]), ([".env.example", "compose.yaml"], [".env.example", "mise.toml"]))
        # The limit counts hidden and nested files of a revision, and nothing next to it.
        for path in (f"{RECIPE2}/.hidden", f"{RECIPE2}/nested/file", f"{MLX2}/notes.md", f"{LLAMA2}/README.md"):
            target = self.root / path
            target.parent.mkdir(exist_ok=True)
            target.write_text("x")
            self.fails("extra file", self.repo.check)
            target.unlink()
        (self.root / MLX2 / "uv.lock").write_text("x")
        self.assertEqual(len(self.repo.files(self.root / MLX2, c.MACOS_APP_FILES, ("mise.toml",))), c.MAX_FILES)
        # A frozen revision stays frozen, the new ones included once they are in the target.
        self.git("checkout", "-q", "--", "."); self.git("clean", "-qfd")
        self.edit(f"{RECIPE2}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.commit()
        self.fails(f"{RECIPE2}: this revision exists in target and was changed", self.repo.frozen, "target")


class ApplicationPages(Copy):
    def test_the_list_is_compact_and_every_revision_has_its_page_and_parameters(self):
        files, problems = self.files()
        commit = self.git("rev-parse", "HEAD")
        paths = [RECIPE, RECIPE2, LLAMA, LLAMA2, MLX, MLX2]
        self.assertEqual((problems, sorted(files)), ([], sorted(["index.html"] + [f"{p}/{n}" for p in paths for n in ("index.html", "parameters.json")])))
        index = files["index.html"]
        for path in paths:
            self.assertIn(f'<a href="{path}/">Recipe and command</a></td><td><a href="{path}/parameters.json">parameters.json</a>', index)
        self.assertIn("<td>llama.cpp</td><td>Ubuntu</td><td>b13499-r2</td><td>The llama.cpp server in an Ubuntu VM", index)
        self.assertNotIn("LLAMA_PORT", index)                                                         # settings are on the detail page only
        page = files[f"{RECIPE2}/index.html"]
        for text in (f'href="{c.REPOSITORY}/blob/{commit}/{GUIDE}">Application guide</a>', f'href="{c.REPOSITORY}/tree/{commit}/{RECIPE2}">Recipe</a>', 'href="parameters.json"',
                     f"utm-cli {c.CLI_VERSION} or later", f'href="{c.CLI_INSTALL}"', 'id="copy"', "restart: unless-stopped", "COMPOSE_PROFILES=download", "@sha256:6a949aba",
                     'data-key="LLAMA_PORT" value="8080"', '<option value="../b13499-r1/">b13499-r1</option>', '<option value="../b13499-r2/" selected>', f'"commit": "{commit}"',
                     "## Requirements", f'<option value="{BASE}" selected>'):
            self.assertIn(text, page)
        for absent in ('data-key="UTM_VAR', "fetch(", "XMLHttpRequest", "location.search", "localStorage", "<form"):
            self.assertNotIn(absent, page)
        # Every relative link of the generated site leads to a generated file or a place in one.
        for name, text in files.items():
            if not name.endswith(".html"):
                continue
            for href in re.findall(r'(?:href|value)="((?:\.\./|apps/|parameters)[^"]*|#[^"]+)"', text):
                target, _, anchor = href.partition("#")
                resolved = Path("/" + name).parent.joinpath(target).resolve().as_posix().lstrip("/") if target else name
                resolved = (resolved + "/index.html").lstrip("/") if target.endswith("/") or resolved == "" else resolved
                self.assertIn(resolved, files, f"{name}: {href}")
                if anchor:
                    self.assertIn(f'id="{anchor}"', files[resolved], f"{name}: {href}")

    def test_parameters_are_what_the_pinned_files_say_and_nothing_else(self):
        files, _ = self.files()
        commit = self.git("rev-parse", "HEAD")
        for path, base in ((RECIPE2, BASE), (LLAMA2, MAC), (MLX2, MAC), (RECIPE, BASE)):
            p = json.loads(files[f"{path}/parameters.json"])
            app, folder = p["application"], self.root / path
            self.assertEqual((p["schema"], p["catalog"], app["path"], app["source"]), (1, {"repository": c.REPOSITORY, "commit": commit}, path, f"{c.REPOSITORY}/tree/{commit}/{path}"))
            self.assertEqual([(f["name"], f["sha256"], f["url"]) for f in app["files"]],
                             [(f.name, c.sha256(f), f"{c.RAW}/{commit}/{path}/{f.name}") for f in sorted(folder.iterdir())])
            example = c.env_example((folder / ".env.example").read_text(), path)
            self.assertEqual([(s["name"], s["default"]) for s in app["settings"]], [(k, v) for k, v in example.items() if not k.startswith("UTM_VAR_")])
            self.assertEqual(app["interfaces"], c.interfaces(example, path))
            self.assertEqual((p["reference_base"]["id"], p["cli"]), (base, {"minimum_version": c.CLI_VERSION, "install": c.CLI_INSTALL}))
            self.assertEqual(p["launch"]["create"], ["utm-cli", "create", "<name>", "--catalog-commit", commit, "--base", base, "--app", app["id"]])
            self.assertNotIn("UTM_VAR", json.dumps(app["settings"]))
            self.assertTrue(app["components"])
        ubuntu = json.loads(files[f"{RECIPE2}/parameters.json"])
        self.assertEqual((ubuntu["application"]["components"], ubuntu["reference_base"]["build_inputs"]["source_image"]["sha256"], ubuntu["reference_base"]["build_inputs"]["cloud_init"]["sha256"]),
                         ([self.repo.compose(self.root / RECIPE2)["services"]["llama"]["image"]], self.repo.sources()[BASE]["sha256"], c.sha256(self.root / CLOUD_INIT)))
        self.assertEqual(json.loads(files[f"{RECIPE}/parameters.json"])["reference_base"]["tested_with_this_application"], True)
        mac = json.loads(files[f"{LLAMA2}/parameters.json"])["reference_base"]["build_inputs"]
        self.assertEqual((mac["restore_image"]["build"], mac["builder"]["commit"], mac["build_toml"]["sha256"]), ("26C62", "52786ea08f57c7ccd033ceca11d1064a44101781", c.sha256(self.root / BUILD_TOML)))
        # A changed default shows in the next export; the export is never written into the repository.
        self.edit(f"{RECIPE2}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.untested("llama.cpp/b13499-r2")
        self.commit()
        settings = {s["name"]: s["default"] for s in json.loads(self.files()[0][f"{RECIPE2}/parameters.json"])["application"]["settings"]}
        self.assertEqual(settings["CONTEXT_SIZE"], "8192")
        r = subprocess.run([sys.executable, str(self.root / "catalog/catalog.py"), "site", str(self.root / "site"), "--assets", str(self.tmp)], capture_output=True, text=True)
        self.assertIn("outside the repository", r.stderr)
        self.assertFalse((self.root / "site").exists())

    @unittest.skipUnless(shutil.which("node"), "the page's script is run with node")
    def test_the_command_follows_the_form_and_never_carries_a_secret(self):
        files, _ = self.files()
        commit = self.git("rev-parse", "HEAD")
        page = self.tmp / "page.html"

        def run(path, base, steps):
            page.write_text(files[f"{path}/index.html"])
            r = subprocess.run(["node", str(HERE / "test_generator.mjs"), str(page), base, json.dumps(steps)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

        quoted = "it's 8k $HOME"
        seen = run(RECIPE2, BASE, [["set", "LLAMA_PORT", "9090"], ["set", "CONTEXT_SIZE", quoted], ["reset", "CONTEXT_SIZE"], ["set", "LLAMA_PORT", "8080"],
                                   ["set", "MODEL_URL", "https://example.com/dummy-secret-token.gguf"], ["secret", "MODEL_URL", True], ["name", "my vm"], ["secret", "MODEL_URL", False]])
        states = seen["states"]
        head = f"utm-cli create llama-cpp \\\n  --catalog-commit {commit} \\\n  --base {BASE} \\\n  --app llama.cpp/b13499-r2"
        start = " && \\\nutm-cli start llama-cpp"
        self.assertEqual(states[0]["command"], head + start)
        self.assertEqual(states[0]["addresses"][0].split(" on this")[0], "API: http://127.0.0.1:8080/v1")
        self.assertEqual(states[1]["command"], head + " \\\n  --env LLAMA_PORT=9090" + start)
        self.assertIn("forwarded to port 9090 in the VM", states[1]["addresses"][0])
        self.assertIn("--env 'CONTEXT_SIZE=it'\\''s 8k $HOME' \\\n  --env LLAMA_PORT=9090", states[2]["command"])
        self.assertEqual(subprocess.run(["sh", "-c", "printf %s " + states[2]["command"].split("--env ")[1].rstrip(" \\\n")], capture_output=True, text=True).stdout, "CONTEXT_SIZE=" + quoted)
        self.assertEqual((states[3]["command"], states[4]["command"]), (states[1]["command"], states[0]["command"]))      # cleared values leave the command
        self.assertIn("dummy-secret-token", states[5]["command"])
        # Marked as secret after it was edited: the value is cleared from the field at once and is nowhere on the page,
        # in the command or on the clipboard. Only the name and the mark remain, with where the value is set instead.
        default = states[0]["values"]["MODEL_URL"]
        for state in (states[6], states[7]):
            self.assertEqual((state["values"]["MODEL_URL"], state["disabled"]), ("", ["MODEL_URL"]))
            for text in (state["command"], state["overrides"], state["secrets"], json.dumps(state["values"])):
                self.assertNotIn("dummy-secret-token", text)
            self.assertNotIn(default, state["command"])
        self.assertNotIn("dummy-secret-token", seen["clipboard"])
        self.assertIn(" \\\n  --secret MODEL_URL && \\\nutm-cli start", states[6]["command"])
        for text in (states[6]["command"], seen["clipboard"]):
            self.assertNotIn("--env-file", text)
            self.assertNotIn("secrets.env", text)
        self.assertTrue(states[6]["secrets"].startswith("Secret: MODEL_URL. This page takes no value"))
        for phrase in ("utm-cli ssh", "application guide", "owns the Mac", "may keep a credential"):
            self.assertIn(phrase, states[6]["secrets"])
        # The mark taken away: the field has its default again, not what was typed before.
        self.assertEqual((states[8]["values"]["MODEL_URL"], states[8]["disabled"], states[8]["secrets"]), (default, [], ""))
        self.assertEqual((seen["clipboard"], seen["copied"]), (states[8]["command"], "Copied."))
        self.assertTrue(seen["clipboard"].startswith("utm-cli create 'my vm' ") and seen["clipboard"].endswith("&& \\\nutm-cli start 'my vm'"))
        for text in (seen["clipboard"], *(s["command"] for s in states)):
            self.assertNotIn("UTM_VAR", text)
        page_text = files[f"{RECIPE2}/index.html"]
        self.assertIn("Never type a credential here", page_text)
        # A setting that holds an interface's port has no secret box: utm-cli refuses that mark.
        self.assertNotIn('data-secret="LLAMA_PORT"', page_text)
        self.assertIn('data-secret="MODEL_URL"', page_text)
        ported = run(RECIPE2, BASE, [["set", "LLAMA_PORT", "9191"], ["reset", "LLAMA_PORT"]])
        self.assertIn("--env LLAMA_PORT=9191", ported["states"][1]["command"])
        self.assertEqual(ported["states"][2]["command"], ported["states"][0]["command"])
        self.assertNotIn("secrets.env", page_text)
        # The copied line starts the VM only if it was created: with a create that fails, as for a name that is taken, start never runs.
        log = self.tmp / "calls"
        for status, expected in ((1, ["create"]), (0, ["create", "start"])):
            log.write_text("")
            fake = self.tmp / "bin"
            fake.mkdir(exist_ok=True)
            (fake / "utm-cli").write_text(f'#!/bin/sh\necho "$1" >> "{log}"\n[ "$1" != create ] || exit {status}\n')
            (fake / "utm-cli").chmod(0o755)
            r = subprocess.run(["sh", "-c", seen["clipboard"] + "\n"], capture_output=True, text=True, env={**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"})
            self.assertEqual((log.read_text().split(), r.returncode), (expected, status), r.stderr)
        # Another revision is another page with its own data: nothing of this one is in it.
        other = run(RECIPE, BASE, [])
        self.assertEqual(other["states"][0]["command"], head.replace("b13499-r2", "b13499-r1") + start)
        mlx = run(MLX2, MAC, [["set", "PORT", "8081"]])
        self.assertIn(f"--base {MAC} \\\n  --app mlx-lm/0.32.2-r2 \\\n  --env PORT=8081", mlx["clipboard"])


class TestedCombinations(Copy):
    def records(self):
        bases, apps = self.repo.bases(), self.repo.apps()
        return self.repo.tested(bases, apps), bases, apps

    def test_every_record_names_the_exact_files_and_pins_of_the_tree(self):
        records, bases, apps = self.records()
        self.assertEqual(sorted((r["base"], r["application"]) for r in records),
                         sorted((b["id"], f"{a['name']}/{a['release']}-{a['revision']}") for b in bases for a in apps if a["os"] == b["os"]))
        for r in records:
            app = next(a for a in apps if f"{a['name']}/{a['release']}-{a['revision']}" == r["application"] and r["base"].startswith(a["os"]))
            self.assertEqual(r["application_files"], {name: c.sha256(self.root / app["path"] / name) for name in app["files"]})
        self.repo.check()

    def test_a_recipe_changed_under_its_name_is_no_longer_recorded_as_tested(self):
        self.edit(f"{RECIPE2}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.fails("the recipe's files are not the ones recorded as tested", self.repo.check)
        # Without its record the revision is simply untested, and its page says so.
        self.untested("llama.cpp/b13499-r2")
        self.repo.check()
        self.commit()
        files, _ = self.files()
        self.assertEqual(json.loads(files[f"{RECIPE2}/parameters.json"])["reference_base"]["tested_with_this_application"], False)
        self.assertIn("no published test on it yet", files[f"{RECIPE2}/index.html"])
        # The list says the same as the page: its label comes from the records too, not from a heading in the results.
        self.assertIn(f"## llama.cpp b13499-r2\n", (self.root / f"docs/results/{BASE}.md").read_text())
        index = files["index.html"]
        self.assertRegex(index, r'b13499-r2/">llama\.cpp b13499-r2</a> \([^)]*\), not tested on this VM')
        self.assertRegex(index, r'b13499-r1/">llama\.cpp b13499-r1</a> \([^)]*\), tested on this VM')
        self.assertEqual(json.loads(files[f"{RECIPE}/parameters.json"])["reference_base"]["tested_with_this_application"], True)

    def test_a_record_with_other_base_inputs_another_runtime_or_no_evidence_is_refused(self):
        original = (self.root / c.TESTED).read_text()
        pin = self.repo.sources()[BASE]["sha256"]
        for old, new, message in ((pin, "0" * 64, "the base's inputs are not the ones recorded"), ('runtime = "mise"', 'runtime = "Docker Compose"', "expected runtime mise"),
                                  ('backend = "vulkan-venus"', 'backend = "metal-shim"', "backend vulkan-venus"), ("docs/results/ubuntu-26.04-arm64-r1.md", "docs/results/none.md", "evidence must be a file"),
                                  ('evidence = "docs/results/macos-27-arm64-r1.md"\n', "", "expected exactly"), ('application = "mlx-lm/0.32.2-r2"', 'application = "mlx-lm/9.9.9-r1"', "is not a base and an application")):
            self.assertIn(old, original)
            (self.root / c.TESTED).write_text(original.replace(old, new, 1))
            self.fails(message, self.repo.check)
        (self.root / c.TESTED).write_text(original + original.split("\n[[tested]]\n", 1)[1].join(["\n[[tested]]\n", ""]))
        self.fails("recorded twice", self.repo.check)


class Upstream(Copy):
    def stream(self, *serials, digest=None):
        pin = self.repo.sources()[BASE]
        return {"products": {"com.ubuntu.cloud:server:26.04:arm64": {"versions": {
            s: {"items": {"disk1.img": {"sha256": digest or pin["sha256"], "path": f"server/releases/resolute/release-{s}/x.img"}}} for s in serials}}}}

    def test_serials(self):
        self.assertEqual(c.upstream(self.repo, self.stream("20261129", "20261212")), [])
        report = c.upstream(self.repo, self.stream("20261212", "20261212.1"))
        self.assertIn("serial 20261212.1 is newer than the pinned 20261212", report[0])
        self.fails("another SHA-256", c.upstream, self.repo, self.stream("20261212", digest=hashlib.sha256(b"x").hexdigest()))

    def test_two_revisions_of_one_release(self):
        sources = self.root / "base-image/ubuntu/sources"
        r1 = sources.read_text()
        r2 = r1.replace("-r1=", "-r2=").replace("20261212", "20261220")
        for order in (r1 + r2, r2 + r1):
            sources.write_text(order)
            self.assertEqual(c.upstream(self.repo, self.stream("20261129", "20261212", "20261215", "20261220")), [])
            report = c.upstream(self.repo, self.stream("20261212", "20261215", "20261220", "20261225"))
            self.assertEqual((len(report), "serial 20261225 is newer than the pinned 20261220" in report[0]), (1, True))


if __name__ == "__main__":
    unittest.main()
