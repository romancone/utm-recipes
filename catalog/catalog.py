#!/usr/bin/env python3
"""Checks the recipes and writes the download page.

  catalog.py check                 validate the pins, the recipe folders, the rendered Compose files and released files
  catalog.py site <folder>         write <folder>/index.html; --assets <folder> reads a release from local files
  catalog.py upstream              report Ubuntu serials newer than the newest pinned one

A base is identified by its path and its pins. The page offers Download and Open in UTM for a base only if a
public release with that exact name holds the archive and a public manifest that match those pins. Needs Python 3.9 or later, git and Docker Compose (no daemon).
"""
import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPOSITORY = "https://github.com/romancone/utm-recipes"
API = "https://api.github.com/repos/romancone/utm-recipes"
STREAM = "https://cloud-images.ubuntu.com/releases/streams/v1/com.ubuntu.cloud:released:download.json"
MAX_FILES = 3
# The public manifest of a release: exactly these fields, all strings.
MANIFEST = {"os": "str", "release": "str", "arch": "str", "revision": "str", "built_utc": "str", "sha256": "str",
            "recipe": ["cloud_init_sha256", "commit", "source_sha256"], "builder": ["commit"]}
TAG = re.compile(r"(ubuntu)-(\d+\.\d+)-(arm64)-(r[1-9]\d*)")
PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Virtual machines for UTM</title>
<style>
  :root { color-scheme: light dark; }
  body { font: 17px/1.5 system-ui, sans-serif; max-width: 44rem; margin: 3rem auto; padding: 0 1.25rem; }
  h1 { font-size: 1.6rem; line-height: 1.25; }
  .open { display: inline-block; padding: .6rem 1.2rem; border-radius: .5rem; background: #0b62d6; color: #fff; text-decoration: none; font-weight: 600; }
  th { text-align: left; vertical-align: top; padding-right: 1rem; white-space: nowrap; }
  code { font-size: .85em; overflow-wrap: anywhere; }
</style>
</head>
<body>
<h1>Virtual machines for UTM</h1>
<p>Plain Ubuntu server VMs with Vulkan, Docker, Compose and SSH for Apple Silicon Macs. They need <a href="https://mac.getutm.app/">UTM</a> 5.0.9 or later.</p>
<!--bases-->
<p><a href="https://github.com/romancone/utm-recipes">Recipes and source</a></p>
</body>
</html>
"""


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

    def git(self, *args, check=True):
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True)
        need(r.returncode == 0 or not check, f"git {' '.join(args)}: {r.stderr.strip()}")
        return r.stdout if r.returncode == 0 else None

    def rel(self, path):
        return path.relative_to(self.root).as_posix()

    def files(self, folder, allowed, required):
        """The files of one recipe folder, hidden and nested ones included."""
        found = {}
        for path in sorted(folder.rglob("*")):
            name = path.relative_to(folder).as_posix()
            need(not path.is_symlink(), f"{self.rel(path)}: symlinks are not allowed")
            need(path.is_file() and name in allowed, f"{self.rel(path)}: extra file; only {', '.join(allowed)} belong here")
            found[name] = sha256(path)
        need(len(found) <= MAX_FILES, f"{self.rel(folder)}: more than {MAX_FILES} files")
        for name in required:
            need(name in found, f"{self.rel(folder)}: {name} is missing")
        return found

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

    def bases(self):
        """Every base revision, newest first: its name from the path, its pinned source and its cloud-init document."""
        pins, result, root = self.sources(), [], self.root / "base-image"
        need([p.name for p in root.iterdir()] == ["ubuntu"], "base-image/: only ubuntu has catalog rules so far")
        for path in (root / "ubuntu").iterdir():
            need(path.is_dir() or path.name == "sources", f"{self.rel(path)}: extra file")
        for folder in (root / "ubuntu").glob("*/*"):
            release, revision = folder.parent.name, folder.name
            need(folder.is_dir() and re.fullmatch(r"r[1-9]\d*", revision), f"{self.rel(folder)}: expected a revision folder r<N>")
            key = f"ubuntu-{release}-arm64-{revision}"
            need(key in pins, f"{self.rel(folder)}: no pin for {release}-arm64-{revision} in base-image/ubuntu/sources")
            found = self.files(folder, ("cloud-init.yaml",), ("cloud-init.yaml",))
            result.append({"id": key, "release": release, "revision": revision, "source": pins.pop(key),
                           "cloud_init": {"path": self.rel(folder / "cloud-init.yaml"), "sha256": found["cloud-init.yaml"]}})
        need(not pins, f"base-image/ubuntu/sources: no recipe folder for {', '.join(pins)}")
        return sorted(result, key=lambda b: (version_key(b["release"]), version_key(b["revision"])), reverse=True)

    def apps(self):
        """Every application revision, by name and then newest first, with its files and pinned images."""
        root, result = self.root / "apps", []
        need([p.name for p in root.iterdir()] == ["ubuntu"], "apps/: only ubuntu has catalog rules so far")
        for folder in (root / "ubuntu").glob("*/*"):
            m = re.fullmatch(r"(\S+)-(r[1-9]\d*)", folder.name)
            need(folder.is_dir() and m, f"{self.rel(folder)}: expected a folder <upstream release>-r<N>")
            found, key, images = self.files(folder, ("compose.yaml", ".env.example"), ("compose.yaml",)), self.rel(folder), []
            for name, service in self.compose(folder)["services"].items():
                image = service.get("image", "")
                need("build" not in service and re.search(r"@sha256:[0-9a-f]{64}$", image), f"{key}: service {name} must use an image pinned by digest")
                need(not service.get("privileged"), f"{key}: service {name} must not be privileged")
                for port in service.get("ports", []):
                    need(port.get("host_ip") == "127.0.0.1", f"{key}: service {name} publishes a port outside loopback")
                images.append(image)
            result.append({"name": folder.parent.name, "release": m[1], "revision": m[2], "path": key, "files": sorted(found), "images": sorted(images)})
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

    def check(self):
        """A revision never changes: recipe files and pins in a release tag must still be as released."""
        bases, apps = self.bases(), self.apps()
        tags = [t for t in (self.git("tag", "--list", check=False) or "").split() if TAG.fullmatch(t)]
        for tag in tags:
            for line in self.git("ls-tree", "-r", tag, "--", "base-image", "apps").splitlines():
                blob, path = line.split()[2], line.split("\t", 1)[1]
                if path.endswith("/sources"):
                    lines = (self.root / path).read_text().splitlines()
                    for pin in self.git("show", f"{tag}:{path}").splitlines():
                        need(pin in lines, f"{path}: a pin released in {tag} was changed")
                else:
                    need((self.root / path).is_file() and self.git("hash-object", path).strip() == blob, f"{path}: changed since it was released in {tag}")
        return bases, apps, tags

    def release(self, base, assets):
        """The download of exactly this revision, or the reason why the release cannot be offered. No release: (None, None)."""
        tag = base["id"]
        archive, manifest = f"{tag}-utm.zip", f"{tag}.manifest.json"
        if assets is None:
            return None, None
        if set(assets) != {archive, manifest}:
            return None, f"{tag}: the release must hold exactly {archive} and {manifest}, not {', '.join(sorted(assets)) or 'nothing'}"
        try:
            built = json.loads(read(assets[manifest]))
            shape = {k: (sorted(v) if isinstance(v, dict) else type(v).__name__) for k, v in built.items()}
        except (ValueError, AttributeError):
            shape = None
        if shape != MANIFEST:
            return None, f"{tag}: the release manifest does not have exactly the public fields; no download is offered"
        commit = built["recipe"]["commit"]
        same = {
            "name": ("-".join(built[k] for k in ("os", "release", "arch", "revision")), tag),
            "source image": (built["recipe"]["source_sha256"], base["source"]["sha256"]),
            "cloud-init document": (built["recipe"]["cloud_init_sha256"], base["cloud_init"]["sha256"]),
            "archive SHA-256": (built["sha256"], assets[archive]["sha256"]),
            "builder named in docs/build.md": (re.fullmatch(r"[0-9a-f]{40}", str(built["builder"]["commit"])) is not None
                                               and built["builder"]["commit"] in (self.root / "docs/build.md").read_text(), True),
            "recipe commit in this history": (re.fullmatch(r"[0-9a-f]{40}", str(commit)) is not None
                                              and self.git("merge-base", "--is-ancestor", commit, "HEAD", check=False) is not None, True),
        }
        wrong = [what for what, (found, wanted) in same.items() if found != wanted]
        if wrong:
            return None, f"{tag}: the release does not match this recipe ({', '.join(wrong)}); no download is offered"
        return {"url": assets[archive]["url"], "file": archive, "size": assets[archive]["size"], "sha256": assets[archive]["sha256"],
                "manifest": assets[manifest]["url"], "builder": built["builder"]["commit"], "built": built["built_utc"]}, None

    def site(self, assets_of):
        """index.html and the releases that could not be offered. `assets_of` returns the assets of a tag, or None."""
        bases, apps, _ = self.check()
        commit, sections, problems = self.git("rev-parse", "HEAD").strip(), [], []
        blob, tree = f"{REPOSITORY}/blob/{commit}/", f"{REPOSITORY}/tree/{commit}/"
        for base in bases:
            release, problem = self.release(base, assets_of(base["id"]))
            problems += [problem] if problem else []
            results = self.root / f"docs/results/{base['id']}.md"
            tested = results.read_text() if results.is_file() else ""
            out = [f'<h2 id="{base["id"]}">Ubuntu {base["release"]} ARM64 {base["revision"]}</h2>']
            if release:
                out += [f'<p><a class="open" href="utm://downloadVM?url={urllib.parse.quote(release["url"], safe="")}">Open in UTM</a></p>',
                        f'<p>Do not start the imported VM. Continue with {link(blob + "docs/walkthrough.md", "the walkthrough")}: it is the template that you clone.</p>',
                        f'<p>If nothing happens, or to check the file first: download {link(release["url"], release["file"])} ({release["size"] / 1e9:.1f} GB), '
                        f'unpack it and double-click the VM inside. Its SHA-256 is <code>{release["sha256"]}</code>. '
                        f'See also the {link(release["manifest"], "release manifest")}.</p>']
            else:
                out.append("<p>No verified download of this revision is published. You can build it yourself.</p>")
            rows = [("Ubuntu image", f'{link(base["source"]["url"], "serial " + base["source"]["serial"])}, SHA-256 <code>{base["source"]["sha256"]}</code>'),
                    ("Build recipe", f'{link(blob + base["cloud_init"]["path"], "cloud-init.yaml")}, SHA-256 <code>{base["cloud_init"]["sha256"]}</code>')]
            if release:
                rows.append(("Built", f'{html.escape(release["built"])} with {link("https://github.com/romancone/utm-cli/commit/" + release["builder"], "utm-cli builder " + release["builder"][:7])}'))
            rows += [("Build yourself", f'{link(blob + "docs/build.md", "Build the image")} from this exact recipe: <code>git -C utm-recipes checkout --detach {commit}</code>'),
                     ("Tested", link(blob + self.rel(results), "Results") if tested else "Not tested yet")]
            for app in apps:
                title = f"{app['name']} {app['release']}-{app['revision']}"
                note = "tested on this VM" if f"## {title}\n" in tested else "not tested on this VM"
                images = ", ".join(f"<code>{html.escape(i)}</code>" for i in app["images"])
                rows.append(("Optional", f'{link(tree + app["path"], title)} ({", ".join(app["files"])}), {note}. Image {images}'))
            out += ["<table>", *(f"<tr><th>{name}</th><td>{value}</td></tr>" for name, value in rows), "</table>"]
            sections.append("\n".join(out))
        return PAGE.replace("<!--bases-->", "\n".join(sections)), problems


def link(address, text):
    return f'<a href="{html.escape(address)}">{html.escape(text)}</a>'


def fetch(address):
    """The bytes at an address, or None if there is nothing. The token, if any, goes to the GitHub API only."""
    token = os.environ.get("GITHUB_TOKEN") if address.startswith(API) else None
    request = urllib.request.Request(address, headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def read(asset):
    return asset["path"].read_bytes() if "path" in asset else fetch(asset["url"])


def published(tag, get=fetch):
    """The assets of the public release `tag`, with the size and SHA-256 that GitHub reports. None: no such release."""
    answer = get(f"{API}/releases/tags/{tag}")
    info = json.loads(answer) if answer else {"draft": True}
    if info["draft"]:
        return None
    return {a["name"]: {"url": a["browser_download_url"], "size": a["size"], "sha256": (a.get("digest") or "").removeprefix("sha256:")} for a in info["assets"]}


def local(tag, folder):
    """The files of a release folder on this machine, with the addresses they get when published."""
    if not (Path(folder) / f"{tag}.manifest.json").is_file():
        return None
    return {p.name: {"url": f"{REPOSITORY}/releases/download/{tag}/{p.name}", "size": p.stat().st_size, "sha256": sha256(p), "path": p}
            for p in Path(folder).iterdir()}


def upstream(repo, stream):
    """Canonical serials newer than the newest pin of each release, and an error if a pinned image changed."""
    newest, new = {}, []
    for key, pin in repo.sources().items():
        release = TAG.fullmatch(key)[2]
        versions = stream["products"][f"com.ubuntu.cloud:server:{release}:arm64"]["versions"]
        listed = versions.get(pin["serial"])
        need(listed is None or listed["items"]["disk1.img"]["sha256"] == pin["sha256"], f"{key}: Canonical now lists another SHA-256 for serial {pin['serial']}")
        newest[release] = max(newest.get(release, pin["serial"]), pin["serial"], key=version_key)
    for release, pinned in sorted(newest.items()):
        versions = stream["products"][f"com.ubuntu.cloud:server:{release}:arm64"]["versions"]
        latest = max(versions, key=version_key)
        if version_key(latest) > version_key(pinned):
            item = versions[latest]["items"]["disk1.img"]
            new.append(f"Ubuntu {release} arm64: serial {latest} is newer than the pinned {pinned}. sha256:{item['sha256']} https://cloud-images.ubuntu.com/releases/{item['path'].split('releases/', 1)[1]}")
    return new


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=Path(__file__).resolve().parents[1], help=argparse.SUPPRESS)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("upstream")
    p = commands.add_parser("site")
    p.add_argument("folder", help="new or existing folder for index.html; keep it outside the repository")
    p.add_argument("--assets", help="folder with a release's ZIP and public manifest; nothing is fetched")
    args = parser.parse_args()
    repo = Repo(args.root)
    if args.command == "check":
        bases, apps, tags = repo.check()
        print(f"ok  {len(bases)} base, {len(apps)} app, {len(tags)} release tags compared")
    elif args.command == "upstream":
        print("\n".join(upstream(repo, json.loads(fetch(STREAM)))))
    else:
        text, problems = repo.site((lambda tag: local(tag, args.assets)) if args.assets else published)
        Path(args.folder).mkdir(parents=True, exist_ok=True)
        (Path(args.folder) / "index.html").write_text(text)
        print(f"wrote {args.folder}/index.html with {text.count('utm://downloadVM')} download")
        need(not problems, "; ".join(problems))


if __name__ == "__main__":
    try:
        main()
    except CatalogError as error:
        sys.exit(f"error: {error}")
