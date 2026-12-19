#!/bin/sh
# tests/run.sh: offline checks for the catalog tools. No VM is started and nothing is downloaded.
# The fixture applications (vLLM, ComfyUI, PyTorch) exist only under tests/fixtures: they test the catalog
# mechanics and say nothing about compatibility.
set -u
# Nothing is written into the tree: temporary files go to a temporary folder and Python keeps no bytecode cache.
export PYTHONDONTWRITEBYTECODE=1
# PYTHON chooses the interpreter for the catalog tool (default python3), for example PYTHON=/usr/bin/python3.
here="$(cd "$(dirname "$0")" && pwd)"; root="$(cd "$here/.." && pwd)"; PY="${PYTHON:-python3}"; cat="$PY $root/tools/catalog.py"
T=$(mktemp -d) || exit 1; trap 'rm -rf "$T"' EXIT
pass=0; failn=0
ok() { pass=$((pass+1)); echo "ok   $1"; }; no() { failn=$((failn+1)); echo "FAIL $1"; }
t() { n=$1; shift; if "$@" >/dev/null 2>&1; then ok "$n"; else no "$n"; fi; }
f() { n=$1; shift; if "$@" >/dev/null 2>&1; then no "$n"; else ok "$n"; fi; }      # expect failure
is() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1 (got '$2', want '$3')"; fi; }
fresh() { rm -rf "$T/$1"; cp -R "$here/fixtures/catalog" "$T/$1"; $cat freeze --root "$T/$1" >/dev/null; $cat build --root "$T/$1"; }

echo "# the real catalog"
# The real catalog is in one of two states: r2 still unverified (nothing can be selected), or r2 verified and current.
if $cat list --root "$root" | grep -q 'v1.1.1-r2.*unverified'; then SEL=4; else SEL=0; fi
t "check passes on the standalone tree" $cat check --root "$root"
for s in sh dash bash; do command -v $s >/dev/null || continue; for x in "$root"/recipes/*/*/*/*.sh "$root"/tests/run.sh; do $s -n "$x" || no "syntax $s $x"; done; done; ok "shell scripts parse"
is "the catalog lists llama.cpp only" "$($PY -c 'import json,sys; print(",".join(r["id"] for r in json.load(open(sys.argv[1]))["recipes"]))' "$root/catalog.json")" llama.cpp
f "no fixture application in the real catalog" grep -q -i -E '"(vllm|comfyui|pytorch)"' "$root/catalog.json"
is "filter text-generation lists both guests" "$($cat list --root "$root" --use-case text-generation | cut -f1,2 | sort -u | tr '\t\n' ' ;')" "llama.cpp macos-27;llama.cpp ubuntu-26.04;"
for g in macos-27 ubuntu-26.04; do
  $cat resolve --root "$root" llama.cpp --guest $g --version v1.1.1-r1 > "$T/out"; is "$g: withdrawn r1 cannot be selected (exit 3)" $? 3
  t "$g: the refusal gives the reason" grep -q "v1.1.1-r1 is withdrawn: " "$T/out"
  $cat resolve --root "$root" llama.cpp --guest $g > "$T/out"; rc=$?
  # r2 is either still unverified (no version can be selected) or verified and then the one that is chosen
  if $cat list --root "$root" | grep "$g" | grep -q 'v1.1.1-r2.*unverified'; then
    is "$g: while r2 is unverified nothing is selected by default, and never r1" "$rc $(grep -c '"version": "v1.1.1-r1"' "$T/out")" "4 0"
    f "$g: an unverified r2 is not frozen" grep -q "recipes/llama.cpp/$g/v1.1.1-r2" "$root/frozen.lock"
  else
    [ $g = macos-27 ] && want=v1.1.1-r5 || want=v1.1.1-r4
    t "$g: the verified $want is chosen by default" sh -c "[ $rc = 0 ] && grep -q '\"version\": \"$want\"' '$T/out'"
    t "$g: a verified r2 is frozen" grep -q "recipes/llama.cpp/$g/v1.1.1-r2" "$root/frozen.lock"
  fi
done
is "r1 is never latest or recommended" "$($cat list --root "$root" | grep 'v1.1.1-r1' | cut -f5 | sort -u | tr '\n' ' ')" "withdrawn "
t "frozen.lock still holds both r1 folders" sh -c "grep -c 'v1.1.1-r1\"' '$root/frozen.lock' | grep -qx 2"
t "r1 folders are byte-identical to the lock" $cat check --root "$root"
echo "# argument parsing (the forms that Python 3.9 to 3.11 rejected with one parser)"
echo '{}' > "$T/e.json"
$cat resolve --root "$root" --config "$T/e.json" llama.cpp >/dev/null 2>&1; is "options before the application ID" $? 2
$cat resolve llama.cpp --root "$root" --config "$T/e.json" >/dev/null 2>&1; is "options after the application ID" $? 2
$cat resolve --root "$root" llama.cpp --guest ubuntu-26.04 --channel latest >/dev/null 2>&1; is "ID between options" $? $SEL
$cat list --use-case text-generation --root "$root" >/dev/null 2>&1; is "list with options in either order" $? 0
$cat >/dev/null 2>&1; is "no command: usage error, not a traceback" $? 2
$cat resolve --root "$root" >/dev/null 2>&1; is "resolve without an ID: usage error" $? 2
is "filter with no match lists nothing" "$($cat list --root "$root" --use-case speech-transcription | wc -l | tr -d ' ')" 0
for p in $($cat list --root "$root" | cut -f6); do t "direct link target exists: $p" test -f "$root/$p/recipe.yaml"; t "README links to $p" grep -q "($p/)" "$root/README.md"; done
cp -R "$root" "$T/copy"; rm -rf "$T/copy/.git"; $cat build --root "$T/copy"
t "catalog bytes identical when generated twice" cmp "$root/catalog.json" "$T/copy/catalog.json"
t "catalog has no timestamp, path of this machine or user name" sh -c "! grep -q -E '20[0-9]{2}-[0-9]{2}-[0-9]{2}|/Users/|$(id -un)' '$root/catalog.json'"

echo "# fixtures: filtering and categories"
fresh a; t "fixture catalog is valid" $cat check --root "$T/a"
is "filter text-generation" "$($cat list --root "$T/a" --use-case text-generation | cut -f1 | tr '\n' ' ')" "vllm "
is "filter image-video-generation" "$($cat list --root "$T/a" --use-case image-video-generation | cut -f1 | tr '\n' ' ')" "comfyui "
is "filter ai-ml-frameworks" "$($cat list --root "$T/a" --use-case ai-ml-frameworks | cut -f1 | tr '\n' ' ')" "pytorch "
# a recipe in more than one category: a new revision of the fixture adds a second use case
d="$T/a/recipes/pytorch/ubuntu-26.04"; cp -R "$d/v0.0.1-r1" "$d/v0.0.1-r2"
sed -i.bak -e 's/^revision: 1/revision: 2/' -e 's/^use_cases: .*/use_cases: [ai-ml-frameworks, fine-tuning]/' "$d/v0.0.1-r2/recipe.yaml"; rm "$d/v0.0.1-r2/recipe.yaml.bak"
echo "- [r2](ubuntu-26.04/v0.0.1-r2/)" >> "$T/a/recipes/pytorch/README.md"; echo "- [PyTorch r2](recipes/pytorch/ubuntu-26.04/v0.0.1-r2/)" >> "$T/a/README.md"
cp "$T/a/catalog.json" "$T/before.json"; $cat freeze --root "$T/a" >/dev/null; $cat build --root "$T/a"
t "new revision: catalog valid" $cat check --root "$T/a"
is "two categories: listed under fine-tuning" "$($cat list --root "$T/a" --use-case fine-tuning | cut -f1,4 | tr '\t\n' ' ;')" "pytorch v0.0.1-r2;"
is "two categories: still listed under ai-ml-frameworks, both revisions" "$($cat list --root "$T/a" --use-case ai-ml-frameworks | cut -f4 | tr '\n' ' ')" "v0.0.1-r1 v0.0.1-r2 "

echo "# an older version survives a new revision and a channel change"
t "r1 directory unchanged" diff -r "$here/fixtures/catalog/recipes/pytorch/ubuntu-26.04/v0.0.1-r1" "$d/v0.0.1-r1"
is "r1 still listed with the same link" "$($cat list --root "$T/a" | grep 'pytorch.*v0.0.1-r1' | cut -f6)" "recipes/pytorch/ubuntu-26.04/v0.0.1-r1"
is "latest moved to r2, recommended stayed on r1" "$($cat list --root "$T/a" | grep pytorch | cut -f4,5 | tr '\t\n' ' ;')" "v0.0.1-r1 recommended;v0.0.1-r2 latest;"
is "r1 inputs hash unchanged in the catalog" "$(grep -c "$(grep -A8 'pytorch-ubuntu-26.04-v0.0.1-r1.utm' "$T/before.json" | sed -n 's/.*inputs_sha256": "\(.*\)",/\1/p')" "$T/a/catalog.json")" 1
sed -i.bak 's/"pytorch": {"display_name": "PyTorch", "guests": {"ubuntu-26.04": {"recommended": "v0.0.1-r1", "legacy": \[\]/"pytorch": {"display_name": "PyTorch", "guests": {"ubuntu-26.04": {"recommended": "v0.0.1-r2", "legacy": ["v0.0.1-r1"]/' "$T/a/lifecycle.json"; rm "$T/a/lifecycle.json.bak"
$cat build --root "$T/a"; t "channel change: catalog valid, no frozen file touched" $cat check --root "$T/a"
is "channel change: r1 is legacy, r2 latest and recommended" "$($cat list --root "$T/a" | grep pytorch | cut -f4,5 | tr '\t\n' ' ;')" "v0.0.1-r1 legacy;v0.0.1-r2 latest,recommended;"
is "Latest and Recommended are per guest: vllm on the same guest is unchanged" "$($cat list --root "$T/a" | grep vllm | cut -f5)" "latest,recommended"
$cat resolve --root "$T/a" pytorch --guest ubuntu-26.04 --version v0.0.1-r1 > "$T/out"; is "legacy selection is preserved: exit 0" $? 0
t "legacy selection: notice names the current version" grep -q '"notice": "v0.0.1-r1 is legacy; the selection is kept. Current: v0.0.1-r2"' "$T/out"
$cat resolve --root "$T/a" pytorch --guest ubuntu-26.04 > "$T/out"; t "no pinned version: recommended is chosen" grep -q '"version": "v0.0.1-r2"' "$T/out"
sed -i.bak 's/"legacy": \["v0.0.1-r1"\], "withdrawn": {}/"legacy": [], "withdrawn": {"v0.0.1-r1": "test reason"}/' "$T/a/lifecycle.json"; rm "$T/a/lifecycle.json.bak"; $cat build --root "$T/a"
t "withdrawn: catalog valid, directory still present" sh -c "$cat check --root '$T/a' && test -f '$d/v0.0.1-r1/recipe.yaml'"
$cat resolve --root "$T/a" pytorch --guest ubuntu-26.04 --version v0.0.1-r1 > "$T/out"; is "withdrawn: no new launch (exit 3)" $? 3
t "withdrawn: the reason is explained" grep -q "withdrawn: test reason" "$T/out"
t "withdrawn: still listed, with its link" sh -c "$cat list --root '$T/a' | grep -q 'v0.0.1-r1.withdrawn.recipes/pytorch/ubuntu-26.04/v0.0.1-r1'"

echo "# guest resolution and user-owned settings"
echo '{}' > "$T/empty.json"; $cat resolve --root "$root" --config "$T/empty.json" llama.cpp > "$T/out"; is "empty client configuration: guest selection is offered (exit 2)" $? 2
t "empty client configuration: both guests offered" sh -c "tr '\n' ' ' < '$T/out' | grep -q 'macos-27.*ubuntu-26.04'"
echo '{"guest": "macos-27", "models": ["PRIVATE-MODEL"], "env": {"TOKEN": "PRIVATE-ENV"}, "onstart": "PRIVATE-SCRIPT", "settings": {"x": "PRIVATE-SETTING"}}' > "$T/cfg.json"
$cat resolve --root "$root" --config "$T/cfg.json" llama.cpp > "$T/out"; is "configuration with a guest is resolved before provisioning (exit $SEL)" $? $SEL
if [ $SEL = 0 ]; then t "resolved to the macOS version directory" grep -q '"path": "recipes/llama.cpp/macos-27/v1.1.1-r5"' "$T/out"
else t "while nothing is verified the answer says so and names no version directory" sh -c "grep -q 'no verified version yet' '$T/out' && ! grep -q '\"path\"' '$T/out'"; fi
f "user-owned values are not copied to the output" grep -q PRIVATE "$T/out"
if [ $SEL = 0 ]; then t "guest readiness and workload readiness are separate" sh -c "tr '\n' ' ' < '$T/out' | grep -q '\"guest\": .*--guest-only.*\"workload\": '"; fi
f "recipe metadata has no user-owned key" grep -q -E '^(models|env|onstart|settings):' "$root"/recipes/*/*/*/recipe.yaml
f "catalog output has no user-owned key" grep -q -E '"(models|env|onstart|settings)"' "$root/catalog.json"

echo "# rejected changes"
fresh b; echo "# changed" >> "$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1/setup.sh"; f "altered frozen file is rejected" $cat check --root "$T/b"
t "altered frozen file: the message says to make a new revision" sh -c "$cat check --root '$T/b' | grep -q 'frozen files changed (setup.sh); copy the directory to a new revision'"
fresh b; echo x > "$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1/extra.txt"; f "file added to a frozen version is rejected" $cat check --root "$T/b"
fresh b; rm -rf "$T/b/recipes/comfyui/macos-27/v0.0.1-r1"; f "removed version directory is rejected" $cat check --root "$T/b"
fresh b; sed -i.bak 's/^use_cases: .*/use_cases: [image-video-generation, text-generation]/' "$T/b/recipes/comfyui/macos-27/v0.0.1-r1/recipe.yaml"; rm "$T/b"/recipes/comfyui/macos-27/v0.0.1-r1/*.bak; f "changed metadata of a frozen version is rejected" $cat check --root "$T/b"
fresh b; sed -i.bak 's|(recipes/vllm/ubuntu-26.04/v0.0.1-r1/)|(recipes/vllm/ubuntu-26.04/v0.0.1-r9/)|' "$T/b/README.md"; f "invalid link is rejected" $cat check --root "$T/b"
fresh b; sed -i.bak '/vLLM/d' "$T/b/README.md"; f "version without a README link is rejected" $cat check --root "$T/b"
bad() { fresh b; d="$T/b/recipes/vllm/ubuntu-26.04"; "$@"; f "$n" $cat build --root "$T/b"; }
n="path and metadata disagree (guest)"; bad sh -c "sed -i.bak 's/^guest: .*/guest: \"macos-27\"/' '$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1/recipe.yaml'"
n="path and metadata disagree (release)"; bad sh -c "sed -i.bak 's/^release: .*/release: \"v0.0.2\"/' '$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1/recipe.yaml'"
n="upstream tag must be kept as written (v prefix dropped)"; bad sh -c "sed -i.bak 's/^release: .*/release: \"0.0.1\"/' '$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1/recipe.yaml'"
n="a new release must start at r1"; bad sh -c "cp -R '$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1' '$T/b/recipes/vllm/ubuntu-26.04/v0.0.2-r2'; sed -i.bak -e 's/v0.0.1/v0.0.2/' -e 's/^revision: 1/revision: 2/' '$T/b/recipes/vllm/ubuntu-26.04/v0.0.2-r2/recipe.yaml'"
n="unknown use case"; bad sh -c "sed -i.bak 's/^use_cases: .*/use_cases: [chat]/' '$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1/recipe.yaml'"
n="user-owned key in recipe metadata"; bad sh -c "echo 'models: [x]' >> '$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1/recipe.yaml'"
n="recommended points to a missing version"; bad sh -c "sed -i.bak 's/\"vllm\": {\"display_name\": \"vLLM\", \"guests\": {\"ubuntu-26.04\": {\"recommended\": \"v0.0.1-r1\"/\"vllm\": {\"display_name\": \"vLLM\", \"guests\": {\"ubuntu-26.04\": {\"recommended\": \"v9-r1\"/' '$T/b/lifecycle.json'"
fresh b
mkdir -p "$T/b/recipes/vllm/macos-27"; cp -R "$T/b/recipes/vllm/ubuntu-26.04/v0.0.1-r1" "$T/b/recipes/vllm/macos-27/v0.0.1-r1"; sed -i.bak -e 's/^guest: .*/guest: "macos-27"/' -e 's/^compute: .*/compute: metal/' "$T/b/recipes/vllm/macos-27/v0.0.1-r1/recipe.yaml"; rm "$T/b"/recipes/vllm/macos-27/v0.0.1-r1/*.bak
sed -i.bak 's/"vllm": {"display_name": "vLLM", "guests": {/"vllm": {"display_name": "vLLM", "guests": {"macos-27": {"legacy": [], "withdrawn": {}}, /' "$T/b/lifecycle.json"
t "a new OS line starts at r1 and has its own channels" $cat build --root "$T/b"
is "new OS line: latest set, recommended not set until decided" "$($cat list --root "$T/b" | grep 'vllm.macos' | cut -f5)" latest

echo "# private references and credentials"
for s in 'see /Users/someone/work' 'mail someone@example.org' 'host 203.0.113.7' 'token ghp_0123456789abcdefghijABCDEFGHIJ012345' '-----BEGIN OPENSSH PRIVATE KEY-----' 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIexample'; do
  fresh b; echo "$s" >> "$T/b/README.md"; f "rejected in the tree: ${s%% *} ..." $cat check --root "$T/b"; done

fresh b; echo 'from example-internal-name' >> "$T/b/README.md"
t "a name is no finding until a maintainer configures it" $cat check --root "$T/b"
f "rejected in the tree: a configured private name" env CATALOG_PRIVATE_NAMES='another-name|example-internal-name' $cat check --root "$T/b"

echo "# unverified versions (fixture)"
fresh u; d="$T/u/recipes/vllm/ubuntu-26.04"; cp -R "$d/v0.0.1-r1" "$d/v0.0.1-r2"; sed -i.bak 's/^revision: 1/revision: 2/' "$d/v0.0.1-r2/recipe.yaml"; rm "$d/v0.0.1-r2/recipe.yaml.bak"
echo "- [r2](ubuntu-26.04/v0.0.1-r2/)" >> "$T/u/recipes/vllm/README.md"; echo "- [vLLM r2](recipes/vllm/ubuntu-26.04/v0.0.1-r2/)" >> "$T/u/README.md"
sed -i.bak 's/"vllm": {"display_name": "vLLM", "guests": {"ubuntu-26.04": {/"vllm": {"display_name": "vLLM", "guests": {"ubuntu-26.04": {"unverified": ["v0.0.1-r2"], /' "$T/u/lifecycle.json"; rm "$T/u/lifecycle.json.bak"
$cat freeze --root "$T/u" >/dev/null; $cat build --root "$T/u"; t "unverified revision: catalog valid without freezing it" $cat check --root "$T/u"
is "unverified revision is not Latest" "$($cat list --root "$T/u" | grep vllm | cut -f4,5 | tr '\t\n' ' ;')" "v0.0.1-r1 latest,recommended;v0.0.1-r2 unverified;"
echo "# still editable" >> "$d/v0.0.1-r2/setup.sh"; $cat build --root "$T/u"; t "an unverified revision may still change" $cat check --root "$T/u"
echo "# changed" >> "$d/v0.0.1-r1/setup.sh"; f "the verified r1 beside it may not" $cat check --root "$T/u"
fresh u; sed -i.bak 's/"recommended": "v0.0.1-r1", "legacy": \[\], "withdrawn": {}}}},$/"recommended": "v0.0.1-r1", "legacy": [], "withdrawn": {}, "unverified": ["v0.0.1-r1"]}}},/' "$T/u/lifecycle.json"; f "an unverified version cannot be Recommended" $cat build --root "$T/u"

echo "# r2 build scripts: folders are validated before anything changes; export needs a confirmed seal and shutdown"
M="$T/mock"; mkdir -p "$M"
for c in utmctl qemu-img hdiutil ssh-keygen osascript curl shasum ssh-keyscan nc openssl security defaults ssh; do printf '#!/bin/sh\necho "$(basename "$0") $*" >> "%s/calls"\ncase "$(basename "$0") $1" in "utmctl list") echo "X stopped llama.cpp-ubuntu-26.04-v1.1.1-r2"; echo "X stopped llama.cpp-macos-27-v1.1.1-r2";; "utmctl status") cat "%s/status" 2>/dev/null;; esac\nexit 0\n' "$M" "$M" > "$M/$c"; chmod +x "$M/$c"; done
for g in ubuntu-26.04 macos-27; do b="$root/recipes/llama.cpp/$g/v1.1.1-r2/build.sh"
  run() { rc=0; ( HOME="$T/home" PATH="$M:$PATH" sh "$b" "$@" ) > "$T/out" 2>&1 || rc=$?; }
  mkdir -p "$T/home" "$T/w-full" "$T/o"; echo keep > "$T/w-full/file"; chmod 755 "$T/w-full"; : > "$M/calls"
  run "$T/w-full" "$T/o"; is "$g: non-empty work folder is refused" "$rc" 1; is "$g: non-empty work folder keeps its permissions" "$(stat -f %Lp "$T/w-full" 2>/dev/null || stat -c %a "$T/w-full")" 755
  t "$g: non-empty work folder keeps its content" grep -q keep "$T/w-full/file"; t "$g: refused before any tool is called" test ! -s "$M/calls"
  run "$T/home" "$T/o"; is "$g: the home folder as work folder is refused" "$rc" 1
  run / "$T/o"; is "$g: / as work folder is refused" "$rc" 1
  run "" "$T/o"; is "$g: an empty work folder argument is refused" "$rc" 1
  ln -sfn "$T/o" "$T/w-link"; run "$T/w-link" "$T/o2"; is "$g: a link as work folder is refused" "$rc" 1; t "$g: link case: the output folder was not created" test ! -e "$T/o2"
  : > "$T/w-file"; run "$T/w-file" "$T/o"; is "$g: a file as work folder is refused" "$rc" 1
  mkdir -p "$T/w-same"; run "$T/w-same" "$T/w-same"; is "$g: work and output folder the same is refused" "$rc" 1; is "$g: same-folder case: permissions unchanged" "$(stat -f %Lp "$T/w-same" 2>/dev/null || stat -c %a "$T/w-same")" 755
  mkdir -p "$T/w-in"; run "$T/w-in" "$T/w-in/out"; is "$g: output inside the work folder is refused" "$rc" 1
  mkdir -p "$T/o-has/llama.cpp-$g-v1.1.1-r2.utm"; run "$T/w-new1" "$T/o-has"; is "$g: an existing package is refused" "$rc" 1; t "$g: existing package: the work folder was not created" test ! -e "$T/w-new1"
  rm -rf "$T/w-new" ; run "$T/w-new" "$T/o"; t "$g: a valid new work folder is created with mode 700, then the script stops at the registered VM" sh -c "[ \"\$(stat -f %Lp '$T/w-new' 2>/dev/null || stat -c %a '$T/w-new')\" = 700 ] && grep -q 'already registered' '$T/out'"
  # confirm_seal, taken from the script as it is
  sed -n '/^confirm_seal() {/,/^}/p' "$b" > "$T/cs.sh"; t "$g: confirm_seal is defined once" sh -c "[ \"\$(grep -c '^confirm_seal() {' '$b')\" = 1 ] && [ -s '$T/cs.sh' ]"
  cs() { rc=0; ( PATH="$M:$PATH"; NAME=x; STOP_TRIES=1; sleep() { :; }; . "$T/cs.sh"; confirm_seal "$@" ) > "$T/out" 2>&1 || rc=$?; }
  echo stopped > "$M/status"; printf 'x\nseal=done\n' > "$T/s"; cs 0 "$T/s"; is "$g: seal done, guest stopped: confirmed" "$rc" 0
  cs 1 "$T/s"; is "$g: seal.sh exit status not 0: no export" "$rc" 1
  cs 255 "$T/s"; is "$g: SSH failure during the seal: no export" "$rc" 1
  printf 'seal=done\nlate error\n' > "$T/s"; cs 0 "$T/s"; is "$g: seal=done is not the last line: no export" "$rc" 1
  printf 'seal=failed: SSH host keys are still there\n' > "$T/s"; cs 0 "$T/s"; is "$g: seal reported a failed check: no export" "$rc" 1
  : > "$T/s"; cs 0 "$T/s"; is "$g: no seal output: no export" "$rc" 1
  echo started > "$M/status"; printf 'seal=done\n' > "$T/s"; : > "$M/calls"; cs 0 "$T/s"; is "$g: guest still running after the seal: no export" "$rc" 1
  f "$g: guest still running: it is not stopped by force" grep -q -E 'utmctl stop' "$M/calls"
  t "$g: build.sh exits when confirm_seal fails, before the export" sh -c "awk '/confirm_seal \"\\\$rc\"/{c=NR} /finalize.applescript\" \"\\\$NAME\"/{e=NR} END{exit !(c && e && c<e)}' '$b' && grep -q 'confirm_seal \"\$rc\" \"\$W/seal.out\" || exit 1' '$b'"
  f "$g: the seal's failure is no longer ignored" grep -q "seal.sh' < /dev/null || true" "$b"
  t "$g: seal.sh ends with seal=done after scheduling the shutdown" sh -c "[ \"\$(grep -v '^\$' '$root/recipes/llama.cpp/$g/v1.1.1-r2/seal.sh' | tail -1)\" = 'echo \"seal=done\"' ]"
done
f "macOS r2: no fixed password in the recipe" grep -q -E "echo llama > |initial password is" "$root"/recipes/llama.cpp/macos-27/v1.1.1-r2/*.sh
t "macOS r2: the password is random per build and kept nowhere" sh -c "grep -q 'openssl rand' '$root/recipes/llama.cpp/macos-27/v1.1.1-r2/build.sh' && ! grep -q 'add-generic-password' '$root/recipes/llama.cpp/macos-27/v1.1.1-r2/build.sh' && grep -q 'rm -f .*build_password' '$root/recipes/llama.cpp/macos-27/v1.1.1-r2/build.sh'"

echo "# access seed (the function is taken from the guest scripts as it is)"
for g in ubuntu-26.04 macos-27; do
  sed -n '/^keys_from() {/,/^}/p' "$root/recipes/llama.cpp/$g/v1.1.1-r2/setup.sh" > "$T/kf.sh"
  t "$g: keys_from is defined once in setup.sh" sh -c "[ \"\$(grep -c '^keys_from() {' '$root/recipes/llama.cpp/$g/v1.1.1-r2/setup.sh')\" = 1 ] && [ -s '$T/kf.sh' ]"
  kf() { ( . "$T/kf.sh"; keys_from "$1" ); }
  K1="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFixtureFixtureFixtureFixtureFixtureFixtureFix fixture-one"
  K2="ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBFixture="
  { head -c 40000 /dev/urandom; printf '\n#UTMSEED-BEGIN v1\n%s\n%s\n#UTMSEED-END\n' "$K1" "$K2"; head -c 3000 /dev/zero; } > "$T/seed.img"
  is "$g: both keys are read from between the markers, binary data around them ignored" "$(kf "$T/seed.img")" "$(printf '%s\n%s' "$K1" "$K2")"
  { printf '\n#UTMSEED-BEGIN v1\n%s\n' "$K1"; head -c 3000 /dev/zero; } > "$T/seed.img"
  is "$g: a seed without the end marker installs nothing" "$(kf "$T/seed.img")" ""
  printf '%s\n' "$K1" > "$T/seed.img"; is "$g: a key outside the markers installs nothing" "$(kf "$T/seed.img")" ""
  printf '\n#UTMSEED-BEGIN v1\ncommand="/bin/sh" %s\nno-pty,%s\n%s\n#UTMSEED-END\n' "$K1" "$K1" "$K2" > "$T/seed.img"
  is "$g: lines with options are dropped, plain keys kept" "$(kf "$T/seed.img")" "$K2"
  printf '\n#UTMSEED-BEGIN v1\nssh-ed25519 AAAA;rm -rf x\nssh-dss AAAAB3 old\n%s $(id)\n#UTMSEED-END\n' "$K1" > "$T/seed.img"
  is "$g: malformed keys, old key types and odd comments are dropped" "$(kf "$T/seed.img")" ""
  { printf '\n#UTMSEED-BEGIN v1\n'; i=0; while [ $i -lt 30 ]; do printf '%s\n' "$K1"; i=$((i+1)); done; printf '#UTMSEED-END\n'; } > "$T/seed.img"
  is "$g: at most 16 keys are taken" "$(kf "$T/seed.img" | wc -l | tr -d ' ')" 16
  { head -c 5000000 /dev/zero; printf '\n#UTMSEED-BEGIN v1\n%s\n#UTMSEED-END\n' "$K1"; } > "$T/seed.img"
  is "$g: only the first 4 MiB of a disk are read" "$(kf "$T/seed.img")" ""
  is "$g: a missing device gives nothing and no error" "$(kf "$T/none"; echo rc=$?)" "rc=0"
  t "$g: the seed service is installed and enabled by setup.sh" grep -q -E 'llama-access-seed.service|org.utm-recipes.access-seed.plist' "$root/recipes/llama.cpp/$g/v1.1.1-r2/setup.sh"
  t "$g: seal.sh refuses to seal without the seed service or with a model in the image" sh -c "grep -q 'access seed service' '$root/recipes/llama.cpp/$g/v1.1.1-r2/seal.sh' && grep -q 'a model file is in the image' '$root/recipes/llama.cpp/$g/v1.1.1-r2/seal.sh'"
done
t "the same reader is used in both guests" sh -c "sed -n '/^keys_from() {/,/^}/p' '$root/recipes/llama.cpp/ubuntu-26.04/v1.1.1-r2/setup.sh' | cmp -s - '$T/kf.sh'"
f "access-seed.sh refuses a private key file" sh -c "printf -- '-----BEGIN OPENSSH PRIV''ATE KEY-----\nx\n' > '$T/priv'; sh '$root/tools/access-seed.sh' '$T/priv' '$T/s.iso'"
f "access-seed.sh refuses a file without a usable key" sh -c "echo hello > '$T/nokey'; sh '$root/tools/access-seed.sh' '$T/nokey' '$T/s.iso'"
t "the macOS licence notice stands beside the recipe link and before the build instructions" sh -c "for f in '$root/README.md' '$root/recipes/llama.cpp/README.md'; do [ \"\$(grep -c 'Personal, non-commercial use only in this guide' \$f)\" -ge 2 ] && grep -q 'macOSGoldenGate.pdf' \$f || exit 1; done; awk '/Personal, non-commercial use only in this guide/{n=NR} /^sh recipes.*macos-27.*build.sh/{b=NR} END{exit !(n && b && n<b)}' '$root/recipes/llama.cpp/README.md'"

echo "# r3 (unverified candidate): only the designated, read-only seed drive may give access"
R3U="$root/recipes/llama.cpp/ubuntu-26.04/v1.1.1-r3"; R3M="$root/recipes/llama.cpp/macos-27/v1.1.1-r3"
for g in ubuntu-26.04 macos-27; do
  is "$g: r3 is an unverified candidate" "$($cat list --root "$root" | grep "$g" | grep 'v1.1.1-r3' | cut -f5)" unverified
  f "$g: r3 is not frozen" grep -q "recipes/llama.cpp/$g/v1.1.1-r3" "$root/frozen.lock"
  $cat resolve --root "$root" llama.cpp --guest $g --version v1.1.1-r3 >/dev/null 2>&1; t "$g: r3 cannot be selected" test $? != 0
  sed -n "/sbin\/llama-access-seed.*<<'S'\$/,/^S\$/p" "$root/recipes/llama.cpp/$g/v1.1.1-r3/setup.sh" | sed '1d;$d' > "$T/seed-$g.sh"
  t "$g: the seed service is one script in setup.sh and parses" sh -c "[ \"\$(grep -c \"sbin/llama-access-seed.*<<'S'\\\$\" '$root/recipes/llama.cpp/$g/v1.1.1-r3/setup.sh')\" = 1 ] && sh -n '$T/seed-$g.sh'"
  t "$g: r3 differs from r2 only in setup.sh, recipe.yaml and the version name" sh -c "for x in '$root/recipes/llama.cpp/$g/v1.1.1-r2'/*; do b=\$(basename \"\$x\"); [ \$b = setup.sh ] || [ \$b = recipe.yaml ] || sed 's/v1\\.1\\.1-r2/v1.1.1-r3/g' \"\$x\" | cmp -s - '$root/recipes/llama.cpp/$g/v1.1.1-r3/'\$b || exit 1; done"
done
t "the same reader is used in both r3 guests" sh -c "sed -n '/^# -- seed reader/,/^# -- end of seed reader/p' '$T/seed-ubuntu-26.04.sh' > '$T/rd1'; sed -n '/^# -- seed reader/,/^# -- end of seed reader/p' '$T/seed-macos-27.sh' | cmp -s - '$T/rd1' && [ -s '$T/rd1' ]"
SID=$(sed -n 's/^SEED_ID=\([0-9A-F-]*\).*/\1/p' "$root/tools/access-seed.sh")
is "the serial the Ubuntu guest expects is what UTM derives from the identifier that attach writes" "$(sed -n 's/^SEED_SERIAL=\([0-9A-F]*\).*/\1/p' "$T/seed-ubuntu-26.04.sh")" "$(printf '%s' "$SID" | tr -d - | cut -c1-20)"
SER=$(printf '%s' "$SID" | tr -d - | cut -c1-20)
# a minimal ISO 9660 image, made by hand so that the tests need no macOS tool: <file> <volume name> <content file> [pad bytes]
mkiso() { { head -c 32768 /dev/zero; printf '\001CD001\001\000'; printf '%32s' ''; printf '%-32s' "$2"; head -c 1976 /dev/zero; cat "$3"; head -c "${4:-4096}" /dev/zero; } > "$1"; }
block() { printf '\n#UTMSEED-BEGIN v1\n'; for k in "$@"; do printf '%s\n' "$k"; done; printf '#UTMSEED-END\n'; }
K3="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOtherOtherOtherOtherOtherOtherOtherOtherOtherO someone-else"
block "$K1" > "$T/b1"; mkiso "$T/seed.iso" UTMSEED "$T/b1"
block "$K3" > "$T/b3"; mkiso "$T/other.iso" UTMSEED "$T/b3"
mkiso "$T/data.iso" DATA "$T/b3"; cat "$T/b1" "$T/b3" > "$T/b13"; mkiso "$T/two.iso" UTMSEED "$T/b13"
mkiso "$T/big.iso" UTMSEED "$T/b1" 9000000
{ head -c 40000 /dev/zero; cat "$T/b1"; } > "$T/raw.img"
block 'command="/bin/sh" '"$K1" "no-pty,$K1" "$K2" > "$T/bo"; mkiso "$T/opts.iso" UTMSEED "$T/bo"
block > "$T/be"; mkiso "$T/empty.iso" UTMSEED "$T/be"

# Ubuntu: a stand-in for /sys/block and /dev. udev <root> <name> <serial> <ro> <image or ->
udev() { mkdir -p "$1/sys/block/$2" "$1/dev"; printf '%s\n' "$3" > "$1/sys/block/$2/serial"; echo "$4" > "$1/sys/block/$2/ro"
  if [ "$5" = - ]; then echo 0 > "$1/sys/block/$2/size"; else cp "$5" "$1/dev/$2"; echo $(( ($(wc -c < "$5") + 511) / 512 )) > "$1/sys/block/$2/size"; fi; }
# wire <path>: puts a pipe there with a writer waiting on it. The writer gets through, and leaves the file $T/read,
# only if something opens the pipe for reading; so a script that reads the "device" is caught and does not hang.
wire() { rm -f "$1" "$T/read"; mkfifo "$1"; ( exec 3> "$1"; echo yes > "$T/read"; head -c 40000 /dev/zero >&3 ) 2>/dev/null & wp=$!; }
unwire() { { kill $wp; wait $wp; } 2>/dev/null; if [ -e "$T/read" ]; then wired=read; else wired=untouched; fi; }
ur() { rm -rf "$T/ur"; mkdir -p "$T/ur/sys/block" "$T/ur/dev"; }
uc() { out=$(sh "$T/seed-ubuntu-26.04.sh" --check "$T/ur" 2>&1); rc=$?; }
ur; udev "$T/ur" vda 0123456789ABCDEF0123 0 -; udev "$T/ur" vdb "$SER" 1 "$T/seed.iso"; uc
is "ubuntu: the designated read-only seed drive gives its key" "$rc $(printf '%s\n' "$out" | tail -1)" "0 $K1"
ur; udev "$T/ur" vdb 0123456789ABCDEF0123 1 "$T/seed.iso"; uc
is "ubuntu: a complete seed image on a drive without the designation is ignored" "$rc $out" "0 llama-access-seed: no designated access seed attached; nothing changed"
ur; udev "$T/ur" vdb 0123456789ABCDEF0123 1 "$T/seed.iso"; wire "$T/ur/dev/vdb"; uc; unwire
is "ubuntu: a drive without the designation is not even read" "$rc $wired" "0 untouched"
ur; for n in sda sr0 nvme0n1; do udev "$T/ur" $n "$SER" 1 "$T/seed.iso"; done; uc
is "ubuntu: only VirtIO drives are considered, whatever serial another kind reports" "$rc $out" "0 llama-access-seed: no designated access seed attached; nothing changed"
ur; udev "$T/ur" vdb "$SER" 0 "$T/seed.iso"; uc; is "ubuntu: a designated drive that is writable is refused" "$rc $(printf '%s' "$out" | grep -c 'not attached read-only')" "1 1"
ur; udev "$T/ur" vdb "$SER" 1 "$T/seed.iso"; udev "$T/ur" vdc "$SER" 1 "$T/other.iso"; uc
is "ubuntu: two designated drives are refused and no key is printed" "$rc $(printf '%s' "$out" | grep -c 'ssh-ed25519')" "1 0"
ur; udev "$T/ur" vdb "$SER" 1 "$T/raw.img"; uc; is "ubuntu: a designated drive with a key block but no seed volume is refused" "$rc $(printf '%s' "$out" | grep -c 'holds no volume named UTMSEED')" "1 1"
ur; udev "$T/ur" vdb "$SER" 1 "$T/data.iso"; uc; is "ubuntu: a designated drive with another volume name is refused" "$rc" 1
ur; udev "$T/ur" vdb "$SER" 1 "$T/big.iso"; uc; is "ubuntu: a designated drive larger than a seed is refused" "$rc $(printf '%s' "$out" | grep -c 'not the size of a seed')" "1 1"
ur; udev "$T/ur" vdb "$SER" 1 "$T/seed.iso"; mkdir "$T/ur/sys/block/vdb/vdb1"; uc; is "ubuntu: a designated drive with partitions is refused" "$rc" 1
ur; udev "$T/ur" vdb "$SER" 1 "$T/two.iso"; uc; is "ubuntu: two key blocks on the seed are refused" "$rc $(printf '%s' "$out" | grep -c 'ssh-ed25519')" "1 0"
ur; udev "$T/ur" vdb "$SER" 1 "$T/empty.iso"; uc; is "ubuntu: a seed without a usable key is refused" "$rc" 1
ur; udev "$T/ur" vdb "$SER" 1 "$T/opts.iso"; uc; is "ubuntu: key lines with options are dropped, the plain key is kept" "$rc $(printf '%s\n' "$out" | sed 1d)" "0 $K2"
ur; udev "$T/ur" vdb "$SER" 1 "$T/seed.iso"; udev "$T/ur" vdc FEDCBA98765432100000 0 "$T/other.iso"; udev "$T/ur" vdd FEDCBA98765432100001 1 "$T/other.iso"; uc
is "ubuntu: with data disks that hold another key block attached, only the seed's key is taken" "$rc $(printf '%s\n' "$out" | sed 1d)" "0 $K1"
ur; uc; is "ubuntu: no drive at all: nothing changed, no error" "$rc" 0

# macOS: a stand-in for /dev and for diskutil. mdev <name> <whole> <writable> <image>
mr() { rm -rf "$T/mr"; mkdir -p "$T/mr/dev" "$T/mr/info"; printf '#!/bin/sh\n[ "$1 $2" = "info -plist" ] && cat "$(dirname "$0")/info/$3"\n' > "$T/mr/diskutil"; chmod +x "$T/mr/diskutil"; }
mdev() { cp "$4" "$T/mr/dev/r$1"; : > "$T/mr/dev/$1"
  printf '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0">\n<dict>\n\t<key>BusProtocol</key>\n\t<string>PCI</string>\n\t<key>Size</key>\n\t<integer>%s</integer>\n\t<key>WholeDisk</key>\n\t<%s/>\n\t<key>Writable</key>\n\t<%s/>\n\t<key>WritableMedia</key>\n\t<%s/>\n</dict>\n</plist>\n' "$(wc -c < "$4" | tr -d ' ')" "$2" "$3" "$3" > "$T/mr/info/$1"; }
mc() { out=$(sh "$T/seed-macos-27.sh" --check "$T/mr" 2>&1); rc=$?; }
NONE="0 llama-access-seed: no access seed attached read-only; nothing changed"
mr; mdev disk4 true false "$T/seed.iso"; mc; is "macos: the read-only seed disk gives its key" "$rc $(printf '%s\n' "$out" | tail -1)" "0 $K1"
mr; mdev disk4 true true "$T/seed.iso"; mc; is "macos: a complete seed image on a writable disk is ignored" "$rc $out" "$NONE"
mr; mdev disk4 true true "$T/seed.iso"; wire "$T/mr/dev/rdisk4"; mc; unwire; is "macos: a writable disk is not even read" "$rc $out $wired" "$NONE untouched"
mr; mdev disk4 true false "$T/big.iso"; wire "$T/mr/dev/rdisk4"; mc; unwire; is "macos: a read-only disk larger than a seed is ignored and not read" "$rc $out $wired" "$NONE untouched"
mr; mdev disk4 true false "$T/data.iso"; mc; is "macos: a small read-only disk with another volume name is ignored" "$rc $out" "$NONE"
mr; mdev disk4 true false "$T/raw.img"; mc; is "macos: a small read-only disk with a key block but no seed volume is ignored" "$rc $out" "$NONE"
mr; mdev disk4 false false "$T/seed.iso"; mc; is "macos: a partition is never a seed" "$rc $out" "$NONE"
mr; mdev disk4 true false "$T/seed.iso"; mdev disk5 true false "$T/other.iso"; mc
is "macos: two read-only seed volumes are refused and no key is printed" "$rc $(printf '%s' "$out" | grep -c 'ssh-ed25519')" "1 0"
mr; mdev disk4 true false "$T/two.iso"; mc; is "macos: two key blocks on the seed are refused" "$rc $(printf '%s' "$out" | grep -c 'ssh-ed25519')" "1 0"
mr; mdev disk4 true false "$T/empty.iso"; mc; is "macos: a seed without a usable key is refused" "$rc" 1
mr; mdev disk4 true false "$T/opts.iso"; mc; is "macos: key lines with options are dropped, the plain key is kept" "$rc $(printf '%s\n' "$out" | sed 1d)" "0 $K2"
mr; mdev disk0 true true "$T/other.iso"; mdev disk4 true false "$T/seed.iso"; mdev disk12 true true "$T/other.iso"; mc
is "macos: with writable data disks that hold another key block attached, only the seed's key is taken" "$rc $(printf '%s\n' "$out" | sed 1d)" "0 $K1"
mr; mdev disk4 true false "$T/seed.iso"; printf '<dict>\n\t<key>Size</key>\n\t<integer>%s</integer>\n\t<key>WholeDisk</key>\n\t<true/>\n</dict>\n' "$(wc -c < "$T/seed.iso" | tr -d ' ')" > "$T/mr/info/disk4"; mc
is "macos: a disk whose read-only state is not reported is ignored" "$rc $out" "$NONE"
mr; mc; is "macos: no disk at all: nothing changed, no error" "$rc" 0
for g in ubuntu-26.04 macos-27; do
  t "$g: nothing is installed before every rule has passed" sh -c "awk '/authorized_keys/ && !c { exit 1 } /if \\[ -n \"\\\$CHECK\" \\]; then say \"seed:/ { c = 1 } END { exit !c }' '$T/seed-$g.sh'"
done

echo "# access-seed.sh attach: the launcher side of the designation"
as="sh $root/tools/access-seed.sh"
mkpkg() { rm -rf "$T/$1.utm"; mkdir -p "$T/$1.utm/Data"; $PY - "$T/$1.utm/config.plist" "$2" <<'P'
import plistlib, sys
d = {"Backend": sys.argv[2], "Drive": [{"Identifier": "0B6C1B6E-1111-4222-8333-444455556666", "ImageName": "system.img", "ReadOnly": False}], "Name": "fixture"}
open(sys.argv[1], "wb").write(plistlib.dumps(d))
P
}
drv() { $PY -c 'import plistlib,sys; c=plistlib.load(open(sys.argv[1],"rb")); print(";".join(",".join("%s=%s" % (k, d[k]) for k in sorted(d)) for d in c["Drive"]))' "$T/$1.utm/config.plist"; }
SYSD="Identifier=0B6C1B6E-1111-4222-8333-444455556666,ImageName=system.img,ReadOnly=False"
mkpkg q QEMU; t "attach to a QEMU package" $as attach "$T/seed.iso" "$T/q.utm"
is "QEMU: one read-only VirtIO drive with the designated identifier is added, the system drive is untouched" "$(drv q)" "$SYSD;Identifier=$SID,ImageName=access-seed.iso,ImageType=Disk,Interface=VirtIO,InterfaceVersion=1,ReadOnly=True"
t "QEMU: the seed is copied into the package" cmp -s "$T/seed.iso" "$T/q.utm/Data/access-seed.iso"
$as attach "$T/other.iso" "$T/q.utm" >/dev/null; is "attaching again replaces the seed: still one seed drive" "$(drv q | tr ';' '\n' | grep -c access-seed) $(cmp -s "$T/other.iso" "$T/q.utm/Data/access-seed.iso" && echo replaced)" "1 replaced"
mkpkg a Apple; $as attach "$T/seed.iso" "$T/a.utm" >/dev/null
is "Apple: one read-only drive with the designated identifier is added" "$(drv a)" "$SYSD;Identifier=$SID,ImageName=access-seed.iso,Nvme=False,ReadOnly=True"
t "detach removes the drive and the file" sh -c "$as detach '$T/a.utm' >/dev/null && [ ! -e '$T/a.utm/Data/access-seed.iso' ]"; is "detach leaves the other drives" "$(drv a)" "$SYSD"
mkpkg s QEMU; before=$(cat "$T/s.utm/config.plist" | cksum); chmod -R a-w "$T/s.utm"
f "a read-only (sealed) package is refused" $as attach "$T/seed.iso" "$T/s.utm"; is "the refused package is unchanged" "$(cat "$T/s.utm/config.plist" | cksum) $(ls "$T/s.utm/Data" | wc -l | tr -d ' ')" "$before 0"; chmod -R u+w "$T/s.utm"
mkpkg n QEMU; f "an image that is not a seed volume is refused" $as attach "$T/data.iso" "$T/n.utm"; f "a raw file with a key block is refused" $as attach "$T/raw.img" "$T/n.utm"
f "an image larger than a seed is refused" $as attach "$T/big.iso" "$T/n.utm"; is "refused attachments leave the package unchanged" "$(drv n)" "$SYSD"

echo "# package manifest"
m="sh $root/tools/manifest.sh"; mkdir -p "$T/o/a.utm/Data" "$T/o/b.utm/Data" "$T/c"; echo cfg > "$T/o/a.utm/config.plist"; echo disk > "$T/o/a.utm/Data/d.img"; echo cfg > "$T/o/b.utm/config.plist"
t "manifest is written" $m write "$T/o"; is "manifest covers every package file" "$(wc -l < "$T/o/SHA256SUMS" | tr -d ' ')" 3
cp -R "$T/o/a.utm" "$T/c/"; t "a single copied package verifies" $m verify "$T/o/SHA256SUMS" "$T/c"
echo x >> "$T/c/a.utm/Data/d.img"; f "changed disk in a copy is rejected" $m verify "$T/o/SHA256SUMS" "$T/c"
rm -rf "$T/c/a.utm"; cp -R "$T/o/a.utm" "$T/c/"; echo x > "$T/c/a.utm/Data/extra"; f "extra file in a copy is rejected" $m verify "$T/o/SHA256SUMS" "$T/c"
rm -rf "$T/c/a.utm"; cp -R "$T/o/a.utm" "$T/c/"; rm "$T/c/a.utm/config.plist"; f "missing file in a copy is rejected" $m verify "$T/o/SHA256SUMS" "$T/c"

is "package digest is stable" "$($m digest "$T/o/a.utm")" "$($m digest "$T/o/a.utm")"
d1=$($m digest "$T/o/a.utm"); cp -R "$T/o/a.utm" "$T/c/d.utm"; is "a copy has the same digest, whatever its name" "$($m digest "$T/c/d.utm")" "$d1"
echo png > "$T/c/d.utm/screenshot.png"; is "UTM's preview picture does not change the digest" "$($m digest "$T/c/d.utm")" "$d1"
echo x >> "$T/c/d.utm/Data/d.img"; t "a changed disk changes the digest" sh -c "[ \"\$($m digest '$T/c/d.utm')\" != '$d1' ]"
for g in ubuntu-26.04 macos-27; do
  sed -n '/^package_digest() {/,/^    printf.*cut -d. . -f1 ); }$/p' "$root/recipes/llama.cpp/$g/v1.1.1-r2/build.sh" > "$T/pd.sh"
  is "$g: build.sh computes the same digest as tools/manifest.sh" "$( . "$T/pd.sh"; package_digest "$T/o/a.utm")" "$d1"
done

echo; echo "passed: $pass   failed: $failn"; [ $failn = 0 ]
