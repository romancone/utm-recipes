#!/usr/bin/env python3
"""Checks the recipes and writes the catalog pages.

  catalog.py check [--against <ref>]
                                   validate the source pins, the base and application folders, the rendered Compose
                                   files, the macOS recipes and the test records; with --against, also the revision
                                   integrity against <ref>, the branch a change is going into
  catalog.py site <folder>         write the pages into <folder>; --assets <folder> reads a release from local files
  catalog.py upstream              report Ubuntu serials newer than the newest pinned one

A base is identified by its path and its pins. A page offers Download and Open in UTM for a Debian base only, and
only if a public release with that exact name holds the archive and a public manifest that match those pins. An
Ubuntu base and a macOS base are never offered as a download, whatever release exists under their name. Every base
can be built with the installed utm-cli.

Revision integrity has two phases, chosen by catalog/freeze.toml. Before the first official release nothing is frozen.
Once `frozen = true` is in the tree or in <ref>, a revision and a source record that exist in <ref> may not change.
Every other check is the same in both phases.

Needs Python 3.11 or later, git, Docker Compose (no daemon) and a POSIX sh.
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
# The first utm-cli release that takes the commands the pages write (build --base, create --base <bundle>, workspace).
CLI_VERSION = "0.5.0"
# An environment starts a task that ends; utm-cli reports that as a successful start from 0.6.0 on, and as an
# application that does not run before.
ENVIRONMENT_CLI_VERSION = "0.6.0"
# The first utm-cli that makes the check a recipe declares. Earlier versions run the same recipe without it.
CHECK_CLI_VERSION = "0.7.0"
# The systems whose release may be offered as a download. Every base can be built; a release of any other system is
# never looked up, so it is never offered, whatever it holds.
DOWNLOADS = ("debian",)
CLI_INSTALL = "https://github.com/romancone/utm-cli#install"
HEX40, HEX64, HEX128 = r"[0-9a-f]{40}", r"[0-9a-f]{64}", r"[0-9a-f]{128}"
DIGESTS = {"sha256": HEX64, "sha512": HEX128}
# The guests with a base. Each has one `sources` file whose records hold build, url and this one digest, and one
# build input in every revision folder. The order is the order of the pages and of the choice of a default base.
SYSTEMS = {
    "ubuntu": {"title": "Ubuntu", "platform": "linux", "digest": "sha256", "input": "cloud-init.yaml", "release": r"\d+\.\d+",
               "build": r"\d{8}(?:\.\d+)?", "build_is": "a Canonical serial such as 20261212", "guide": "docs/build.md"},
    "debian": {"title": "Debian", "platform": "linux", "digest": "sha512", "input": "cloud-init.yaml", "release": r"\d+",
               "build": r"\d{8}-\d+", "build_is": "a full Debian build identifier such as 20261217-2695", "guide": "docs/build.md"},
    "macos": {"title": "macOS", "platform": "macos", "digest": "sha256", "input": "build.toml", "release": r"\d+",
              "build": r"\d{2}[A-Z]\d{1,4}[a-z]?", "build_is": "a macOS build such as 26C62", "guide": "docs/build-macos.md"},
}
# The application platforms: apps/<platform>/. Ubuntu and Debian share the Linux applications. The backends are the
# GPU paths of the guest, under the names a test record and utm-cli use for them: on macOS, Metal through the
# base's capability shim (metal-shim) and stock Metal without it (metal), which is what PyTorch's MPS runs on.
PLATFORMS = {"linux": {"title": "Linux", "runtime": "Docker Compose", "backends": ("vulkan-venus",)},
             "macos": {"title": "macOS", "runtime": "mise", "backends": ("metal-shim", "metal")}}
# Whether the revision freeze is in force: one key, `frozen`, true or false.
FREEZE = "catalog/freeze.toml"
# base-image/macos/<release>/r<N>/build.toml: exactly these tables and keys, as the builder reads them.
BUILD_TOML = {"tools": {"mise": {"version", "url", "sha256", "archive_binary"}, "uv": {"version", "url", "sha256", "archive_binary"}},
              "metal_shim": {"repository", "commit", "path"}, "workspace": {"jupyterlab", "python"}}
# The record of the combinations that were run, and what each record holds. A record names every input of the base
# it ran on; it may also name the builder commit and the archive of that run, which the catalog does not pin.
TESTED = "docs/results/tested.toml"
TESTED_KEYS = {"base", "base_inputs", "application", "application_files", "runtime", "backend", "evidence"}
TESTED_EXTRA_INPUTS = {"builder_commit": HEX40, "archive_sha256": HEX64}
# The form of every input a record may name. A value of another form is no input of any base, now or earlier.
TESTED_INPUT_FORMS = {"source_sha256": HEX64, "source_sha512": HEX128, "cloud_init_sha256": HEX64, "restore_build": r"[0-9]{2}[A-Z][0-9]{1,4}[a-z]?",
                      "restore_sha256": HEX64, "build_config_sha256": HEX64, **TESTED_EXTRA_INPUTS}
# What a macOS application may hold, and what it must hold. Three files is the limit for every recipe.
MACOS_APP_FILES = ("mise.toml", ".env.example", "uv.lock")
MACOS_APP_REQUIRED = {"llama.cpp": ("mise.toml", ".env.example")}
# Applications that are an environment and not a server: they take no model and listen nowhere. Each names the package
# whose release its folders carry.
MACOS_ENVIRONMENTS = {"pytorch": "torch"}
# Applications with an interface of their own that keep their models themselves, in a folder of the VM: they serve
# on loopback like a server, and the rules for the one model of a server (MODEL_PATH) do not apply.
MACOS_WORKBENCHES = ("comfyui",)
# A wheel taken from one address: <package> @ https://.../<package>-<version>[+<build>]-<tags>.whl#sha256=<digest>
WHEEL = r"([A-Za-z0-9][A-Za-z0-9._-]*) @ (https://[^\s\"'#]+/\1-([A-Za-z0-9.]+?)((?:\+|%2B)[A-Za-z0-9.]+)?-[^/\s\"'#]+\.whl)#sha256=(" + HEX64 + ")(?![0-9A-Za-z])"
# Where the pages suggest to keep a base that the reader builds; the reader can change it on the page.
OUTPUT = "~/utm-bases"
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
  pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: .85rem; }
  .list td, .list th { padding: .2rem 1rem .2rem 0; vertical-align: top; white-space: normal; }
</style>
</head>
<body>
<h1>Virtual machines for UTM</h1>
<p>Virtual machines for Apple Silicon Macs with the GPU of the Mac working inside: plain Ubuntu and Debian server VMs with Vulkan, Docker, Compose and SSH, and a macOS VM with its desktop, SSH and Metal that you build on your own Mac. Every base holds JupyterLab, switched off until you enable it. They need <a href="https://mac.getutm.app/">UTM</a> 5.0.9 or later.</p>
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
  .open { display: inline-block; padding: .6rem 1.2rem; border-radius: .5rem; background: #0b62d6; color: #fff; text-decoration: none; font-weight: 600; }
  #build { white-space: pre-wrap; overflow-wrap: anywhere; }
  #rejected:not(:empty), .warning { border-left: .25rem solid #c60; padding-left: .75rem; }
</style>
</head>
<body>
<!--body-->
</body>
</html>
"""
# The script of an application page. It reads the page's own data and form, writes text and links into the page and,
# on Copy, to the clipboard. It sends nothing anywhere. The one thing it puts into the address is the id of a base the
# reader chose, as the fragment #base=<id>, so that the choice survives a reload and a change of revision; a fragment
# is not sent to a server.
GENERATOR = r"""
const data = JSON.parse(document.getElementById('data').textContent);
const $ = (id) => document.getElementById(id);
const defaults = Object.fromEntries(data.settings.map((s) => [s.name, s.default]));
const quote = (v) => /^[A-Za-z0-9_@%+=:,.\/-]+$/.test(v) ? v : "'" + v.replace(/'/g, "'\\''") + "'";
// A path under the home folder keeps its leading ~/ outside the quotes, so the shell still expands it.
const path = (v) => v.startsWith('~/') ? '~/' + quote(v.slice(2)) : quote(v);
const field = (key) => document.querySelector('[data-key="' + key + '"]');
const secret = (key) => { const box = document.querySelector('[data-secret="' + key + '"]'); return box ? box.checked : false; };
const known = (id) => data.bases.find((b) => b.id === id);
// The base. Without a choice of the reader's the page shows its default: a base this revision was tested on, or
// else the first eligible one. A choice is kept as it is: one that names no eligible base is refused and nothing
// stands in for it until the reader chooses again.
let explicit = null, rejected = null;
const asked = /^#base=(.+)$/.exec(location.hash || '');
if (asked) {
  let id = asked[1];
  try { id = decodeURIComponent(id); } catch (error) { /* shown as it was written */ }
  // A refused choice leaves nothing selected: the empty option stands there, so that choosing any base, the only
  // one included, is a change.
  if (known(id)) { explicit = id; $('base').value = id; } else { rejected = id; $('base').value = ''; }
}
function state() {
  const overrides = [], secrets = [];
  for (const s of data.settings) {
    if (secret(s.name)) { secrets.push(s.name); continue; }
    const value = field(s.name).value;
    if (value !== s.default) overrides.push([s.name, value]);
  }
  return { overrides, secrets };
}
// What follows from the selected base: whether the command uses a download or the reader's own build, and where
// that build is.
function plan() {
  const base = rejected ? null : known($('base').value);
  if (!base) return null;
  const own = !base.download || $('own').checked;
  const folder = ($('output').value.trim() || data.output).replace(/\/+$/, '') + '/' + base.id;
  return { base, own, bundle: folder + '/' + base.id + '.utm',
           build: 'utm-cli build --base ' + quote(base.id) + ' \\\n  --catalog-commit ' + data.commit + ' \\\n  --output ' + path(folder) };
}
function command() {
  const p = plan();
  if (!p) return '';
  const { overrides, secrets } = state();
  const name = $('name').value.trim() || data.name;
  const parts = ['utm-cli create ' + quote(name), '--catalog-commit ' + data.commit, '--base ' + (p.own ? path(p.bundle) : quote(p.base.id)), '--app ' + quote(data.app)];
  for (const [key, value] of overrides) parts.push('--env ' + quote(key + '=' + value));
  for (const key of secrets) parts.push('--secret ' + key);
  // One command line: the VM is started only if it was created. A name that is taken, or any other failure of
  // create, ends the line there, so nothing that already has this name is started.
  return parts.join(' \\\n  ') + ' && \\\nutm-cli start ' + quote(name);
}
function anchor(id, address, text) {
  const a = $(id);
  if (address) { a.setAttribute('href', address); a.textContent = text; } else { a.removeAttribute('href'); a.textContent = ''; }
  a.hidden = !address;
}
// The command, the test evidence and the download actions all follow the one selected base, in one pass.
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
  const p = plan(), b = p && p.base, d = b && b.download;
  $('rejected').textContent = rejected === null ? '' : rejected + ' is not a base that runs this application: it needs ' + data.runtime + ' on an ARM64 ' + data.platform + ' base. Nothing else was chosen for you. Choose one of: ' + data.bases.map((x) => x.id).join(', ') + '.';
  $('command').textContent = command();
  $('copied').textContent = '';
  $('built').textContent = '';
  // The evidence of what the command uses: the published build, or a base built from the pinned inputs.
  const e = b && (p.own ? b.built : b), published = b && !p.own;
  $('evidence').textContent = !b ? '' : e.tested
    ? 'Tested: exactly these recipe files ran on ' + b.id + (published ? ', on the published build offered here.' : ' made from the inputs this catalog pins.')
    : 'Warning: not tested. No published test ran exactly these recipe files on ' + b.id + (published ? ', on the published build offered here.' + (b.built.tested ? ' A test on a base built from the same inputs is recorded; it is of another build than this download.' : '') : ' made from the inputs this catalog pins.') + ' It may work; nothing says that it does.' + (e.results ? ' The results linked here are from an earlier build under the same name.' : '');
  $('evidence').className = b && !e.tested ? 'warning' : '';
  anchor('results', b && e.results, b && (e.tested ? 'Test results for ' : 'Earlier results for ') + b.id);
  $('downloads').hidden = !d;
  anchor('open', d && d.open, 'Open in UTM');
  anchor('zip', d && d.url, d && d.file);
  anchor('manifest', d && d.manifest, 'release manifest');
  $('size').textContent = d ? d.size : '';
  $('digest').textContent = d ? d.sha256 : '';
  $('nodownload').textContent = !b || d ? '' : b.local_only
    ? b.id + ' is built on your own Mac and is not offered as a download. Build it with the command below; the create command then uses your build.'
    : b.downloadable ? 'No verified download of ' + b.id + ' is published for the inputs this catalog pins. Build it on your Mac with the command below; the create command then uses your build.'
    : b.id + ' is not offered as a download. Build it on your Mac with the command below; the create command then uses your build.';
  $('build').textContent = p ? p.build : '';
  $('buildnote').textContent = !b ? '' : b.local_only
    ? 'The build installs macOS from Apple\'s restore image and pauses once for a step at the build machine: switching Screen Sharing on. Add --automate-consent to authorize utm-cli to do that step through UTM\'s input commands, or --no-screen-sharing to leave it out.'
    : 'The build takes a few minutes and writes ' + b.id + '.utm, ' + b.id + '-utm.zip and its records to the folder.';
  anchor('buildguide', b && b.guide, 'Build guide');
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
document.querySelectorAll('[data-key], [data-secret]').forEach((e) => e.addEventListener('input', render));
for (const id of ['name', 'output', 'own']) $(id).addEventListener('input', render);
$('base').addEventListener('change', () => {
  if (!known($('base').value)) return;
  explicit = $('base').value;
  rejected = null;
  if (typeof history !== 'undefined' && history.replaceState) history.replaceState(null, '', '#base=' + encodeURIComponent(explicit));
  render();
});
document.querySelectorAll('[data-reset]').forEach((b) => b.addEventListener('click', () => {
  const key = b.dataset.reset;
  const box = document.querySelector('[data-secret="' + key + '"]');
  if (box) box.checked = false;
  field(key).value = defaults[key];
  render();
}));
// Another revision is another page. A base the reader asked for goes with them, a refused one included, so it
// stays refused there; the page's own default does not.
$('revision').addEventListener('change', (e) => { const kept = explicit || rejected; location.href = e.target.value + (kept ? '#base=' + encodeURIComponent(kept) : ''); });
async function copy(text, status) {
  if (!text) { $(status).textContent = 'Choose a base first.'; return; }
  try { await navigator.clipboard.writeText(text); $(status).textContent = 'Copied.'; }
  catch (error) { $(status).textContent = 'Could not copy: select the command and copy it.'; }
}
$('copy').addEventListener('click', () => copy(command(), 'copied'));
$('copybuild').addEventListener('click', () => copy((plan() || { build: '' }).build, 'built'));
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


def sources(text, system, where):
    """base-image/<os>/sources: one table ["<release>-arm64-r<N>"] per base with the publisher's build, the address of
    its image and the one digest of that guest. Returns the records by base id."""
    rules, pins = SYSTEMS[system], {}
    digest = rules["digest"]
    other = next(d for d in DIGESTS if d != digest)
    for name, pin in toml(text, where).items():
        at = f'{where}: ["{name}"]'
        need(re.fullmatch(rf"{rules['release']}-arm64-r[1-9]\d*", name) and isinstance(pin, dict),
             f'{where}: {name}: expected a table ["<release>-arm64-r<N>"] of a {rules["title"]} release, with the key in quotes')
        need(not (digest in pin and other in pin), f"{at}: sha256 and sha512 are both given; an image has one source digest, and {rules['title']} is pinned by {digest}")
        need(other not in pin, f"{at}: {other} is not the digest of this guest; {rules['title']} is pinned by {digest}")
        need(digest in pin, f"{at}: the source digest {digest} is missing")
        extra = sorted(set(pin) - {"build", "url", digest})
        need(not extra, f"{at}: unknown key {', '.join(extra)}; a record holds build, url and {digest} and no builder pin")
        need({"build", "url"} <= set(pin), f"{at}: expected build, url and {digest}")
        need(all(isinstance(v, str) for v in pin.values()), f"{at}: every value is a string")
        need(re.fullmatch(DIGESTS[digest], pin[digest]), f"{at}: {digest} is not {len(hashlib.new(digest).hexdigest())} lowercase hex digits")
        need(re.fullmatch(rules["build"], pin["build"]), f"{at}: build is not {rules['build_is']}")
        need(pin["url"].startswith("https://") and not re.search(r"\s", pin["url"]), f"{at}: the URL is not an https address")
        release, build, url = name.split("-arm64-")[0], pin["build"], pin["url"]
        if system == "ubuntu":
            need(url.startswith("https://cloud-images.ubuntu.com/releases/") and url.endswith(".img"), f"{at}: not a Canonical release image")
            need(f"/release-{build}/" in url, f"{at}: the URL is not the one of serial {build}")
        elif system == "debian":
            need(url.startswith("https://cloud.debian.org/images/cloud/") and url.endswith(f"/{build}/debian-{release}-generic-arm64-{build}.qcow2"),
                 f"{at}: the URL is not Debian's generic ARM64 cloud image of Debian {release}, build {build}")
        else:
            need(url.startswith("https://updates.cdn-apple.com/") and macos_version(url, release, build),
                 f"{at}: the URL is not Apple's restore image of macOS {release}, build {build}")
        pins[f"{system}-{name}"] = pin
    return pins


def macos_version(url, release, build):
    """The macOS version that the name of Apple's restore image states, such as 27.3; None if it is not that image."""
    m = re.search(rf"/UniversalMac_({re.escape(release)}(?:\.\d+){{0,2}})_{re.escape(build)}_Restore\.ipsw$", url)
    return m[1] if m else None


def build_toml(text, where):
    """A macOS build.toml: the pins of mise, uv, the Metal capability shim and the shared workspace, and nothing about
    the restore image or the builder."""
    pins = toml(text, where)
    need(keys(pins) == shape(BUILD_TOML), f"{where}: expected exactly [tools.mise] and [tools.uv] with version, url, sha256 and archive_binary, "
                                          "[metal_shim] with repository, commit and path, and [workspace] with jupyterlab and python")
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
    need(all(isinstance(v, str) and re.fullmatch(r"\d+(\.\d+){1,2}", v) for v in pins["workspace"].values()),
         f"{where}: [workspace]: jupyterlab and python are exact versions such as 4.7.0")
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
# UTM_CHECK_<NAME>=/path: the request that shows the HTTP or HTTPS interface <NAME> works. Metadata like the interface.
CHECK = "UTM_CHECK_"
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
        need(not variable.startswith((METADATA, CHECK)) and variable in example, f"{where}: {key} refers to {{{variable}}}, which the file does not set")
        need(re.fullmatch(r"[1-9]\d{0,4}", example[variable]) and int(example[variable]) <= 65535, f"{where}: {key}: {variable}={example[variable]} is not a port")
        found.append({"name": key[len(METADATA):], "scheme": scheme, "port_variable": variable, "path": path, "default_port": int(example[variable])})
    # One optional check per HTTP(S) interface: a path under the interface's own address, asked with a plain GET.
    for key, value in example.items():
        if not key.startswith(CHECK):
            continue
        mine = next((i for i in found if i["name"] == key[len(CHECK):]), None)
        need(mine, f"{where}: {key} is a check of an interface that the file does not declare with {METADATA}{key[len(CHECK):]}")
        need(mine["scheme"] in ("http", "https"), f"{where}: {key}: a check is an HTTP request, and the interface {mine['name']} is {mine['scheme']}")
        need("?" not in mine["path"] and "#" not in mine["path"], f"{where}: {key}: the address of the interface {mine['name']} ends in a query or a fragment, and a check cannot be added to that")
        need(value, f"{where}: {key} is empty; a check is a path that starts with /")
        need("://" not in value and re.fullmatch(r"/(?!/)[^\s\\@#]*", value) and ".." not in value.split("?", 1)[0].split("/"),
             f"{where}: {key}={value} is not a path under the interface's own address: it starts with one /, and names no other address, host or port")
        mine["check"] = value
    return found


def settings(example):
    """The editable settings of an .env.example: everything except the interface metadata and its checks."""
    return {k: v for k, v in example.items() if not k.startswith((METADATA, CHECK))}


STARTED = {}  # the start tasks that were run, by task and values


def start_command(folder, **values):
    """The command a macOS recipe's start task ends in, with the values of .env.example overridden by `values`
    (None leaves a key out, so the task's own default applies).

    The task runs in sh with stand-ins for every program it starts, so nothing of the application is needed. Returns
    (exit status, the lines the task printed, the final command as a list or None)."""
    recipe = toml((folder / "mise.toml").read_text(), folder.name)
    example = folder / ".env.example"
    env = {**(settings(env_example(example.read_text(), example.name)) if example.exists() else {}), **values}
    # The answer depends on the task and the values alone, so one run serves every later question about the same ones.
    asked = (recipe["tasks"]["start"]["run"], tuple(sorted(env.items(), key=lambda item: item[0])))
    if asked not in STARTED:
        STARTED[asked] = run_start(recipe["tasks"]["start"]["run"], env)
    status, said, command = STARTED[asked]
    return status, list(said), None if command is None else list(command)


def run_start(task, env):
    """One run of a start task in sh, with stand-ins for the programs, a model file and a model folder."""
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
        r = subprocess.run(["sh", "-c", task], capture_output=True, text=True, cwd=tmp,
                           env={"PATH": f"{bin}:/usr/bin:/bin", **env})
    lines = r.stdout.splitlines()
    at = next((i for i, line in enumerate(lines) if line.startswith("argv:")), None)
    said = [line.replace(tmp + "/", "") for line in (lines if at is None else lines[:at]) + r.stderr.splitlines()]
    return r.returncode, said, None if at is None else [lines[at][5:], *lines[at + 1:]]


def identifier(app):
    return f"{app['name']}/{app['release']}-{app['revision']}"


def title(base):
    return f"{SYSTEMS[base['os']]['title']} {base['release']} ARM64 {base['revision']}"


def matching(records, base, app=None, release=None):
    """The record of a run that matches the catalog: of exactly this application revision on this base, or without
    an application of any run on this base. None when there is no such record.

    Where a download of the base is published, the run must be of that build: the record names the archive's
    SHA-256 and the builder commit, and both are the release's. A record that names neither stands for the inputs
    alone. Another build of the same inputs is another artifact, so such a record says nothing about the download,
    and neither does a record of another archive or builder. The order of the file never decides."""
    found = [r for r in records if r["base"] == base["id"] and (app is None or r["application"] == identifier(app))]
    if release:
        build = {"archive_sha256": release["sha256"], "builder_commit": release["builder"]}
        found = [r for r in found if all(r["base_inputs"].get(k) == v for k, v in build.items())]
    return found[0] if found else None


def evidence(records, base, app=None, release=None):
    """The results file of the matching record, or None."""
    record = matching(records, base, app, release)
    return record and record["evidence"]


def recorded(records, base, app, release=None):
    """Whether the records that match the catalog hold a run of exactly this application revision on exactly this
    base and, where a download is published, on that build: its archive and its builder."""
    return matching(records, base, app, release) is not None


def base_inputs(base):
    """What a base is made from, under the names a test record and utm-cli use for it."""
    if base["platform"] == "linux":
        digest = SYSTEMS[base["os"]]["digest"]
        return {f"source_{digest}": base["source"][digest], "cloud_init_sha256": base["input"]["sha256"]}
    return {"restore_build": base["source"]["build"], "restore_sha256": base["source"]["sha256"], "build_config_sha256": base["input"]["sha256"]}


def eligible(app, bases):
    """The bases that offer what an application needs before anything runs: its platform's runtime on ARM64. The
    order is that of the catalog, so the first one is always the same. Whether a base was tested is another matter."""
    return [b for b in bases if b["platform"] == app["os"]]


def manifest_fields(system):
    """The public manifest of a Linux release: exactly these ten values, all strings, with the one source digest
    of its guest."""
    return {"os": "str", "release": "str", "arch": "str", "revision": "str", "built_utc": "str", "sha256": "str",
            "recipe": {"cloud_init_sha256": "str", "commit": "str", f"source_{SYSTEMS[system]['digest']}": "str"}, "builder": {"commit": "str"}}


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

    def sources(self, system):
        """The source records of one guest, by base id."""
        path = self.root / "base-image" / system / "sources"
        need(path.is_file() and not path.is_symlink(), f"{self.rel(path)}: the source records of {SYSTEMS[system]['title']} are missing")
        return sources(path.read_text(), system, self.rel(path))

    def bases(self):
        """Every base revision in the order of the pages: Ubuntu, Debian, macOS, and the newest first within each. A
        base has its name from the path, its record in `sources` and the one build input of its guest."""
        root, result = self.root / "base-image", []
        need(sorted(p.name for p in root.iterdir()) == sorted(SYSTEMS), f"base-image/: expected exactly the folders {', '.join(sorted(SYSTEMS))}")
        for system, rules in SYSTEMS.items():
            home, pins = root / system, self.sources(system)
            need(pins, f"base-image/{system}/sources: no pin")
            for path in home.iterdir():
                need(path.is_dir() or path.name == "sources", f"{self.rel(path)}: extra file")
            for folder in home.glob("*/*"):
                release, revision = folder.parent.name, folder.name
                need(folder.is_dir() and re.fullmatch(r"r[1-9]\d*", revision), f"{self.rel(folder)}: expected a revision folder r<N>")
                key = f"{system}-{release}-arm64-{revision}"
                need(key in pins, f"{self.rel(folder)}: no pin for {release}-arm64-{revision} in base-image/{system}/sources")
                found = self.files(folder, (rules["input"],), (rules["input"],))
                base = {"os": system, "platform": rules["platform"], "id": key, "release": release, "revision": revision, "source": pins.pop(key),
                        "input": {"name": rules["input"], "path": self.rel(folder / rules["input"]), "sha256": found[rules["input"]]}}
                if system == "macos":
                    base["pins"] = build_toml((folder / rules["input"]).read_text(), base["input"]["path"])
                    base["version"] = macos_version(base["source"]["url"], release, base["source"]["build"])
                result.append(base)
            need(not pins, f"base-image/{system}/sources: no recipe folder for {', '.join(pins)}")
        return sorted(result, key=lambda b: (list(SYSTEMS).index(b["os"]), [-n for n in version_key(b["release"])], [-n for n in version_key(b["revision"])]))

    def apps(self):
        """Every application revision, by name and then newest first, with its files and pinned images."""
        root, result = self.root / "apps", []
        need(sorted(p.name for p in root.iterdir()) == sorted(PLATFORMS), f"apps/: expected exactly the folders {', '.join(sorted(PLATFORMS))}")
        self.guides()
        for folder in self.revisions("linux"):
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
            result.append({"os": "linux", "name": folder.parent.name, "release": m[1], "revision": m[2], "path": key, "files": sorted(found), "hashes": found,
                           "images": sorted(set(images)), "pins": sorted(set(images)), "settings": settings(example), "interfaces": declared, "runtime": PLATFORMS["linux"]["runtime"],
                           "backends": list(PLATFORMS["linux"]["backends"])})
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
            wheels = re.findall(WHEEL, install)
            pins += [f"{package} {version}{urllib.parse.unquote(build)}, {address}, sha256:{digest}" for package, address, version, build, digest in wheels]
            if packages or wheels:
                need(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", str(recipe.get("env", {}).get("UV_EXCLUDE_NEWER"))) or "uv.lock" in found,
                     f"{key}/mise.toml: packages need a uv.lock or env UV_EXCLUDE_NEWER as a UTC time, so that their dependencies do not change")
                pins += packages + ([f"dependencies as published by {recipe['env']['UV_EXCLUDE_NEWER']}"] if "uv.lock" not in found else ["uv.lock"])
            for word in ("curl ", "wget ", "git clone", "cmake", "make ", "cc ", "clang"):
                need(word not in install + start, f"{key}/mise.toml: tasks download no model and compile nothing ({word.strip()})")
            # Every address in the task belongs to one such wheel: no other form of a requirement names an address.
            need(len(wheels) == install.count(" @ ") == install.count("://"),
                 f"{key}/mise.toml: a package taken from an address must be a wheel of that package at an https address with its sha256")
            package = MACOS_ENVIRONMENTS.get(name, name)
            need(exact or f"{package}=={release}" in packages or any(w[0] == package and w[2] == release for w in wheels),
                 f"{key}/mise.toml: nothing pins the upstream release {release} of the folder name")
            need(".env.example" in found or ".env.example" not in (folder / "mise.toml").read_text(), f"{key}/mise.toml: points to .env.example, which is missing")
            example = env_example((folder / ".env.example").read_text(), f"{key}/.env.example") if ".env.example" in found else {}
            declared = interfaces(example, f"{key}/.env.example")
            if name in MACOS_ENVIRONMENTS:
                # An environment: nothing to serve and no model to take, so the checks of a server do not apply.
                need(not declared, f"{key}/.env.example: an environment declares no interface")
                need(not re.search(r"0\.0\.0\.0|--host|--port|MODEL", install + start), f"{key}/mise.toml: an environment starts no server and takes no model")
                for variable in settings(example):
                    need("$" + variable in install + start or "${" + variable in install + start, f"{key}/.env.example: {variable} is not read by a task")
                # What the start task runs, not what it mentions: a comment or a printed word names no GPU path.
                code = re.sub(r"(^|\s)#.*", "", start, flags=re.M)
                shim = bool(re.search(r"(^|[;&|(]|\bexec)\s*utm-metal-shim\s+run\b", code, flags=re.M))
                result.append({"os": "macos", "name": name, "release": release, "revision": m[2], "path": key, "files": sorted(found), "hashes": found, "pins": pins,
                               "settings": settings(example), "interfaces": declared, "runtime": PLATFORMS["macos"]["runtime"],
                               "backends": ["metal-shim" if shim else "metal"], "cli": ENVIRONMENT_CLI_VERSION,
                               "backend": "Metal with the base's capability shim" if shim else "Metal, without the capability shim"})
                continue
            if name in MACOS_WORKBENCHES:
                need(declared, f"{key}/.env.example: the application declares no interface")
                # What the start task runs, not what it mentions: a comment names no listener and no GPU path.
                code = re.sub(r"(^|\s)#.*", "", start, flags=re.M)
                need("0.0.0.0" not in code and re.search(r"--(listen|host) 127\.0\.0\.1\b", code), f"{key}/mise.toml: the start task must listen on 127.0.0.1 only")
                for variable in settings(example):
                    need("${" + variable in start or "$" + variable in start, f"{key}/.env.example: {variable} is not read by the start task")
                shim = bool(re.search(r"(^|[;&|(]|\bexec)\s*utm-metal-shim\s+run\b", code, flags=re.M))
                result.append({"os": "macos", "name": name, "release": release, "revision": m[2], "path": key, "files": sorted(found), "hashes": found, "pins": pins,
                               "settings": settings(example), "interfaces": declared, "runtime": PLATFORMS["macos"]["runtime"],
                               "backends": ["metal-shim" if shim else "metal"],
                               "backend": "Metal with the base's capability shim" if shim else "Metal, without the capability shim"})
                continue
            need("0.0.0.0" not in start and "--host 127.0.0.1" in start, f"{key}/mise.toml: the start task must listen on 127.0.0.1 only")
            need("MODEL_PATH" in start, f"{key}/mise.toml: the start task must take MODEL_PATH")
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
                           "settings": settings(example), "interfaces": declared, "runtime": PLATFORMS["macos"]["runtime"],
                           # The GPU paths the start task takes: what it starts by default and with METAL_SHIM on and off.
                           "backends": [b for b in PLATFORMS["macos"]["backends"] if b in
                                        {"metal-shim" if c[0] == "utm-metal-shim" else "metal" for s, _, c in
                                         [(0, None, command)] + [start_command(folder, MODEL_PATH=model, METAL_SHIM=v) for v in ("on", "off")] if s == 0 and c}],
                           "backend": "Metal with the base's capability shim by default" if shim else "Metal, without the capability shim by default"})
        return result

    def revisions(self, platform):
        """The revision folders of one platform's applications. The guide next to them is not one."""
        return [p for p in (self.root / "apps" / platform).glob("*/*") if p.name != "README.md"]

    def guides(self):
        """Every application has one guide, apps/<platform>/<app>/README.md, that is not empty. It is prose: nothing reads settings from it."""
        found = {}
        for folder in sorted(p for platform in PLATFORMS for p in (self.root / "apps" / platform).iterdir()):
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

    def freeze(self, ref=None):
        """Whether the revision freeze is in force: in this tree, or in the commit `ref`. A commit from before the
        file existed is not frozen."""
        if ref is None:
            path = self.root / FREEZE
            need(path.is_file() and not path.is_symlink(), f"{FREEZE} is missing: it says whether the revision freeze is in force")
            text, where = path.read_text(), FREEZE
        else:
            text, where = self.git("show", f"{ref}:{FREEZE}", check=False), f"{ref}:{FREEZE}"
            if text is None:
                return False
        value = toml(text, where)
        need(set(value) == {"frozen"} and isinstance(value["frozen"], bool), f"{where}: expected exactly `frozen = true` or `frozen = false`")
        return value["frozen"]

    def integrity(self, ref):
        """Revision integrity against `ref`, the branch a change is going into. Returns whether the freeze is in force.

        Before the first official release it is not: recipes, revisions and source records are drafts and may be
        edited, replaced, renamed or removed. The freeze is in force once this tree or `ref` says so, so a change
        cannot lift it for itself. Then nothing that exists in `ref` may change: every base and application revision
        keeps its whole tree, hidden files included, and every source record its key and value. New revisions, new
        source records and the application guides stay free."""
        need(self.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False), f"{ref}: no such commit to compare with")
        need(self.freeze() or not self.freeze(ref), f"{FREEZE}: the freeze is in force in {ref} and cannot be set back to false")
        if not (self.freeze() or self.freeze(ref)):
            return False
        need(not self.git("status", "--porcelain", "--", "base-image", "apps").strip(), "base-image/ and apps/: commit the changes before comparing with " + ref)

        def tree(commit):
            folders = {}
            for line in self.git("ls-tree", "-r", commit, "--", "base-image", "apps").splitlines():
                entry, path = line.split("\t", 1)
                parts = path.split("/")
                if parts[0] == "apps" and len(parts) == 4 and parts[3] == "README.md":
                    continue  # the application guide: edited freely, never frozen
                if len(parts) > 3:  # base-image/<os>/<release>/r<N>/... and apps/<platform>/<app>/<release>-r<N>/...
                    folders.setdefault("/".join(parts[:4]), []).append(f"{entry} {'/'.join(parts[4:])}")
            return folders
        was, now = tree(ref), tree("HEAD")
        for folder, entries in was.items():
            need(folder in now, f"{folder}: this revision exists in {ref} and was removed or renamed; a frozen revision is never deleted")
            need(now[folder] == entries, f"{folder}: this revision exists in {ref} and was changed; copy it to a new r<N> instead")
        for system in SYSTEMS:
            path = f"base-image/{system}/sources"
            old = self.git("show", f"{ref}:{path}", check=False)
            if old is None:
                continue
            new = self.git("show", f"HEAD:{path}", check=False)
            need(new is not None, f"{path}: exists in {ref} and was removed")
            current = sources(new, system, path)
            for key, pin in sources(old, system, f"{ref}:{path}").items():
                need(current.get(key) == pin, f"{path}: the pin {key} exists in {ref} and was changed or removed")
        return True

    def check(self, against=None):
        """Everything that holds in both phases: the source pins, the base and application folders, the recipes and
        the test records. With `against`, also the revision integrity; the third value says whether the freeze is
        in force (None without `against`)."""
        bases, apps = self.bases(), self.apps()
        self.freeze()
        frozen = self.integrity(against) if against else None
        self.tested(bases, apps)
        return bases, apps, frozen

    def release(self, base, assets):
        """The download of exactly this Linux base, or the reason why the release cannot be offered. No release:
        (None, None). Only the release named like the base is looked at, and nothing stands in for it."""
        tag, digest = base["id"], SYSTEMS[base["os"]]["digest"]
        archive, manifest = f"{tag}-utm.zip", f"{tag}.manifest.json"
        if assets is None:
            return None, None
        if set(assets) != {archive, manifest}:
            return None, f"{tag}: the release must hold exactly {archive} and {manifest}, not {', '.join(sorted(assets)) or 'nothing'}; no download is offered"
        try:
            built = json.loads(read(assets[manifest]))
            fields = {k: ({n: type(x).__name__ for n, x in v.items()} if isinstance(v, dict) else type(v).__name__) for k, v in built.items()}
        except (ValueError, TypeError, AttributeError):
            fields = None
        if fields != manifest_fields(base["os"]):
            return None, (f"{tag}: the release manifest does not have exactly the ten public fields, with recipe.source_{digest} as the one source digest "
                          f"of {SYSTEMS[base['os']]['title']}; no download is offered")
        commit = built["recipe"]["commit"]
        same = {
            "name": ("-".join(built[k] for k in ("os", "release", "arch", "revision")), tag),
            "source image": (built["recipe"][f"source_{digest}"], base["source"][digest]),
            "cloud-init document": (built["recipe"]["cloud_init_sha256"], base["input"]["sha256"]),
            "archive SHA-256": (built["sha256"], assets[archive]["sha256"]),
            "builder commit": (re.fullmatch(HEX40, built["builder"]["commit"]) is not None, True),
            "recipe commit in this history": (re.fullmatch(HEX40, commit) is not None
                                              and self.git("merge-base", "--is-ancestor", commit, "HEAD", check=False) is not None, True),
        }
        wrong = [what for what, (found, wanted) in same.items() if found != wanted]
        if wrong:
            return None, f"{tag}: the release does not match this recipe ({', '.join(wrong)}); no download is offered"
        return {"url": assets[archive]["url"], "file": archive, "size": assets[archive]["size"], "sha256": assets[archive]["sha256"],
                "manifest": assets[manifest]["url"], "builder": built["builder"]["commit"], "built": built["built_utc"]}, None

    def tested(self, bases, apps):
        """docs/results/tested.toml: the combinations that were run, each with the exact inputs of that run. Returns
        the records that match the catalog and the ones that do not.

        A record is evidence only for the files and pins it names. One that names other inputs than the catalog has
        now stays as the record of that earlier run and counts for nothing: the combination is untested until it is
        run again. Every record must be well formed and name a base and an application of this catalog."""
        path = self.root / TESTED
        if not path.is_file():
            return [], []
        records, current, earlier = toml(path.read_text(), TESTED).get("tested", []), [], []
        need(isinstance(records, list) and records, f"{TESTED}: expected [[tested]] records")
        for number, record in enumerate(records, 1):
            where = f"{TESTED}: record {number}"
            need(isinstance(record, dict) and set(record) == TESTED_KEYS, f"{where}: expected exactly {', '.join(sorted(TESTED_KEYS))}")
            base = next((b for b in bases if b["id"] == record["base"]), None)
            app = next((a for a in apps if identifier(a) == record["application"] and base and a["os"] == base["platform"]), None)
            need(base and app, f"{where}: {record['base']} with {record['application']} is not a base and an application of one platform in this catalog")
            where = f"{where} ({record['application']} on {record['base']})"
            wanted, inputs, files = base_inputs(base), record["base_inputs"], record["application_files"]
            need(isinstance(inputs, dict) and set(wanted) <= set(inputs) and set(inputs) - set(wanted) <= set(TESTED_EXTRA_INPUTS)
                 and all(isinstance(v, str) and re.fullmatch(TESTED_INPUT_FORMS[k], v) for k, v in inputs.items()),
                 f"{where}: base_inputs names {', '.join(wanted)} and, where known, {' and '.join(TESTED_EXTRA_INPUTS)}")
            need(isinstance(files, dict) and files and all(isinstance(v, str) and re.fullmatch(HEX64, v) for v in files.values()),
                 f"{where}: application_files names each file of the recipe with its SHA-256")
            # The GPU path is one the guest has. For a record of the recipe as it is now it is also one this recipe
            # takes: a recipe that never starts through the capability shim was not run on metal-shim. A record of
            # earlier files is of another recipe under the same name, which this one says nothing about.
            allowed = app["backends"] if files == app["hashes"] else list(PLATFORMS[base["platform"]]["backends"])
            need(record["runtime"] == app["runtime"] and record["backend"] in allowed, f"{where}: expected runtime {app['runtime']} and backend {' or '.join(allowed)}")
            need(isinstance(record["evidence"], str) and (self.root / record["evidence"]).is_file() and record["evidence"].startswith("docs/results/"), f"{where}: evidence must be a file under docs/results/")
            need(sum(1 for r in records if r == record) == 1, f"{where}: recorded twice")
            exact = files == app["hashes"] and all(inputs[k] == v for k, v in wanted.items())
            (current if exact else earlier).append(record)
        return current, earlier

    def reference_base(self, app, bases, current, releases=None):
        """The one base an application revision is shown with by default: the first eligible base with a record of a
        run of exactly these files on exactly its inputs, or else the first eligible base. A base whose system may
        be offered as a download comes before one that is only built, so a reader lands where a download can be;
        within each kind the order of the catalog decides. The answer is the same on every run."""
        mine = sorted(eligible(app, bases), key=lambda b: b["os"] not in DOWNLOADS)
        need(mine, f"{app['path']}: no base of this catalog runs a {PLATFORMS[app['os']]['title']} application")
        for base in mine:
            if recorded(current, base, app, (releases or {}).get(base["id"])):
                return base, True
        return mine[0], False

    def parameters(self, app, bases, commit, current, releases=None):
        """The public launch inputs of one application revision, every value read from the pinned files: no user input,
        no secret, nothing that is not in the catalog at `commit`. It names one reference base as the example of
        its command; what a reader selects on the page never changes it."""
        base, tested = self.reference_base(app, bases, current, releases)
        blob, tree, raw = f"{REPOSITORY}/blob/{commit}/", f"{REPOSITORY}/tree/{commit}/", f"{RAW}/{commit}/"
        digest, document = SYSTEMS[base["os"]]["digest"], {k: base["input"][k] for k in ("path", "sha256")} | {"url": raw + base["input"]["path"]}
        image = {"build": base["source"]["build"], "url": base["source"]["url"], digest: base["source"][digest]}
        if base["platform"] == "linux":
            inputs = {"source_image": image, "cloud_init": document}
        else:
            inputs = {"restore_image": image, "build_toml": {**document, "pins": base["pins"]}}
        guide = f"apps/{app['os']}/{app['name']}/README.md"
        # The command names what exists: the base by its id only while its verified release is offered, which
        # utm-cli then downloads; otherwise the bundle of the base the reader builds with `launch.build`.
        local = ["--base", f"<folder>/{base['id']}.utm"]
        offered = bool((releases or {}).get(base["id"]))
        create = ["utm-cli", "create", "<name>", "--catalog-commit", commit, *(["--base", base["id"]] if offered else local), "--app", identifier(app)]
        return {
            "schema": 2,
            "catalog": {"repository": REPOSITORY, "commit": commit},
            "application": {
                "id": identifier(app), "os": app["os"], "name": app["name"], "upstream_release": app["release"], "revision": app["revision"],
                "runtime": app["runtime"], "path": app["path"], "source": tree + app["path"], "guide": blob + guide,
                "files": [{"name": name, "sha256": app["hashes"][name], "url": raw + app["path"] + "/" + name} for name in app["files"]],
                "components": app["pins"],
                "settings": [{"name": k, "default": v} for k, v in app["settings"].items()],
                "interfaces": app["interfaces"],
            },
            "reference_base": {"id": base["id"], "os": base["os"], "release": base["release"], "arch": "arm64", "revision": base["revision"],
                               "tested_with_this_application": tested, "build_inputs": inputs},
            "cli": {"minimum_version": app.get("cli", CLI_VERSION), "install": CLI_INSTALL},
            "launch": {"create": create, "start": ["utm-cli", "start", "<name>"], "override": ["--env", "KEY=VALUE"],
                       "build": ["utm-cli", "build", "--base", base["id"], "--catalog-commit", commit, "--output", "<folder>"],
                       "base_built_locally": local},
        }

    def offers(self, app, bases, commit, current, releases):
        """What an application page shows for each base its reader can select: whether exactly this revision was
        tested on it, the results there are, and the download, which exists only for a verified release."""
        blob, found = f"{REPOSITORY}/blob/{commit}/", []
        for base in eligible(app, bases):
            # The results of the run that matches, or else the earlier results kept under the base's name.
            earlier, release = self.root / f"docs/results/{base['id']}.md", releases.get(base["id"])
            def shown(release):
                results = evidence(current, base, app, release)
                return {"tested": recorded(current, base, app, release), "results": blob + results if results else blob + self.rel(earlier) if earlier.is_file() else None}
            # Two kinds of evidence. For the download: a run of that build. For a base the reader builds from the
            # pinned inputs: a run on those inputs. Without a download they are the same.
            found.append({"id": base["id"], "title": title(base), **shown(release), "built": shown(None),
                          "local_only": base["platform"] == "macos", "downloadable": base["os"] in DOWNLOADS, "guide": blob + SYSTEMS[base["os"]]["guide"],
                          "download": release and {"url": release["url"], "open": "utm://downloadVM?url=" + urllib.parse.quote(release["url"], safe=""), "file": release["file"],
                                                   "size": f"{release['size'] / 1e9:.1f} GB", "sha256": release["sha256"], "manifest": release["manifest"]}})
        return found

    def app_page(self, app, family, bases, commit, current, releases):
        """The page of one application revision: the recipe as it is, its guide, its build inputs, the choice of a
        base, its settings as a form, and the commands that the browser writes from them. Nothing leaves the page."""
        parameters = self.parameters(app, bases, commit, current, releases)
        blob, tree = f"{REPOSITORY}/blob/{commit}/", f"{REPOSITORY}/tree/{commit}/"
        folder, application, base = self.root / app["path"], parameters["application"], parameters["reference_base"]
        platform, offers = PLATFORMS[app["os"]], self.offers(app, bases, commit, current, releases)
        data = {"commit": commit, "app": application["id"], "platform": platform["title"], "runtime": app["runtime"], "output": OUTPUT, "bases": offers,
                "settings": application["settings"], "interfaces": application["interfaces"], "name": re.sub(r"[^a-z0-9]+", "-", app["name"].lower()).strip("-")}
        guide = (self.root / f"apps/{app['os']}/{app['name']}/README.md").read_text()
        revisions = "".join(f'<option value="../{a["release"]}-{a["revision"]}/"{" selected" if a is app else ""}>{html.escape(a["release"] + "-" + a["revision"])}</option>' for a in family)
        choices = '<option value="" hidden disabled>Choose a base</option>' + "".join(f'<option value="{o["id"]}"{" selected" if o["id"] == base["id"] else ""}>{html.escape(o["title"])}</option>' for o in offers)
        ports = {i["port_variable"] for i in app["interfaces"]}  # shown in every address and forwarded: never a secret
        rows = "".join(
            f'<tr><th><label for="s-{k}">{k}</label></th><td><input id="s-{k}" data-key="{k}" value="{html.escape(v, quote=True)}" autocomplete="off" spellcheck="false"></td>'
            + (f'<td><label><input type="checkbox" data-secret="{k}"> secret</label></td>' if k not in ports else "<td>port of an interface</td>")
            + f'<td><button type="button" data-reset="{k}">Default</button></td></tr>'
            for k, v in app["settings"].items())
        settings_text = """<p>The values are the defaults of this revision's <code>.env.example</code>. Change one and it is added to the command; set it back and it is removed.</p>
<p>The defaults need no credential. Never type a credential here. Tick <em>secret</em> for a setting whose value would be one: its field is cleared and takes no input, and the command carries only its name. The VM gets no line for that setting, not even this default, so you set the value yourself inside the VM over SSH; the application guide has the steps. A setting that holds the port of an interface cannot be marked. Neither this page nor utm-cli stores or delivers a secret.</p>""" if rows else "<p>This revision has no settings.</p>"
        files = "".join(f'<h3>{html.escape(name)}</h3><p>SHA-256 <code>{app["hashes"][name]}</code></p><pre>{html.escape((folder / name).read_text())}</pre>' for name in app["files"])
        inputs = "".join(f"<li><code>{html.escape(p)}</code></li>" for p in app["pins"])
        shared = " The same recipe serves Ubuntu and Debian; each base is tested on its own." if app["os"] == "linux" else ""
        checks = [i for i in app["interfaces"] if "check" in i]
        checked = "" if not checks else (" From utm-cli " + CHECK_CLI_VERSION + " on, <code>start</code> also asks " + " and ".join(f'<code>{html.escape(i["path"] + i["check"])}</code>' for i in checks)
                                         + " and reports " + ("that interface" if len(checks) == 1 else "those interfaces") + " as verified when the answer is a success; an earlier version starts the same VM without that check.")
        embedded = json.dumps(data).replace("</", "<\\/")  # outside the f-string: Python 3.11 allows no backslash inside one
        body = f"""
<p><a href="../../../../">All virtual machines and applications</a></p>
<h1>{html.escape(app["name"])} for {platform["title"]}</h1>
<p>{html.escape(summary(guide))}</p>
<p>{link(blob + f"apps/{app['os']}/{app['name']}/README.md", "Application guide")} · {link(tree + app["path"], "Recipe")} · <a href="parameters.json">parameters.json</a></p>
<h2>Create this VM</h2>
<table>
<tr><th><label for="revision">Revision</label></th><td><select id="revision">{revisions}</select></td></tr>
<tr><th><label for="base">Base</label></th><td><select id="base">{choices}</select></td></tr>
<tr><th><label for="name">VM name</label></th><td><input id="name" value="{data["name"]}" autocomplete="off" spellcheck="false"></td></tr>
<tr><th><label for="output">Folder for bases you build</label></th><td><input id="output" value="{OUTPUT}" autocomplete="off" spellcheck="false"></td></tr>
</table>
<p>The page starts with a base this revision was tested on, or else with the first base that can run it. A base that you choose stays chosen.{shared}</p>
<p id="rejected" role="alert"></p>
<h3>Base</h3>
<p id="evidence" role="status"></p>
<p><a id="results" hidden></a></p>
<div id="downloads" hidden>
<p><a class="open" id="open" hidden></a></p>
<p>Or download <a id="zip" hidden></a> (<span id="size"></span>), SHA-256 <code id="digest"></code>, and see the <a id="manifest" hidden></a>. These two are for use by hand with stock UTM, as {link(blob + "docs/walkthrough.md", "the walkthrough")} shows: do not start the imported VM. <code>utm-cli create</code> needs neither: it downloads and verifies the same archive itself.</p>
<p><label><input type="checkbox" id="own"> Use a base that I built on this Mac instead of the download</label></p>
</div>
<p id="nodownload"></p>
<h4>Build yourself</h4>
<pre id="build"></pre>
<p><button type="button" id="copybuild">Copy</button> <span id="built" role="status"></span></p>
<p><span id="buildnote"></span> <a id="buildguide" hidden></a></p>
<p>The build needs utm-cli {CLI_VERSION} or later and no checkout of any repository: it reads this base's pins from the catalog commit in the command.</p>
<h3>Settings</h3>
{settings_text}
<table id="settings">{rows}</table>
<h3>Command</h3>
<pre id="command"></pre>
<p><button type="button" id="copy">Copy</button> <span id="copied" role="status"></span></p>
<p id="overrides"></p>
<p id="secrets" role="status"></p>
<ul id="addresses"></ul>
<p>Needs utm-cli {app.get("cli", CLI_VERSION)} or later: {link(CLI_INSTALL, "install utm-cli")}.{checked} The first command makes the VM; only if that succeeds does the second start it, let the application fetch what it needs and print the addresses. A name that is already taken stops the line at the first command. The disk belongs to the VM: removing or replacing the VM deletes it, downloaded models included.</p>
<h2>Recipe</h2>
<p>Catalog commit <code>{commit}</code>, path <code>{html.escape(app["path"])}</code>, run by {html.escape(app["runtime"])}.</p>
{files}
<h2>Build inputs</h2>
<ul>{inputs}</ul>
<p>Reference base {link(f"../../../../#{base['id']}", base["id"])}{"" if base["tested_with_this_application"] else " (this revision has no published test on it yet)"}; its own build inputs are on that page and in <a href="parameters.json">parameters.json</a>, apart from the application's. parameters.json always names this one base, whatever is selected above.</p>
<h2>Application guide</h2>
<pre class="guide">{html.escape(guide)}</pre>
<script type="application/json" id="data">{embedded}</script>
<script>
{GENERATOR}
</script>
"""
        return SUBPAGE.replace("<!--title-->", html.escape(f"{app['name']} {app['release']}-{app['revision']} for {platform['title']}")).replace("<!--body-->", body), parameters

    def site(self, assets_of):
        """The files of the site by path, and the releases that could not be offered. `assets_of` returns the assets of a
        tag, or None."""
        bases, apps, _ = self.check()
        current, _ = self.tested(bases, apps)
        commit, problems, releases = self.git("rev-parse", "HEAD").strip(), [], {}
        for base in bases:
            if base["os"] in DOWNLOADS:  # no other base is looked up: a release of it, matching or not, is never offered
                release, problem = self.release(base, assets_of(base["id"]))
                problems += [problem] if problem else []
                if release:
                    releases[base["id"]] = release
        files, listing = {}, []
        for app in apps:
            family = [a for a in apps if (a["os"], a["name"]) == (app["os"], app["name"])]
            page, parameters = self.app_page(app, family, bases, commit, current, releases)
            files[app["path"] + "/index.html"] = page
            files[app["path"] + "/parameters.json"] = json.dumps(parameters, indent=2) + "\n"
            guide = (self.root / f"apps/{app['os']}/{app['name']}/README.md").read_text()
            guests = ", ".join(dict.fromkeys(SYSTEMS[b["os"]]["title"] for b in eligible(app, bases)))
            listing.append(f'<tr><td>{html.escape(app["name"])}</td><td>{guests}</td><td>{html.escape(app["release"] + "-" + app["revision"])}</td>'
                           f'<td>{html.escape(summary(guide))}</td><td><a href="{app["path"]}/">Recipe and command</a></td><td><a href="{app["path"]}/parameters.json">parameters.json</a></td></tr>')
        sections = ['<h2 id="applications">Applications</h2>\n<p>Choose an application to get the command that creates its VM. A VM without an application: '
                    '<code>utm-cli create &lt;name&gt; --base &lt;base&gt;</code> with one of the bases below.</p>\n'
                    '<table class="list"><tr><th>Application</th><th>Guest</th><th>Revision</th><th>What it is</th><th></th><th></th></tr>\n' + "\n".join(listing) + "\n</table>"]
        sections += [self.base_section(base, apps, commit, current, releases.get(base["id"])) for base in bases]
        files["index.html"] = PAGE.replace("<!--bases-->", "\n".join(sections))
        return files, problems

    def base_section(self, base, apps, commit, current, release):
        """One base on the first page: its pins, the command that builds it, what was tested on it and, for a Linux
        base that may be downloaded and has a verified release, its download. Every other base has local instructions only."""
        blob = f"{REPOSITORY}/blob/{commit}/"
        rules, source, document, tag = SYSTEMS[base["os"]], base["source"], base["input"], base["id"]
        digest, results = rules["digest"], self.root / f"docs/results/{tag}.md"
        out = [f'<h2 id="{tag}">{title(base)}</h2>']
        if base["platform"] == "macos":
            tools, workspace = base["pins"]["tools"], base["pins"]["workspace"]
            out.append("<p>Built on your own Mac from Apple's restore image. There is no download of this VM: Apple's licence does not allow a macOS image to be passed on.</p>")
            rows = [("macOS", f'{html.escape(base["version"])}, build <code>{html.escape(source["build"])}</code>, ARM64. Apple\'s own restore image, '
                              f'SHA-256 <code>{source["sha256"]}</code>; the builder fetches it from Apple'),
                    ("Contains", f'The macOS desktop, SSH, mise {html.escape(tools["mise"]["version"])}, uv {html.escape(tools["uv"]["version"])}, the Metal capability shim and '
                                 f'JupyterLab {html.escape(workspace["jupyterlab"])}, which is off until you enable it; Screen Sharing is switched on per VM')]
            build = " Add <code>--automate-consent</code> to authorize the build to switch Screen Sharing on for you, or <code>--no-screen-sharing</code> to leave that step out."
        else:
            if release:
                out += [f'<p><a class="open" href="utm://downloadVM?url={urllib.parse.quote(release["url"], safe="")}">Open in UTM</a></p>',
                        f'<p>Do not start the imported VM. Continue with {link(blob + "docs/walkthrough.md", "the walkthrough")}: it is the template that you clone.</p>',
                        f'<p>If nothing happens, or to check the file first: download {link(release["url"], release["file"])} ({release["size"] / 1e9:.1f} GB), '
                        f'unpack it and double-click the VM inside. Its SHA-256 is <code>{release["sha256"]}</code>. '
                        f'See also the {link(release["manifest"], "release manifest")}.</p>']
            elif base["os"] in DOWNLOADS:
                out.append("<p>No verified download of this revision is published for these inputs. You can build it yourself with the command below.</p>")
            else:
                out.append("<p>This VM is not offered as a download. Build it yourself with the command below.</p>")
            rows = [(f'{rules["title"]} image', f'{link(source["url"], ("serial " if base["os"] == "ubuntu" else "build ") + source["build"])}, '
                                                f'SHA-{digest[3:]} <code>{source[digest]}</code>')]
            build = ""
        rows.append(("Build recipe", f'{link(blob + document["path"], document["name"])}, SHA-256 <code>{document["sha256"]}</code>'))
        if release:
            rows.append(("Built", f'{html.escape(release["built"])} with {link("https://github.com/romancone/utm-cli/commit/" + release["builder"], "utm-cli " + release["builder"][:7])}'))
        tested = evidence(current, base, None, release)
        rows += [("Build yourself", f'<pre>utm-cli build --base {tag} \\\n  --catalog-commit {commit} \\\n  --output {OUTPUT}/{tag}</pre>'
                                    f'With utm-cli {CLI_VERSION} or later ({link(CLI_INSTALL, "install")}) and no checkout of any repository.{build} '
                                    f'Then <code>utm-cli create &lt;name&gt; --base {OUTPUT}/{tag}/{tag}.utm</code> makes a VM from your build. {link(blob + rules["guide"], "Build guide")}'),
                 ("Tested", link(blob + tested, "Results") if tested else
                            "Not tested with these inputs yet. " + link(blob + self.rel(results), "Results of an earlier build under this name") if results.is_file() else "Not tested yet")]
        for app in (a for a in apps if a["os"] == base["platform"]):
            note = "tested on this VM" if recorded(current, base, app, release) else "not tested on this VM"
            pins = "; ".join(f"<code>{html.escape(p)}</code>" for p in app["pins"])
            backend = f' {html.escape(app["backend"])}.' if "backend" in app else ""
            rows.append(("Optional", f'<a href="{app["path"]}/#base={tag}">{html.escape(app["name"] + " " + app["release"] + "-" + app["revision"])}</a> ({", ".join(app["files"])}), {note}.{backend} Pins: {pins}'))
        return "\n".join([*out, "<table>", *(f"<tr><th>{name}</th><td>{value}</td></tr>" for name, value in rows), "</table>"])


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
    """Canonical serials newer than the newest pin of each Ubuntu release, and an error if a pinned image changed."""
    newest, new = {}, []
    for key, pin in repo.sources("ubuntu").items():
        release = key.split("-")[1]
        versions = stream["products"][f"com.ubuntu.cloud:server:{release}:arm64"]["versions"]
        listed = versions.get(pin["build"])
        need(listed is None or listed["items"]["disk1.img"]["sha256"] == pin["sha256"], f"{key}: Canonical now lists another SHA-256 for serial {pin['build']}")
        newest[release] = max(newest.get(release, pin["build"]), pin["build"], key=version_key)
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
    commands.add_parser("check").add_argument("--against", metavar="<ref>", help="the commit a change is going into: once the freeze is in force, nothing that exists there may change")
    commands.add_parser("upstream")
    p = commands.add_parser("site")
    p.add_argument("folder", help="new or existing folder for the pages; keep it outside the repository")
    p.add_argument("--assets", help="folder with a release's ZIP and public manifest; nothing is fetched, and a release that does not match is an error")
    args = parser.parse_args()
    repo = Repo(args.root)
    if args.command == "check":
        bases, apps, frozen = repo.check(args.against)
        current, earlier = repo.tested(bases, apps)
        phase = "" if frozen is None else (f"; the freeze is in force and nothing that exists in {args.against} changed" if frozen
                                           else f"; the freeze is not in force, so nothing in {args.against} is frozen")
        print(f"ok  {len(bases)} bases, {len(apps)} application revisions, {len(current)} test records for the current inputs and {len(earlier)} for earlier ones{phase}")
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
        # A release that is being prepared from local files must match. A published one that no longer matches the
        # recipe is reported and simply not offered: before the freeze a recipe may move on from a development release.
        need(not (problems and args.assets), "; ".join(problems))
        for problem in problems:
            print(f"warning: {problem}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except CatalogError as error:
        sys.exit(f"error: {error}")
