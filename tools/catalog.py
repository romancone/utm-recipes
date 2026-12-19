#!/usr/bin/env python3
"""catalog.py: build and check the static catalog. Python 3 standard library only.

  catalog.py build   [--root DIR]            write catalog.json from the version directories and lifecycle.json
  catalog.py check   [--root DIR]            validate metadata, paths, frozen files, links, private references
  catalog.py freeze  [--root DIR]            record new version directories in frozen.lock (never changes an entry)
  catalog.py list    [--root DIR] [--use-case U]
  catalog.py resolve [--root DIR] [--config FILE] ID [--guest G] [--version V] [--channel recommended|latest]

A version directory is recipes/<id>/<guest>/<release>-r<revision>/ and holds one author-maintained metadata
file, recipe.yaml. Lifecycle decisions (recommended, legacy, withdrawn, unverified) live in lifecycle.json, outside the
version directories, so a decision never changes a frozen file.
"""
import argparse, hashlib, json, os, re, sys

FIELDS = ["schema_version", "id", "use_cases", "guest", "arch", "compute", "release", "revision"]
USE_CASES = ["ai-agents", "ai-ml-frameworks", "apple-development", "batch-data-processing", "fine-tuning",
             "gpu-programming", "graphics-rendering", "image-video-generation", "speech-transcription",
             "text-generation", "virtual-computing"]
USER_OWNED = ["settings", "models", "env", "onstart"]      # client configuration keys that never enter the catalog


class Bad(Exception):
    pass


def parse_recipe(path):
    """recipe.yaml uses a small subset of YAML: 'key: value' lines, quoted or bare scalars, [a, b] lists."""
    out = {}
    for n, line in enumerate(open(path, encoding="utf-8").read().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.fullmatch(r"([a-z_]+): (.+)", line)
        if not m:
            raise Bad(f"{path}:{n}: expected 'key: value'")
        k, v = m.group(1), m.group(2).strip()
        if k in out:
            raise Bad(f"{path}:{n}: {k} given twice")
        if v.startswith("["):
            if not v.endswith("]"):
                raise Bad(f"{path}:{n}: list not closed")
            out[k] = [x.strip().strip('"') for x in v[1:-1].split(",") if x.strip()]
        elif re.fullmatch(r"\d+", v):
            out[k] = int(v)
        else:
            out[k] = v.strip('"')
    return out


def tree_hash(d):
    """sha256 per file of a version directory, by relative path."""
    files = {}
    for base, dirs, names in os.walk(d):
        dirs.sort()
        for name in sorted(names):
            p = os.path.join(base, name)
            if os.path.islink(p):
                raise Bad(f"{p}: links are not allowed in a version directory")
            files[os.path.relpath(p, d).replace(os.sep, "/")] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return files


def digest(files):
    return hashlib.sha256("".join(f"{h}  {p}\n" for p, h in sorted(files.items())).encode()).hexdigest()


def vkey(release):
    return [int(x) if x.isdigit() else x for x in re.split(r"[.\-]", release.lstrip("v"))]


def load(root):
    """Returns (versions, lifecycle, errors). versions: list of dicts, one per version directory."""
    errors, versions = [], []
    rdir = os.path.join(root, "recipes")
    lifecycle = json.load(open(os.path.join(root, "lifecycle.json"), encoding="utf-8"))
    for app in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        adir = os.path.join(rdir, app)
        if not os.path.isdir(adir):
            continue
        for guest in sorted(os.listdir(adir)):
            gdir = os.path.join(adir, guest)
            if not os.path.isdir(gdir):
                continue
            for ver in sorted(os.listdir(gdir)):
                vdir = os.path.join(gdir, ver)
                if not os.path.isdir(vdir):
                    continue
                rel = f"recipes/{app}/{guest}/{ver}"
                try:
                    r = parse_recipe(os.path.join(vdir, "recipe.yaml"))
                except (Bad, OSError) as e:
                    errors.append(f"{rel}: {e}")
                    continue
                if list(r) != FIELDS:
                    errors.append(f"{rel}/recipe.yaml: fields must be exactly {', '.join(FIELDS)}, in this order")
                    continue
                if r["schema_version"] != 1:
                    errors.append(f"{rel}: unknown schema_version")
                if r["id"] != app or r["guest"] != guest:
                    errors.append(f"{rel}: id and guest must match the path")
                if not isinstance(r["revision"], int) or r["revision"] < 1 or f'{r["release"]}-r{r["revision"]}' != ver:
                    errors.append(f"{rel}: the directory name must be <release>-r<revision>")
                if not isinstance(r["use_cases"], list) or not r["use_cases"] or len(set(r["use_cases"])) != len(r["use_cases"]):
                    errors.append(f"{rel}: use_cases must be a list without repeats")
                else:
                    for u in r["use_cases"]:
                        if u not in USE_CASES:
                            errors.append(f"{rel}: unknown use case {u}")
                if r["arch"] != "arm64":
                    errors.append(f"{rel}: arch must be arm64")
                for f in ("setup.sh", "verify.sh"):
                    if not os.path.isfile(os.path.join(vdir, f)):
                        errors.append(f"{rel}: {f} is missing")
                try:
                    r.update(path=rel, version=ver, files=tree_hash(vdir))
                except Bad as e:
                    errors.append(str(e))
                    continue
                versions.append(r)
    # revisions of one release start at 1 and have no gaps
    seen = {}
    for v in versions:
        seen.setdefault((v["id"], v["guest"], v["release"]), []).append(v["revision"])
    for (a, g, rel), revs in sorted(seen.items()):
        if sorted(revs) != list(range(1, len(revs) + 1)):
            errors.append(f"recipes/{a}/{g}: revisions of {rel} must be r1..r{len(revs)} without gaps, found {sorted(revs)}")
    return versions, lifecycle, errors


def build(root):
    versions, lc, errors = load(root)
    apps = {}
    for v in versions:
        apps.setdefault(v["id"], {}).setdefault(v["guest"], []).append(v)
    recipes = []
    for app in sorted(apps):
        meta = lc.get("apps", {}).get(app)
        if meta is None:
            errors.append(f"lifecycle.json: no entry for {app}")
            meta = {}
        guests, ucs = [], []
        for guest in sorted(apps[app]):
            vs = sorted(apps[app][guest], key=lambda v: (vkey(v["release"]), v["revision"]))
            g = meta.get("guests", {}).get(guest, {})
            status = {v["version"]: "active" for v in vs}
            for name in g.get("legacy", []):
                status[name] = "legacy" if name in status else errors.append(f"lifecycle.json: {app}/{guest}: legacy {name} does not exist")
            withdrawn = g.get("withdrawn", {})
            for name in withdrawn:
                status[name] = "withdrawn" if name in status else errors.append(f"lifecycle.json: {app}/{guest}: withdrawn {name} does not exist")
            for name in g.get("unverified", []):
                status[name] = "unverified" if name in status else errors.append(f"lifecycle.json: {app}/{guest}: unverified {name} does not exist")
            launchable = [v["version"] for v in vs if status[v["version"]] not in ("withdrawn", "unverified")]
            rec = g.get("recommended")
            if rec is not None and (rec not in status or status[rec] != "active"):
                errors.append(f"lifecycle.json: {app}/{guest}: recommended {rec} must be an existing active version")
            if len({(v["arch"], v["compute"]) for v in vs}) != 1:
                errors.append(f"recipes/{app}/{guest}: arch and compute differ between versions")
            out = []
            for v in vs:
                e = {"version": v["version"], "release": v["release"], "revision": v["revision"], "status": status[v["version"]],
                     "path": v["path"], "artifact": f'{app}-{guest}-{v["version"]}.utm', "use_cases": v["use_cases"],
                     "inputs_sha256": digest(v["files"])}
                if e["status"] == "withdrawn":
                    e["withdrawn_reason"] = withdrawn[v["version"]]
                out.append(e)
                ucs += [u for u in v["use_cases"] if u not in ucs]
            guests.append({"guest": guest, "arch": vs[-1]["arch"], "compute": vs[-1]["compute"],
                           "latest": launchable[-1] if launchable else None, "recommended": rec, "versions": out})
        recipes.append({"id": app, "display_name": meta.get("display_name", app), "use_cases": sorted(ucs), "guests": guests})
    for app in lc.get("apps", {}):
        if app not in apps:
            errors.append(f"lifecycle.json: {app} has no version directory")
    by_uc = {}
    for r in recipes:
        for u in r["use_cases"]:
            by_uc.setdefault(u, []).append(r["id"])
    cat = {"schema_version": 1, "use_cases": {u: by_uc[u] for u in sorted(by_uc)}, "recipes": recipes}
    return cat, versions, errors


def dump(cat):
    return (json.dumps(cat, indent=2, sort_keys=True, ensure_ascii=True) + "\n").encode()


PRIVATE = [(r"/Users/(?![$<{\"'])[^\s/]|/home/[a-z]", "home directory path"),
           (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}", "e-mail address"), (r"BEGIN [A-Z ]*PRIVATE KEY", "private key"),
           (r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|hf_[A-Za-z0-9]{20,}", "access token"),
           (r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?!10\.0\.2\.\d{1,3}\b)(?!\d{1,3}\.\d{1,3}\.0\.0/\d)\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", "network address"),
           (r"\b([0-9a-f]{2}:){5}[0-9a-f]{2}\b", "hardware address"), (r"ssh-(ed25519|rsa) AAAA", "SSH key")]
ALLOW = [r"noreply@", r"git@github\.com", r"@ADMIN_PUBLIC_KEY@", r"llama@127\.0\.0\.1", r'"\$U@\$ip"', r"/home/llama\b", r"getty@tty1", r'"/Users/\$u"', r"/Users/(llama|imagesetup)\b"]


def private_names():
    """Names a maintainer never wants in the tree, such as a private repository or a working name. None is built in:
    set CATALOG_PRIVATE_NAMES to a '|'-separated list of literal names, in a local shell or as a CI secret."""
    names = [re.escape(n.strip()) for n in os.environ.get("CATALOG_PRIVATE_NAMES", "").split("|") if n.strip()]
    return [("|".join(names), "private repository or working name")] if names else []


def check(root):
    cat, versions, errors = build(root)
    extra = private_names()
    # frozen files
    lock_path = os.path.join(root, "frozen.lock")
    lock = json.load(open(lock_path, encoding="utf-8")) if os.path.exists(lock_path) else {}
    have = {v["path"]: v["files"] for v in versions}
    for path, files in sorted(lock.items()):
        if path not in have:
            errors.append(f"{path}: a frozen version directory was removed or renamed")
        elif have[path] != files:
            changed = sorted(set(f for f in set(files) | set(have[path]) if files.get(f) != have[path].get(f)))
            errors.append(f"{path}: frozen files changed ({', '.join(changed)}); copy the directory to a new revision instead")
    unverified = {v["path"] for r in cat["recipes"] for g in r["guests"] for v in g["versions"] if v["status"] == "unverified"}
    for path in sorted(have):
        if path in unverified and path in lock:
            errors.append(f"{path}: an unverified version must not be frozen; freeze it when an image built from it has passed")
        if path not in lock and path not in unverified:
            errors.append(f"{path}: not recorded in frozen.lock (run: tools/catalog.py freeze)")
    # generated index is current
    cpath = os.path.join(root, "catalog.json")
    if not os.path.exists(cpath) or open(cpath, "rb").read() != dump(cat):
        errors.append("catalog.json is not current (run: tools/catalog.py build)")
    # links: every relative Markdown link resolves; every version directory is linked from both READMEs
    linked = {}
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in (".git", "fixtures"))
        for name in sorted(names):
            if not name.endswith(".md"):
                continue
            p = os.path.join(base, name)
            for target in re.findall(r"\]\(([^)\s]+)\)", open(p, encoding="utf-8").read()):
                if re.match(r"[a-z]+:|#", target):
                    continue
                t = os.path.normpath(os.path.join(base, target.split("#")[0]))
                if not os.path.exists(t):
                    errors.append(f"{os.path.relpath(p, root)}: link does not resolve: {target}")
                linked.setdefault(os.path.relpath(p, root), set()).add(os.path.relpath(t, root).replace(os.sep, "/"))
    for v in versions:
        for readme in ("README.md", f'recipes/{v["id"]}/README.md'):
            if v["path"] not in linked.get(readme, set()):
                errors.append(f'{readme}: no link to {v["path"]}')
    # private references and credentials anywhere in the tree
    for base, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        for name in sorted(names):
            p = os.path.join(base, name)
            try:
                text = open(p, encoding="utf-8").read()
            except UnicodeDecodeError:
                errors.append(f"{os.path.relpath(p, root)}: binary file")
                continue
            if os.path.relpath(p, root) in (os.path.join("tools", "catalog.py"), os.path.join("tests", "run.sh")):
                continue                                     # these two hold the patterns and the test strings themselves
            for n, line in enumerate(text.splitlines(), 1):
                for rx, what in PRIVATE + extra:
                    m = re.search(rx, line)
                    if m and not any(re.search(a, line) for a in ALLOW):
                        errors.append(f"{os.path.relpath(p, root)}:{n}: {what}")
    return errors


def resolve(root, app, guest=None, version=None, channel="recommended", config=None):
    """Resolve the guest and version before anything is provisioned. Returns (exit code, dict)."""
    cat, _, errors = build(root)
    if errors:
        return 1, {"error": "the catalog is not valid"}
    config = config or {}
    ignored = sorted(k for k in config if k in USER_OWNED)       # user-owned: never read, never copied to the output
    guest = guest or config.get("guest")
    version = version or config.get("version")
    r = next((r for r in cat["recipes"] if r["id"] == app), None)
    if r is None:
        return 1, {"error": f"{app} is not in the catalog"}
    if guest is None:
        return 2, {"select_guest": [g["guest"] for g in r["guests"]], "ignored_user_keys": ignored}
    g = next((g for g in r["guests"] if g["guest"] == guest), None)
    if g is None:
        return 1, {"error": f"{app} has no guest {guest}", "select_guest": [g["guest"] for g in r["guests"]]}
    version = version or g[channel] or g["latest"]
    if version is None:
        return 4, {"error": f"{app}/{guest} has no verified version yet: no image was built and checked. Nothing can be launched."}
    v = next((v for v in g["versions"] if v["version"] == version), None)
    if v is None:
        return 1, {"error": f"{app}/{guest} has no version {version}"}
    if v["status"] == "withdrawn":
        return 3, {"error": f'{version} is withdrawn: {v["withdrawn_reason"]}. It cannot be launched. Current: {g["recommended"] or g["latest"]}'}
    if v["status"] == "unverified":
        return 4, {"error": f'{version} is not verified: no image was built and checked from it. It cannot be launched. Current: {g["recommended"] or g["latest"]}'}
    out = {"id": app, "guest": guest, "version": version, "path": v["path"], "artifact": v["artifact"], "compute": g["compute"],
           "status": v["status"], "ignored_user_keys": ignored,
           "readiness": {"guest": f'{v["path"]}/verify.sh --guest-only exits 0', "workload": f'{v["path"]}/verify.sh exits 0 after the user supplied a model'}}
    if v["status"] == "legacy":
        out["notice"] = f'{version} is legacy; the selection is kept. Current: {g["recommended"] or g["latest"]}'
    return 0, out


def main():
    # Subcommands, each with its own options: a single parser with an optional positional is parsed differently by
    # Python 3.9 to 3.11 ("resolve --config f.json llama.cpp" was rejected there).
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command")
    for name in ("build", "check", "freeze"):
        sub.add_parser(name, parents=[common])
    sp = sub.add_parser("list", parents=[common])
    sp.add_argument("--use-case")
    sp = sub.add_parser("resolve", parents=[common])
    sp.add_argument("id")
    sp.add_argument("--guest")
    sp.add_argument("--version")
    sp.add_argument("--config")
    sp.add_argument("--channel", choices=["recommended", "latest"], default="recommended")
    a = ap.parse_args()
    if a.command is None:
        ap.print_usage(sys.stderr)
        return 2
    root = os.path.normpath(a.root)
    if a.command == "build":
        cat, _, errors = build(root)
        if errors:
            print("\n".join(errors), file=sys.stderr); return 1
        open(os.path.join(root, "catalog.json"), "wb").write(dump(cat)); return 0
    if a.command == "check":
        errors = check(root)
        print("\n".join(errors) if errors else "ok"); return 1 if errors else 0
    if a.command == "freeze":
        cat, versions, errors = build(root)
        if errors:
            print("\n".join(errors), file=sys.stderr); return 1
        skip = {v["path"] for r in cat["recipes"] for g in r["guests"] for v in g["versions"] if v["status"] == "unverified"}
        versions = [v for v in versions if v["path"] not in skip]
        p = os.path.join(root, "frozen.lock")
        lock = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        for v in versions:
            if v["path"] not in lock:
                lock[v["path"]] = v["files"]; print("frozen:", v["path"])
        open(p, "w", encoding="utf-8").write(json.dumps(lock, indent=2, sort_keys=True) + "\n"); return 0
    if a.command == "list":
        cat, _, errors = build(root)
        if errors:
            print("\n".join(errors), file=sys.stderr); return 1
        for r in cat["recipes"]:
            for g in r["guests"]:
                for v in g["versions"]:
                    if a.use_case and a.use_case not in v["use_cases"]:
                        continue
                    marks = [m for m in ("latest", "recommended") if g[m] == v["version"]] + ([v["status"]] if v["status"] != "active" else [])
                    print(f'{r["id"]}\t{g["guest"]}\t{g["compute"]}\t{v["version"]}\t{",".join(marks)}\t{v["path"]}')
        return 0
    cfg = json.load(open(a.config, encoding="utf-8")) if a.config else {}
    code, out = resolve(root, a.id, a.guest, a.version, a.channel, cfg)
    print(json.dumps(out, indent=2, sort_keys=True)); return code


if __name__ == "__main__":
    sys.exit(main())
