#!/usr/bin/env python3
"""Offline tests of catalog.py: python3 catalog/test_catalog.py

Each test works on a temporary copy of this repository. Needs git, Docker Compose and sh; no daemon, no network and
nothing of macOS. The test of the page's script also needs node and is skipped without it.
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

BASE, DEB, MAC = "ubuntu-26.04-arm64-r1", "debian-13-arm64-r1", "macos-27-arm64-r1"
SOURCES = {system: f"base-image/{system}/sources" for system in c.SYSTEMS}
CLOUD_INIT, DEB_CLOUD_INIT, BUILD_TOML = "base-image/ubuntu/26.04/r1/cloud-init.yaml", "base-image/debian/13/r1/cloud-init.yaml", "base-image/macos/27/r1/build.toml"
INPUTS = {BASE: CLOUD_INIT, DEB: DEB_CLOUD_INIT, MAC: BUILD_TOML}
RECIPE2 = "apps/linux/llama.cpp/b13499-r2"
# An earlier revision of three applications. The catalog holds none: a test that needs two revisions of one application
# makes these in its own copy with older(), from the files of the revision the catalog has.
RECIPE, LLAMA, MLX = "apps/linux/llama.cpp/b13499-r1", "apps/macos/llama.cpp/b13526-r1", "apps/macos/mlx-lm/0.32.2-r1"
LLAMA2, MLX2 = "apps/macos/llama.cpp/b13526-r2", "apps/macos/mlx-lm/0.32.2-r2"
TORCH = "apps/macos/pytorch/2.16.0-r1"
COMFY = "apps/macos/comfyui/0.50.0-r1"
SD = "apps/linux/stable-diffusion/5.3.1-r1"
GUIDE = "apps/linux/llama.cpp/README.md"
RESULTS = {BASE: "docs/results/ubuntu-26.04-arm64-r1.md", DEB: "docs/results/r1-bases-2026-12-29.md", MAC: "docs/results/macos-27-arm64-r1.md"}


# What a record names when its run was of the build that `build()` publishes: that archive and that builder.
PUBLISHED = {"archive_sha256": hashlib.sha256(b"archive").hexdigest(), "builder_commit": "b" * 40}
DOWNLOADS = "utm-recipes/releases/download"                                                         # where a release of a base is, and nothing else of the site


def archive(tag):
    return f"https://github.com/romancone/{DOWNLOADS}/{tag}/{tag}-utm.zip"


def section(page, tag):
    """What the first page says about one base."""
    return page.split(f'<h2 id="{tag}">')[1].split('<h2 id="')[0]


def page_data(page):
    """The data an application page gives its script."""
    return json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)[1].replace("<\\/", "</"))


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
        self.git("commit", "-q", "--allow-empty", "-m", "test")
        return self.git("rev-parse", "HEAD")

    def edit(self, path, old, new):
        text = (self.root / path).read_text()
        self.assertIn(old, text)
        (self.root / path).write_text(text.replace(old, new, 1))

    def base(self, tag):
        return next(b for b in self.repo.bases() if b["id"] == tag)

    def older(self):
        """Gives llama.cpp on both platforms and MLX LM an earlier revision, r1, with the files of r2. A fixture: it
        exists only in the temporary copy, for the tests of what two revisions of one application share and do not."""
        for earlier, current in ((RECIPE, RECIPE2), (LLAMA, LLAMA2), (MLX, MLX2)):
            shutil.copytree(self.root / current, self.root / earlier)
        return self.commit()

    def unrecorded(self, name):
        """Removes the records of an application or a base: a record must name something the catalog still has."""
        blocks = (self.root / c.TESTED).read_text().split("\n[[tested]]\n")
        (self.root / c.TESTED).write_text("\n[[tested]]\n".join(b for b in blocks if f'= "{name}"\n' not in b))

    def record(self, tag, path, **more):
        """Adds the record of a run of exactly this recipe on exactly this base, with the inputs the copy has now. It
        is a fixture: it stands for a run, and exists only in the temporary copy."""
        base, app = self.base(tag), next(a for a in self.repo.apps() if a["path"] == path)
        lines = ["", "[[tested]]", f'base = "{tag}"', f'application = "{c.identifier(app)}"', f'runtime = "{app["runtime"]}"',
                 f'backend = "{app["backends"][0]}"', f'evidence = "{RESULTS[tag]}"', "", "[tested.base_inputs]",
                 *(f'{k} = "{v}"' for k, v in {**c.base_inputs(base), **more}.items()), "", "[tested.application_files]", *(f'"{k}" = "{v}"' for k, v in app["hashes"].items()), ""]
        with open(self.root / c.TESTED, "a") as f:
            f.write("\n".join(lines))

    def fails(self, text, call, *args, **kwargs):
        with self.assertRaises(c.CatalogError) as raised:
            call(*args, **kwargs)
        self.assertIn(text, str(raised.exception))

    def build(self, tag=DEB, **manifest):
        """A release folder for one Linux base, with a small stand-in archive and the public manifest of the committed
        recipe: ten values, with the one source digest of its guest."""
        base, assets = self.base(tag), self.tmp / "assets" / tag
        digest = c.SYSTEMS[base["os"]]["digest"]
        assets.mkdir(parents=True)
        (assets / f"{tag}-utm.zip").write_bytes(b"archive")
        (assets / f"{tag}.manifest.json").write_text(json.dumps({
            "os": base["os"], "release": base["release"], "arch": "arm64", "revision": base["revision"], "built_utc": "2026-12-22T22:25:27Z",
            "sha256": hashlib.sha256(b"archive").hexdigest(),
            "recipe": {"commit": self.git("rev-parse", "HEAD"), f"source_{digest}": base["source"][digest], "cloud_init_sha256": base["input"]["sha256"]},
            "builder": {"commit": "b" * 40},
            **manifest}))
        return assets

    def unbuild(self):
        shutil.rmtree(self.tmp / "assets")

    def files(self):
        """The site, with the releases that build() made: each tag has its own folder, as each has its own release."""
        return self.repo.site(lambda tag: c.local(tag, self.tmp / "assets" / tag))

    def site(self):
        files, problems = self.files()
        return files["index.html"], problems

    def offered(self, files):
        """Every place of the site that offers a download: none of them may exist for a release that does not match."""
        return sorted(name for name, text in files.items() if "utm://" in text or DOWNLOADS in text)


class Recipes(Copy):
    def test_committed_recipes(self):
        bases, apps, frozen = self.repo.check()
        self.assertEqual(([b["id"] for b in bases], [a["path"] for a in apps], frozen), ([BASE, DEB, MAC], [RECIPE2, SD, COMFY, LLAMA2, MLX2, TORCH], None))
        self.assertEqual([(b["os"], b["platform"], b["input"]["path"]) for b in bases], [("ubuntu", "linux", CLOUD_INIT), ("debian", "linux", DEB_CLOUD_INIT), ("macos", "macos", BUILD_TOML)])
        self.assertEqual({a["os"] for a in apps}, {"linux", "macos"})
        # A record holds the publisher's build, the address and the one digest of its guest, and nothing else.
        self.assertEqual([sorted(b["source"]) for b in bases], [["build", "sha256", "url"], ["build", "sha512", "url"], ["build", "sha256", "url"]])
        self.assertEqual([len(b["source"][c.SYSTEMS[b["os"]]["digest"]]) for b in bases], [64, 128, 64])

    def test_missing_conflicting_or_mismatched_source_pins(self):
        for system, rules in c.SYSTEMS.items():
            sources = self.root / SOURCES[system]
            text = sources.read_text()
            key = re.search(r'^\["(.+)"\]$', text, re.M)[1]
            digest, other = rules["digest"], "sha512" if rules["digest"] == "sha256" else "sha256"
            record, build = text[text.index("["):], re.search(r'^build = "(.+)"$', text, re.M)[1]
            line = re.search(rf'^{digest} = ".+"\n', text, re.M)[0]
            cases = [(text.replace(line, ""), f"the source digest {digest} is missing"),
                     (text.replace(f'{digest} = "', f'{digest} = "z'), "lowercase hex digits"),
                     (text.replace(line, line.upper().replace(digest.upper(), digest)), "lowercase hex digits"),
                     (text.replace(line, line[:-10] + '"\n'), "lowercase hex digits"),
                     (text.replace(f'{digest} = "', f'{other} = "'), f"{other} is not the digest of this guest"),
                     (text + f'{other} = "{"0" * (128 if other == "sha512" else 64)}"\n', "sha256 and sha512 are both given"),
                     (text + f'builder_commit = "{"5" * 40}"\n', "unknown key builder_commit"),
                     (text + 'builder = "https://github.com/romancone/utm-cli"\n', "no builder pin"),
                     (text + 'version = "1"\n', "unknown key version"),
                     (text.replace("https://", "http://"), "not an https address"),
                     (text.replace(f'build = "{build}"\n', ""), "expected build, url"),
                     (text.replace(f'build = "{build}"', "build = 7"), "every value is a string"),
                     (text.replace(f'["{key}"]', f'["{key.replace("arm64", "amd64")}"]'), "expected a table"),
                     (text.replace(f'["{key}"]', '["latest"]'), "expected a table"),
                     (text.replace(f'["{key}"]', f'["{key}"]\nnote = 1\n["{key}"]'), SOURCES[system]),                  # the same key twice
                     (text + record, SOURCES[system]),
                     ("", "no pin"), (text.replace(f'["{key}"]', f'["{key[:-1]}2"]'), f"no pin for {key}")]
            if "." in key:                                                                              # unquoted, a dotted release is two keys
                cases.append((text.replace(f'["{key}"]', f'[{key}]'), "expected a table"))
            cases += {"ubuntu": [(text.replace(f'build = "{build}"', 'build = "20261213"'), "not the one of serial 20261213"),
                                 (text.replace("cloud-images.ubuntu.com", "example.com"), "not a Canonical"),
                                 (text.replace(f'build = "{build}"', 'build = "resolute"'), "Canonical serial")],
                      "debian": [(text.replace(f'build = "{build}"', 'build = "20261217"'), "full Debian build identifier"),
                                 (text.replace(f'build = "{build}"', 'build = "20261218-2700"'), "not Debian's generic ARM64 cloud image of Debian 13, build 20261218-2700"),
                                 (text.replace("generic-arm64", "genericcloud-arm64"), "not Debian's generic ARM64 cloud image"),
                                 (text.replace("cloud.debian.org", "example.com"), "not Debian's generic ARM64 cloud image")],
                      "macos": [(text.replace(f'build = "{build}"', 'build = "26C91"'), "not Apple's restore image of macOS 27, build 26C91"),
                                (text.replace("UniversalMac_27.3", "UniversalMac_26.3"), "not Apple's restore image of macOS 27"),
                                (text.replace("updates.cdn-apple.com", "example.com"), "not Apple's restore image"),
                                (text.replace(f'build = "{build}"', 'build = "27.3"'), "macOS build")]}[system]
            for broken, message in cases:
                with self.subTest(system=system, message=message):
                    sources.write_text(broken)
                    self.fails(message, self.repo.check)
            sources.write_text(text + record.replace(f'["{key}"]', f'["{key[:-1]}2"]'))
            self.fails(f"no recipe folder for {system}-{key[:-1]}2", self.repo.check)
            sources.unlink()
            self.fails(f"the source records of {rules['title']} are missing", self.repo.check)
            sources.write_text(text)
            self.repo.check()

    def test_a_base_revision_holds_its_one_build_input_and_nothing_else(self):
        for tag, path in INPUTS.items():
            document, folder = self.root / path, (self.root / path).parent
            other = "build.toml" if document.name == "cloud-init.yaml" else "cloud-init.yaml"
            for name in (other, "user-data", "meta-data", "sources", ".hidden", "notes.md", "nested/file"):
                with self.subTest(base=tag, extra=name):
                    target = folder / name
                    target.parent.mkdir(exist_ok=True)
                    target.write_text("x")
                    self.fails("extra file", self.repo.check)
                    target.unlink()
                    if target.parent != folder:
                        target.parent.rmdir()
            text = document.read_text()
            document.unlink()
            self.fails(f"{folder.relative_to(self.root).as_posix()}: {document.name} is missing", self.repo.check)        # a pinned base without its input
            document.symlink_to(self.root / "README.md")
            self.fails("symlinks", self.repo.check)
            document.unlink()
            document.write_text(text)
            (folder.parent.parent / "notes").write_text("x")
            self.fails("extra file", self.repo.check)
            (folder.parent.parent / "notes").unlink()
        (self.root / "base-image/fedora").mkdir()
        self.fails("expected exactly the folders debian, macos, ubuntu", self.repo.check)

    def test_container_image_without_digest(self):
        image = "ghcr.io/ggml-org/llama.cpp"
        self.edit(f"{RECIPE2}/compose.yaml", f"image: {image}@sha256:", f"image: {image}:server-vulkan # ")
        self.fails("pinned by digest", self.repo.check)

    def test_port_outside_loopback(self):
        self.edit(f"{RECIPE2}/compose.yaml", "- 127.0.0.1:${LLAMA_PORT:-8080}:8080", "- ${LLAMA_PORT:-8080}:8080")
        self.fails("outside loopback", self.repo.check)

    def test_extra_recipe_files(self):
        for path in (f"{RECIPE2}/run.sh", f"{RECIPE2}/.hidden", f"{RECIPE2}/nested/file", f"{LLAMA2}/run.sh", f"{LLAMA2}/.env", f"{LLAMA2}/uv.lock", f"{MLX2}/nested/file"):
            target = self.root / path
            target.parent.mkdir(exist_ok=True)
            target.write_text("x")
            self.fails("extra file", self.repo.check)
            target.unlink()
        (self.root / RECIPE2 / "link").symlink_to("compose.yaml")
        self.fails("symlinks", self.repo.check)

    def test_linux_applications_have_one_home_shared_by_ubuntu_and_debian(self):
        bases, apps, _ = self.repo.check()
        linux = [a for a in apps if a["os"] == "linux"]
        self.assertEqual(([a["path"] for a in linux], sorted(p.name for p in (self.root / "apps").iterdir())), ([RECIPE2, SD], ["linux", "macos"]))
        for app in linux:
            self.assertEqual([b["id"] for b in c.eligible(app, bases)], [BASE, DEB])
        self.assertEqual([b["id"] for b in c.eligible(next(a for a in apps if a["path"] == MLX2), bases)], [MAC])
        # The former path is gone and not accepted beside the new one: no alias and no copy.
        shutil.copytree(self.root / "apps/linux", self.root / "apps/ubuntu")
        self.fails("apps/: expected exactly the folders linux, macos", self.repo.check)


class Releases(Copy):
    """Download and Open in UTM exist for a Debian base only, and only while its exact release is there, complete and
    the same as the recipe. An Ubuntu base and a macOS base are never a download, whatever release has their name."""

    def test_matching_release(self):
        for tag, other in ((DEB, BASE),):
            with self.subTest(tag):
                self.build(tag)
                files, problems = self.files()
                index, zip_url = files["index.html"], archive(tag)
                mine = section(index, tag)
                self.assertEqual(problems, [])
                opened = re.search(r'href="utm://downloadVM\?url=([^"]+)"', mine)[1]
                self.assertEqual((urllib.parse.unquote(opened), "%25" in opened, "/" in opened), (zip_url, False, False))       # the direct address, encoded once
                for address in (zip_url, zip_url.replace("-utm.zip", ".manifest.json")):
                    self.assertIn(f'href="{address}"', mine)
                self.assertIn(hashlib.sha256(b"archive").hexdigest(), mine)
                self.assertEqual((index.count("utm://downloadVM"), "utm://" in section(index, other), DOWNLOADS in section(index, other), DOWNLOADS in section(index, MAC)), (1, False, False, False))
                # The application pages offer the same download for that base and for no other.
                for path in (RECIPE2, SD):
                    offers = {o["id"]: o["download"] for o in page_data(files[f"{path}/index.html"])["bases"]}
                    self.assertEqual((offers[other], offers[tag]["url"], urllib.parse.unquote(offers[tag]["open"]), offers[tag]["manifest"], offers[tag]["sha256"]),
                                     (None, zip_url, "utm://downloadVM?url=" + zip_url, zip_url.replace("-utm.zip", ".manifest.json"), hashlib.sha256(b"archive").hexdigest()))
                self.assertEqual(self.offered(files), [f"{RECIPE2}/index.html", f"{SD}/index.html", "index.html"])
                self.assertEqual(self.files()[0], files)
                self.unbuild()

    def test_without_a_release_every_base_is_still_built_with_the_installed_tool(self):
        files, problems = self.files()
        page, commit = files["index.html"], self.git("rev-parse", "HEAD")
        self.assertEqual((problems, self.offered(files)), ([], []))
        for tag in (BASE, DEB, MAC):
            mine = section(page, tag)
            for text in (f"<pre>utm-cli build --base {tag} \\\n  --catalog-commit {commit} \\\n  --output {c.OUTPUT}/{tag}</pre>", f"utm-cli {c.CLI_VERSION} or later",
                         "no checkout of any repository", f"--base {c.OUTPUT}/{tag}/{tag}.utm</code>", c.sha256(self.root / INPUTS[tag]), f"{c.SYSTEMS[tag.split('-')[0]]['guide']}\">Build guide</a>"):
                self.assertIn(text, mine)
            for absent in ("git clone", "git -C", "checkout --detach", "builder/", "--restore-url", "--source-commit"):
                self.assertNotIn(absent, mine)
        for text in ("Ubuntu 26.04 ARM64 r1", "serial 20261212", "SHA-256 <code>7fd0f52ad740e2ab", "llama.cpp b13499-r2", "@sha256:", "This VM is not offered as a download"):
            self.assertIn(text, section(page, BASE))
        for text in ("Debian 13 ARM64 r1", "build 20261217-2695", "SHA-512 <code>659b0c994ed75fc7", "llama.cpp b13499-r2", "No verified download"):
            self.assertIn(text, section(page, DEB))

    def test_incomplete_release(self):
        for tag in (DEB,):
            with self.subTest(tag):
                assets = self.build(tag)
                zip_file, manifest = assets / f"{tag}-utm.zip", assets / f"{tag}.manifest.json"
                (assets / "SHA256SUMS").write_text("x")                                               # a third file
                files, problems = self.files()
                self.assertIn(f"{tag}: the release must hold exactly", problems[0])
                self.assertEqual(self.offered(files), [])
                (assets / "SHA256SUMS").unlink()
                zip_file.unlink()                                                                     # the manifest without its archive
                files, problems = self.files()
                self.assertIn("exactly", problems[0])
                self.assertEqual(self.offered(files), [])
                # The archive without its manifest, as a release reports it.
                asset = {"url": archive(tag), "size": 7, "sha256": hashlib.sha256(b"archive").hexdigest()}
                self.assertEqual((self.repo.release(self.base(tag), {zip_file.name: asset})[0], self.repo.release(self.base(tag), {})[0]), (None, None))
                self.assertIn("not nothing", self.repo.release(self.base(tag), {})[1])
                zip_file.write_bytes(b"archive")
                for text in ("not JSON", "[]", '"text"', json.dumps({k: v for k, v in json.loads(manifest.read_text()).items() if k != "built_utc"})):
                    manifest.write_text(text)
                    files, problems = self.files()
                    self.assertIn("ten public fields", problems[0])
                    self.assertEqual(self.offered(files), [])
                self.unbuild()

    def test_stale_or_mismatched_release(self):
        for tag in (DEB,):
            good = json.loads((self.build(tag) / f"{tag}.manifest.json").read_text())
            self.unbuild()
            digest = c.SYSTEMS[tag.split("-")[0]]["digest"]
            mine, foreign = f"source_{digest}", "source_sha512" if digest == "sha256" else "source_sha256"
            source = good["recipe"][mine]
            builds = {"cloud-init document": {"recipe": {**good["recipe"], "cloud_init_sha256": "0" * 64}},
                      "source image": {"recipe": {**good["recipe"], mine: "0" * len(source)}},
                      "recipe commit": {"recipe": {**good["recipe"], "commit": "0" * 40}},
                      "archive SHA-256": {"sha256": "0" * 64}, "name": {"revision": "r2"}, "(name)": {"os": "debian" if tag == BASE else "ubuntu"},
                      "builder commit": {"builder": {"commit": "main"}},
                      # Exactly ten values: no other field, no missing one, and exactly the source digest of this guest.
                      "ten public fields": {"packages": {}}, "ten public fields,": {"builder": {"commit": "0" * 40, "version": "0.5.0"}}, "ten public fields, with": {"sha256": 7},
                      f"recipe.{mine} as the one source digest": {"recipe": {k: v for k, v in good["recipe"].items() if k != mine} | {foreign: source}},
                      f"with recipe.{mine}": {"recipe": {**good["recipe"], foreign: "0" * 64}},
                      "the one source digest": {"recipe": {k: v for k, v in good["recipe"].items() if k != mine}}}
            for what, manifest in builds.items():
                with self.subTest(tag=tag, what=what):
                    self.build(tag, **manifest)
                    files, problems = self.files()
                    self.assertEqual(len(problems), 1)
                    self.assertIn(what, problems[0])
                    self.assertIn("no download is offered", problems[0])
                    self.assertEqual(self.offered(files), [])
                    self.assertIn("No verified download", section(files["index.html"], tag))
                    self.unbuild()

    def test_recipe_changed_after_the_build(self):
        for tag in (DEB,):
            with self.subTest(tag):
                self.build(tag)
                self.edit(INPUTS[tag], "package_upgrade: false", "package_upgrade: true")
                self.commit()
                files, problems = self.files()
                self.assertIn(f"{tag}: the release does not match this recipe (cloud-init document)", problems[0])
                self.assertEqual(self.offered(files), [])
                self.unbuild()

    def test_a_source_record_changed_after_the_build(self):
        for tag, digest in ((DEB, "sha512"),):
            with self.subTest(tag):
                self.build(tag)
                first = re.search(rf'{digest} = "(.)', (self.root / SOURCES[tag.split("-")[0]]).read_text())[1]
                self.edit(SOURCES[tag.split("-")[0]], f'{digest} = "{first}', f'{digest} = "{"1" if first == "0" else "0"}')
                self.commit()
                files, problems = self.files()
                self.assertIn("(source image)", problems[0])
                self.assertEqual(self.offered(files), [])
                self.unbuild()

    def test_app_change_keeps_the_base(self):
        self.build()
        before = self.repo.bases()
        self.edit(f"{RECIPE2}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.commit()
        self.assertEqual(self.repo.bases(), before)
        page, problems = self.site()
        self.assertEqual((problems, f'href="{archive(DEB)}"' in page), ([], True))

    def test_another_revision_gets_no_download_and_no_other_archive_stands_in(self):
        for tag, system, release in ((DEB, "debian", "13"),):
            with self.subTest(tag):
                self.build(tag)
                shutil.copytree(self.root / f"base-image/{system}/{release}/r1", self.root / f"base-image/{system}/{release}/r2")
                sources = self.root / SOURCES[system]
                text = sources.read_text()
                sources.write_text(text + text[text.index("["):].replace('-r1"]', '-r2"]'))
                self.commit()
                files, problems = self.files()
                newer, older = section(files["index.html"], tag[:-1] + "2"), section(files["index.html"], tag)
                self.assertEqual((problems, "utm://" in newer, DOWNLOADS in newer, "No verified download" in newer, "Not tested yet" in newer, "utm://" in older), ([], False, False, True, True, True))
                offers = {o["id"]: o["download"] for o in page_data(files[f"{RECIPE2}/index.html"])["bases"]}
                self.assertEqual((offers[tag[:-1] + "2"], offers[tag]["url"]), (None, archive(tag)))
                self.unbuild()
                self.git("reset", "-q", "--hard", "HEAD~1")

    def test_an_ubuntu_release_that_matches_is_never_looked_up_and_never_offered(self):
        # A release of Ubuntu that is complete and the same as the recipe, as the one Debian would be offered with.
        assets = self.build(BASE)
        self.assertEqual(self.repo.release(self.base(BASE), c.local(BASE, assets))[1], None)           # it does match
        asked = []
        files, problems = self.repo.site(lambda tag: asked.append(tag) or c.local(tag, self.tmp / "assets" / tag))
        self.assertEqual((asked, problems, self.offered(files)), ([DEB], [], []))
        ubuntu = section(files["index.html"], BASE)
        for absent in ("utm://", DOWNLOADS, "Open in UTM", "-utm.zip", "manifest.json", "No verified download"):
            self.assertNotIn(absent, ubuntu)
        for text in ("This VM is not offered as a download", f"<pre>utm-cli build --base {BASE} ", f"--base {c.OUTPUT}/{BASE}/{BASE}.utm</code>"):
            self.assertIn(text, ubuntu)
        for path in (RECIPE2, SD):
            offers = {o["id"]: (o["download"], o["downloadable"]) for o in page_data(files[f"{path}/index.html"])["bases"]}
            self.assertEqual((offers, "utm://" in files[f"{path}/index.html"], DOWNLOADS in files[f"{path}/parameters.json"]), ({BASE: (None, False), DEB: (None, True)}, False, False))
        # A record of a run on that very archive does not bring it back, and a stale release of Ubuntu is no problem to report.
        self.record(BASE, RECIPE2, **PUBLISHED)
        self.commit()
        self.assertEqual(self.offered(self.files()[0]), [])
        self.unbuild()
        self.build(BASE, sha256="0" * 64)
        files, problems = self.files()
        self.assertEqual((problems, self.offered(files)), ([], []))
        if shutil.which("node"):
            page = self.tmp / "page.html"
            page.write_text(files[f"{RECIPE2}/index.html"])
            r = subprocess.run(["node", str(HERE / "test_generator.mjs"), str(page), f"#base={BASE}", json.dumps([["own", False]])], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            for state in json.loads(r.stdout)["states"]:
                self.assertEqual((state["base"], state["downloads"]), (BASE, None))
                self.assertIn(f"--base {c.OUTPUT}/{BASE}/{BASE}.utm", state["command"])
                self.assertIn(f"{BASE} is not offered as a download", state["nodownload"])
        # With both releases in place the site offers Debian's and nothing else.
        self.unbuild()
        self.build(BASE)
        self.build(DEB)
        files, problems = self.files()
        self.assertEqual((problems, files["index.html"].count("utm://downloadVM"), "utm://" in section(files["index.html"], BASE), DOWNLOADS in section(files["index.html"], BASE)), ([], 1, False, False))

    def test_a_macos_base_is_never_looked_up_and_never_offered(self):
        asked = []
        files, problems = self.repo.site(lambda tag: asked.append(tag))
        self.assertEqual((asked, problems), ([DEB], []))
        self.build(BASE)
        self.build(DEB)
        files, problems = self.files()
        macos = section(files["index.html"], MAC)
        self.assertEqual((problems, files["index.html"].count("utm://downloadVM")), ([], 1))
        for absent in ("utm://", DOWNLOADS, ".ipsw", "updates.cdn-apple.com", "Open in UTM", "utm-cli/tree", "b13499"):
            self.assertNotIn(absent, macos)
        for text in ("macOS 27 ARM64 r1", "27.3, build <code>26C62</code>", "4a7db30fe135832b8955753c21722894324640f6cf772a5cb7522cda31d9cb87", "docs/build-macos.md",
                     c.sha256(self.root / BUILD_TOML), "llama.cpp b13526-r2", "mlx-lm 0.32.2-r2", "sha256:4e5908c1dcbea76e7465485be630e2799a56dab5015f1fbed447546a7f7c40d5", "mlx-lm==0.32.2",
                     "capability shim by default", "without the capability shim by default", "JupyterLab 4.7.0", "--automate-consent", "--no-screen-sharing", "There is no download of this VM"):
            self.assertIn(text, macos)
        self.assertNotIn("b13526", section(files["index.html"], BASE) + section(files["index.html"], DEB))
        for path in (LLAMA2, MLX2):
            self.assertEqual(([(o["id"], o["download"], o["local_only"]) for o in page_data(files[f"{path}/index.html"])["bases"]], "utm://" in files[f"{path}/index.html"]), ([(MAC, None, True)], False))

    def test_published_release(self):
        asset = {"name": "a.zip", "browser_download_url": "https://example.com/a.zip", "size": 3, "digest": "sha256:" + "a" * 64}
        answers = {None: None, "draft": json.dumps({"draft": True, "assets": [asset]}), "public": json.dumps({"draft": False, "assets": [asset, {**asset, "name": "old", "digest": None}]})}
        self.assertEqual([c.published(BASE, lambda address: answers[key]) for key in (None, "draft")], [None, None])
        self.assertEqual(c.published(BASE, lambda address: answers["public"]),
                         {"a.zip": {"url": "https://example.com/a.zip", "size": 3, "sha256": "a" * 64}, "old": {"url": "https://example.com/a.zip", "size": 3, "sha256": ""}})
        # An asset whose digest the host does not report cannot equal the manifest's: no download.
        assets = self.build()
        reported = {p.name: {"url": archive(DEB), "size": 7, "sha256": "", "path": p} for p in assets.iterdir()}
        self.assertIn("archive SHA-256", self.repo.release(self.base(DEB), reported)[1])

    def test_a_release_prepared_from_local_files_must_match(self):
        command = [sys.executable, str(self.root / "catalog/catalog.py"), "site", str(self.tmp / "site"), "--assets"]
        good = subprocess.run([*command, str(self.build(DEB))], capture_output=True, text=True)
        self.assertEqual((good.returncode, "index.html with 1 download" in good.stdout), (0, True), good.stderr)
        self.unbuild()
        stale = subprocess.run([*command, str(self.build(DEB, sha256="0" * 64))], capture_output=True, text=True)
        self.assertEqual((stale.returncode, "archive SHA-256" in stale.stderr), (1, True), stale.stderr)
        self.assertNotIn("utm://", (self.tmp / "site/index.html").read_text())


class MacOS(Copy):
    def start(self, recipe, **values):
        return c.start_command(self.root / recipe, **values)

    def test_build_toml_holds_the_builder_pins_and_nothing_else(self):
        build = self.root / BUILD_TOML
        text = build.read_text()
        for broken, message in ((text.replace('archive_binary = "mise/bin/mise"\n', ""), "expected exactly"), (text + '[restore]\nbuild = "26C62"\n', "expected exactly"),
                                (text + '[builder]\ncommit = "x"\n', "expected exactly"), (text.replace('"mise/bin/mise"', '"/mise/bin/mise"'), "relative path"),
                                (text.replace('"mise/bin/mise"', '"../mise"'), "relative path"), (text.replace('version = "0.14.0"', 'version = "0.14.1"'), "version 0.14.1"),
                                (text.replace('sha256 = "9f', 'sha256 = "9g'), "64 hex"), (text.replace('commit = "043f13c29d', 'commit = "main'), "full commit"),
                                (text.replace('jupyterlab = "4.7.0"\n', ""), "[workspace] with jupyterlab and python"), (text.replace('python = "3.12.16"', 'python = "3"'), "exact versions"),
                                (text.replace('jupyterlab = "4.7.0"', 'jupyterlab = "latest"'), "exact versions"), (text + 'token = "x"\n', "expected exactly"),
                                (text[:text.index("[workspace]")], "expected exactly"), (text + text, BUILD_TOML)):
            build.write_text(broken)
            self.fails(message, self.repo.check)

    def test_application_pins(self):
        for path, old, new, message in ((f"{LLAMA2}/mise.toml", 'version = "13526"', 'version = "13527"', "macOS ARM64 asset of b13527"),
                                        (f"{LLAMA2}/mise.toml", 'checksum = "sha256:', 'checksum = "md5:', "sha256 checksum"),
                                        (f"{LLAMA2}/mise.toml", "arm64.tar.gz", "x64.tar.gz", "macOS ARM64 asset"),
                                        (f"{MLX2}/mise.toml", "mlx-lm==0.32.2", "mlx-lm==0.32.1", "nothing pins the upstream release 0.32.2"),
                                        (f"{MLX2}/mise.toml", 'UV_EXCLUDE_NEWER = "2026-12-25T00:00:00Z"', 'UV_EXCLUDE_NEWER = "yesterday"', "UV_EXCLUDE_NEWER"),
                                        (f"{LLAMA2}/mise.toml", "--host 127.0.0.1", "--host 0.0.0.0", "127.0.0.1 only"),
                                        (f"{MLX2}/mise.toml", "[tasks.install]\nrun = 'uv", "[tasks.install]\nrun = 'curl -O https://example.com/model && uv", "download no model"),
                                        (f"{LLAMA2}/.env.example", "MODEL_PATH=\n", "MODEL=x\n", "MODEL_PATH is missing"),
                                        (f"{LLAMA2}/.env.example", "PORT=8080", "LISTEN_PORT=8080", "UTM_VAR_API refers to {PORT}, which the file does not set"),
                                        (f"{LLAMA2}/mise.toml", "${METAL_SHIM:-on}", "${METAL_SHIM:-off}", "disagree about the default of METAL_SHIM"),
                                        (f"{LLAMA2}/.env.example", "METAL_SHIM=on", "METAL_SHIM=off", "disagree about the default of METAL_SHIM")):
            self.edit(path, old, new)
            self.fails(message, self.repo.check)
            self.git("checkout", "-q", "--", ".")
        (self.root / LLAMA2 / ".env.example").unlink()
        self.fails(".env.example is missing", self.repo.check)
        (self.root / MLX2 / ".env.example").unlink()
        self.git("checkout", "-q", "--", LLAMA2)
        self.fails("points to .env.example, which is missing", self.repo.check)

    def test_llama_model_path_context_size_and_backend(self):
        model = "@/model.gguf"
        status, said, command = self.start(LLAMA2, MODEL_PATH=model)
        self.assertEqual((status, command[:3], said), (0, ["utm-metal-shim", "run", "bin/llama-server"], ["llama.cpp: starting through the Metal capability shim (METAL_SHIM=on)"]))
        larger = self.start(LLAMA2, MODEL_PATH=model, CONTEXT_SIZE="8192")[2]
        at = command.index("--ctx-size") + 1
        self.assertEqual((command[at], larger[at], command[:at], command[at + 1:]), ("4096", "8192", larger[:at], larger[at + 1:]))
        self.assertEqual(command[command.index("--model") + 1], "model.gguf")
        status, said, stock = self.start(LLAMA2, MODEL_PATH=model, METAL_SHIM="off")
        self.assertEqual((status, stock, said), (0, ["llama-server", *command[3:]], ["llama.cpp: stock Metal, no capability shim (METAL_SHIM=off)"]))
        for values, message in (({"MODEL_PATH": "@/none.gguf"}, "MODEL_PATH is not a file"), ({"MODEL_PATH": "@/model"}, "MODEL_PATH is not a file"),
                                ({"MODEL_PATH": model, "METAL_SHIM": "auto"}, "METAL_SHIM must be on or off")):
            status, said, command = self.start(LLAMA2, **values)
            self.assertEqual((status != 0, command), (True, None))
            self.assertIn(message, " ".join(said))

    def test_mlx_starts_without_the_shim_unless_asked(self):
        status, said, command = self.start(MLX2, MODEL_PATH="@/model")
        self.assertEqual((status, command, said), (0, ["mlx_lm.server", "--host", "127.0.0.1", "--port", "8080", "--model", "model"], ["mlx-lm: stock Metal, no capability shim (METAL_SHIM=off)"]))
        self.assertEqual(self.start(MLX2, MODEL_PATH="@/model", METAL_SHIM="on")[2][:2], ["utm-metal-shim", "run"])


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
        self.assertEqual([(i["name"], i["scheme"], i["port_variable"], i["path"], i["default_port"], i.get("check")) for i in c.interfaces(c.env_example(example.read_text(), "x"), "x")],
                         [("API", "http", "LLAMA_PORT", "/v1", 8080, "/models"), ("WEB_UI", "http", "LLAMA_PORT", "/", 8080, None)])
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
        self.assertEqual(c.interfaces(c.env_example(text.replace("UTM_VAR_", "# UTM_VAR_").replace("UTM_CHECK_", "# UTM_CHECK_"), "x"), "x"), [])

    def test_a_check_is_one_path_under_an_http_interface_and_never_a_setting(self):
        ok = {"P": "8080", "UTM_VAR_API": "{P}/v1", "UTM_VAR_UI": "https://{P}/", "UTM_VAR_EVENTS": "ws://{P}/events", "UTM_VAR_RAW": "tcp://{P}"}
        checks = lambda **more: {i["name"]: i.get("check") for i in c.interfaces({**ok, **more}, "x")}
        self.assertEqual(checks(), {"API": None, "UI": None, "EVENTS": None, "RAW": None})                # optional: without one nothing is exported
        self.assertNotIn("check", c.interfaces(ok, "x")[0])
        self.assertEqual(checks(UTM_CHECK_API="/models", UTM_CHECK_UI="/index.html?x=1"), {"API": "/models", "UI": "/index.html?x=1", "EVENTS": None, "RAW": None})
        self.assertEqual(checks(**{"UTM_CHECK_API": "/models"}), {**checks(), "API": "/models"})
        # The order of the file does not matter: a check may stand before its interface.
        self.assertEqual({i["name"]: i.get("check") for i in c.interfaces({"UTM_CHECK_API": "/models", **ok}, "x")}["API"], "/models")
        for key, value, message in (("UTM_CHECK_OTHER", "/x", "does not declare with UTM_VAR_OTHER"), ("UTM_CHECK_EVENTS", "/x", "the interface EVENTS is ws"), ("UTM_CHECK_RAW", "/x", "the interface RAW is tcp"),
                                    ("UTM_CHECK_API", "", "is empty"), ("UTM_CHECK_API", "models", "not a path under"), ("UTM_CHECK_API", "http://127.0.0.1:9/models", "not a path under"),
                                    ("UTM_CHECK_API", "https://example.org/", "not a path under"), ("UTM_CHECK_API", "//example.org/models", "not a path under"), ("UTM_CHECK_API", "/@example.org", "not a path under"),
                                    ("UTM_CHECK_API", "/../admin", "not a path under"), ("UTM_CHECK_API", "/a b", "not a path under"), ("UTM_CHECK_API", "/x#y", "not a path under"), ("UTM_CHECK_", "/x", "does not declare")):
            self.fails(message, c.interfaces, {**ok, key: value}, "x")
        for address in ("{P}/v1?x=1", "{P}/v1#top"):
            self.fails("ends in a query or a fragment", c.interfaces, {**ok, "UTM_VAR_API": address, "UTM_CHECK_API": "/models"}, "x")
        self.fails("each key once", c.env_example, "P=1\nUTM_VAR_API={P}/v1\nUTM_CHECK_API=/models\nUTM_CHECK_API=/health\n", "x")
        # Metadata: no setting of the page or the export, no variable a Compose file or a start task must read, and nothing in a command.
        self.assertEqual(c.settings({**ok, "UTM_CHECK_API": "/models"}), {"P": "8080"})
        files, problems = self.files()
        self.assertEqual(problems, [])
        for path, name in ((RECIPE2, "llama.cpp"), (LLAMA2, "llama.cpp"), (MLX2, "mlx-lm"), (SD, "stable-diffusion")):
            page, p = files[f"{path}/index.html"], json.loads(files[f"{path}/parameters.json"])
            api = next(i for i in p["application"]["interfaces"] if i["name"] == "API")
            self.assertEqual((api["path"], api["check"], [i.get("check") for i in p["application"]["interfaces"] if i["name"] != "API"]), ("/v1", "/models", [None] * (len(p["application"]["interfaces"]) - 1)))
            self.assertEqual(([s for s in p["application"]["settings"] if s["name"].startswith("UTM_")], 'data-key="UTM_' in page, p["launch"]["start"], p["cli"]["minimum_version"]),
                             ([], False, ["utm-cli", "start", "<name>"], c.CLI_VERSION))
            self.assertNotIn("--check", json.dumps(p["launch"]) + c.GENERATOR)
            self.assertIn(f"From utm-cli {c.CHECK_CLI_VERSION} on, <code>start</code> also asks <code>/v1/models</code>", page)
            self.assertEqual(page_data(page)["interfaces"], p["application"]["interfaces"])
        # An application without a declared check says nothing of one: ComfyUI's page and PyTorch, which has no interface.
        for path in (COMFY, TORCH):
            self.assertNotIn("also asks", files[f"{path}/index.html"])
            self.assertNotIn('"check"', files[f"{path}/parameters.json"])
        # A recipe whose check is not a path of its own interface is refused as a whole.
        self.edit(f"{SD}/.env.example", "UTM_CHECK_API=/models", "UTM_CHECK_API=http://127.0.0.1:8080/v1/models")
        self.fails("not a path under the interface's own address", self.repo.check)


class Environments(Copy):
    """An application that is an environment: no model, no server, nothing left running."""

    def app(self):
        return next(a for a in self.repo.macos_apps() if a["path"] == TORCH)

    def test_pytorch_is_an_environment_pinned_to_one_wheel(self):
        app = self.app()
        self.assertEqual((app["name"], app["release"], app["revision"], app["files"], app["settings"], app["interfaces"]), ("pytorch", "2.16.0", "r1", ["mise.toml"], {}, []))
        self.assertEqual(app["backend"], "Metal, without the capability shim")
        wheel = [p for p in app["pins"] if p.startswith("torch 2.16.0+utm.1, https://github.com/romancone/pytorch/releases/download/")]
        self.assertEqual(len(wheel), 1)
        self.assertRegex(wheel[0], r"macosx_14_0_arm64\.whl, sha256:[0-9a-f]{64}$")
        for pin in ("torchvision==0.29.2", "numpy==2.6.0", "ipykernel==7.4.0", "dependencies as published by 2026-12-30T00:00:00Z"):
            self.assertIn(pin, app["pins"])
        self.repo.check()

    def test_the_folder_names_the_torch_release_and_the_wheel_has_its_digest(self):
        for old, new, message in (("torch-2.16.0%2Butm.1-", "torch-2.15.0%2Butm.1-", "nothing pins the upstream release 2.16.0"),
                                  ("torch @ https://", "torch @ http://", "at an https address with its sha256"),
                                  ("#sha256=", "#md5=", "at an https address with its sha256"),
                                  ("torch @ https://github.com/romancone/pytorch/releases/download/v2.16.0-utm.1/torch-", "torch @ https://example.com/other-", "at an https address with its sha256"),
                                  ('UV_EXCLUDE_NEWER = "2026-12-30T00:00:00Z"', 'UV_EXCLUDE_NEWER = "today"', "UV_EXCLUDE_NEWER")):
            with self.subTest(new=new):
                text = (self.root / TORCH / "mise.toml").read_text()
                self.edit(f"{TORCH}/mise.toml", old, new)
                self.fails(message, self.repo.macos_apps)
                (self.root / TORCH / "mise.toml").write_text(text)
        digest = re.search(r"#sha256=([0-9a-f]{64})", (self.root / TORCH / "mise.toml").read_text())[1]
        for broken in (digest[:-1], digest + "0"):                                                   # one character short, one too many
            with self.subTest(digest=len(broken)):
                text = (self.root / TORCH / "mise.toml").read_text()
                self.edit(f"{TORCH}/mise.toml", digest, broken)
                self.fails("at an https address with its sha256", self.repo.macos_apps)
                (self.root / TORCH / "mise.toml").write_text(text)

    def test_no_other_requirement_names_an_address_and_a_wheel_alone_still_needs_a_cutoff(self):
        pins = "torchvision==0.29.2 numpy==2.6.0 ipykernel==7.4.0"
        for more in ('"extra@https://example.com/extra-1.0-py3-none-any.whl"', "https://example.com/extra-1.0-py3-none-any.whl", '"extra @ file:///tmp/extra-1.0-py3-none-any.whl"'):
            with self.subTest(more=more):
                text = (self.root / TORCH / "mise.toml").read_text()
                self.edit(f"{TORCH}/mise.toml", pins, pins + " " + more)
                self.fails("at an https address with its sha256", self.repo.macos_apps)
                (self.root / TORCH / "mise.toml").write_text(text)
        self.edit(f"{TORCH}/mise.toml", " " + pins, "")
        self.edit(f"{TORCH}/mise.toml", 'UV_EXCLUDE_NEWER = "2026-12-30T00:00:00Z"\n', "")
        self.fails("UV_EXCLUDE_NEWER", self.repo.macos_apps)

    def test_an_environment_serves_nothing_takes_no_model_and_compiles_nothing(self):
        start = "echo \"pytorch: notebook kernel pytorch; nothing is left running\""
        for old, new, message in ((start, start + "\nexec python -m http.server --host 127.0.0.1", "starts no server and takes no model"),
                                  (start, start + "\nexec python -m http.server --bind 0.0.0.0", "starts no server and takes no model"),
                                  (start, start + "\necho ${MODEL_PATH:-}", "starts no server and takes no model"),
                                  ("set -eu\nuv venv", "set -eu\ncurl -O https://example.com/weights\nuv venv", "download no model"),
                                  ("set -eu\nuv venv", "set -eu\nmake install\nuv venv", "compile nothing")):
            with self.subTest(new=new):
                text = (self.root / TORCH / "mise.toml").read_text()
                self.edit(f"{TORCH}/mise.toml", old, new)
                self.fails(message, self.repo.macos_apps)
                (self.root / TORCH / "mise.toml").write_text(text)
        (self.root / TORCH / ".env.example").write_text("PORT=8888\nUTM_VAR_WEB=http://{PORT}/\n")
        self.fails("an environment declares no interface", self.repo.macos_apps)
        (self.root / TORCH / ".env.example").write_text("EXTRA=1\n")
        self.fails("EXTRA is not read by a task", self.repo.macos_apps)

    def test_a_server_is_still_held_to_its_address_and_its_model(self):
        self.edit(f"{MLX2}/mise.toml", "--host 127.0.0.1", "--host 0.0.0.0")
        self.fails("127.0.0.1 only", self.repo.macos_apps)
        self.edit(f"{MLX2}/mise.toml", "--host 0.0.0.0", "--host 127.0.0.1")
        self.edit(f"{MLX2}/mise.toml", "mlx-lm==0.32.2", "torch==0.32.2")
        self.fails("nothing pins the upstream release 0.32.2", self.repo.macos_apps)

    def test_the_page_has_no_settings_no_addresses_and_one_command(self):
        files, problems = self.files()
        commit = self.git("rev-parse", "HEAD")
        page, parameters = files[f"{TORCH}/index.html"], json.loads(files[f"{TORCH}/parameters.json"])
        self.assertEqual(problems, [])
        self.assertEqual((parameters["application"]["id"], parameters["application"]["settings"], parameters["application"]["interfaces"]), ("pytorch/2.16.0-r1", [], []))
        self.assertEqual([f["name"] for f in parameters["application"]["files"]], ["mise.toml"])
        self.assertEqual(parameters["launch"]["create"], ["utm-cli", "create", "<name>", "--catalog-commit", commit, "--base", f"<folder>/{MAC}.utm", "--app", "pytorch/2.16.0-r1"])
        self.assertEqual(parameters["launch"]["build"][:4], ["utm-cli", "build", "--base", MAC])
        self.assertIn("This revision has no settings.", page)
        # The environment needs the utm-cli that reports a finished start task as a start: the page, the export and the guide say so.
        # The builder's own minimum, on the same page, stays what it is.
        self.assertEqual((parameters["cli"], c.ENVIRONMENT_CLI_VERSION), ({"minimum_version": "0.6.0", "install": c.CLI_INSTALL}, "0.6.0"))
        self.assertIn(f'<p>Needs utm-cli 0.6.0 or later: <a href="{c.CLI_INSTALL}">install utm-cli</a>.', page)
        self.assertIn(f"The build needs utm-cli {c.CLI_VERSION} or later", page)
        self.assertIn("0.6.0", (self.root / "apps/macos/pytorch/README.md").read_text())
        self.assertEqual({json.loads(files[f"{path}/parameters.json"])["cli"]["minimum_version"] for path in (RECIPE2, SD, LLAMA2, MLX2, COMFY)}, {c.CLI_VERSION})
        self.assertNotIn('<input id="s-', page)
        self.assertNotIn("utm://", page)                                                              # a macOS base is never a download
        self.assertIn("<td>pytorch</td><td>macOS</td><td>2.16.0-r1</td>", files["index.html"])
        if shutil.which("node"):
            written = self.tmp / "page.html"
            written.write_text(page)
            r = subprocess.run(["node", str(HERE / "test_generator.mjs"), str(written), "", "[]"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            shown = json.loads(r.stdout)
            self.assertIn(f"--base {c.OUTPUT}/{MAC}/{MAC}.utm \\\n  --app pytorch/2.16.0-r1", shown["clipboard"])
            self.assertNotIn("--env", shown["clipboard"])
            self.assertEqual((shown["states"][0]["addresses"], shown["states"][0]["downloads"]), ([], None))
            self.assertEqual(shown["build"], f"utm-cli build --base {MAC} \\\n  --catalog-commit {commit} \\\n  --output {c.OUTPUT}/{MAC}")

    def test_the_run_on_stock_metal_is_recorded_for_exactly_its_inputs(self):
        tested = lambda: c.recorded(self.repo.tested(self.repo.bases(), self.repo.apps())[0], self.base(MAC), self.app())
        record = next(r for r in self.repo.tested(self.repo.bases(), self.repo.apps())[0] if r["application"] == "pytorch/2.16.0-r1")
        self.assertEqual((record["backend"], record["runtime"], tested()), ("metal", "mise", True))
        files, _ = self.files()
        self.assertNotIn("Warning: not tested", self.shown(files[f"{TORCH}/index.html"]))
        self.assertIn("pytorch 2.16.0-r1</a> (mise.toml), tested on this VM. Metal, without the capability shim.", files["index.html"])
        original = (self.root / c.TESTED).read_text()
        # The shim's name on a recipe that never starts through it, and stock Metal on a guest that has none.
        self.edit(c.TESTED, 'application = "pytorch/2.16.0-r1"\nruntime = "mise"\nbackend = "metal"', 'application = "pytorch/2.16.0-r1"\nruntime = "mise"\nbackend = "metal-shim"')
        self.fails("pytorch/2.16.0-r1 on macos-27-arm64-r1): expected runtime mise and backend metal", self.repo.check)
        (self.root / c.TESTED).write_text(original.replace('backend = "vulkan-venus"', 'backend = "metal"', 1))
        self.fails("expected runtime Docker Compose and backend vulkan-venus", self.repo.check)
        # A recipe that chooses with METAL_SHIM may be recorded on either path; the shim records stay as they are.
        (self.root / c.TESTED).write_text(original)
        records = [r for group in self.repo.tested(self.repo.bases(), self.repo.apps()) for r in group]
        self.assertEqual({r["application"].split("/")[0]: r["backend"] for r in records if r["base"] == MAC}, {"llama.cpp": "metal-shim", "mlx-lm": "metal", "pytorch": "metal", "comfyui": "metal"})
        # What the start task runs decides, not what it mentions: a comment and a printed word change nothing.
        self.edit(f"{TORCH}/mise.toml", "[tasks.start]\nrun = \'\'\'\nset -eu\n", "[tasks.start]\nrun = \'\'\'\nset -eu\n# Stock Metal, not utm-metal-shim run\necho \"no utm-metal-shim run here\"\n")
        self.assertEqual(self.app()["backends"], ["metal"])
        self.edit(f"{TORCH}/mise.toml", "# Stock Metal, not utm-metal-shim run\necho \"no utm-metal-shim run here\"\n", "")
        self.assertTrue(tested())
        # A recipe edited to stock Metal alone keeps the shim record of its earlier files as an earlier run.
        current, earlier = self.repo.tested(self.repo.bases(), self.repo.apps())
        text = (self.root / LLAMA2 / "mise.toml").read_text()
        self.edit(f"{LLAMA2}/mise.toml", "# METAL_SHIM=on starts", "# Edited. METAL_SHIM=on starts")
        after = self.repo.tested(self.repo.bases(), self.repo.apps())
        self.assertEqual((len(after[0]), len(after[1])), (len(current) - 1, len(earlier) + 1))
        (self.root / c.TESTED).write_text(original.replace('application = "llama.cpp/b13526-r2"\nruntime = "mise"\nbackend = "metal-shim"', 'application = "llama.cpp/b13526-r2"\nruntime = "mise"\nbackend = "vulkan-venus"', 1))
        self.fails("expected runtime mise and backend metal-shim or metal", self.repo.check)
        (self.root / c.TESTED).write_text(original)
        (self.root / LLAMA2 / "mise.toml").write_text(text)
        self.assertEqual([a["backends"] for a in self.repo.apps() if a["path"] in (LLAMA2, MLX2, TORCH, RECIPE2)], [["vulkan-venus"], ["metal-shim", "metal"], ["metal-shim", "metal"], ["metal"]])
        # Other recipe files or another base input: the record stays and counts for nothing.
        self.edit(f"{TORCH}/mise.toml", "nothing is left running", "nothing stays running")
        self.assertFalse(tested())
        self.assertIn("Warning: not tested", self.shown(self.files()[0][f"{TORCH}/index.html"]))
        self.edit(f"{TORCH}/mise.toml", "nothing stays running", "nothing is left running")
        self.assertTrue(tested())
        self.edit(BUILD_TOML, "# The Metal", "# the Metal")
        self.assertFalse(tested())

    def shown(self, page):
        """What the page says about the evidence for its reference base, or the page itself without node."""
        if not shutil.which("node"):
            return "" if '"tested": true' in page else "Warning: not tested"
        written = self.tmp / "evidence.html"
        written.write_text(page)
        r = subprocess.run(["node", str(HERE / "test_generator.mjs"), str(written), "", "[]"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.dumps(json.loads(r.stdout)["states"][0])


class Workbenches(Copy):
    """An application with its own interface that keeps its models itself: it serves on loopback and takes no MODEL_PATH."""

    def app(self):
        return next(a for a in self.repo.macos_apps() if a["path"] == COMFY)

    def test_comfyui_serves_on_loopback_and_pins_its_source_and_torch(self):
        app = self.app()
        self.assertEqual((app["name"], app["release"], app["files"], list(app["settings"]), [i["name"] for i in app["interfaces"]], app["backends"]),
                         ("comfyui", "0.50.0", [".env.example", "mise.toml"], ["MODEL_URL", "PORT"], ["WEB_UI"], ["metal"]))
        self.assertTrue(any(p.startswith("http:comfyui 0.50.0, sha256:") for p in app["pins"]))
        self.assertTrue(any(p.startswith("torch 2.16.0+utm.1, https://github.com/romancone/pytorch/releases/download/") for p in app["pins"]))
        for pin in ("torchvision==0.29.2", "comfy-cli==1.33.0", "dependencies as published by 2026-12-31T00:00:00Z"):
            self.assertIn(pin, app["pins"])
        for old, new, message in (("--listen 127.0.0.1", "--listen 0.0.0.0", "127.0.0.1 only"), ("--listen 127.0.0.1", "--listen", "127.0.0.1 only"),
                                  ('--port "${PORT:-8188}"', "--port 8188", "PORT is not read by the start task"),
                                  ('version = "0.50.0"', 'version = "0.49.0"', "nothing pins the upstream release 0.50.0"),
                                  ("checksum = \"sha256:", "checksum = \"sha1:", "must have an exact version and a sha256 checksum")):
            with self.subTest(message=message, new=new):
                text = (self.root / COMFY / "mise.toml").read_text()
                self.edit(f"{COMFY}/mise.toml", old, new)
                self.fails(message, self.repo.macos_apps)
                (self.root / COMFY / "mise.toml").write_text(text)
        # A comment that names the loopback address is no listener: the command itself must name it.
        text = (self.root / COMFY / "mise.toml").read_text()
        self.edit(f"{COMFY}/mise.toml", "main.py --listen 127.0.0.1", "main.py --listen")
        self.edit(f"{COMFY}/mise.toml", 'echo "comfyui: PyTorch', '# --listen 127.0.0.1\necho "comfyui: PyTorch')
        self.fails("127.0.0.1 only", self.repo.macos_apps)
        (self.root / COMFY / "mise.toml").write_text(text)
        self.edit(f"{COMFY}/mise.toml", 'echo "comfyui: PyTorch', '# not 0.0.0.0\necho "comfyui: PyTorch')
        self.repo.macos_apps()
        (self.root / COMFY / "mise.toml").write_text(text)
        self.edit(f"{COMFY}/.env.example", "UTM_VAR_WEB_UI=http://{PORT}/\n", "")
        self.fails("declares no interface", self.repo.macos_apps)


class Integrity(Copy):
    """Revision integrity against the branch a change is going into, in its two phases."""

    def freeze(self, on=True):
        self.edit(c.FREEZE, f"frozen = {str(not on).lower()}", f"frozen = {str(on).lower()}")

    def source(self, system, old, new):
        """Changes one value of a source record, keeping it well formed."""
        path = self.root / SOURCES[system]
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new))

    def changes(self):
        """Changes to what the target branch holds, each valid on its own, with what the freeze says about it."""
        changed = "this revision exists in target and was changed"
        gone = "this revision exists in target and was removed or renamed"

        def rename(path, new, name):
            (self.root / path).rename(self.root / new)
            self.unrecorded(name)

        def remove(path, name):
            shutil.rmtree(self.root / path)
            self.unrecorded(name)

        def base_revision(system, release):
            (self.root / f"base-image/{system}/{release}/r1").rename(self.root / f"base-image/{system}/{release}/r7")
            self.source(system, '-arm64-r1"]', '-arm64-r7"]')
            self.unrecorded(f"{system}-{release}-arm64-r1")
        return {
            "an example value edited": (lambda: self.edit(f"{LLAMA}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192"), f"{LLAMA}: {changed}"),
            "a Linux recipe edited": (lambda: self.edit(f"{RECIPE2}/compose.yaml", "restart: unless-stopped", "restart: always"), f"{RECIPE2}: {changed}"),
            "the macOS build input edited": (lambda: self.edit(BUILD_TOML, "# The Metal", "# the Metal"), f"base-image/macos/27/r1: {changed}"),
            "the Ubuntu build input edited": (lambda: self.edit(CLOUD_INIT, "package_upgrade: false", "package_upgrade: true"), f"base-image/ubuntu/26.04/r1: {changed}"),
            "the Debian build input edited": (lambda: self.edit(DEB_CLOUD_INIT, "package_upgrade: false", "package_upgrade: true"), f"base-image/debian/13/r1: {changed}"),
            "a file added": (lambda: (self.root / MLX / "uv.lock").write_text("version = 1\n"), f"{MLX}: {changed}"),
            "an application revision removed": (lambda: remove(MLX, "mlx-lm/0.32.2-r1"), f"{MLX}: {gone}"),
            "an application revision renamed": (lambda: rename(MLX, "apps/macos/mlx-lm/0.32.2-r9", "mlx-lm/0.32.2-r1"), f"{MLX}: {gone}"),
            "a Linux application revision renamed": (lambda: rename(RECIPE, "apps/linux/llama.cpp/b13499-r9", "llama.cpp/b13499-r1"), f"{RECIPE}: {gone}"),
            "a base revision renamed with its record": (lambda: base_revision("debian", "13"), f"base-image/debian/13/r1: {gone}"),
            "an Ubuntu source digest changed": (lambda: self.source("ubuntu", 'sha256 = "7', 'sha256 = "8'), "the pin ubuntu-26.04-arm64-r1 exists in target and was changed"),
            "a Debian source digest changed": (lambda: self.source("debian", 'sha512 = "6', 'sha512 = "7'), "the pin debian-13-arm64-r1 exists in target and was changed"),
            "a Debian source build and address changed": (lambda: self.source("debian", "20261217-2695", "20261218-2700"), "the pin debian-13-arm64-r1 exists in target and was changed"),
            "a macOS source digest changed": (lambda: self.source("macos", 'sha256 = "4', 'sha256 = "5'), "the pin macos-27-arm64-r1 exists in target and was changed"),
            "an Ubuntu source address changed": (lambda: self.source("ubuntu", "/resolute/", "/resolute-updates/"), "the pin ubuntu-26.04-arm64-r1 exists in target and was changed"),
        }

    def test_before_the_first_official_release_nothing_is_frozen(self):
        self.older()
        self.git("branch", "target")
        self.git("tag", BASE)                                                                         # a development release freezes nothing
        self.assertEqual((self.repo.freeze(), self.repo.freeze("target"), self.repo.check("target")[2]), (False, False, False))
        for what, (change, _) in self.changes().items():
            with self.subTest(what):
                change()
                self.commit()
                self.assertEqual(self.repo.check("target")[2], False)
                self.git("reset", "-q", "--hard", "target")
        # Not committed yet is fine too: nothing is compared. The other checks are all there.
        self.edit(f"{LLAMA}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.assertEqual(self.repo.check("target")[2], False)
        self.fails("no such commit", self.repo.check, "absent")
        self.source("debian", 'sha512 = "6', 'sha512 = "z')
        self.fails("lowercase hex digits", self.repo.check, "target")
        self.git("checkout", "-q", "--", ".")
        (self.root / DEB_CLOUD_INIT).unlink()
        self.fails("cloud-init.yaml is missing", self.repo.check, "target")
        self.git("checkout", "-q", "--", ".")
        self.edit(f"{RECIPE2}/compose.yaml", "    profiles: [file]\n", "    profiles: [file]\n    privileged: true\n")
        self.fails("must not be privileged", self.repo.check, "target")

    def test_once_frozen_what_the_target_branch_holds_does_not_change(self):
        self.older()
        self.freeze()
        self.commit()
        self.git("branch", "target")
        self.assertEqual((self.repo.freeze(), self.repo.freeze("target"), self.repo.check("target")[2]), (True, True, True))
        for what, (change, message) in self.changes().items():
            with self.subTest(what):
                change()
                self.commit()
                self.fails(message, self.repo.check, "target")
                self.git("reset", "-q", "--hard", "target")
        # Additions inside a frozen folder, hidden and nested ones included. The folder rules refuse them as well,
        # so the comparison is asked on its own.
        for path in (f"{MLX}/.hidden", f"{RECIPE}/.env", f"{RECIPE2}/nested/file", "base-image/debian/13/r1/.keep", "base-image/ubuntu/26.04/r1/user-data", "base-image/macos/27/r1/notes"):
            with self.subTest(added=path):
                (self.root / path).parent.mkdir(exist_ok=True)
                (self.root / path).write_text("x")
                self.commit()
                self.fails(f"{'/'.join(path.split('/')[:4])}: this revision exists in target and was changed", self.repo.integrity, "target")
                self.fails("extra file", self.repo.check, "target")
                self.git("reset", "-q", "--hard", "target")
        # A source record removed, and the whole file removed.
        for system, tag in (("ubuntu", BASE), ("debian", DEB), ("macos", MAC)):
            text = (self.root / SOURCES[system]).read_text()
            (self.root / SOURCES[system]).write_text(text.replace("-arm64-r1", "-arm64-r2"))
            self.commit()
            self.fails(f"the pin {tag} exists in target and was changed or removed", self.repo.integrity, "target")
            self.git("rm", "-q", SOURCES[system])
            self.commit()
            self.fails(f"{SOURCES[system]}: exists in target and was removed", self.repo.integrity, "target")
            self.git("reset", "-q", "--hard", "target")
        self.edit(f"{LLAMA}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.fails("commit the changes", self.repo.check, "target")
        self.fails("no such commit", self.repo.check, "absent")

    def test_once_frozen_new_revisions_new_source_records_and_guides_stay_free(self):
        self.older()
        self.freeze()
        self.commit()
        self.git("branch", "target")
        bases = self.repo.bases()
        shutil.copytree(self.root / LLAMA, self.root / "apps/macos/llama.cpp/b13526-r3")
        self.edit("apps/macos/llama.cpp/b13526-r3/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        shutil.copytree(self.root / RECIPE2, self.root / "apps/linux/llama.cpp/b13499-r3")
        self.edit("apps/linux/llama.cpp/b13499-r3/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        for system, release in (("ubuntu", "26.04"), ("debian", "13"), ("macos", "27")):
            shutil.copytree(self.root / f"base-image/{system}/{release}/r1", self.root / f"base-image/{system}/{release}/r2")
            sources = self.root / SOURCES[system]
            text = sources.read_text()
            sources.write_text(text + text[text.index("["):].replace('-r1"]', '-r2"]'))
        self.edit("base-image/debian/13/r2/cloud-init.yaml", "package_upgrade: false", "package_upgrade: true")
        self.edit(GUIDE, "# llama.cpp", "# About llama.cpp")
        self.edit("apps/macos/mlx-lm/README.md", "# MLX LM", "# About MLX LM")
        self.edit("README.md", "# utm-recipes", "# utm-recipes, reworded")
        self.commit()
        new_bases, apps, frozen = self.repo.check("target")
        self.assertEqual(([b["id"] for b in new_bases], [b for b in new_bases if not b["id"].endswith("r2")], frozen), ([BASE[:-1] + "2", BASE, DEB[:-1] + "2", DEB, MAC[:-1] + "2", MAC], bases, True))
        self.assertEqual([a["path"] for a in apps if a["name"] == "llama.cpp"],
                         ["apps/linux/llama.cpp/b13499-r3", RECIPE2, RECIPE, "apps/macos/llama.cpp/b13526-r3", LLAMA2, LLAMA])
        # A new revision may still change during review, until it is on the target branch. Then it is frozen too.
        self.edit("apps/linux/llama.cpp/b13499-r3/.env.example", "CONTEXT_SIZE=8192", "CONTEXT_SIZE=16384")
        self.commit()
        self.assertEqual(self.repo.check("target")[2], True)
        self.git("branch", "-f", "target")
        self.edit("apps/linux/llama.cpp/b13499-r3/.env.example", "CONTEXT_SIZE=16384", "CONTEXT_SIZE=4096")
        self.commit()
        self.fails("apps/linux/llama.cpp/b13499-r3: this revision exists in target and was changed", self.repo.check, "target")
        # A new record must be as valid as any other, and its key new.
        self.git("reset", "-q", "--hard", "target")
        self.source("debian", '["13-arm64-r2"]\n', '["13-arm64-r2"]\nbuilder_commit = "' + "5" * 40 + '"\n')
        self.fails("unknown key builder_commit", self.repo.check, "target")

    def test_a_change_cannot_lift_the_freeze_or_escape_it(self):
        self.older()
        self.freeze()
        self.commit()
        self.git("branch", "target")
        self.freeze(False)                                                                            # lifted by the change itself
        self.edit(f"{RECIPE}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.commit()
        self.assertEqual((self.repo.freeze(), self.repo.freeze("target")), (False, True))
        self.fails("the freeze is in force in target and cannot be set back to false", self.repo.check, "target")
        # Setting it back is refused on its own as well, with nothing else changed.
        self.git("reset", "-q", "--hard", "target")
        self.freeze(False)
        self.commit()
        self.fails("the freeze is in force in target and cannot be set back to false", self.repo.check, "target")
        # A change under a freeze that stays in force is held to it.
        self.git("reset", "-q", "--hard", "target")
        self.edit(f"{RECIPE}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.commit()
        self.fails(f"{RECIPE}: this revision exists in target and was changed", self.repo.check, "target")
        # The change that switches the freeze on is held to it at once.
        self.git("reset", "-q", "--hard", "target")
        self.freeze(False)
        self.commit()
        self.git("branch", "-f", "target")
        self.freeze()
        self.edit(CLOUD_INIT, "package_upgrade: false", "package_upgrade: true")
        self.commit()
        self.assertEqual((self.repo.freeze(), self.repo.freeze("target")), (True, False))
        self.fails("base-image/ubuntu/26.04/r1: this revision exists in target and was changed", self.repo.check, "target")
        # A target from before the switch existed is not frozen, and a switch that says anything else is refused.
        self.git("reset", "-q", "--hard", "target")
        self.git("rm", "-q", c.FREEZE)
        self.commit()
        self.git("branch", "-f", "target")
        self.fails("catalog/freeze.toml is missing", self.repo.check)
        for text, message in (("frozen = false\n", None), ('frozen = "no"\n', "expected exactly"), ("frozen = true\nsince = 1\n", "expected exactly"), ("", "expected exactly"), ("frozen", "catalog/freeze.toml")):
            (self.root / c.FREEZE).write_text(text)
            if message:
                self.fails(message, self.repo.check, "target")
            else:
                self.assertEqual((self.repo.freeze("target"), self.repo.check("target")[2]), (False, False))

    def test_the_other_checks_are_the_same_in_both_phases(self):
        self.older()
        for frozen in (False, True):
            with self.subTest(frozen=frozen):
                if frozen:
                    self.freeze()
                self.commit()
                self.git("branch", "-f", "target")
                # A stale release is not offered, whatever the phase.
                self.build(DEB, recipe={"commit": self.git("rev-parse", "HEAD"), "source_sha512": self.base(DEB)["source"]["sha512"], "cloud_init_sha256": "0" * 64})
                files, problems = self.files()
                self.assertEqual((len(problems), self.offered(files)), (1, []))
                self.unbuild()
                # A record of other inputs is no evidence, and a broken one is refused.
                before = len(self.repo.tested(self.repo.bases(), self.repo.apps())[0])
                self.record(BASE, RECIPE)
                self.assertEqual(len(self.repo.tested(self.repo.bases(), self.repo.apps())[0]), before + 1)
                self.edit(c.TESTED, 'backend = "vulkan-venus"\nevidence = "docs/results/ubuntu-26.04-arm64-r1.md"\n\n[tested.base_inputs]\nsource_sha256', 'backend = "metal-shim"\nevidence = "docs/results/ubuntu-26.04-arm64-r1.md"\n\n[tested.base_inputs]\nsource_sha256')
                self.fails("backend vulkan-venus", self.repo.check, "target")
                self.git("checkout", "-q", "--", ".")
                # Source pins, base folders and recipes.
                for path, old, new, message in ((SOURCES["ubuntu"], 'sha256 = "', 'sha512 = "', "sha512 is not the digest of this guest"),
                                                (f"{RECIPE}/compose.yaml", "- 127.0.0.1:${LLAMA_PORT:-8080}:8080", "- ${LLAMA_PORT:-8080}:8080", "outside loopback"),
                                                (BUILD_TOML, 'sha256 = "9f', 'sha256 = "9g', "64 hex")):
                    self.edit(path, old, new)
                    self.fails(message, self.repo.check, "target")
                    self.git("checkout", "-q", "--", ".")


class Guides(Copy):
    def test_every_application_needs_a_guide_that_is_not_empty(self):
        guide = self.root / GUIDE
        text = guide.read_text()
        guide.unlink()
        self.fails("apps/linux/llama.cpp: the application guide README.md is missing", self.repo.check)
        guide.write_text(" \n")
        self.fails("the application guide is empty", self.repo.check)
        guide.write_text(text)
        self.repo.check()
        (self.root / "apps/macos/notes.txt").write_text("x")
        self.fails("extra file; an application is a folder", self.repo.check)

    def test_a_guide_changes_freely_and_is_not_one_of_the_three_files(self):
        self.edit(c.FREEZE, "frozen = false", "frozen = true")
        self.commit()
        self.git("branch", "target")
        self.edit(GUIDE, "# llama.cpp", "# About llama.cpp")
        self.commit()
        self.assertEqual(self.repo.check("target")[2], True)                                          # a guide-only edit touches nothing frozen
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
        # A guide inside a revision folder is a file of that revision, not a guide.
        self.git("checkout", "-q", "--", "."); self.git("clean", "-qfd")
        (self.root / RECIPE2 / "README.md").write_text("x")
        self.commit()
        self.fails(f"{RECIPE2}: this revision exists in target and was changed", self.repo.integrity, "target")

    def test_the_guides_and_shared_documents_name_only_commands_that_exist(self):
        documents = [GUIDE, "README.md", "CONTRIBUTING.md", *(p.relative_to(self.root).as_posix() for p in sorted((self.root / "docs").glob("*.md")))]
        self.assertIn("docs/workspace.md", documents)
        for path in documents:
            text = (self.root / path).read_text()
            for gone in ("apps/ubuntu", "--set ", "builder/ubuntu", "builder/shared", "--restore-url", "--source-commit", "--config utm-recipes", "--serial ", "--cloud-init ",
                         "ubuntu@127.0.0.1", "chown ubuntu", "git -C utm-cli", "git clone", "public-manifest", "swift build -c release\n"):
                self.assertFalse(gone in text, f"{path} still names {gone}")
            for link in re.findall(r"\]\((?!https?://|#|mailto:)([^)#\s]+)", text):                       # every relative link leads to a file of this repository
                self.assertTrue((self.root / path).parent.joinpath(link).exists(), f"{path}: {link}")


class ApplicationPages(Copy):
    def test_the_list_is_compact_and_every_revision_has_its_page_and_parameters(self):
        files, problems = self.files()
        commit = self.git("rev-parse", "HEAD")
        paths = [RECIPE2, SD, COMFY, LLAMA2, MLX2, TORCH]
        self.assertEqual((problems, sorted(files)), ([], sorted(["index.html"] + [f"{p}/{n}" for p in paths for n in ("index.html", "parameters.json")])))
        index = files["index.html"]
        for path in paths:
            self.assertIn(f'<a href="{path}/">Recipe and command</a></td><td><a href="{path}/parameters.json">parameters.json</a>', index)
        self.assertIn("<td>llama.cpp</td><td>Ubuntu, Debian</td><td>b13499-r2</td><td>The llama.cpp server in an Ubuntu or a Debian VM", index)
        self.assertIn("<td>mlx-lm</td><td>macOS</td><td>0.32.2-r2</td>", index)
        self.assertNotIn("LLAMA_PORT", index)                                                         # settings are on the detail page only
        self.assertNotIn("apps/ubuntu", "".join(files.values()))
        page = files[f"{RECIPE2}/index.html"]
        for text in (f'href="{c.REPOSITORY}/blob/{commit}/{GUIDE}">Application guide</a>', f'href="{c.REPOSITORY}/tree/{commit}/{RECIPE2}">Recipe</a>', 'href="parameters.json"',
                     f"utm-cli {c.CLI_VERSION} or later", f'href="{c.CLI_INSTALL}"', 'id="copy"', "restart: unless-stopped", "COMPOSE_PROFILES=download", "@sha256:6a949aba",
                     'data-key="LLAMA_PORT" value="8080"', '<select id="revision"><option value="../b13499-r2/" selected>b13499-r2</option></select>', f'"commit": "{commit}"',
                     "## Requirements", "<h1>llama.cpp for Linux</h1>", f'<option value="{BASE}">Ubuntu 26.04 ARM64 r1</option><option value="{DEB}" selected>Debian 13 ARM64 r1</option>',
                     "The same recipe serves Ubuntu and Debian"):
            self.assertIn(text, page)
        self.assertIn(f'<select id="base"><option value="" hidden disabled>Choose a base</option><option value="{MAC}" selected>macOS 27 ARM64 r1</option></select>', files[f"{MLX2}/index.html"])
        for absent in ('data-key="UTM_VAR', "fetch(", "XMLHttpRequest", "location.search", "localStorage", "sessionStorage", "document.cookie", "<form"):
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
                if anchor.startswith("base="):
                    # Not a place in the page: the base its reader arrives with. It must be one the page offers.
                    self.assertIn(anchor[5:], [b["id"] for b in page_data(files[resolved])["bases"]], f"{name}: {href}")
                elif anchor:
                    self.assertIn(f'id="{anchor}"', files[resolved], f"{name}: {href}")

    def test_parameters_are_what_the_pinned_files_say_and_nothing_else(self):
        files, _ = self.files()
        commit = self.git("rev-parse", "HEAD")
        for path, base, platform in ((RECIPE2, DEB, "linux"), (LLAMA2, MAC, "macos"), (MLX2, MAC, "macos"), (SD, DEB, "linux")):
            p = json.loads(files[f"{path}/parameters.json"])
            app, folder = p["application"], self.root / path
            self.assertEqual((p["schema"], p["catalog"], app["path"], app["source"], app["os"]), (2, {"repository": c.REPOSITORY, "commit": commit}, path, f"{c.REPOSITORY}/tree/{commit}/{path}", platform))
            self.assertEqual([(f["name"], f["sha256"], f["url"]) for f in app["files"]],
                             [(f.name, c.sha256(f), f"{c.RAW}/{commit}/{path}/{f.name}") for f in sorted(folder.iterdir())])
            example = c.env_example((folder / ".env.example").read_text(), path)
            self.assertEqual([(s["name"], s["default"]) for s in app["settings"]], [(k, v) for k, v in example.items() if not k.startswith(("UTM_VAR_", "UTM_CHECK_"))])
            self.assertEqual(app["interfaces"], c.interfaces(example, path))
            self.assertEqual((p["reference_base"]["id"], p["reference_base"]["os"], p["cli"]), (base, base.split("-")[0], {"minimum_version": c.CLI_VERSION, "install": c.CLI_INSTALL}))
            # No release is offered here, so the command names the bundle that `build` writes: an id would have nothing to download.
            self.assertEqual(p["launch"]["create"], ["utm-cli", "create", "<name>", "--catalog-commit", commit, "--base", f"<folder>/{base}.utm", "--app", app["id"]])
            self.assertEqual((p["launch"]["build"], p["launch"]["base_built_locally"]), (["utm-cli", "build", "--base", base, "--catalog-commit", commit, "--output", "<folder>"], ["--base", f"<folder>/{base}.utm"]))
            self.assertNotIn("UTM_VAR", json.dumps(app["settings"]))
            self.assertNotIn("UTM_CHECK", json.dumps(app["settings"]) + json.dumps(p["launch"]))
            self.assertTrue(app["components"])
            # One reference base and no table of combinations: no other base is named anywhere in the export.
            self.assertEqual(sorted(p), ["application", "catalog", "cli", "launch", "reference_base", "schema"])
            self.assertEqual(sorted(p["reference_base"]), ["arch", "build_inputs", "id", "os", "release", "revision", "tested_with_this_application"])
            for other in {BASE, DEB, MAC} - {base}:
                self.assertNotIn(other, files[f"{path}/parameters.json"])
            for absent in ("builder", "utm://", DOWNLOADS):
                self.assertNotIn(absent, files[f"{path}/parameters.json"])
        debian = json.loads(files[f"{RECIPE2}/parameters.json"])
        source = self.repo.sources("debian")[DEB]
        self.assertEqual((debian["application"]["components"], debian["reference_base"]["build_inputs"]),
                         ([self.repo.compose(self.root / RECIPE2)["services"]["llama"]["image"]],
                          {"source_image": {"build": "20261217-2695", "url": source["url"], "sha512": source["sha512"]},
                           "cloud_init": {"path": DEB_CLOUD_INIT, "sha256": c.sha256(self.root / DEB_CLOUD_INIT), "url": f"{c.RAW}/{commit}/{DEB_CLOUD_INIT}"}}))
        # With Debian's verified release in place the command names the base by its id, which utm-cli then downloads.
        # Ubuntu's id is never written: no release of it is offered. Nothing else of the export changes.
        # The published build counts as tested only by a record of that very build; with one, Debian stays the reference.
        self.record(DEB, RECIPE2, **PUBLISHED)
        commit = self.commit()
        self.build(DEB)
        offered = json.loads(self.files()[0][f"{RECIPE2}/parameters.json"])
        self.assertEqual((offered["launch"]["create"], offered["reference_base"]["id"], offered["launch"]["base_built_locally"]),
                         (["utm-cli", "create", "<name>", "--catalog-commit", commit, "--base", DEB, "--app", "llama.cpp/b13499-r2"], DEB, ["--base", f"<folder>/{DEB}.utm"]))
        self.assertNotIn(BASE, json.dumps(offered))
        self.unbuild()
        commit = self.git("rev-parse", "HEAD")
        mac = json.loads(files[f"{LLAMA2}/parameters.json"])["reference_base"]["build_inputs"]
        self.assertEqual((mac["restore_image"], mac["build_toml"]["sha256"], mac["build_toml"]["pins"]["workspace"]),
                         ({k: self.repo.sources("macos")[MAC][k] for k in ("build", "url", "sha256")}, c.sha256(self.root / BUILD_TOML), {"jupyterlab": "4.7.0", "python": "3.12.16"}))
        # A changed default shows in the next export; the export is never written into the repository.
        self.edit(f"{RECIPE2}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.commit()
        settings = {s["name"]: s["default"] for s in json.loads(self.files()[0][f"{RECIPE2}/parameters.json"])["application"]["settings"]}
        self.assertEqual(settings["CONTEXT_SIZE"], "8192")
        r = subprocess.run([sys.executable, str(self.root / "catalog/catalog.py"), "site", str(self.root / "site"), "--assets", str(self.tmp)], capture_output=True, text=True)
        self.assertIn("outside the repository", r.stderr)
        self.assertFalse((self.root / "site").exists())

    def test_the_reference_base_is_a_tested_one_and_among_equals_one_that_can_be_downloaded(self):
        self.older()
        def reference(path):
            p = json.loads(self.files()[0][f"{path}/parameters.json"])["reference_base"]
            return p["id"], p["os"], p["tested_with_this_application"], sorted(p["build_inputs"]["source_image"])
        (self.root / c.TESTED).write_text("")                                                          # nothing recorded at all
        (self.root / c.TESTED).unlink()
        self.commit()
        ubuntu, debian = (BASE, "ubuntu", True, ["build", "sha256", "url"]), (DEB, "debian", False, ["build", "sha512", "url"])
        # Untested: the first eligible base, every time. That is Debian, which may be offered as a download, before
        # Ubuntu, which is only built; the catalog's own order, Ubuntu first, decides only within one kind.
        self.assertEqual((reference(RECIPE2), reference(RECIPE), [b["id"] for b in self.repo.bases()][:2]), (debian, debian, [BASE, DEB]))
        (self.root / c.TESTED).write_text("# fixture\n")
        self.record(BASE, RECIPE2)
        self.commit()
        self.assertEqual((reference(RECIPE2), reference(RECIPE)), (ubuntu, debian))                       # a tested base comes first, for that revision only
        page = self.files()[0][f"{RECIPE2}/index.html"]
        self.assertIn(f'<option value="{BASE}" selected>Ubuntu 26.04 ARM64 r1</option><option value="{DEB}">', page)
        self.assertEqual([(o["id"], o["tested"]) for o in page_data(page)["bases"]], [(BASE, True), (DEB, False)])
        self.record(DEB, RECIPE2)
        self.commit()
        self.assertEqual(reference(RECIPE2), (DEB, "debian", True, ["build", "sha512", "url"]))         # both tested: the one that can be a download
        self.assertIn(f'<option value="{BASE}">Ubuntu 26.04 ARM64 r1</option><option value="{DEB}" selected>', self.files()[0][f"{RECIPE2}/index.html"])
        self.assertEqual([self.files()[0][f"{RECIPE2}/parameters.json"] for _ in range(2)][0], self.files()[0][f"{RECIPE2}/parameters.json"])
        # A macOS application has one kind of base, and the rule changes nothing for it.
        self.assertEqual(json.loads(self.files()[0][f"{MLX2}/parameters.json"])["reference_base"]["id"], MAC)

    def run_page(self, files, path, steps=(), fragment=""):
        page = self.tmp / "page.html"
        page.write_text(files[f"{path}/index.html"])
        r = subprocess.run(["node", str(HERE / "test_generator.mjs"), str(page), fragment, json.dumps(steps)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    @unittest.skipUnless(shutil.which("node"), "the page's script is run with node")
    def test_the_evidence_shown_is_that_of_what_the_command_uses(self):
        def page(**named):
            (self.root / c.TESTED).write_text("# fixture\n")
            self.record(DEB, RECIPE2, **named)
            commit = self.commit()
            files, _ = self.files()
            download, own = self.run_page(files, RECIPE2, [["own", True]], f"#base={DEB}")["states"]
            return commit, download, own
        self.build(DEB)
        # A run on the inputs alone, next to a published build of them. The download is not called tested and says
        # what the record is of; the reader's own build from the same inputs is, with the results of that run.
        commit, download, own = page()
        results = {"href": f"{c.REPOSITORY}/blob/{commit}/{RESULTS[DEB]}", "text": f"Test results for {DEB}"}
        self.assertTrue(download["evidence"].startswith(f"Warning: not tested. No published test ran exactly these recipe files on {DEB}, on the published build offered here."))
        self.assertIn("A test on a base built from the same inputs is recorded; it is of another build than this download.", download["evidence"])
        self.assertIn(f"--base {DEB} \\\n", download["command"])
        self.assertEqual((own["evidence"], own["results"]), (f"Tested: exactly these recipe files ran on {DEB} made from the inputs this catalog pins.", results))
        self.assertIn(f"--base {c.OUTPUT}/{DEB}/{DEB}.utm", own["command"])
        self.assertNotEqual(download["results"], results)
        # A run of exactly the published build: the download is tested, and so is a build from the same inputs.
        commit, download, own = page(**PUBLISHED)
        results = {"href": f"{c.REPOSITORY}/blob/{commit}/{RESULTS[DEB]}", "text": f"Test results for {DEB}"}
        self.assertEqual((download["evidence"], download["results"]), (f"Tested: exactly these recipe files ran on {DEB}, on the published build offered here.", results))
        self.assertEqual((own["evidence"], own["results"]), (f"Tested: exactly these recipe files ran on {DEB} made from the inputs this catalog pins.", results))

    @unittest.skipUnless(shutil.which("node"), "the page's script is run with node")
    def test_the_selected_base_moves_the_command_the_evidence_and_the_downloads_together(self):
        self.older()
        (self.root / c.TESTED).write_text("# fixture\n")
        self.record(DEB, RECIPE2, **PUBLISHED)
        commit = self.commit()
        self.build(DEB)
        files, problems = self.files()
        parameters = files[f"{RECIPE2}/parameters.json"]
        self.assertEqual((problems, json.loads(parameters)["reference_base"]["id"]), ([], DEB))
        local = {tag: f"{c.OUTPUT}/{tag}/{tag}.utm" for tag in (DEB, BASE, MAC)}
        seen = self.run_page(files, RECIPE2, [["base", BASE], ["set", "CONTEXT_SIZE", "8192"], ["name", "two"], ["own", True], ["output", "~/my bases/"], ["base", DEB], ["own", False],
                                              ["revision", "../b13499-r1/"]])
        first, debian, edited, named, own, moved, mine, published, left = seen["states"]
        # The default: the tested base, taken from its verified release.
        self.assertEqual((first["base"], first["address"], first["rejected"]), (DEB, None, ""))
        self.assertIn(f"--base {DEB} \\\n  --app llama.cpp/b13499-r2", first["command"])
        self.assertTrue(first["evidence"].startswith(f"Tested: exactly these recipe files ran on {DEB}"))
        self.assertEqual(first["results"], {"href": f"{c.REPOSITORY}/blob/{commit}/{RESULTS[DEB]}", "text": f"Test results for {DEB}"})
        self.assertEqual((first["downloads"]["open"], first["downloads"]["zip"], first["downloads"]["manifest"]["href"], first["downloads"]["digest"], first["nodownload"]),
                         ({"href": "utm://downloadVM?url=" + urllib.parse.quote(archive(DEB), safe=""), "text": "Open in UTM"}, {"href": archive(DEB), "text": f"{DEB}-utm.zip"},
                          archive(DEB).replace("-utm.zip", ".manifest.json"), hashlib.sha256(b"archive").hexdigest(), ""))
        self.assertEqual(first["build"], f"utm-cli build --base {DEB} \\\n  --catalog-commit {commit} \\\n  --output {c.OUTPUT}/{DEB}")
        # Ubuntu selected: one change moves all three. Untested is a warning, and Ubuntu is never a download.
        self.assertEqual((debian["base"], debian["address"], debian["downloads"], debian["rejected"]), (BASE, f"#base={BASE}", None, ""))
        self.assertIn(f"--base {local[BASE]} \\\n  --app llama.cpp/b13499-r2", debian["command"])
        self.assertTrue(debian["evidence"].startswith(f"Warning: not tested. No published test ran exactly these recipe files on {BASE}"))
        self.assertEqual((debian["results"], debian["buildguide"]["href"]), ({"href": f"{c.REPOSITORY}/blob/{commit}/{RESULTS[BASE]}", "text": f"Earlier results for {BASE}"}, f"{c.REPOSITORY}/blob/{commit}/docs/build.md"))
        self.assertIn(f"{BASE} is not offered as a download", debian["nodownload"])
        self.assertEqual(debian["build"], f"utm-cli build --base {BASE} \\\n  --catalog-commit {commit} \\\n  --output {c.OUTPUT}/{BASE}")
        for state in (debian, edited, named, own, moved):
            self.assertNotIn(DEB, state["command"] + state["build"] + state["evidence"] + json.dumps(state["downloads"]))
        # The choice stays while everything else on the page changes.
        self.assertEqual([s["base"] for s in (edited, named, own, moved)], [BASE] * 4)
        self.assertIn("--env CONTEXT_SIZE=8192", edited["command"])
        self.assertTrue(named["command"].startswith("utm-cli create two "))
        self.assertEqual(own["command"], named["command"])                                            # without a download the build is used anyway
        self.assertIn(f"--base ~/'my bases/{BASE}/{BASE}.utm' ", moved["command"])
        self.assertTrue(moved["build"].endswith(f"--output ~/'my bases/{BASE}'"))
        # Back to Debian, with a build of one's own instead of the download, and back to the download.
        self.assertEqual((mine["base"], mine["address"], mine["downloads"] is not None), (DEB, f"#base={DEB}", True))
        self.assertIn(f"--base ~/'my bases/{DEB}/{DEB}.utm' ", mine["command"])
        self.assertIn(f"--base {DEB} ", published["command"])
        self.assertEqual((mine["evidence"], published["evidence"]), (f"Tested: exactly these recipe files ran on {DEB} made from the inputs this catalog pins.", first["evidence"]))
        # Another revision: the chosen base goes along, the page's own default does not.
        self.assertEqual((left["went"], self.run_page(files, RECIPE2, [["revision", "../b13499-r1/"]])["states"][1]["went"]), (f"../b13499-r1/#base={DEB}", "../b13499-r1/"))
        self.assertEqual((seen["clipboard"], seen["build"], seen["built"]), (left["command"], left["build"], "Copied."))
        # Arriving with a choice: it is taken as it is, on a page whose default is another base.
        arrived = self.run_page(files, RECIPE, fragment=f"#base={BASE}")["states"][0]
        self.assertEqual((arrived["base"], arrived["downloads"], arrived["rejected"]), (BASE, None, ""))
        self.assertIn(f"--base {local[BASE]} \\\n  --app llama.cpp/b13499-r1", arrived["command"])
        # A choice that cannot run the application is refused with the reason. Nothing stands in for it.
        for fragment, shown in ((f"#base={MAC}", MAC), ("#base=ubuntu-24.04-arm64-r1", "ubuntu-24.04-arm64-r1"), ("#base=%3Cb%3E", "<b>")):
            refused = self.run_page(files, RECIPE2, [["base", BASE]], fragment)
            state = refused["states"][0]
            self.assertTrue(state["rejected"].startswith(f"{shown} is not a base that runs this application: it needs Docker Compose on an ARM64 Linux base."))
            self.assertIn(f"Choose one of: {BASE}, {DEB}.", state["rejected"])
            self.assertEqual((state["command"], state["build"], state["evidence"], state["downloads"], state["results"], state["nodownload"]), ("", "", "", None, None, ""))
            self.assertEqual((refused["states"][1]["rejected"], refused["states"][1]["base"], refused["clipboard"] == refused["states"][1]["command"]), ("", BASE, True))
            self.assertEqual(state["base"], "")                                                         # the empty option, so that any choice is a change
        # On a page with one base the refusal is undone by choosing that base: it was not the selected option.
        alone = self.run_page(files, MLX2, [["base", MAC]], f"#base={DEB}")["states"]
        self.assertEqual((alone[0]["base"], alone[0]["command"], alone[0]["rejected"] != ""), ("", "", True))
        self.assertEqual((alone[1]["base"], alone[1]["rejected"], alone[1]["address"]), (MAC, "", f"#base={MAC}"))
        self.assertIn(f"--app mlx-lm/0.32.2-r2", alone[1]["command"])
        stuck = self.run_page(files, RECIPE2, fragment=f"#base={MAC}")
        self.assertEqual((stuck["clipboard"], stuck["copied"], stuck["build"], stuck["built"]), (None, "Choose a base first.", None, "Choose a base first."))
        # Nothing a reader selects reaches the export: it is a file of the site, written once.
        self.assertEqual((self.files()[0][f"{RECIPE2}/parameters.json"], "parameters.json" in c.GENERATOR), (parameters, False))
        # A stale release: the same page offers no download for that base and the command uses a build.
        self.edit(DEB_CLOUD_INIT, "package_upgrade: false", "package_upgrade: true")
        self.commit()
        files, problems = self.files()
        stale = self.run_page(files, RECIPE2, fragment=f"#base={DEB}")["states"][0]
        self.assertEqual((len(problems), stale["base"], stale["downloads"], self.offered(files)), (1, DEB, None, []))
        self.assertIn(f"--base {local[DEB]} ", stale["command"])
        self.assertTrue(stale["evidence"].startswith("Warning: not tested."))                             # the record names the earlier input
        self.assertEqual(stale["results"], None)                                                       # no results are kept under Debian's own name
        # macOS: local instructions only.
        mac = self.run_page(files, MLX2, [["set", "PORT", "8081"]])
        self.assertIn(f"--base {local[MAC]} \\\n  --app mlx-lm/0.32.2-r2 \\\n  --env PORT=8081", mac["clipboard"])
        self.assertEqual((mac["states"][0]["downloads"], mac["states"][0]["buildguide"]["href"].endswith("docs/build-macos.md")), (None, True))
        self.assertIn("is built on your own Mac and is not offered as a download", mac["states"][0]["nodownload"])
        for option in ("--automate-consent", "--no-screen-sharing"):
            self.assertIn(option, mac["states"][0]["buildnote"])
        self.assertEqual(mac["build"], f"utm-cli build --base {MAC} \\\n  --catalog-commit {self.git('rev-parse', 'HEAD')} \\\n  --output {c.OUTPUT}/{MAC}")

    @unittest.skipUnless(shutil.which("node"), "the page's script is run with node")
    def test_the_command_follows_the_form_and_never_carries_a_secret(self):
        self.older()
        files, _ = self.files()
        commit = self.git("rev-parse", "HEAD")
        run = lambda path, steps: self.run_page(files, path, steps)  # noqa: E731
        quoted = "it's 8k $HOME"
        seen = run(RECIPE2, [["set", "LLAMA_PORT", "9090"], ["set", "CONTEXT_SIZE", quoted], ["reset", "CONTEXT_SIZE"], ["set", "LLAMA_PORT", "8080"],
                             ["set", "MODEL_URL", "https://example.com/dummy-secret-token.gguf"], ["secret", "MODEL_URL", True], ["name", "my vm"], ["secret", "MODEL_URL", False]])
        states = seen["states"]
        head = f"utm-cli create llama-cpp \\\n  --catalog-commit {commit} \\\n  --base {c.OUTPUT}/{DEB}/{DEB}.utm \\\n  --app llama.cpp/b13499-r2"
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
            self.assertNotIn("--set", text)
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
        ported = run(RECIPE2, [["set", "LLAMA_PORT", "9191"], ["reset", "LLAMA_PORT"]])
        self.assertIn("--env LLAMA_PORT=9191", ported["states"][1]["command"])
        self.assertEqual(ported["states"][2]["command"], ported["states"][0]["command"])
        self.assertNotIn("secrets.env", page_text)
        # The copied lines as a shell reads them: the build gets the base, the catalog commit and a folder under the
        # home folder; the VM is started only if it was created, so with a create that fails, as for a name that is
        # taken, start never runs.
        log, fake = self.tmp / "calls", self.tmp / "bin"
        fake.mkdir()
        environment = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "HOME": "/home/reader"}
        for status, expected in ((1, ["create"]), (0, ["create", "start"])):
            log.write_text("")
            (fake / "utm-cli").write_text(f'#!/bin/sh\necho "$1" >> "{log}"\n[ "$1" != create ] || exit {status}\n')
            (fake / "utm-cli").chmod(0o755)
            r = subprocess.run(["sh", "-c", seen["clipboard"] + "\n"], capture_output=True, text=True, env=environment)
            self.assertEqual((log.read_text().split(), r.returncode), (expected, status), r.stderr)
        (fake / "utm-cli").write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{log}"\n')
        for text, expected in ((seen["build"], ["build", "--base", DEB, "--catalog-commit", commit, "--output", f"/home/reader/utm-bases/{DEB}"]),
                               (seen["clipboard"].split(" && ")[0], ["create", "my vm", "--catalog-commit", commit, "--base", f"/home/reader/utm-bases/{DEB}/{DEB}.utm", "--app", "llama.cpp/b13499-r2"])):
            subprocess.run(["sh", "-c", text + "\n"], check=True, env=environment)
            self.assertEqual(log.read_text().splitlines(), expected)
        # Another revision is another page with its own data: nothing of this one is in it.
        other = run(RECIPE, [])
        self.assertEqual(other["states"][0]["command"], head.replace("b13499-r2", "b13499-r1") + start)


class TestedCombinations(Copy):
    def records(self):
        bases, apps = self.repo.bases(), self.repo.apps()
        return *self.repo.tested(bases, apps), bases, apps

    def labels(self, files, path, tag):
        """What the site says about one application revision on one base: on the first page, on the application's
        page and, when that base is the reference, in the export."""
        offer = next(o for o in page_data(files[f"{path}/index.html"])["bases"] if o["id"] == tag)
        row = re.search(rf'{re.escape(path)}/#base={re.escape(tag)}">[^<]+</a> \([^)]*\), ((?:not )?tested) on this VM', section(files["index.html"], tag))[1]
        return offer["tested"], row == "tested"

    def test_the_committed_records_are_well_formed_and_count_only_for_the_inputs_they_name(self):
        current, earlier, bases, apps = self.records()
        self.assertTrue(current + earlier)
        for record in current + earlier:
            base = next(b for b in bases if b["id"] == record["base"])
            app = next(a for a in apps if c.identifier(a) == record["application"] and a["os"] == base["platform"])
            exact = record["application_files"] == {name: c.sha256(self.root / app["path"] / name) for name in app["files"]} and \
                all(record["base_inputs"][k] == v for k, v in c.base_inputs(base).items())
            self.assertEqual(exact, record in current, f"{record['application']} on {record['base']}")
        files, _ = self.files()
        for base in bases:
            for app in (a for a in apps if base in c.eligible(a, bases)):
                tested = any((r["base"], r["application"]) == (base["id"], c.identifier(app)) for r in current)
                self.assertEqual(self.labels(files, app["path"], base["id"]), (tested, tested), f"{app['path']} on {base['id']}")
        self.repo.check()

    def test_a_record_with_an_input_of_no_valid_form_is_refused_not_kept_as_an_earlier_run(self):
        for name, value in (("cloud_init_sha256", "not-a-digest"), ("builder_commit", "5" * 39)):
            (self.root / c.TESTED).write_text("# fixture\n")
            self.record(BASE, RECIPE2, **{name: value})
            with self.assertRaises(c.CatalogError, msg=name):
                self.records()
        (self.root / c.TESTED).write_text("# fixture\n")
        self.record(BASE, RECIPE2, cloud_init_sha256="0" * 64)                                           # well formed and of another input: an earlier run
        current, earlier, _, _ = self.records()
        self.assertEqual((len(current), len(earlier)), (0, 1))

    def test_next_to_a_download_the_run_is_of_that_build_whatever_the_order_of_the_records(self):
        base, app = {"id": BASE}, {"name": "x", "release": "1", "revision": "r1"}
        def run(report, **build): return {"base": BASE, "application": "x/1-r1", "evidence": report, "base_inputs": build}
        release = {"sha256": "b" * 64, "builder": "2" * 40}
        other = run("other.md", archive_sha256="a" * 64, builder_commit="2" * 40)                  # another archive of the same builder
        exact = run("exact.md", archive_sha256="b" * 64, builder_commit="2" * 40)
        rebuilt = run("rebuilt.md", archive_sha256="b" * 64, builder_commit="3" * 40)              # the archive's digest with another builder
        unnamed = run("unnamed.md", archive_sha256="b" * 64)                                       # the archive without its builder
        plain = run("inputs.md")                                                                   # the inputs alone
        for records in ([other, rebuilt, unnamed, plain, exact], [exact, plain, unnamed, rebuilt, other]):
            self.assertEqual((c.evidence(records, base, app, release), c.recorded(records, base, app, release)), ("exact.md", True))
        # Without a run of exactly that build nothing qualifies the download, the inputs alone least of all.
        for records in ([plain], [other], [rebuilt], [unnamed], [plain, other, rebuilt, unnamed]):
            self.assertEqual((c.evidence(records, base, app, release), c.recorded(records, base, app, release)), (None, False), records[0]["evidence"])
        # No download: the base is built on the Mac from the inputs, and a run on those inputs is its record.
        self.assertEqual((c.evidence([plain, exact], base, app), c.recorded([other], base, app)), ("inputs.md", True))

    def test_input_only_evidence_does_not_qualify_a_published_build_as_tested(self):
        def shown(**named):
            (self.root / c.TESTED).write_text("# fixture\n")
            self.record(DEB, RECIPE2, **named)
            self.commit()
            files, problems = self.files()
            self.assertEqual(problems, [])
            offer = next(o for o in page_data(files[f"{RECIPE2}/index.html"])["bases"] if o["id"] == DEB)
            return (*self.labels(files, RECIPE2, DEB), json.loads(files[f"{RECIPE2}/parameters.json"])["reference_base"]["tested_with_this_application"],
                    bool(offer["download"]), (offer["results"] or "").endswith("/" + RESULTS[DEB]), "Results</a>" in section(files["index.html"], DEB))
        # No download is published: the base is built from the inputs, and a run on them counts.
        self.assertEqual(shown(), (True, True, True, False, True, True))
        self.build(DEB)
        # The same record next to a published build: the download is offered and is not called tested, on the
        # application's page, on the first page and in the export. The earlier results stay linked as such.
        self.assertEqual(shown()[:4], (False, False, False, True))
        self.assertEqual(shown(archive_sha256="6" * 64, builder_commit=PUBLISHED["builder_commit"])[:4], (False, False, False, True))     # another archive
        self.assertEqual(shown(archive_sha256=PUBLISHED["archive_sha256"], builder_commit="5" * 40)[:4], (False, False, False, True))    # another builder
        self.assertEqual(shown(archive_sha256=PUBLISHED["archive_sha256"])[:4], (False, False, False, True))                             # no builder named
        self.assertEqual(shown(**PUBLISHED), (True, True, True, True, True, True))

    def test_a_recorded_run_counts_for_exactly_its_files_and_inputs(self):
        self.older()
        (self.root / c.TESTED).write_text("# fixture\n")
        self.record(BASE, RECIPE2, builder_commit="5" * 40, archive_sha256="6" * 64)                    # what a run may also name
        self.record(DEB, RECIPE)
        self.record(MAC, MLX2, builder_commit="5" * 40)
        self.commit()
        files, _ = self.files()
        self.assertEqual([self.labels(files, path, tag) for tag, path in ((BASE, RECIPE2), (BASE, RECIPE), (DEB, RECIPE2), (DEB, RECIPE), (MAC, MLX2), (MAC, MLX))],
                         [(True, True), (False, False), (False, False), (True, True), (True, True), (False, False)])     # one distribution's run says nothing about the other
        self.assertEqual([json.loads(files[f"{p}/parameters.json"])["reference_base"]["tested_with_this_application"] for p in (RECIPE2, RECIPE, MLX2, MLX)], [True, True, True, False])
        self.assertIn("Results</a>", section(files["index.html"], BASE))
        offers = {(path, o["id"]): o["results"] for path in (RECIPE2, RECIPE) for o in page_data(files[f"{path}/index.html"])["bases"]}
        self.assertTrue(offers[(RECIPE2, BASE)].endswith("/" + RESULTS[BASE]) and offers[(RECIPE, DEB)].endswith("/" + RESULTS[DEB]) and RESULTS[BASE] != RESULTS[DEB])
        self.assertNotIn("this revision has no published test on it yet", files[f"{RECIPE2}/index.html"])
        self.assertIn("this revision has no published test on it yet", files[f"{MLX}/index.html"])
        # The recipe changes under its name: the record stays as the record of the earlier files and counts for nothing.
        self.edit(f"{RECIPE2}/.env.example", "CONTEXT_SIZE=4096", "CONTEXT_SIZE=8192")
        self.commit()
        current, earlier, _, _ = self.records()
        self.assertEqual(([r["application"] for r in earlier], len(current)), (["llama.cpp/b13499-r2"], 2))
        files, _ = self.files()
        self.assertEqual((self.labels(files, RECIPE2, BASE), json.loads(files[f"{RECIPE2}/parameters.json"])["reference_base"]["tested_with_this_application"]), ((False, False), False))
        self.assertIn("this revision has no published test on it yet", files[f"{RECIPE2}/index.html"])
        # The same for a base whose input changes: every record on it is of the earlier input.
        self.edit(DEB_CLOUD_INIT, "package_upgrade: false", "package_upgrade: true")
        self.edit(BUILD_TOML, "# The Metal", "# the Metal")
        self.commit()
        self.assertEqual(len(self.records()[0]), 0)
        files, _ = self.files()
        self.assertEqual((self.labels(files, RECIPE, DEB), self.labels(files, MLX2, MAC)), ((False, False), (False, False)))
        self.assertIn("Not tested with these inputs yet.", section(files["index.html"], MAC))
        self.assertIn("Results of an earlier build under this name", section(files["index.html"], MAC))
        self.assertIn("Not tested yet", section(files["index.html"], DEB))                             # Debian has no results document
        self.repo.check()

    def test_a_malformed_record_is_refused(self):
        (self.root / c.TESTED).write_text("# fixture\n")
        self.record(BASE, RECIPE2)
        self.record(MAC, MLX2)
        self.record(DEB, RECIPE2)
        original = (self.root / c.TESTED).read_text()
        self.repo.check()
        pin, long = self.repo.sources("ubuntu")[BASE]["sha256"], self.repo.sources("debian")[DEB]["sha512"]
        for old, new, message in ((f'source_sha256 = "{pin}"\n', "", "base_inputs names source_sha256, cloud_init_sha256"),
                                  (f'source_sha512 = "{long}"', f'source_sha256 = "{pin}"', "base_inputs names source_sha512, cloud_init_sha256"),
                                  (f'source_sha256 = "{pin}"', f'source_sha256 = "{pin}"\nserial = "20261212"', "base_inputs names"),
                                  (f'source_sha256 = "{pin}"', f'source_sha256 = "{pin}"\nbuilder_commit = "main"', "base_inputs names"),
                                  ('runtime = "mise"', 'runtime = "Docker Compose"', "expected runtime mise"),
                                  ('backend = "vulkan-venus"', 'backend = "metal-shim"', "backend vulkan-venus"), ("docs/results/ubuntu-26.04-arm64-r1.md", "docs/results/none.md", "evidence must be a file"),
                                  ("docs/results/ubuntu-26.04-arm64-r1.md", "README.md", "evidence must be a file"),
                                  ('evidence = "docs/results/macos-27-arm64-r1.md"\n', "", "expected exactly"), ('application = "mlx-lm/0.32.2-r2"', 'application = "mlx-lm/9.9.9-r1"', "is not a base and an application"),
                                  (f'base = "{MAC}"', f'base = "{DEB}"', "is not a base and an application of one platform"),
                                  (f'base = "{DEB}"', 'base = "debian-12-arm64-r1"', "is not a base and an application"),
                                  ('"compose.yaml" = "', '"compose.yaml" = "z', "application_files names each file")):
            with self.subTest(message=message, new=new[:40]):
                self.assertIn(old, original)
                (self.root / c.TESTED).write_text(original.replace(old, new, 1))
                self.fails(message, self.repo.check)
        (self.root / c.TESTED).write_text(original + "\n[[tested]]\n" + original.split("\n[[tested]]\n", 1)[1].split("\n[[tested]]\n")[0])
        self.fails("recorded twice", self.repo.check)
        (self.root / c.TESTED).write_text("# nothing\n")
        self.fails("expected [[tested]] records", self.repo.check)


class Upstream(Copy):
    def stream(self, *serials, digest=None):
        pin = self.repo.sources("ubuntu")[BASE]
        return {"products": {"com.ubuntu.cloud:server:26.04:arm64": {"versions": {
            s: {"items": {"disk1.img": {"sha256": digest or pin["sha256"], "path": f"server/releases/resolute/release-{s}/x.img"}}} for s in serials}}}}

    def test_serials(self):
        self.assertEqual(c.upstream(self.repo, self.stream("20261129", "20261212")), [])
        report = c.upstream(self.repo, self.stream("20261212", "20261212.1"))
        self.assertIn("serial 20261212.1 is newer than the pinned 20261212", report[0])
        self.fails("another SHA-256", c.upstream, self.repo, self.stream("20261212", digest=hashlib.sha256(b"x").hexdigest()))

    def test_two_revisions_of_one_release(self):
        sources = self.root / SOURCES["ubuntu"]
        text = sources.read_text()
        comment, r1 = text[:text.index("[")], text[text.index("["):]
        r2 = r1.replace('-r1"]', '-r2"]').replace("20261212", "20261220")
        for order in (r1 + r2, r2 + r1):
            sources.write_text(comment + order)
            self.assertEqual(c.upstream(self.repo, self.stream("20261129", "20261212", "20261215", "20261220")), [])
            report = c.upstream(self.repo, self.stream("20261212", "20261215", "20261220", "20261225"))
            self.assertEqual((len(report), "serial 20261225 is newer than the pinned 20261220" in report[0]), (1, True))


if __name__ == "__main__":
    unittest.main()
