#!/usr/bin/env bash
# Build the Agensi upload: dist/esitimaty.zip with a single top-level esitimaty/ folder.
set -euo pipefail
cd "$(dirname "$0")"

name=esitimaty
version=$(python3 -I -c 'import json;print(json.load(open("../.claude-plugin/plugin.json"))["version"])')

# Checks Agensi's scan cares about: SKILL.md name matches the folder, executable
# scripts, no symlinks, no binaries, no caches.
grep -q "^name: $name$" "$name/SKILL.md" || { echo "SKILL.md name must be '$name'"; exit 1; }
[ -z "$(find "$name" -type l)" ] || { echo "symlinks are not allowed"; exit 1; }
find "$name" -name '__pycache__' -prune -exec rm -rf {} +
chmod +x "$name"/scripts/*
python3 -I -m py_compile "$name/scripts/esitimaty.py" && find "$name" -name '__pycache__' -prune -exec rm -rf {} +
for f in $(find "$name" -type f); do
  if ! grep -Iq . "$f"; then echo "binary file not allowed: $f"; exit 1; fi
done

mkdir -p dist
rm -f "dist/$name.zip"
zip -qrX "dist/$name.zip" "$name"
echo "Built dist/$name.zip (v$version):"
unzip -l "dist/$name.zip"
