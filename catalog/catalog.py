#!/usr/bin/env python3
"""Checks the recipes and writes the download page.

  catalog.py check [--against <ref>]
                                   validate the pins, the recipe folders, the rendered Compose files, the macOS recipes
                                   and released files; with --against, also that no revision that exists in <ref>
                                   (the branch a change is going into) was changed, removed or renamed
  catalog.py site <folder>         write <folder>/index.html; --assets <folder> reads a release from local files
  catalog.py upstream              report Ubuntu serials newer than the newest pinned one

A base is identified by its path and its pins. The page offers Download and Open in UTM for an Ubuntu base only if a
public release with that exact name holds the archive and a public manifest that match those pins. A macOS base is
built on the owner's Mac and is never offered as a download. Needs Python 3.11 or later, git, Docker Compose (no
daemon) and a POSIX sh.
"""
import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPOSITORY = "https://github.com/romancone/utm-recipes"
API = "https://api.github.com/repos/romancone/utm-recipes"
STREAM = "https://cloud-images.ubuntu.com/releases/streams/v1/com.ubuntu.cloud:released:download.json"
MAX_FILES = 3
RAW = "https://raw.githubusercontent.com/romancone/utm-recipes"
# The first utm-cli release that takes the commands the pages write (--env, --catalog-commit with these recipes).
CLI_VERSION = "0.4.0"
CLI_INSTALL = "https://github.com/romancone/utm-cli#install"
# The public manifest of a release: exactly these fields, all strings.
MANIFEST = {"os": "str", "release": "str", "arch": "str", "revision": "str", "built_utc": "str", "sha256": "str",
            "recipe": ["cloud_init_sha256", "commit", "source_sha256"], "builder": ["commit"]}
TAG = re.compile(r"(ubuntu)-(\d+\.\d+)-(arm64)-(r[1-9]\d*)")
BUILDER = "https://github.com/romancone/utm-cli"
HEX40, HEX64 = r"[0-9a-f]{40}", r"[0-9a-f]{64}"
# base-image/macos/sources: one table per base revision with exactly these keys.
MACOS_SOURCE = {"build", "version", "url", "sha256", "builder", "builder_commit"}
# base-image/macos/<release>/r<N>/build.toml: exactly these tables and keys, as the builder reads them.
BUILD_TOML = {"tools": {"mise": {"version", "url", "sha256", "archive_binary"}, "uv": {"version", "url", "sha256", "archive_binary"}},
              "metal_shim": {"repository", "commit", "path"}}
# What a macOS application may hold, and what it must hold. Three files is the limit for every recipe.
# The record of the combinations that were run, and what each record holds. The backend is the GPU path of the guest.
TESTED = "docs/results/tested.toml"
TESTED_KEYS = {"base", "base_inputs", "application", "application_files", "runtime", "backend", "evidence"}
BACKENDS = {"ubuntu": "vulkan-venus", "macos": "metal-shim"}
MACOS_APP_FILES = ("mise.toml", ".env.example", "uv.lock")
MACOS_APP_REQUIRED = {"llama.cpp": ("mise.toml", ".env.example")}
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
  .list td, .list th { padding: .2rem 1rem .2rem 0; vertical-align: top; white-space: normal; }
</style>
</head>
<body>
<h1>Virtual machines for UTM</h1>
<p>Virtual machines for Apple Silicon Macs with the GPU of the Mac working inside: plain Ubuntu server VMs with Vulkan, Docker, Compose and SSH, and a macOS VM with its desktop, SSH and Metal that you build on your own Mac. They need <a href="https://mac.getutm.app/">UTM</a> 5.0.9 or later.</p>
<!--bases-->
<p><a href="https://github.com/romancone/utm-recipes">Recipes and source</a></p>
</body>
</html>
"""


SUBPAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title><!--title--></title>
<style>
  :root { color-scheme: light dark; }
  body { font: 17px/1.5 system-ui, sans-serif; max-width: 52rem; margin: 3rem auto; padding: 0 1.25rem; }
  h1 { font-size: 1.6rem; line-height: 1.25; }
  th { text-align: left; vertical-align: top; padding-right: 1rem; white-space: nowrap; font-weight: 600; }
  td { padding: .15rem .5rem .15rem 0; }
  input:not([type]), select { font: inherit; width: 22rem; max-width: 60vw; }
  #settings input:not([type]) { font-family: ui-monospace, monospace; font-size: .85em; }
  pre { overflow-x: auto; padding: .75rem; border: 1px solid #8884; border-radius: .4rem; font-size: .8rem; }
  #command { white-space: pre-wrap; overflow-wrap: anywhere; font-size: .9rem; }
  code { font-size: .85em; overflow-wrap: anywhere; }
  button { font: inherit; }
</style>
</head>
<body>
<!--body-->
</body>
</html>
"""
# The command generator of an application page. It reads the page's own data and form, writes text into the page and,
# on Copy, to the clipboard. It sends nothing anywhere and puts nothing into the address.
GENERATOR = r"""
const data = JSON.parse(document.getElementById('data').textContent);
const $ = (id) => document.getElementById(id);
const defaults = Object.fromEntries(data.settings.map((s) => [s.name, s.default]));
const quote = (v) => /^[A-Za-z0-9_@%+=:,.\/-]+$/.test(v) ? v : "'" + v.replace(/'/g, "'\\''") + "'";
const field = (key) => document.querySelector('[data-key="' + key + '"]');
const secret = (key) => { const box = document.querySelector('[data-secret="' + key + '"]'); return box ? box.checked : false; };
function state() {
  const overrides = [], secrets = [];
  for (const s of data.settings) {
    if (secret(s.name)) { secrets.push(s.name); continue; }
    const value = field(s.name).value;
    if (value !== s.default) overrides.push([s.name, value]);
  }
  return { overrides, secrets };
}
function command() {
  const { overrides, secrets } = state();
  const name = $('name').value.trim() || data.name;
  const parts = ['utm-cli create ' + quote(name), '--catalog-commit ' + data.commit, '--base ' + quote($('base').value), '--app ' + quote(data.app)];
  for (const [key, value] of overrides) parts.push('--env ' + quote(key + '=' + value));
  for (const key of secrets) parts.push('--secret ' + key);
  // One command line: the VM is started only if it was created. A name that is taken, or any other failure of
  // create, ends the line there, so nothing that already has this name is started.
  return parts.join(' \\\n  ') + ' && \\\nutm-cli start ' + quote(name);
}
function render() {
  // A marked setting holds no value on this page: what was typed is cleared at once and the field takes no input.
  // Taking the mark away gives the field its default back.
  for (const s of data.settings) {
    const f = field(s.name), marked = secret(s.name);
    if (marked) f.value = ''; else if (f.disabled) f.value = s.default;
    f.disabled = marked;
    f.placeholder = marked ? 'set in the VM, never here' : '';
  }
  const { overrides, secrets } = state();
  $('command').textContent = command();
  $('copied').textContent = '';
  $('overrides').textContent = overrides.length ? 'Overrides in the command: ' + overrides.map(([k, v]) => k + '=' + v).join(', ') + '.' : 'No overrides: every setting is at its default.';
  $('secrets').textContent = secrets.length ? 'Secret: ' + secrets.join(', ') + '. This page takes no value for ' + (secrets.length === 1 ? 'it' : 'them') + ' and the command carries only the name. When the VM runs, connect with utm-cli ssh <name> and set ' + (secrets.length === 1 ? 'it' : 'them') + ' there with the application\'s own tools, as the application guide says. Whoever owns the Mac can read everything in the VM, and the VM or the application may keep a credential on its disk after you entered it.' : '';
  const effective = Object.assign({}, defaults, Object.fromEntries(overrides));
  const list = $('addresses');
  list.textContent = '';
  for (const i of data.interfaces) {
    const item = document.createElement('li');
    const port = effective[i.port_variable];
    item.textContent = i.name + ': ' + i.scheme + '://127.0.0.1:' + port + i.path + ' on this Mac after start, forwarded to port ' + port + ' in the VM (utm-cli start prints the address it opened)';
    list.appendChild(item);
  }
}
document.querySelectorAll('[data-key], [data-secret], #name, #base').forEach((e) => e.addEventListener('input', render));
document.querySelectorAll('[data-reset]').forEach((b) => b.addEventListener('click', () => {
  const key = b.dataset.reset;
  const box = document.querySelector('[data-secret="' + key + '"]');
  if (box) box.checked = false;
  field(key).value = defaults[key];
  render();
}));
$('revision').addEventListener('change', (e) => { location.href = e.target.value; });
$('copy').addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(command()); $('copied').textContent = 'Copied.'; }
  catch (error) { $('copied').textContent = 'Could not copy: select the command and copy it.'; }
});
// A page restored from the browser's history shows the form as it was left; the command follows the form.
window.addEventListener('pageshow', render);
render();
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


def toml(text, where):
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise CatalogError(f"{where}: {error}")


def keys(value):
    """The shape of a TOML document: tables as dictionaries of shapes, everything else as its key."""
    return {k: keys(v) for k, v in value.items()} if isinstance(value, dict) else None


def shape(expected):
    return {k: shape(v) for k, v in expected.items()} if isinstance(expected, dict) else {k: None for k in expected}


def macos_sources(text, where):
    """base-image/macos/sources: [<release>-arm64-r<N>] with Apple's restore image and the builder it was tested with."""
    pins = {}
    for name, pin in toml(text, where).items():
        m = re.fullmatch(r"(\d+)-(arm64)-(r[1-9]\d*)", name)
        need(m and isinstance(pin, dict), f"{where}: [{name}]: expected a table [<release>-arm64-r<N>]")
        need(set(pin) == MACOS_SOURCE and all(isinstance(v, str) for v in pin.values()),
             f"{where}: [{name}]: expected exactly the strings {', '.join(sorted(MACOS_SOURCE))}")
        need(re.fullmatch(r"\d{2}[A-Z]\d{1,4}[a-z]?", pin["build"]), f"{where}: [{name}]: build is not a macOS build such as 26C62")
        need(re.fullmatch(re.escape(m[1]) + r"(\.\d+){0,2}", pin["version"]), f"{where}: [{name}]: version is not a macOS {m[1]} version")
        need(pin["url"].startswith("https://updates.cdn-apple.com/")
             and pin["url"].endswith(f"/UniversalMac_{pin['version']}_{pin['build']}_Restore.ipsw"),
             f"{where}: [{name}]: the URL is not Apple's restore image of macOS {pin['version']} ({pin['build']})")
        need(re.fullmatch(HEX64, pin["sha256"]), f"{where}: [{name}]: sha256 is not 64 hex digits")
        need(pin["builder"] == BUILDER and re.fullmatch(HEX40, pin["builder_commit"]), f"{where}: [{name}]: the builder must be {BUILDER} at a full commit")
        pins[f"macos-{m[1]}-{m[2]}-{m[3]}"] = pin
    return pins


def build_toml(text, where):
    """A macOS build.toml: the pins of mise, uv and the Metal capability shim, and nothing about the restore image or the builder."""
    pins = toml(text, where)
    need(keys(pins) == shape(BUILD_TOML), f"{where}: expected exactly [tools.mise] and [tools.uv] with version, url, sha256 and archive_binary, "
                                          "and [metal_shim] with repository, commit and path")
    for name, tool in pins["tools"].items():
        need(all(isinstance(v, str) and v for v in tool.values()), f"{where}: [tools.{name}]: every value is a non-empty string")
        need(tool["url"].startswith("https://") and tool["version"] in tool["url"], f"{where}: [tools.{name}]: the URL is not the HTTPS address of version {tool['version']}")
        need(re.fullmatch(HEX64, tool["sha256"]), f"{where}: [tools.{name}]: sha256 is not 64 hex digits")
        parts = tool["archive_binary"].split("/")
        need(not tool["archive_binary"].startswith("/") and all(part not in ("", ".", "..") for part in parts),
             f"{where}: [tools.{name}]: archive_binary is the relative path of the executable inside the archive")
    shim = pins["metal_shim"]
    need(all(isinstance(v, str) and v for v in shim.values()) and shim["repository"].startswith("https://") and re.fullmatch(HEX40, shim["commit"])
         and not shim["path"].startswith("/") and ".." not in shim["path"].split("/"),
         f"{where}: [metal_shim]: expected an HTTPS repository, a full commit and a relative source path")
    return pins


def env_example(text, where):
    """KEY=value lines of an .env.example, in order."""
    values = {}
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            m = re.fullmatch(r"([A-Z][A-Z0-9_]*)=(.*)", line)
            need(m and m[1] not in values, f"{where}: expected one KEY=value per line, each key once")
            values[m[1]] = m[2]
    return values


METADATA = "UTM_VAR_"
SCHEMES = ("http", "https", "ws", "wss", "tcp")


def interfaces(example, where):
    """The interfaces an .env.example declares: UTM_VAR_<NAME>=[scheme://]{PORT_VARIABLE}/path, or tcp://{PORT_VARIABLE}.
    Each refers to a setting of the same file whose default is a port."""
    found = []
    for key, value in example.items():
        if not key.startswith(METADATA):
            continue
        m = re.fullmatch(r"(?:([a-z]+)://)?\{([A-Z][A-Z0-9_]*)\}(/\S*)?", value)
        need(m and len(key) > len(METADATA), f"{where}: {key}={value} is not [scheme://]{{PORT_VARIABLE}}/path")
        scheme, variable, path = m[1] or "http", m[2], m[3] or ""
        need(scheme in SCHEMES, f"{where}: {key}: the scheme {scheme} is not one of {', '.join(SCHEMES)}")
        need(scheme != "tcp" or not path, f"{where}: {key}: a tcp interface has no path")
        need(not variable.startswith(METADATA) and variable in example, f"{where}: {key} refers to {{{variable}}}, which the file does not set")
        need(re.fullmatch(r"[1-9]\d{0,4}", example[variable]) and int(example[variable]) <= 65535, f"{where}: {key}: {variable}={example[variable]} is not a port")
        found.append({"name": key[len(METADATA):], "scheme": scheme, "port_variable": variable, "path": path, "default_port": int(example[variable])})
    return found


def settings(example):
    """The editable settings of an .env.example: everything except the interface metadata."""
    return {k: v for k, v in example.items() if not k.startswith(METADATA)}


def start_command(folder, **values):
    """The command a macOS recipe's start task ends in, with the values of .env.example overridden by `values`
    (None leaves a key out, so the task's own default applies).

    The task runs in sh with stand-ins for every program it starts, so nothing of the application is needed. Returns
    (exit status, the lines the task printed, the final command as a list or None)."""
    recipe = toml((folder / "mise.toml").read_text(), folder.name)
    example = folder / ".env.example"
    env = {**(settings(env_example(example.read_text(), example.name)) if example.exists() else {}), **values}
    with tempfile.TemporaryDirectory() as tmp:
        bin = Path(tmp) / "bin"
        bin.mkdir()
        for name in ("llama-server", "utm-metal-shim", "uv"):
            (bin / name).write_text(f'#!/bin/sh\n[ "$1 $2" = "tool dir" ] && {{ echo "{tmp}/tools"; exit 0; }}\nprintf \'%s\\n\' "argv:{name}" "$@" | sed \'s|^{tmp}/||\'\n')
            (bin / name).chmod(0o755)
        server = Path(tmp) / "tools/mlx-lm/bin/mlx_lm.server"
        server.parent.mkdir(parents=True)
        server.write_text(f'#!/bin/sh\nprintf \'%s\\n\' "argv:mlx_lm.server" "$@" | sed \'s|^{tmp}/||\'\n')
        server.chmod(0o755)
        (Path(tmp) / "model.gguf").write_text("x")
        (Path(tmp) / "model").mkdir()
        (Path(tmp) / "model/config.json").write_text("{}")
        env = {k: v.replace("@", tmp) for k, v in env.items() if v is not None}
        r = subprocess.run(["sh", "-c", recipe["tasks"]["start"]["run"]], capture_output=True, text=True, cwd=tmp,
                           env={"PATH": f"{bin}:/usr/bin:/bin", **env})
    lines = r.stdout.splitlines()
    at = next((i for i, line in enumerate(lines) if line.startswith("argv:")), None)
    said = [line.replace(tmp + "/", "") for line in (lines if at is None else lines[:at]) + r.stderr.splitlines()]
    return r.returncode, said, None if at is None else [lines[at][5:], *lines[at + 1:]]


def recorded(records, base, app):
    """Whether the validated records hold a run of exactly this application revision on exactly this base."""
    identifier = f"{app['name']}/{app['release']}-{app['revision']}"
    return any((r["base"], r["application"]) == (base["id"], identifier) for r in records)


def base_inputs(base):
    """What a base is made from, under the names a test record and utm-cli use for it."""
    if base["os"] == "ubuntu":
        return {"source_sha256": base["source"]["sha256"], "cloud_init_sha256": base["cloud_init"]["sha256"]}
    return {"restore_build": base["source"]["build"], "restore_sha256": base["source"]["sha256"],
            "builder_commit": base["source"]["builder_commit"], "build_config_sha256": base["build"]["sha256"]}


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
        need(sorted(p.name for p in root.iterdir()) == ["macos", "ubuntu"], "base-image/: only macos and ubuntu have catalog rules so far")
        for path in (root / "ubuntu").iterdir():
            need(path.is_dir() or path.name == "sources", f"{self.rel(path)}: extra file")
        for folder in (root / "ubuntu").glob("*/*"):
            release, revision = folder.parent.name, folder.name
            need(folder.is_dir() and re.fullmatch(r"r[1-9]\d*", revision), f"{self.rel(folder)}: expected a revision folder r<N>")
            key = f"ubuntu-{release}-arm64-{revision}"
            need(key in pins, f"{self.rel(folder)}: no pin for {release}-arm64-{revision} in base-image/ubuntu/sources")
            found = self.files(folder, ("cloud-init.yaml",), ("cloud-init.yaml",))
            result.append({"os": "ubuntu", "id": key, "release": release, "revision": revision, "source": pins.pop(key),
                           "cloud_init": {"path": self.rel(folder / "cloud-init.yaml"), "sha256": found["cloud-init.yaml"]}})
        need(not pins, f"base-image/ubuntu/sources: no recipe folder for {', '.join(pins)}")
        result += self.macos_bases()
        return sorted(result, key=lambda b: (b["os"] == "ubuntu", version_key(b["release"]), version_key(b["revision"])), reverse=True)

    def macos_bases(self):
        """Every macOS base revision: Apple's restore image and the builder from sources, the builder's pins from build.toml."""
        root, result = self.root / "base-image/macos", []
        pins = macos_sources((root / "sources").read_text(), "base-image/macos/sources") if (root / "sources").is_file() else {}
        need(pins, "base-image/macos/sources: no pin")
        for path in root.iterdir():
            need(path.is_dir() or path.name == "sources", f"{self.rel(path)}: extra file")
        for folder in root.glob("*/*"):
            release, revision = folder.parent.name, folder.name
            need(folder.is_dir() and re.fullmatch(r"r[1-9]\d*", revision), f"{self.rel(folder)}: expected a revision folder r<N>")
            key = f"macos-{release}-arm64-{revision}"
            need(key in pins, f"{self.rel(folder)}: no pin for {release}-arm64-{revision} in base-image/macos/sources")
            found = self.files(folder, ("build.toml",), ("build.toml",))
            build = build_toml((folder / "build.toml").read_text(), self.rel(folder / "build.toml"))
            result.append({"os": "macos", "id": key, "release": release, "revision": revision, "source": pins.pop(key),
                           "build": {"path": self.rel(folder / "build.toml"), "sha256": found["build.toml"], "pins": build}})
        need(not pins, f"base-image/macos/sources: no recipe folder for {', '.join(pins)}")
        return result

    def apps(self):
        """Every application revision, by name and then newest first, with its files and pinned images."""
        root, result = self.root / "apps", []
        need(sorted(p.name for p in root.iterdir()) == ["macos", "ubuntu"], "apps/: only macos and ubuntu have catalog rules so far")
        self.guides()
        for folder in self.revisions("ubuntu"):
            m = re.fullmatch(r"(\S+)-(r[1-9]\d*)", folder.name)
            need(folder.is_dir() and m, f"{self.rel(folder)}: expected a folder <upstream release>-r<N>")
            found, key, images = self.files(folder, ("compose.yaml", ".env.example"), ("compose.yaml",)), self.rel(folder), []
            example = env_example((folder / ".env.example").read_text(), f"{key}/.env.example") if ".env.example" in found else {}
            declared = interfaces(example, f"{key}/.env.example")
            text = (folder / "compose.yaml").read_text()
            for variable in settings(example):
                need(variable.startswith("COMPOSE_") or "${" + variable in text, f"{key}/.env.example: {variable} is not read by compose.yaml")
            # Every service is checked, whichever profile .env.example selects.
            for name, service in self.compose(folder, profiles=True)["services"].items():
                image = service.get("image", "")
                need("build" not in service and re.search(r"@sha256:[0-9a-f]{64}$", image), f"{key}: service {name} must use an image pinned by digest")
                need(not service.get("privileged"), f"{key}: service {name} must not be privileged")
                for port in service.get("ports", []):
                    need(port.get("host_ip") == "127.0.0.1", f"{key}: service {name} publishes a port outside loopback")
                for volume in service.get("volumes", []):
                    need(volume.get("type") != "bind" or (volume.get("read_only") and volume.get("bind", {}).get("create_host_path") is False),
                         f"{key}: service {name} must mount {volume.get('source')} read-only and never create it")
                images.append(image)
            result.append({"os": "ubuntu", "name": folder.parent.name, "release": m[1], "revision": m[2], "path": key, "files": sorted(found), "hashes": found,
                           "images": sorted(set(images)), "pins": sorted(set(images)), "settings": settings(example), "interfaces": declared, "runtime": "Docker Compose"})
        result += self.macos_apps()
        return sorted(result, key=lambda a: (a["os"], a["name"], [-n for n in version_key(a["release"])], [-n for n in version_key(a["revision"])]))

    def macos_apps(self):
        """Every macOS application revision: a native mise recipe with its upstream release pinned exactly."""
        result = []
        for folder in self.revisions("macos"):
            m = re.fullmatch(r"(\S+)-(r[1-9]\d*)", folder.name)
            need(folder.is_dir() and m, f"{self.rel(folder)}: expected a folder <upstream release>-r<N>")
            name, release, key = folder.parent.name, m[1], self.rel(folder)
            found = self.files(folder, MACOS_APP_FILES, MACOS_APP_REQUIRED.get(name, ("mise.toml",)))
            need(name != "llama.cpp" or "uv.lock" not in found, f"{key}/uv.lock: extra file; llama.cpp has no dependency lock")
            recipe = toml((folder / "mise.toml").read_text(), f"{key}/mise.toml")
            tasks = recipe.get("tasks", {})
            need(all(isinstance(tasks.get(t, {}).get("run"), str) for t in ("install", "start")), f"{key}/mise.toml: the install and start tasks are missing")
            install, start, pins, exact = tasks["install"]["run"], tasks["start"]["run"], [], False
            for tool, pin in recipe.get("tools", {}).items():
                need(isinstance(pin, dict) and re.fullmatch("sha256:" + HEX64, str(pin.get("checksum"))) and pin.get("version"),
                     f"{key}/mise.toml: tool {tool} must have an exact version and a sha256 checksum")
                version = f"{pin.get('version_prefix', '')}{pin['version']}"
                need("asset_pattern" not in pin or (version in pin["asset_pattern"] and "macos-arm64" in pin["asset_pattern"]),
                     f"{key}/mise.toml: tool {tool} must take the macOS ARM64 asset of {version}")
                pins.append(f"{tool} {version}, {pin['checksum']}")
                exact = exact or version == release
            packages = re.findall(r"[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9.]+", install)
            if packages:
                need(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", str(recipe.get("env", {}).get("UV_EXCLUDE_NEWER"))) or "uv.lock" in found,
                     f"{key}/mise.toml: packages need a uv.lock or env UV_EXCLUDE_NEWER as a UTC time, so that their dependencies do not change")
                pins += packages + ([f"dependencies as published by {recipe['env']['UV_EXCLUDE_NEWER']}"] if "uv.lock" not in found else ["uv.lock"])
            need(exact or f"{name}=={release}" in packages, f"{key}/mise.toml: nothing pins the upstream release {release} of the folder name")
            need("0.0.0.0" not in start and "--host 127.0.0.1" in start, f"{key}/mise.toml: the start task must listen on 127.0.0.1 only")
            need("MODEL_PATH" in start, f"{key}/mise.toml: the start task must take MODEL_PATH")
            for word in ("curl ", "wget ", "git clone", "cmake", "make ", "cc ", "clang"):
                need(word not in install + start, f"{key}/mise.toml: tasks download no model and compile nothing ({word.strip()})")
            need(".env.example" in found or ".env.example" not in (folder / "mise.toml").read_text(), f"{key}/mise.toml: points to .env.example, which is missing")
            example = env_example((folder / ".env.example").read_text(), f"{key}/.env.example") if ".env.example" in found else {}
            declared = interfaces(example, f"{key}/.env.example")
            need("MODEL_PATH" in example or not example, f"{key}/.env.example: MODEL_PATH is missing")
            for variable in settings(example):
                need("${" + variable in start or "$" + variable in start, f"{key}/.env.example: {variable} is not read by the start task")
            model = "@/model.gguf" if name == "llama.cpp" else "@/model"
            if example.get("MODEL_PATH") or not example:
                # A recipe for a file of the user's: the task itself requires the path.
                need("${MODEL_PATH:?" in start, f"{key}/mise.toml: the start task must require MODEL_PATH")
                status, said, command = start_command(folder, MODEL_PATH=model)
                need(status == 0 and command, f"{key}/mise.toml: the start task does not start the application with the example values: {' '.join(said)}")
            else:
                # A ready-to-use recipe: the defaults start the application, which fetches its own model; a file of the
                # user's replaces the download; a missing file and no model at all are both refused.
                status, said, command = start_command(folder)
                need(status == 0 and command, f"{key}/mise.toml: the start task does not start the application with the example values: {' '.join(said)}")
                source = [k for k, v in example.items() if k != "MODEL_PATH" and v and v in command]
                need(source, f"{key}: the defaults name no model for the application to fetch")
                status, _, own = start_command(folder, MODEL_PATH=model)
                need(status == 0 and own and model[2:] in " ".join(own) and not any(example[k] in own for k in source if k.startswith("MODEL")),
                     f"{key}/mise.toml: MODEL_PATH does not replace the default model")
                need(start_command(folder, MODEL_PATH="@/missing")[0] != 0, f"{key}/mise.toml: a MODEL_PATH that does not exist must be refused")
                need(start_command(folder, **{k: "" for k in example if k.startswith("MODEL")})[0] != 0, f"{key}/mise.toml: an empty model must be refused")
            bare = start_command(folder, MODEL_PATH=model, METAL_SHIM=None)[2]
            shim = command[0] == "utm-metal-shim"
            need(bare and (bare[0] == "utm-metal-shim") == shim, f"{key}: .env.example and the start task disagree about the default of METAL_SHIM")
            need(name != "llama.cpp" or shim, f"{key}/mise.toml: llama.cpp must start through utm-metal-shim by default")
            result.append({"os": "macos", "name": name, "release": release, "revision": m[2], "path": key, "files": sorted(found), "hashes": found, "pins": pins,
                           "settings": settings(example), "interfaces": declared, "runtime": "mise",
                           "backend": "Metal with the base's capability shim by default" if shim else "Metal, without the capability shim by default"})
        return result

    def revisions(self, system):
        """The revision folders of one guest's applications. The guide next to them is not one."""
        return [p for p in (self.root / "apps" / system).glob("*/*") if p.name != "README.md"]

    def guides(self):
        """Every application has one guide, apps/<os>/<app>/README.md, that is not empty. It is prose: nothing reads settings from it."""
        found = {}
        for folder in sorted(p for system in ("ubuntu", "macos") for p in (self.root / "apps" / system).iterdir()):
            need(folder.is_dir(), f"{self.rel(folder)}: extra file; an application is a folder")
            guide = folder / "README.md"
            need(guide.is_file() and not guide.is_symlink(), f"{self.rel(folder)}: the application guide README.md is missing")
            need(guide.read_text().strip(), f"{self.rel(guide)}: the application guide is empty")
            found[self.rel(folder)] = guide
        return found

    def compose(self, folder, profiles=False, **values):
        """The rendered Compose model with the values of .env.example, overridden by `values`; with `profiles`, of every
        profile and not only the one the values select."""
        command = ["docker", "compose", "--project-directory", str(folder), "-f", str(folder / "compose.yaml")]
        if profiles:
            command += ["--profile", "*"]
        if (folder / ".env.example").exists():
            command += ["--env-file", str(folder / ".env.example")]
        env = {k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ}
        r = subprocess.run([*command, "config", "--format", "json"], capture_output=True, text=True, env={**env, **values})
        need(r.returncode == 0, f"{self.rel(folder)}: {r.stderr.strip()}")
        return json.loads(r.stdout)

    def frozen(self, ref):
        """Nothing that exists in `ref` changed: every revision folder has the same tree, and every pin its key and value."""
        need(self.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False), f"{ref}: no such commit to compare with")
        need(not self.git("status", "--porcelain", "--", "base-image", "apps").strip(), "base-image/ and apps/: commit the changes before comparing with " + ref)

        def tree(commit):
            folders = {}
            for line in self.git("ls-tree", "-r", commit, "--", "base-image", "apps").splitlines():
                entry, path = line.split("\t", 1)
                parts = path.split("/")
                if parts[0] == "apps" and len(parts) == 4 and parts[3] == "README.md":
                    continue  # the application guide: edited freely, never frozen
                if len(parts) > 3:  # base-image/<os>/<release>/r<N>/... and apps/<os>/<app>/<release>-r<N>/...
                    folders.setdefault("/".join(parts[:4]), []).append(f"{entry} {'/'.join(parts[4:])}")
            return folders
        was, now = tree(ref), tree("HEAD")
        for folder, entries in was.items():
            need(folder in now, f"{folder}: this revision exists in {ref} and was removed or renamed; revisions are never deleted")
            need(now[folder] == entries, f"{folder}: this revision exists in {ref} and was changed; copy it to a new r<N> instead")
        for path in ("base-image/ubuntu/sources", "base-image/macos/sources"):
            old = self.git("show", f"{ref}:{path}", check=False)
            if old is None:
                continue
            new = self.git("show", f"HEAD:{path}", check=False)
            need(new is not None, f"{path}: exists in {ref} and was removed")
            if path.endswith("ubuntu/sources"):
                for pin in old.splitlines():
                    need(pin in new.splitlines(), f"{path}: the pin {pin.split('=')[0]} exists in {ref} and was changed or removed")
            else:
                current = macos_sources(new, path)
                for key, pin in macos_sources(old, f"{ref}:{path}").items():
                    need(current.get(key) == pin, f"{path}: the pin {key} exists in {ref} and was changed or removed")

    def check(self, against=None):
        """A revision never changes: recipe files and pins in a release tag, and in `against`, must still be as they were."""
        bases, apps = self.bases(), self.apps()
        if against:
            self.frozen(against)
        tags = [t for t in (self.git("tag", "--list", check=False) or "").split() if TAG.fullmatch(t)]
        for tag in tags:
            for line in self.git("ls-tree", "-r", tag, "--", "base-image", "apps").splitlines():
                blob, path = line.split()[2], line.split("\t", 1)[1]
                if re.fullmatch(r"apps/[^/]+/[^/]+/README\.md", path):
                    continue  # the application guide: edited freely, also after a release
                if path.endswith("/sources"):
                    lines = (self.root / path).read_text().splitlines()
                    for pin in self.git("show", f"{tag}:{path}").splitlines():
                        need(pin in lines, f"{path}: a pin released in {tag} was changed")
                else:
                    need((self.root / path).is_file() and self.git("hash-object", path).strip() == blob, f"{path}: changed since it was released in {tag}")
        self.tested(bases, apps)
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

    def tested(self, bases, apps):
        """docs/results/tested.toml: the combinations that were run, each with the exact inputs of that run. A record
        is evidence only for the files and pins it names, so one that no longer matches the catalog is refused: a
        recipe or a base that changed under its name was not tested, and its record goes or the run is repeated."""
        path = self.root / TESTED
        if not path.is_file():
            return []
        records = toml(path.read_text(), TESTED).get("tested", [])
        need(isinstance(records, list) and records, f"{TESTED}: expected [[tested]] records")
        for number, record in enumerate(records, 1):
            where = f"{TESTED}: record {number}"
            need(isinstance(record, dict) and set(record) == TESTED_KEYS, f"{where}: expected exactly {', '.join(sorted(TESTED_KEYS))}")
            base = next((b for b in bases if b["id"] == record["base"]), None)
            app = next((a for a in apps if f"{a['name']}/{a['release']}-{a['revision']}" == record["application"] and base and a["os"] == base["os"]), None)
            need(base and app, f"{where}: {record['base']} with {record['application']} is not a base and an application of one guest in this catalog")
            where = f"{where} ({record['application']} on {record['base']})"
            need(record["application_files"] == app["hashes"], f"{where}: the recipe's files are not the ones recorded as tested; a changed recipe needs a new run, or the record is removed")
            need(record["base_inputs"] == base_inputs(base), f"{where}: the base's inputs are not the ones recorded as tested")
            need(record["runtime"] == app["runtime"] and record["backend"] == BACKENDS[base["os"]], f"{where}: expected runtime {app['runtime']} and backend {BACKENDS[base['os']]}")
            need(isinstance(record["evidence"], str) and (self.root / record["evidence"]).is_file() and record["evidence"].startswith("docs/results/"), f"{where}: evidence must be a file under docs/results/")
            need(sum(1 for r in records if (r.get("base"), r.get("application")) == (record["base"], record["application"])) == 1, f"{where}: recorded twice")
        return records

    def reference_base(self, app, bases, tested):
        """The base an application was qualified on: the newest base of its guest with a record of a run of exactly
        this revision's files, or else the newest base of its guest."""
        mine = [b for b in bases if b["os"] == app["os"]]
        for base in mine:
            if recorded(tested, base, app):
                return base, True
        return mine[0], False

    def parameters(self, app, bases, commit, tested):
        """The public launch inputs of one application revision, every value read from the pinned files: no user input,
        no secret, nothing that is not in the catalog at `commit`."""
        base, tested = self.reference_base(app, bases, tested)
        blob, tree, raw = f"{REPOSITORY}/blob/{commit}/", f"{REPOSITORY}/tree/{commit}/", f"{RAW}/{commit}/"
        identifier = f"{app['name']}/{app['release']}-{app['revision']}"
        if base["os"] == "ubuntu":
            inputs = {"source_image": base["source"], "cloud_init": {**base["cloud_init"], "url": raw + base["cloud_init"]["path"]}}
        else:
            inputs = {"restore_image": {k: base["source"][k] for k in ("build", "version", "url", "sha256")},
                      "builder": {"repository": base["source"]["builder"], "commit": base["source"]["builder_commit"]},
                      "build_toml": {"path": base["build"]["path"], "sha256": base["build"]["sha256"], "url": raw + base["build"]["path"], "pins": base["build"]["pins"]}}
        guide = f"apps/{app['os']}/{app['name']}/README.md"
        create = ["utm-cli", "create", "<name>", "--catalog-commit", commit, "--base", base["id"], "--app", identifier]
        return {
            "schema": 1,
            "catalog": {"repository": REPOSITORY, "commit": commit},
            "application": {
                "id": identifier, "os": app["os"], "name": app["name"], "upstream_release": app["release"], "revision": app["revision"],
                "runtime": app["runtime"], "path": app["path"], "source": tree + app["path"], "guide": blob + guide,
                "files": [{"name": name, "sha256": app["hashes"][name], "url": raw + app["path"] + "/" + name} for name in app["files"]],
                "components": app["pins"],
                "settings": [{"name": k, "default": v} for k, v in app["settings"].items()],
                "interfaces": app["interfaces"],
            },
            "reference_base": {"id": base["id"], "os": base["os"], "release": base["release"], "arch": "arm64", "revision": base["revision"],
                               "tested_with_this_application": tested, "build_inputs": inputs},
            "cli": {"minimum_version": CLI_VERSION, "install": CLI_INSTALL},
            "launch": {"create": create, "start": ["utm-cli", "start", "<name>"], "override": ["--env", "KEY=VALUE"]},
        }

    def app_page(self, app, family, bases, commit, tested):
        """The page of one application revision: the recipe as it is, its guide, its build inputs, its settings as a
        form, and the command that the browser writes from them. Nothing leaves the page."""
        parameters = self.parameters(app, bases, commit, tested)
        blob, tree = f"{REPOSITORY}/blob/{commit}/", f"{REPOSITORY}/tree/{commit}/"
        folder, application, base = self.root / app["path"], parameters["application"], parameters["reference_base"]
        mine = [b for b in bases if b["os"] == app["os"]]
        data = {"commit": commit, "app": application["id"], "settings": application["settings"], "interfaces": application["interfaces"],
                "name": re.sub(r"[^a-z0-9]+", "-", app["name"].lower()).strip("-")}
        guide = (self.root / f"apps/{app['os']}/{app['name']}/README.md").read_text()
        revisions = "".join(f'<option value="../{a["release"]}-{a["revision"]}/"{" selected" if a is app else ""}>{html.escape(a["release"] + "-" + a["revision"])}</option>' for a in family)
        choices = "".join(f'<option value="{b["id"]}"{" selected" if b["id"] == base["id"] else ""}>{b["id"]}</option>' for b in mine)
        ports = {i["port_variable"] for i in app["interfaces"]}  # shown in every address and forwarded: never a secret
        rows = "".join(
            f'<tr><th><label for="s-{k}">{k}</label></th><td><input id="s-{k}" data-key="{k}" value="{html.escape(v, quote=True)}" autocomplete="off" spellcheck="false"></td>'
            + (f'<td><label><input type="checkbox" data-secret="{k}"> secret</label></td>' if k not in ports else "<td>port of an interface</td>")
            + f'<td><button type="button" data-reset="{k}">Default</button></td></tr>'
            for k, v in app["settings"].items())
        files = "".join(f'<h3>{html.escape(name)}</h3><p>SHA-256 <code>{app["hashes"][name]}</code></p><pre>{html.escape((folder / name).read_text())}</pre>' for name in app["files"])
        inputs = "".join(f"<li><code>{html.escape(p)}</code></li>" for p in app["pins"])
        embedded = json.dumps(data).replace("</", "<\\/")  # outside the f-string: Python 3.11 allows no backslash inside one
        body = f"""
<p><a href="../../../../">All virtual machines and applications</a></p>
<h1>{html.escape(app["name"])} for {"Ubuntu" if app["os"] == "ubuntu" else "macOS"}</h1>
<p>{html.escape(summary(guide))}</p>
<p>{link(blob + f"apps/{app['os']}/{app['name']}/README.md", "Application guide")} · {link(tree + app["path"], "Recipe")} · <a href="parameters.json">parameters.json</a></p>
<h2>Create this VM</h2>
<table>
<tr><th><label for="revision">Revision</label></th><td><select id="revision">{revisions}</select></td></tr>
<tr><th><label for="base">Base</label></th><td><select id="base">{choices}</select></td></tr>
<tr><th><label for="name">VM name</label></th><td><input id="name" value="{data["name"]}" autocomplete="off" spellcheck="false"></td></tr>
</table>
<h3>Settings</h3>
<p>The values are the defaults of this revision's <code>.env.example</code>. Change one and it is added to the command; set it back and it is removed.</p>
<p>The defaults need no credential. Never type a credential here. Tick <em>secret</em> for a setting whose value would be one: its field is cleared and takes no input, and the command carries only its name. The VM gets no line for that setting, not even this default, so you set the value yourself inside the VM over SSH; the application guide has the steps. A setting that holds the port of an interface cannot be marked. Neither this page nor utm-cli stores or delivers a secret.</p>
<table id="settings">{rows}</table>
<h3>Command</h3>
<pre id="command"></pre>
<p><button type="button" id="copy">Copy</button> <span id="copied" role="status"></span></p>
<p id="overrides"></p>
<p id="secrets" role="status"></p>
<ul id="addresses"></ul>
<p>Needs utm-cli {CLI_VERSION} or later: {link(CLI_INSTALL, "install utm-cli")}. The first command makes the VM; only if that succeeds does the second start it, let the application fetch what it needs and print the addresses. A name that is already taken stops the line at the first command. The disk belongs to the VM: removing or replacing the VM deletes it, downloaded models included.</p>
<h2>Recipe</h2>
<p>Catalog commit <code>{commit}</code>, path <code>{html.escape(app["path"])}</code>, run by {html.escape(app["runtime"])}.</p>
{files}
<h2>Build inputs</h2>
<ul>{inputs}</ul>
<p>Reference base {link(f"../../../../#{base['id']}", base["id"])}{"" if base["tested_with_this_application"] else " (this revision has no published test on it yet)"}; its own build inputs are on that page and in <a href="parameters.json">parameters.json</a>, apart from the application's.</p>
<h2>Application guide</h2>
<pre class="guide">{html.escape(guide)}</pre>
<script type="application/json" id="data">{embedded}</script>
<script>
{GENERATOR}
</script>
"""
        return SUBPAGE.replace("<!--title-->", html.escape(f"{app['name']} {app['release']}-{app['revision']} for {app['os']}")).replace("<!--body-->", body), parameters

    def site(self, assets_of):
        """The files of the site by path, and the releases that could not be offered. `assets_of` returns the assets of a
        tag, or None."""
        bases, apps, _ = self.check()
        records = self.tested(bases, apps)
        commit, sections, problems = self.git("rev-parse", "HEAD").strip(), [], []
        blob, tree = f"{REPOSITORY}/blob/{commit}/", f"{REPOSITORY}/tree/{commit}/"
        files, listing = {}, []
        for app in apps:
            family = [a for a in apps if (a["os"], a["name"]) == (app["os"], app["name"])]
            page, parameters = self.app_page(app, family, bases, commit, records)
            files[app["path"] + "/index.html"] = page
            files[app["path"] + "/parameters.json"] = json.dumps(parameters, indent=2) + "\n"
            guide = (self.root / f"apps/{app['os']}/{app['name']}/README.md").read_text()
            listing.append(f'<tr><td>{html.escape(app["name"])}</td><td>{"Ubuntu" if app["os"] == "ubuntu" else "macOS"}</td><td>{html.escape(app["release"] + "-" + app["revision"])}</td>'
                           f'<td>{html.escape(summary(guide))}</td><td><a href="{app["path"]}/">Recipe and command</a></td><td><a href="{app["path"]}/parameters.json">parameters.json</a></td></tr>')
        sections.append('<h2 id="applications">Applications</h2>\n<p>Choose an application to get the command that creates its VM. A VM without an application: '
                        '<code>utm-cli create &lt;name&gt; --base &lt;base&gt;</code> with one of the bases below.</p>\n'
                        '<table class="list"><tr><th>Application</th><th>Guest</th><th>Revision</th><th>What it is</th><th></th><th></th></tr>\n' + "\n".join(listing) + "\n</table>")
        for base in bases:
            if base["os"] == "macos":
                sections.append(self.macos_section(base, apps, commit, records))
                continue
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
            for app in (a for a in apps if a["os"] == "ubuntu"):
                title = f"{app['name']} {app['release']}-{app['revision']}"
                note = "tested on this VM" if recorded(records, base, app) else "not tested on this VM"
                images = ", ".join(f"<code>{html.escape(i)}</code>" for i in app["images"])
                rows.append(("Optional", f'<a href="{app["path"]}/">{html.escape(title)}</a> ({", ".join(app["files"])}), {note}. Image {images}'))
            out += ["<table>", *(f"<tr><th>{name}</th><td>{value}</td></tr>" for name, value in rows), "</table>"]
            sections.append("\n".join(out))
        files["index.html"] = PAGE.replace("<!--bases-->", "\n".join(sections))
        return files, problems

    def macos_section(self, base, apps, commit, records):
        """A macOS base: local build instructions only. No restore image, no VM download and no Open in UTM."""
        blob, tree = f"{REPOSITORY}/blob/{commit}/", f"{REPOSITORY}/tree/{commit}/"
        source, build = base["source"], base["build"]
        results = self.root / f"docs/results/{base['id']}.md"
        tested = results.read_text() if results.is_file() else ""
        tools = build["pins"]["tools"]
        rows = [("macOS", f'{html.escape(source["version"])}, build <code>{html.escape(source["build"])}</code>, ARM64. Apple\'s own restore image, '
                          f'SHA-256 <code>{source["sha256"]}</code>; the builder fetches it from Apple'),
                ("Contains", "The macOS desktop, SSH, "
                             f'mise {html.escape(tools["mise"]["version"])}, uv {html.escape(tools["uv"]["version"])} and the Metal capability shim; Screen Sharing is switched on per VM'),
                ("Builder", link(f'{BUILDER}/tree/{source["builder_commit"]}', "utm-cli " + source["builder_commit"])),
                ("Build recipe", f'{link(blob + build["path"], "build.toml")}, SHA-256 <code>{build["sha256"]}</code>'),
                ("Build yourself", f'{link(blob + "docs/build-macos.md", "Build the macOS image")} from this exact recipe: <code>git -C utm-recipes checkout --detach {commit}</code>'),
                ("Tested", link(blob + self.rel(results), "Results") if tested else "Not tested yet")]
        for app in (a for a in apps if a["os"] == "macos"):
            title = f"{app['name']} {app['release']}-{app['revision']}"
            note = "tested on this VM" if recorded(records, base, app) else "not tested on this VM"
            pins = "; ".join(f"<code>{html.escape(p)}</code>" for p in app["pins"])
            rows.append(("Optional", f'<a href="{app["path"]}/">{html.escape(title)}</a> ({", ".join(app["files"])}), {note}. {html.escape(app["backend"])}. Pins: {pins}'))
        return "\n".join([f'<h2 id="{base["id"]}">macOS {base["release"]} ARM64 {base["revision"]}</h2>',
                          "<p>Built on your own Mac from Apple's restore image. There is no download of this VM: Apple's licence does not allow a macOS image to be passed on.</p>",
                          "<table>", *(f"<tr><th>{name}</th><td>{value}</td></tr>" for name, value in rows), "</table>"])


def summary(guide):
    """The first paragraph of a guide, as one line: what the application is, in the guide's own words."""
    for block in re.split(r"\n\s*\n", guide.strip()):
        if block.strip() and not block.lstrip().startswith(("#", "|", "```", "-", "<")):
            return re.sub(r"[`*_]|\[([^\]]*)\]\([^)]*\)", lambda m: m[1] or "", " ".join(block.split()))
    return ""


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
    commands.add_parser("check").add_argument("--against", metavar="<ref>", help="the commit a change is going into: nothing that exists there may change")
    commands.add_parser("upstream")
    p = commands.add_parser("site")
    p.add_argument("folder", help="new or existing folder for index.html; keep it outside the repository")
    p.add_argument("--assets", help="folder with a release's ZIP and public manifest; nothing is fetched")
    args = parser.parse_args()
    repo = Repo(args.root)
    if args.command == "check":
        bases, apps, tags = repo.check(args.against)
        print(f"ok  {len(bases)} base, {len(apps)} app, {len(tags)} release tags compared" + (f", nothing frozen in {args.against} changed" if args.against else ""))
    elif args.command == "upstream":
        print("\n".join(upstream(repo, json.loads(fetch(STREAM)))))
    else:
        files, problems = repo.site((lambda tag: local(tag, args.assets)) if args.assets else published)
        need(not Path(args.folder).resolve().is_relative_to(repo.root), "write the site outside the repository: it is generated, never committed")
        for name, text in files.items():
            path = Path(args.folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        print(f"wrote {len(files)} files to {args.folder}: index.html with {files['index.html'].count('utm://downloadVM')} download, "
              f"{sum(n.endswith('parameters.json') for n in files)} application pages with parameters.json")
        need(not problems, "; ".join(problems))


if __name__ == "__main__":
    try:
        main()
    except CatalogError as error:
        sys.exit(f"error: {error}")
