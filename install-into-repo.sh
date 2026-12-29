#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 /path/to/target-repo"
  exit 1
fi

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_REPO="$(cd "$1" && pwd)"

mkdir -p "$TARGET_REPO/.agents/scripts" "$TARGET_REPO/workflows"

cp -n "$KIT_DIR/.agents/hooks.json" "$TARGET_REPO/.agents/hooks.json" || true
cp "$KIT_DIR/.agents/scripts/merge-gate.py" "$TARGET_REPO/.agents/scripts/merge-gate.py"
chmod +x "$TARGET_REPO/.agents/scripts/merge-gate.py"

if [[ ! -f "$TARGET_REPO/AGENTS.md" ]]; then
  cp "$KIT_DIR/AGENTS.md" "$TARGET_REPO/AGENTS.md"
  echo "Created $TARGET_REPO/AGENTS.md (customize build/test commands)."
else
  echo "Skipped AGENTS.md (already exists)."
fi

if [[ ! -f "$TARGET_REPO/.agents/environment.json" ]]; then
  cp "$KIT_DIR/.agents/environment.json" "$TARGET_REPO/.agents/environment.json"
  echo "Created $TARGET_REPO/.agents/environment.json (or run /env-setup in AGY)."
fi

cp -n "$KIT_DIR/workflows/parallel-pr-review.py" "$TARGET_REPO/workflows/parallel-pr-review.py" || true

echo "Done! Next in Antigravity:"
echo "  1. Run /env-setup to auto-configure .agents/environment.json"
echo "  2. Run create-verification-skill to generate .agents/skills/verify-<app>/"
