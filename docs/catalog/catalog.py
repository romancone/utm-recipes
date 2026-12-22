#!/usr/bin/env python3
"""Generates and checks catalog.json, and checks a release before and after it is published.

  catalog.py generate             write catalog.json from the recipe paths, pins and records.json
  catalog.py check                validate the recipes and compare the committed catalog.json
  catalog.py select ...           resolve a base and an optional app the way a client must
  catalog.py upstream             report Ubuntu serials newer than the newest pinned one
  catalog.py gpu <log>            check that a llama.cpp log shows every layer on the virtual GPU
  catalog.py release --tag <tag>  match a release tag, and with --dir its assets, to this checkout

Needs Python 3.9 or later, git, and Docker Compose for `check` (no Docker daemon).
docs/catalog.md explains the rules.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

REPOSITORY = "https://github.com/romancone/utm-recipes"
STREAM = "https://cloud-images.ubuntu.com/releases/streams/v1/com.ubuntu.cloud:released:download.json"
STATES = ("stable", "experimental", "legacy", "withdrawn")
STATUSES = ("untested", "tested", "incompatible")
ASSET_LIMIT = 2 * 1024**3  # GitHub Releases: each file must be smaller than 2 GiB
MAX_APP_FILES = 3
HEX64 = re.compile(r"[0-9a-f]{64}")
TAG = re.compile(r"(ubuntu)-(\d+\.\d+)-(arm64)-(r[1-9]\d*)")


class CatalogError(Exception):
    pass


def need(condition, message):
    if not condition:
        raise CatalogError(message)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def version_key(text):
    """Orders 26.04 < 26.10, b13499 < b13526 and r2 < r10."""
    return [int(n) for n in re.findall(r"\d+", text)]


class Repo:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.catalog_path = self.root / "docs/catalog/catalog.json"
        self.records = json.loads((self.root / "docs/catalog/records.json").read_text())

    def git(self, *args, check=True):
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True)
        need(r.returncode == 0 or not check, f"git {' '.join(args)}: {r.stderr.strip()}")
        return r.stdout if r.returncode == 0 else None

    # Recipe files

    def files(self, folder, allowed, required):
        """The files of one recipe folder, hidden and nested ones included."""
        found = {}
        for path in sorted(folder.rglob("*")):
            name = path.relative_to(folder).as_posix()
            need(not path.is_symlink(), f"{self.rel(path)}: symlinks are not allowed")
            need(path.is_file() and name in allowed, f"{self.rel(path)}: extra file; only {', '.join(allowed)} belong here")
            found[name] = sha256(path)
        need(len(found) <= MAX_APP_FILES, f"{self.rel(folder)}: more than {MAX_APP_FILES} files")
        for name in required:
            need(name in found, f"{self.rel(folder)}: {name} is missing")
        return found

    def rel(self, path):
        return path.relative_to(self.root).as_posix()

    def sources(self):
        """base-image/ubuntu/sources: <release>-<arch>-<revision>=<serial> <url> sha256:<digest>"""
        path, pins = self.root / "base-image/ubuntu/sources", {}
        for number, line in enumerate(path.read_text().splitlines(), 1):
            where = f"{self.rel(path)}:{number}"
            m = re.fullmatch(r"(\d+\.\d+)-(arm64)-(r[1-9]\d*)=(\d{8}(?:\.\d+)?) (https://\S+\.img) sha256:([0-9a-f]{64})", line)
            need(m, f"{where}: expected <release>-arm64-r<N>=<serial> <https URL>.img sha256:<64 hex digits>")
            release, arch, revision, serial, url, digest = m.groups()
            need(url.startswith("https://cloud-images.ubuntu.com/releases/"), f"{where}: not a Canonical release image")
            need(f"/release-{serial}/" in url, f"{where}: the URL is not the one of serial {serial}")
            key = f"ubuntu-{release}-{arch}-{revision}"
            need(key not in pins, f"{where}: {key} is pinned twice")
            pins[key] = {"url": url, "serial": serial, "sha256": digest}
        return pins

    def frozen(self, kind, key, found):
        """A revision never changes: its files must have the digests recorded when it was added."""
        record = self.records[kind].get(key)
        need(record, f"{key}: no entry in records.json")
        need(record.get("state") in STATES, f"{key}: state must be one of {', '.join(STATES)}")
        need(record.get("frozen") == found, f"{key}: its files or pins differ from the frozen digests in records.json; changed inputs need a new revision")
        return record

    # Catalog

    def bases(self):
        pins, result = self.sources(), []
        root = self.root / "base-image"
        need([p.name for p in root.iterdir()] == ["ubuntu"], "base-image/: only ubuntu has catalog rules so far")
        folders = [p for p in (root / "ubuntu").glob("*/*")]
        for path in (root / "ubuntu").iterdir():
            need(path.is_dir() or path.name == "sources", f"{self.rel(path)}: extra file")
        for folder in folders:
            release, revision = folder.parent.name, folder.name
            need(folder.is_dir() and re.fullmatch(r"r[1-9]\d*", revision), f"{self.rel(folder)}: expected a revision folder r<N>")
            key = f"ubuntu-{release}-arm64-{revision}"
            need(key in pins, f"{self.rel(folder)}: no pin for {release}-arm64-{revision} in base-image/ubuntu/sources")
            source = pins.pop(key)
            found = self.files(folder, ("cloud-init.yaml",), ("cloud-init.yaml",))
            record = self.frozen("bases", key, {**found, "source": source["sha256"]})
            builder, recipe = record["builder"], self.rel(folder / "cloud-init.yaml")
            need(re.fullmatch(r"[0-9a-f]{40}", builder.get("commit", "")) and re.fullmatch(r"[0-9a-f]{40}", builder.get("tree", "")),
                 f"{key}: the builder must be pinned by commit and tree")
            need(record["status"] in STATUSES, f"{key}: status must be one of {', '.join(STATUSES)}")
            need(record["status"] == "untested" or record.get("evidence"), f"{key}: {record['status']} needs evidence")
            result.append({
                "id": key, "os": "ubuntu", "release": release, "arch": "arm64", "revision": revision,
                "state": record["state"], "status": record["status"],
                "inputs": {"source": source, "cloud_init": {"path": recipe, "sha256": found["cloud-init.yaml"]}},
                "builder": {**builder, "command": [
                    "builder/ubuntu/build", "--source-url", source["url"], "--serial", source["serial"], "--sha256", source["sha256"],
                    "--cloud-init", recipe, "--revision", revision, "--output", "<new folder>"]},
                "artifact": self.artifact(key, record),
                "runtime": record.get("runtime"), "evidence": record.get("evidence"),
            })
        need(not pins, f"base-image/ubuntu/sources: no recipe folder for {', '.join(pins)}")
        return sorted(result, key=lambda b: (version_key(b["release"]), version_key(b["revision"])), reverse=True)

    def artifact(self, key, record):
        given = record.get("artifact")
        if given is None:
            need(record["status"] == "untested", f"{key}: {record['status']} without an artifact")
            return None
        for name in ("sha256", "manifest_sha256", "bundle_tree_sha256"):
            need(HEX64.fullmatch(given.get(name, "")), f"{key}: artifact {name} is missing")
        need(0 < given["bytes"] < ASSET_LIMIT, f"{key}: the archive is not smaller than 2 GiB")
        url = f"{REPOSITORY}/releases/download/{key}/{key}-utm.zip"
        return {"tag": key, "file": f"{key}-utm.zip", "url": url,
                "open_in_utm": "utm://downloadVM?url=" + urllib.parse.quote(url, safe=""),
                "sha256": given["sha256"], "bytes": given["bytes"], "bundle_tree_sha256": given["bundle_tree_sha256"],
                "manifest": {"file": f"{key}.manifest.json", "sha256": given["manifest_sha256"]}}

    def apps(self):
        root, result = self.root / "apps", []
        need([p.name for p in root.iterdir()] == ["ubuntu"], "apps/: only ubuntu has catalog rules so far")
        for folder in (root / "ubuntu").glob("*/*"):
            m = re.fullmatch(r"(\S+)-(r[1-9]\d*)", folder.name)
            need(folder.is_dir() and m, f"{self.rel(folder)}: expected a folder <upstream release>-r<N>")
            found = self.files(folder, ("compose.yaml", ".env.example"), ("compose.yaml",))
            key = self.rel(folder)[len("apps/"):]
            record = self.frozen("apps", key, found)
            images = []
            for name, service in self.compose(folder)["services"].items():
                image = service.get("image", "")
                need("build" not in service and re.search(r"@sha256:[0-9a-f]{64}$", image), f"{key}: service {name} must use an image pinned by digest")
                need(not service.get("privileged"), f"{key}: service {name} must not be privileged")
                for port in service.get("ports", []):
                    need(port.get("host_ip") == "127.0.0.1", f"{key}: service {name} publishes a port outside loopback")
                images.append(image)
            result.append({"id": key, "os": "ubuntu", "name": folder.parent.name, "release": m[1], "revision": m[2],
                           "state": record["state"], "path": self.rel(folder), "files": found, "images": sorted(images)})
        return sorted(result, key=lambda a: (a["name"], [-n for n in version_key(a["release"])], [-n for n in version_key(a["revision"])]))

    def compose(self, folder, **values):
        """The rendered Compose model with the values of .env.example, overridden by `values`."""
        command = ["docker", "compose", "--project-directory", str(folder), "-f", str(folder / "compose.yaml")]
        if (folder / ".env.example").exists():
            command += ["--env-file", str(folder / ".env.example")]
        env = {k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ}
        r = subprocess.run([*command, "config", "--format", "json"], capture_output=True, text=True, env={**env, **values})
        need(r.returncode == 0, f"{self.rel(folder)}: {r.stderr.strip()}")
        return json.loads(r.stdout)

    def build(self):
        bases, apps = self.bases(), self.apps()
        known = {(c["base"], c["app"]): c for c in self.records["combinations"]}
        need(len(known) == len(self.records["combinations"]), "records.json: a combination is recorded twice")
        for kind, items in (("bases", bases), ("apps", apps)):
            missing = set(self.records[kind]) - {i["id"] for i in items}
            need(not missing, f"records.json: no recipe for {', '.join(sorted(missing))}; revisions are never removed")
        combinations = []
        for base in bases:
            for app in (a for a in apps if a["os"] == base["os"]):
                record = known.pop((base["id"], app["id"]), {"status": "untested"})
                need(record["status"] in STATUSES, f"{base['id']} + {app['id']}: unknown status")
                need(record["status"] == "untested" or (record.get("evidence") and base["artifact"]),
                     f"{base['id']} + {app['id']}: {record['status']} needs evidence and a base artifact")
                combinations.append({"base": base["id"], "app": app["id"], "status": record["status"],
                                     "artifact_sha256": base["artifact"]["sha256"] if record["status"] != "untested" else None,
                                     "runtime": record.get("runtime"), "evidence": record.get("evidence")})
        need(not known, f"records.json: unknown combination {' + '.join(next(iter(known), ()))}")
        catalog = {"schema_version": 1, "repository": REPOSITORY, "channels": {}, "bases": bases, "apps": apps, "combinations": combinations}
        for os_name in sorted({b["os"] for b in bases}):
            catalog["channels"][os_name] = self.channels(catalog, os_name)
        return catalog

    def channels(self, catalog, os_name):
        """Latest is computed; Recommended is a recorded decision that lapses when its target is not eligible."""
        chosen = self.records["recommended"].get(os_name, {})
        bases = [b["id"] for b in catalog["bases"] if b["os"] == os_name and eligible_base(b)]
        result = {"latest": next(iter(bases), None), "recommended": chosen.get("base") if chosen.get("base") in bases else None, "apps": {}}
        for base in (b for b in catalog["bases"] if b["os"] == os_name and b["state"] != "withdrawn"):
            tested = {c["app"] for c in catalog["combinations"] if c["base"] == base["id"] and c["status"] == "tested"}
            result["apps"][base["id"]] = per_app = {}
            for name in sorted({a["name"] for a in catalog["apps"] if a["os"] == os_name}):
                ids = [a["id"] for a in catalog["apps"] if a["name"] == name and a["os"] == os_name and a["state"] == "stable" and a["id"] in tested]
                pick = chosen.get("apps", {}).get(name)
                per_app[name] = {"latest": next(iter(ids), None), "recommended": pick if pick in ids else None}
        return result

    # Checks

    def released(self, catalog):
        """Everything in a release tag stays as released: recipe files, pins and the artifact digests."""
        tags = [t for t in (self.git("tag", "--list", check=False) or "").split() if TAG.fullmatch(t)]
        now = {b["id"]: b for b in catalog["bases"]}
        for tag in tags:
            for line in self.git("ls-tree", "-r", tag, "--", "base-image", "apps").splitlines():
                blob, path = line.split()[2], line.split("\t", 1)[1]
                if path.endswith("/sources"):
                    lines = (self.root / path).read_text().splitlines()
                    for pin in self.git("show", f"{tag}:{path}").splitlines():
                        need(pin in lines, f"{path}: a pin released in {tag} was changed")
                else:
                    need((self.root / path).is_file() and self.git("hash-object", path).strip() == blob, f"{path}: changed since it was released in {tag}")
            then = {b["id"]: b for b in json.loads(self.git("show", f"{tag}:docs/catalog/catalog.json"))["bases"]}
            need(then[tag]["artifact"] == now[tag]["artifact"], f"{tag}: the artifact record differs from the released one")
        return tags

    def check(self):
        text = render(self.build())
        need(text == render(self.build()), "catalog.json is not deterministic")
        need(self.catalog_path.is_file() and self.catalog_path.read_text() == text, "catalog.json is out of date; run catalog.py generate")
        catalog = json.loads(text)
        tags = self.released(catalog)
        for base in catalog["bases"]:
            if base["artifact"] and base["state"] != "withdrawn":
                page, readme = (self.root / "docs/index.html").read_text(), (self.root / "README.md").read_text()
                need(base["artifact"]["open_in_utm"] in page, f"docs/index.html: no Open in UTM link for {base['id']}")
                for name, body in (("docs/index.html", page), ("README.md", readme)):
                    need(base["artifact"]["url"] in body and base["artifact"]["sha256"] in body, f"{name}: no download link or SHA-256 for {base['id']}")
        return catalog, tags

    def release(self, tag, folder=None, planned=False):
        """`planned` checks the commit that is about to be tagged."""
        need(TAG.fullmatch(tag), f"{tag}: not a release tag; expected ubuntu-<release>-arm64-r<N>")
        catalog, _ = self.check()
        base = {b["id"]: b for b in catalog["bases"]}.get(tag)
        need(base, f"{tag}: no such base in this checkout")
        need(base["artifact"] and base["status"] == "tested", f"{tag}: no tested artifact is recorded")
        need(base["state"] != "withdrawn", f"{tag}: withdrawn")
        need(not self.git("status", "--porcelain").strip(), "the checkout has uncommitted changes")
        head = self.git("rev-parse", "HEAD").strip()
        target = self.git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}", check=False)
        if planned:
            need(target is None, f"{tag}: the tag exists already")
        else:
            need(target and target.strip() == head, f"{tag}: the tag does not exist or is not at this checkout's commit {head}")
        if folder is None:
            return base, head
        folder, artifact = Path(folder), base["artifact"]
        names = {artifact["file"], artifact["manifest"]["file"], "SHA256SUMS", "catalog.json"}
        need({p.name for p in folder.iterdir()} == names, f"{folder}: expected exactly {', '.join(sorted(names))}")
        for name in names:
            need((folder / name).stat().st_size < ASSET_LIMIT, f"{name}: not smaller than 2 GiB")
        need((folder / "catalog.json").read_bytes() == self.catalog_path.read_bytes(), "catalog.json differs from the one in this checkout")
        expected = {artifact["file"]: artifact["sha256"], artifact["manifest"]["file"]: artifact["manifest"]["sha256"]}
        for name, digest in expected.items():
            need(sha256(folder / name) == digest, f"{name}: SHA-256 differs from catalog.json")
        sums = dict(reversed(line.split("  ", 1)) for line in (folder / "SHA256SUMS").read_text().splitlines())
        need(sums == expected, "SHA256SUMS differs from catalog.json")
        manifest = json.loads((folder / artifact["manifest"]["file"]).read_text())
        same = {
            "name": (manifest["name"], tag),
            "archive": (manifest["archive"]["sha256"], artifact["sha256"]),
            "archive size": (manifest["archive"]["bytes"], artifact["bytes"]),
            "bundle": (manifest["bundle"]["tree_sha256"], artifact["bundle_tree_sha256"]),
            "source": ({k: manifest["source"][k] for k in ("url", "serial", "sha256")}, base["inputs"]["source"]),
            "cloud-init document": (manifest["inputs"]["cloud_init"]["sha256"], base["inputs"]["cloud_init"]["sha256"]),
            "builder commit": (manifest["builder"]["commit"], base["builder"]["commit"]),
            "builder changes": (manifest["builder"]["uncommitted_files"], 0),
        }
        for what, (built, wanted) in same.items():
            need(built == wanted, f"manifest: {what} is {built}, the catalog has {wanted}")
        built_from = manifest["inputs"]["source_repository_commit"]
        need(built_from and self.git("merge-base", "--is-ancestor", built_from, head, check=False) is not None,
             f"manifest: built from commit {built_from}, which is not in the history of {head}")
        return base, head


def render(catalog):
    return json.dumps(catalog, indent=2, ensure_ascii=False) + "\n"


def eligible_base(base):
    return base["state"] == "stable" and base["status"] == "tested" and base["artifact"] is not None


def pick(items, wanted, channels, what, experimental):
    """An exact id, or the channel `latest` or `recommended` (the default)."""
    channel = wanted or "recommended"
    if channel in ("latest", "recommended"):
        need(channels.get(channel), f"{what}: the {channel} channel is empty; select an exact version")
        channel = channels[channel]
    item = {i["id"]: i for i in items}.get(channel)
    need(item, f"{what}: {channel} is not in the catalog")
    need(item["state"] != "withdrawn", f"{what}: {channel} is withdrawn")
    need(item["state"] != "experimental" or experimental, f"{what}: {channel} is experimental; opt in with --experimental")
    return item


def select(catalog, os_name, base=None, app=None, app_version=None, experimental=False):
    channels = catalog["channels"].get(os_name)
    need(channels, f"{os_name}: not in the catalog")
    chosen = pick([b for b in catalog["bases"] if b["os"] == os_name], base, channels, "base", experimental)
    result = {"base": chosen["id"], "status": chosen["status"], "app": None}
    if app:
        options = [a for a in catalog["apps"] if a["os"] == os_name and a["name"] == app]
        need(options, f"app: {app} is not in the catalog for {os_name}")
        item = pick(options, app_version, channels["apps"][chosen["id"]][app], "app", experimental)
        status = next(c["status"] for c in catalog["combinations"] if (c["base"], c["app"]) == (chosen["id"], item["id"]))
        need(status != "incompatible", f"app: {item['id']} is incompatible with {chosen['id']}")
        result.update(app=item["id"], status=status)
    return result


def upstream(repo, stream):
    """Newer Canonical serials per release, and an error if a pinned image changed."""
    newest, new = {}, []
    for key, pin in repo.sources().items():
        release = TAG.fullmatch(key)[2]
        versions = stream["products"][f"com.ubuntu.cloud:server:{release}:arm64"]["versions"]
        listed = versions.get(pin["serial"])
        need(listed is None or listed["items"]["disk1.img"]["sha256"] == pin["sha256"], f"{key}: Canonical now lists another SHA-256 for serial {pin['serial']}")
        newest[release] = max(newest.get(release, pin["serial"]), pin["serial"], key=version_key), versions
    for release, (pinned, versions) in sorted(newest.items()):
        latest = max(versions, key=version_key)
        if version_key(latest) > version_key(pinned):
            item = versions[latest]["items"]["disk1.img"]
            new.append(f"Ubuntu {release} arm64: serial {latest} is newer than the pinned {pinned}. sha256:{item['sha256']} https://cloud-images.ubuntu.com/releases/{item['path'].split('releases/', 1)[1]}")
    return new


def gpu(log):
    """llama.cpp must use the VM's virtual GPU, not a software Vulkan device, for every layer."""
    device = re.search(r"using device Vulkan0 \((.*)", log)
    need(device and "Virtio-GPU Venus" in device[1], f"llama.cpp does not use the virtual GPU: {device[1] if device else 'no Vulkan device in the log'}")
    layers = re.findall(r"offloaded (\d+)/(\d+) layers to GPU", log)
    need(layers and layers[-1][0] == layers[-1][1] != "0", f"not every layer runs on the GPU: {'/'.join(layers[-1]) if layers else 'no offload line in the log'}")
    return f"{device[1].split(' - ')[0].strip()}, {'/'.join(layers[-1])} layers"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[2], help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("generate", "check", "upstream"):
        commands.add_parser(name)
    p = commands.add_parser("select")
    p.add_argument("--os", required=True)
    p.add_argument("--base", help="exact id, latest or recommended (default)")
    p.add_argument("--app", help="app name, for example llama.cpp")
    p.add_argument("--app-version", help="exact id, latest or recommended (default)")
    p.add_argument("--experimental", action="store_true", help="allow an experimental version")
    p = commands.add_parser("gpu")
    p.add_argument("log")
    p = commands.add_parser("release")
    p.add_argument("--tag", required=True)
    p.add_argument("--dir", help="folder with the four release assets")
    p.add_argument("--planned", action="store_true", help="the tag does not exist yet; check the commit to be tagged")
    args = parser.parse_args()
    if args.command == "gpu":
        print("ok ", gpu(Path(args.log).read_text(errors="replace")))
        return
    repo = Repo(args.root)
    if args.command == "generate":
        repo.catalog_path.write_text(render(repo.build()))
        print(f"wrote {repo.rel(repo.catalog_path)}  sha256 {sha256(repo.catalog_path)}")
    elif args.command == "check":
        catalog, tags = repo.check()
        print(f"ok  {len(catalog['bases'])} base, {len(catalog['apps'])} app, {len(tags)} release tags compared, catalog.json sha256 {sha256(repo.catalog_path)}")
    elif args.command == "select":
        print(json.dumps(select(repo.build(), args.os, args.base, args.app, args.app_version, args.experimental), indent=2))
    elif args.command == "upstream":
        with urllib.request.urlopen(STREAM, timeout=120) as response:
            print("\n".join(upstream(repo, json.load(response))))
    elif args.command == "release":
        base, head = repo.release(args.tag, args.dir, args.planned)
        print(f"ok  {args.tag} at {head}" + (f", archive sha256 {base['artifact']['sha256']}" if args.dir else ", assets not checked (no --dir)"))


if __name__ == "__main__":
    try:
        main()
    except CatalogError as error:
        sys.exit(f"error: {error}")
