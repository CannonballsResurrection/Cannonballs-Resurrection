#!/bin/bash
# Package the Web build as ONE self-contained file: dist/Cannonballs.html.
# A double click opens it in a browser. It needs no server and no network.
#
#   1. shared/Resources is packed RAW into assets.pck (tools/pack_assets.gd),
#      without the duplicate Resources/Resources.
#   2. Godot exports the "Web" preset with the host page shell/shell.html. The
#      export is a folder: index.html, index.js, index.wasm, index.pck and two
#      audio worklets. assets.pck rides inside index.pck and assets.gd mounts it
#      at boot.
#   3. tools/inline_web.py folds that folder into one .html.
#
# The export folder (web/build/web) stays on disk. It is the same game:
# put it on a web server if you want a hosted page.
#
# Needs the Godot Web export templates for the installed Godot version:
#     uv run web/tools/fetch_web_templates.py
#
# Run from anywhere. CB_WEB_OUT=<path> changes the output file.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
REPO_DIR="$(dirname "$PROJECT_DIR")"
BUILD="$PROJECT_DIR/build/web"
OUT="${CB_WEB_OUT:-$REPO_DIR/dist/Cannonballs.html}"
PCK="$PROJECT_DIR/assets.pck"          # transient: staged under res:// for the export

GODOT="${GODOT:-godot}"
command -v "$GODOT" >/dev/null || { echo "godot not on PATH (brew install --cask godot)"; exit 1; }

cleanup() { rm -f "$PCK"; }
trap cleanup EXIT

# build/ and dist/ are inside the Godot project. Without .gdignore the editor
# imports every PNG an export writes there and packs it into the next export.
mkdir -p "$PROJECT_DIR/build" "$PROJECT_DIR/dist"
touch "$PROJECT_DIR/build/.gdignore" "$PROJECT_DIR/dist/.gdignore"

echo "== building raw asset pack (assets.pck) =="
rm -f "$PCK"
CB_SRC="$REPO_DIR/shared/Resources" CB_OUT="$PCK" CB_EXCLUDE="Resources" \
    "$GODOT" --headless --path "$PROJECT_DIR" --script "$PROJECT_DIR/tools/pack_assets.gd" 2>&1 \
    | grep -E "pack_assets:" || { echo "asset pack build failed" >&2; exit 1; }

echo "== exporting the Web preset =="
rm -rf "$BUILD"; mkdir -p "$BUILD"
"$GODOT" --headless --path "$PROJECT_DIR" --export-release "Web" "$BUILD/index.html" 2>&1 \
    | grep -E "ERROR|WARNING|export template" || true
for f in index.html index.js index.wasm index.pck; do
    [ -s "$BUILD/$f" ] || {
        echo "export did not write $f. If the Web export templates are missing, run:" >&2
        echo "    uv run web/tools/fetch_web_templates.py" >&2
        exit 1
    }
done

echo "== folding the export into one file =="
python3 "$PROJECT_DIR/tools/inline_web.py" "$BUILD" "$OUT"
echo "packaged $OUT  (single self-contained file: open it in a browser)"
