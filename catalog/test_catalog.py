#!/usr/bin/env python3
"""Offline tests of catalog.py: python3 catalog/test_catalog.py

Each test works on a temporary copy of this repository. Needs git, Docker Compose and sh; no daemon, no network and
nothing of macOS.
"""
import hashlib
import json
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

    def site(self, assets=None):
        return self.repo.site(lambda tag: c.local(tag, assets) if assets else None)


class Recipes(Copy):
    def test_committed_recipes(self):
        bases, apps, tags = self.repo.check()
        self.assertEqual(([b["id"] for b in bases], [a["path"] for a in apps], tags), ([BASE, MAC], [LLAMA, MLX, RECIPE], []))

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
        self.commit()
        page, problems = self.site(assets)
        self.assertIn("cloud-init document", problems[0])
        self.assertNotIn("utm://", page)

    def test_app_change_keeps_the_base(self):
        assets, before = self.build(), self.repo.bases()
        self.edit(f"{RECIPE}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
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
                                        (f"{LLAMA}/.env.example", "MODEL_PATH=/Users/vmuser/models/model.gguf", "MODEL_PATH=", "MODEL_PATH is missing or empty"),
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
        self.assertEqual([a["files"] for a in self.repo.check()[1] if a["name"] == "mlx-lm"], [["mise.toml"]])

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
                                (lambda: (self.root / MLX).rename(self.root / "apps/macos/mlx-lm/0.32.2-r2"), f"{MLX}: this revision exists in target and was removed or renamed"),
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
        shutil.copytree(self.root / LLAMA, self.root / "apps/macos/llama.cpp/b13526-r2")
        self.edit("apps/macos/llama.cpp/b13526-r2/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        shutil.copytree(self.root / "base-image/macos/27/r1", self.root / "base-image/macos/27/r2")
        sources = self.root / MAC_SOURCES
        sources.write_text(sources.read_text() + sources.read_text()[sources.read_text().index("[27-"):].replace("-r1]", "-r2]"))
        self.commit()
        new_bases, apps, _ = self.repo.check("target")
        self.assertEqual(([b["id"] for b in new_bases], [b for b in new_bases if b["id"] != "macos-27-arm64-r2"]), ([BASE, "macos-27-arm64-r2", MAC], bases))
        self.assertEqual([a["path"] for a in apps if a["name"] == "llama.cpp" and a["os"] == "macos"], ["apps/macos/llama.cpp/b13526-r2", LLAMA])

    def test_page_offers_no_macos_download(self):
        page, problems = self.site(self.build())
        ubuntu, macos = page.split(f'<h2 id="{MAC}">')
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
