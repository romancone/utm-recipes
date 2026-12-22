#!/usr/bin/env python3
"""Offline tests of catalog.py: python3 docs/catalog/test_catalog.py

Each test works on a temporary copy of this repository. Needs git and Docker Compose, no daemon and no network.
"""
import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import catalog as c  # noqa: E402

BASE, APP = "ubuntu-26.04-arm64-r1", "ubuntu/llama.cpp/b13499-r1"
RECIPE = f"apps/{APP}"
CLOUD_INIT = "base-image/ubuntu/26.04/r1/cloud-init.yaml"


class Copy(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name).resolve()
        self.root = self.tmp / "repo"
        shutil.copytree(HERE.parents[1], self.root, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.git("init", "-q", "-b", "main")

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

    def records(self, change):
        path = self.root / "docs/catalog/records.json"
        records = json.loads(path.read_text())
        change(records)
        path.write_text(json.dumps(records))

    def repo(self):
        return c.Repo(self.root)

    def fails(self, text, call, *args, **kwargs):
        with self.assertRaises(c.CatalogError) as raised:
            call(*args, **kwargs)
        self.assertIn(text, str(raised.exception))

    def make_release(self):
        """A recorded, tested release with small stand-in assets, committed but not tagged."""
        recipe_commit = self.commit()
        assets = self.tmp / "assets"
        assets.mkdir()
        archive, manifest = assets / f"{BASE}-utm.zip", assets / f"{BASE}.manifest.json"
        archive.write_bytes(b"archive")
        repo = self.repo()
        base = repo.bases()[0]
        manifest.write_text(json.dumps({
            "name": BASE, "archive": {"sha256": c.sha256(archive), "bytes": 7}, "bundle": {"tree_sha256": "b" * 64},
            "source": {**base["inputs"]["source"], "bytes": 1},
            "inputs": {"cloud_init": {"sha256": base["inputs"]["cloud_init"]["sha256"]}, "source_repository_commit": recipe_commit},
            "builder": {"commit": base["builder"]["commit"], "uncommitted_files": 0}}))
        (assets / "SHA256SUMS").write_text("".join(f"{c.sha256(p)}  {p.name}\n" for p in (archive, manifest)))

        def tested(r):
            r["bases"][BASE].update(state="stable", status="tested", evidence="docs/results/x.md", artifact={
                "sha256": c.sha256(archive), "bytes": 7, "bundle_tree_sha256": "b" * 64, "manifest_sha256": c.sha256(manifest)})
            r["combinations"] = [{"base": BASE, "app": APP, "status": "tested", "evidence": "docs/results/x.md"}]
            r["recommended"] = {"ubuntu": {"base": None, "apps": {}}}
        self.records(tested)
        self.publish_links(assets)
        return assets

    def publish_links(self, assets):
        repo = self.repo()
        built = repo.build()
        repo.catalog_path.write_text(c.render(built))
        artifact = built["bases"][0]["artifact"]
        for path in ("README.md", "docs/index.html"):
            (self.root / path).write_text(" ".join((artifact["url"], artifact["open_in_utm"], artifact["sha256"])))
        shutil.copy(repo.catalog_path, assets / "catalog.json")
        self.commit()


class Recipes(Copy):
    def test_committed_catalog_is_current_and_deterministic(self):
        first, second = c.render(self.repo().build()), c.render(self.repo().build())
        self.assertEqual(first, second)
        self.assertEqual(first, (self.root / "docs/catalog/catalog.json").read_text())

    def test_missing_or_broken_pins(self):
        sources = self.root / "base-image/ubuntu/sources"
        good = sources.read_text()
        for text, message in (("", "no pin for"), (good.replace("sha256:7", "sha256:"), "expected <release>"),
                              (good.replace("=20261212 ", "= "), "expected <release>"), (good.replace("=20261212 ", "=20261129 "), "not the one of serial"),
                              (good.replace("cloud-images.ubuntu.com", "example.com"), "not a Canonical"), (good + good, "pinned twice"),
                              (good + good.replace("-r1=", "-r2="), "no recipe folder")):
            with self.subTest(message=message):
                sources.write_text(text)
                self.fails(message, self.repo().build)

    def test_container_image_without_digest(self):
        path = self.root / RECIPE / "compose.yaml"
        image = next(line for line in path.read_text().splitlines() if "image:" in line)
        self.edit(f"{RECIPE}/compose.yaml", image, "    image: ghcr.io/ggml-org/llama.cpp:server-vulkan-b13499")
        self.records(lambda r: r["apps"][APP]["frozen"].update({"compose.yaml": c.sha256(path)}))
        self.fails("pinned by digest", self.repo().build)

    def test_port_outside_loopback(self):
        path = self.root / RECIPE / "compose.yaml"
        self.edit(f"{RECIPE}/compose.yaml", "- 127.0.0.1:$", "- $")
        self.records(lambda r: r["apps"][APP]["frozen"].update({"compose.yaml": c.sha256(path)}))
        self.fails("outside loopback", self.repo().build)

    def test_altered_frozen_files(self):
        for path in (CLOUD_INIT, f"{RECIPE}/compose.yaml", f"{RECIPE}/.env.example"):
            with self.subTest(path=path):
                original = (self.root / path).read_text()
                (self.root / path).write_text(original + "# changed\n")
                self.fails("changed inputs need a new revision", self.repo().build)
                (self.root / path).write_text(original)

    def test_changed_source_pin(self):
        self.edit("base-image/ubuntu/sources", "sha256:7", "sha256:8")
        self.fails("changed inputs need a new revision", self.repo().build)

    def test_extra_recipe_files(self):
        for path in (f"{RECIPE}/setup.sh", f"{RECIPE}/.hidden", f"{RECIPE}/nested/file", "base-image/ubuntu/26.04/r1/meta-data"):
            with self.subTest(path=path):
                extra = self.root / path
                extra.parent.mkdir(exist_ok=True)
                extra.write_text("x")
                self.fails("extra file", self.repo().build)
                extra.unlink()
                if extra.parent.name == "nested":
                    extra.parent.rmdir()
        (self.root / RECIPE / "link").symlink_to("compose.yaml")
        self.fails("symlinks", self.repo().build)

    def test_removed_revision(self):
        shutil.rmtree(self.root / "apps/ubuntu/llama.cpp")
        self.fails("revisions are never removed", self.repo().build)


class Compose(Copy):
    def render(self, **values):
        return self.repo().compose(self.root / RECIPE, **values)

    def test_empty_model_path(self):
        self.fails("LLAMA_MODEL", self.render, LLAMA_MODEL="")

    def test_context_size_keeps_the_model(self):
        before, after = self.render(LLAMA_MODEL="/models/a.gguf"), self.render(LLAMA_MODEL="/models/a.gguf", CONTEXT_SIZE="8192")
        self.assertEqual(before["services"]["llama"]["environment"]["LLAMA_ARG_CTX_SIZE"], "4096")
        self.assertEqual(after["services"]["llama"]["environment"].pop("LLAMA_ARG_CTX_SIZE"), "8192")
        del before["services"]["llama"]["environment"]["LLAMA_ARG_CTX_SIZE"]
        self.assertEqual(before, after)
        self.assertEqual(after["services"]["llama"]["environment"]["LLAMA_ARG_MODEL"], "/models/a.gguf")


class Channels(Copy):
    def setUp(self):
        super().setUp()
        self.make_release()

    def test_untested_combination_and_empty_channels(self):
        self.records(lambda r: (r["bases"][BASE].update(status="untested", artifact=None), r.update(combinations=[])))
        built = self.repo().build()
        self.assertEqual(built["combinations"][0]["status"], "untested")
        self.assertEqual(built["channels"]["ubuntu"], {"latest": None, "recommended": None, "apps": {BASE: {"llama.cpp": {"latest": None, "recommended": None}}}})
        for channel in (None, "latest", "recommended"):
            self.fails("channel is empty; select an exact version", c.select, built, "ubuntu", channel)
        self.assertEqual(c.select(built, "ubuntu", BASE)["base"], BASE)

    def test_recommended_needs_a_decision_and_a_tested_target(self):
        built = self.repo().build()
        self.assertEqual(built["channels"]["ubuntu"]["latest"], BASE)
        self.fails("recommended channel is empty", c.select, built, "ubuntu")
        self.fails("recommended channel is empty", c.select, built, "ubuntu", BASE, "llama.cpp")
        self.records(lambda r: r["recommended"]["ubuntu"].update(base=BASE, apps={"llama.cpp": APP}))
        self.assertEqual(c.select(self.repo().build(), "ubuntu", app="llama.cpp"), {"base": BASE, "status": "tested", "app": APP})

    def test_withdrawal(self):
        self.records(lambda r: (r["recommended"]["ubuntu"].update(base=BASE), r["bases"][BASE].update(state="withdrawn")))
        built = self.repo().build()
        self.assertEqual(built["channels"]["ubuntu"], {"latest": None, "recommended": None, "apps": {}})
        self.fails("is withdrawn", c.select, built, "ubuntu", BASE)

    def test_withdrawn_app(self):
        self.records(lambda r: r["apps"][APP].update(state="withdrawn"))
        built = self.repo().build()
        self.assertEqual(built["channels"]["ubuntu"]["apps"][BASE]["llama.cpp"], {"latest": None, "recommended": None})
        self.fails("is withdrawn", c.select, built, "ubuntu", BASE, "llama.cpp", APP)
        self.assertEqual(c.select(built, "ubuntu", BASE)["base"], BASE)

    def test_legacy_and_experimental(self):
        self.records(lambda r: r["bases"][BASE].update(state="legacy"))
        built = self.repo().build()
        self.assertIsNone(built["channels"]["ubuntu"]["latest"])
        self.assertEqual(c.select(built, "ubuntu", BASE)["base"], BASE)
        self.records(lambda r: r["bases"][BASE].update(state="experimental"))
        built = self.repo().build()
        self.fails("opt in", c.select, built, "ubuntu", BASE)
        self.assertEqual(c.select(built, "ubuntu", BASE, experimental=True)["base"], BASE)

    def test_incompatible(self):
        self.records(lambda r: r["combinations"][0].update(status="incompatible"))
        self.fails("incompatible", c.select, self.repo().build(), "ubuntu", BASE, "llama.cpp", APP)

    def test_latest_follows_release_then_revision(self):
        built = self.repo().build()
        for release, revision in (("26.04", "r2"), ("26.04", "r10"), ("28.04", "r1")):
            new = copy.deepcopy(built["bases"][-1])
            new.update(id=f"ubuntu-{release}-arm64-{revision}", release=release, revision=revision)
            built["bases"].append(new)
        built["bases"].sort(key=lambda b: (c.version_key(b["release"]), c.version_key(b["revision"])), reverse=True)
        self.assertEqual([b["id"] for b in built["bases"]], [f"ubuntu-{x}" for x in ("28.04-arm64-r1", "26.04-arm64-r10", "26.04-arm64-r2", "26.04-arm64-r1")])
        self.assertEqual(self.repo().channels(built, "ubuntu")["latest"], "ubuntu-28.04-arm64-r1")
        built["bases"][0]["state"] = "withdrawn"
        self.assertEqual(self.repo().channels(built, "ubuntu")["latest"], "ubuntu-26.04-arm64-r10")


class Release(Copy):
    def setUp(self):
        super().setUp()
        self.assets = self.make_release()

    def test_good_release(self):
        self.repo().release(BASE, self.assets, planned=True)
        self.git("tag", BASE)
        self.repo().release(BASE, self.assets)

    def test_wrong_tags(self):
        for tag in ("v1", "ubuntu-26.04-r1", "ubuntu-26.04-amd64-r1", "ubuntu-26.04-arm64-r0", f"{BASE}-utm"):
            self.fails("not a release tag", self.repo().release, tag)
        self.fails("no such base", self.repo().release, "ubuntu-26.04-arm64-r2")
        self.fails("the tag does not exist or is not at", self.repo().release, BASE)
        self.git("tag", BASE)
        self.git("commit", "-q", "--allow-empty", "-m", "later")
        self.fails("the tag does not exist or is not at", self.repo().release, BASE)
        self.fails("exists already", self.repo().release, BASE, planned=True)

    def test_uncommitted_changes(self):
        self.git("tag", BASE)
        (self.root / "stray").write_text("x")
        self.fails("uncommitted changes", self.repo().release, BASE)

    def test_corrupt_downloads(self):
        self.git("tag", BASE)
        for name in (f"{BASE}-utm.zip", f"{BASE}.manifest.json", "SHA256SUMS", "catalog.json"):
            with self.subTest(name=name):
                original = (self.assets / name).read_bytes()
                (self.assets / name).write_bytes(original[:-2] + b"0\n")
                self.fails(" differs from ", self.repo().release, BASE, self.assets)
                (self.assets / name).unlink()
                self.fails("expected exactly", self.repo().release, BASE, self.assets)
                (self.assets / name).write_bytes(original)
        (self.assets / "extra").write_text("x")
        self.fails("expected exactly", self.repo().release, BASE, self.assets)

    def test_released_files_stay_frozen_even_when_records_change(self):
        self.git("tag", BASE)
        path = self.root / RECIPE / "compose.yaml"
        path.write_text(path.read_text() + "# changed\n")
        self.records(lambda r: r["apps"][APP]["frozen"].update({"compose.yaml": c.sha256(path)}))
        self.publish_links(self.assets)
        self.fails("changed since it was released", self.repo().check)

    def test_released_artifact_record_stays(self):
        self.git("tag", BASE)
        self.records(lambda r: r["bases"][BASE]["artifact"].update(sha256="c" * 64))
        self.publish_links(self.assets)
        self.fails("differs from the released one", self.repo().check)

    def manifest(self, change):
        path = self.assets / f"{BASE}.manifest.json"
        manifest = json.loads(path.read_text())
        change(manifest)
        path.write_text(json.dumps(manifest))
        digest = c.sha256(path)
        self.records(lambda r: r["bases"][BASE]["artifact"].update(manifest_sha256=digest))
        archive = self.assets / f"{BASE}-utm.zip"
        (self.assets / "SHA256SUMS").write_text(f"{c.sha256(archive)}  {archive.name}\n{digest}  {path.name}\n")
        self.publish_links(self.assets)

    def test_manifest_must_match_the_pins(self):
        self.manifest(lambda m: m["builder"].update(commit="0" * 40))
        self.fails("builder commit", self.repo().release, BASE, self.assets, planned=True)

    def test_manifest_must_name_a_commit_of_this_history(self):
        self.manifest(lambda m: m["inputs"].update(source_repository_commit="0" * 40))
        self.fails("not in the history", self.repo().release, BASE, self.assets, planned=True)

    def test_archive_size_limit(self):
        self.records(lambda r: r["bases"][BASE]["artifact"].update(bytes=c.ASSET_LIMIT))
        self.fails("2 GiB", self.repo().build)


class Gpu(unittest.TestCase):
    DEVICE = "llama_model_load_from_file_impl: using device Vulkan0 (Virtio-GPU Venus (Apple M4)) - 4096 MiB free\n"

    def rejects(self, log):
        with self.assertRaises(c.CatalogError):
            c.gpu(log)

    def test_logs(self):
        self.assertIn("25/25", c.gpu(self.DEVICE + "load_tensors: offloaded 25/25 layers to GPU\n"))
        self.rejects("")
        self.rejects(self.DEVICE)
        self.rejects("load_tensors: offloaded 25/25 layers to GPU\n")
        self.rejects(self.DEVICE + "load_tensors: offloaded 20/25 layers to GPU\n")
        self.rejects(self.DEVICE + "load_tensors: offloaded 0/0 layers to GPU\n")
        self.rejects(self.DEVICE.replace("Virtio-GPU Venus (Apple M4)", "llvmpipe (LLVM 21.1.8, 128 bits)") + "load_tensors: offloaded 25/25 layers to GPU\n")


class Upstream(Copy):
    def stream(self, *serials, digest=None):
        pin = self.repo().sources()[BASE]
        return {"products": {"com.ubuntu.cloud:server:26.04:arm64": {"versions": {
            s: {"items": {"disk1.img": {"sha256": digest or pin["sha256"], "path": f"server/releases/resolute/release-{s}/x.img"}}} for s in serials}}}}

    def test_serials(self):
        self.assertEqual(c.upstream(self.repo(), self.stream("20261129", "20261212")), [])
        report = c.upstream(self.repo(), self.stream("20261212", "20261212.1"))
        self.assertIn("serial 20261212.1 is newer than the pinned 20261212", report[0])
        self.fails("another SHA-256", c.upstream, self.repo(), self.stream("20261212", digest=hashlib.sha256(b"x").hexdigest()))


if __name__ == "__main__":
    unittest.main()
