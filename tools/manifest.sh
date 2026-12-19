#!/bin/sh
# manifest.sh: SHA-256 manifest for UTM packages. Runs on the Mac.
#   manifest.sh write <folder>              writes <folder>/SHA256SUMS covering every file of every *.utm package in it
#   manifest.sh verify <manifest> <folder>  checks the packages in <folder> (for example copies) against a manifest:
#                                           every listed file must match and no package may hold an unlisted file
#   manifest.sh digest <package.utm>        prints one SHA-256 for the package: over the sorted "<sha256>  <path>"
#                                           lines of its files. Compare it with package_digest in <name>.recipe.json
set -eu
[ $# -ge 2 ] || { sed -n '2,7p' "$0"; exit 2; }
list() { (cd "$1" && find ./*.utm -type f ! -name .DS_Store | LC_ALL=C sort); }
case "$1" in
write) d=$2; (cd "$d" && list . | while IFS= read -r f; do shasum -a 256 "$f"; done) > "$d/SHA256SUMS.tmp"; mv "$d/SHA256SUMS.tmp" "$d/SHA256SUMS"
  echo "written: $d/SHA256SUMS ($(wc -l < "$d/SHA256SUMS" | tr -d ' ') files)";;
verify) m=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); d=$3; t=$(mktemp)
  # only the packages present in <folder> are checked, so one copy can be verified at a time
  for p in "$d"/*.utm; do n=$(basename "$p"); grep -F "  ./$n/" "$m" >> "$t" || { echo "not in the manifest: $n"; rm -f "$t"; exit 1; }; done
  (cd "$d" && shasum -a 256 -c "$t" >/dev/null) || { echo "MISMATCH against $m"; rm -f "$t"; exit 1; }
  [ "$(list "$d" | wc -l | tr -d ' ')" = "$(wc -l < "$t" | tr -d ' ')" ] || { echo "MISMATCH: a package holds files that are not in the manifest"; rm -f "$t"; exit 1; }
  echo "verified: $(wc -l < "$t" | tr -d ' ') files in $d match the manifest"; rm -f "$t";;
digest) ( cd "$2" && find . -type f ! -name .DS_Store ! -name screenshot.png | sed 's|^\./||' | LC_ALL=C sort | while IFS= read -r f; do
    printf '%s  %s\n' "$(shasum -a 256 "$f" | cut -d' ' -f1)" "$f"; done | shasum -a 256 | cut -d' ' -f1 );;
*) echo "use write, verify or digest"; exit 2;;
esac
