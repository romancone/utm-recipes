#!/usr/bin/env python3
"""Offline tests of catalog.py: python3 catalog/test_catalog.py

Each test works on a temporary copy of this repository. Needs git and Docker Compose, no daemon and no network.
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
        self.assertEqual(([b["id"] for b in bases], [a["path"] for a in apps], tags), ([BASE], [RECIPE], []))

    def test_missing_or_broken_pins(self):
        sources = self.root / "base-image/ubuntu/sources"
        line = sources.read_text()
        for broken, message in ((line.replace("sha256:", "sha256:zz"), "expected"), (line.replace("20261212 ", "20261213 "), "not the one of serial"),
                                (line.replace("cloud-images.ubuntu.com", "example.com"), "not a Canonical"), (line + line, "pinned twice"), ("", "no pin")):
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
        for path in (f"{RECIPE}/run.sh", f"{RECIPE}/.hidden", f"{RECIPE}/nested/file", "base-image/ubuntu/26.04/r1/user-data", "base-image/ubuntu/notes"):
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
        self.assertEqual((problems, "utm://" in newer, "No verified download" in newer, "Not tested yet" in newer, "utm://" in older), ([], False, True, True, True))

    def test_published_release(self):
        asset = {"name": "a.zip", "browser_download_url": "https://example.com/a.zip", "size": 3, "digest": "sha256:" + "a" * 64}
        answers = {None: None, "draft": json.dumps({"draft": True, "assets": [asset]}), "public": json.dumps({"draft": False, "assets": [asset, {**asset, "name": "old", "digest": None}]})}
        self.assertEqual([c.published(BASE, lambda address: answers[key]) for key in (None, "draft")], [None, None])
        self.assertEqual(c.published(BASE, lambda address: answers["public"]),
                         {"a.zip": {"url": "https://example.com/a.zip", "size": 3, "sha256": "a" * 64}, "old": {"url": "https://example.com/a.zip", "size": 3, "sha256": ""}})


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
