#!/usr/bin/env bash
# Builds the examples as a project of somebody else would: with the package.blood in README.md, and balaur
# from GitHub. Inside the workspace Blood checks less, for example not whether `caps` are complete.
# The last commit has to be on GitHub.
set -euo pipefail
cd "$(dirname "$0")/.."

rev=$(git rev-parse HEAD)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

cp examples/*.blood "$work"
sed -n '/^```blood$/,/^```$/{/^```/d;p}' README.md |
    sed "s/tag: \"v[0-9.]*\"/rev: \"$rev\"/; s/name: \"app\"/name: \"examples\"/" > "$work/package.blood"
[ "$(grep -c "rev: \"$rev\"" "$work/package.blood")" = 3 ] || { echo "the README's package.blood looks different"; exit 1; }
# The README leaves it out until there's a release with a server.
sed -i 's|^\( *\)Dep { name: "balaur", .*|&\n\1Dep { name: "balaur_server", source: .Git { url: "https://github.com/aoprisan/balaur.git", rev: "'"$rev"'", path: "balaur_server" }, caps: [.Clock, .Net, .Random] },|' "$work/package.blood"
toolchain=$(sed -n 's/^ *toolchain: "\(.*\)"/\1/p' workspace.blood)
sed -i "s/^    name: .*/&\n    toolchain: \"$toolchain\"/" "$work/package.blood"

cd "$work"
blood pkg lock
blood check --all-errors
for example in browse subscribe secure write call alarms check serve guarded; do
    blood build "examples.$example.main" -o "./$example"
done
