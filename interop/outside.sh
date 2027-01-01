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
[ "$(grep -c "rev: \"$rev\"" "$work/package.blood")" = 4 ] || { echo "the README's package.blood looks different"; exit 1; }
toolchain=$(sed -n 's/^ *toolchain: "\(.*\)"/\1/p' workspace.blood)
sed -i "s/^    name: .*/&\n    toolchain: \"$toolchain\"/" "$work/package.blood"

cd "$work"
blood pkg lock
blood check --all-errors
for example in browse subscribe secure write call alarms check serve guarded; do
    blood build "examples.$example.main" -o "./$example"
done
