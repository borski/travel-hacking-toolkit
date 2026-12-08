#!/usr/bin/env bash
# Sync CLAUDE.md (source of truth) to the plugin copies that need a real file:
#
#   agents/travel-hacker.md  Claude Code plugin agent (and Antigravity agent).
#                            Exact copy, frontmatter included.
#   rules/AGENTS.md          Antigravity plugin rule. Same body with the YAML
#                            frontmatter stripped, since Antigravity treats
#                            AGENTS.md as plain Markdown and would inject the
#                            frontmatter lines as text.
#
# Why: plugin loaders don't honor symlinks or @file includes for these files.
#
# Run this any time CLAUDE.md changes. The pre-commit hook also enforces it.
# Pass --check to verify both copies are current without writing anything.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SOURCE="$REPO_ROOT/CLAUDE.md"
AGENT_TARGET="$REPO_ROOT/agents/travel-hacker.md"
RULES_TARGET="$REPO_ROOT/rules/AGENTS.md"

CHECK=0
for arg in "$@"; do
  case "$arg" in
    --check) CHECK=1 ;;
    *) echo "Usage: $0 [--check]" >&2; exit 2 ;;
  esac
done

if [ ! -f "$SOURCE" ]; then
  echo "ERROR: $SOURCE not found." >&2
  exit 1
fi

# Verify CLAUDE.md has the required frontmatter
if ! head -1 "$SOURCE" | grep -q '^---$'; then
  echo "ERROR: $SOURCE must start with YAML frontmatter (---)." >&2
  echo "First line is: $(head -1 "$SOURCE")" >&2
  exit 1
fi

# Print CLAUDE.md without its leading frontmatter block and the blank lines
# right after it.
strip_frontmatter() {
  awk '
    NR == 1 && /^---$/ { infm = 1; next }
    infm && /^---$/    { infm = 0; skipblank = 1; next }
    infm               { next }
    skipblank && /^[[:space:]]*$/ { next }
    { skipblank = 0; print }
  ' "$1"
}

if [ "$CHECK" -eq 1 ]; then
  drift=0
  if ! cmp -s "$SOURCE" "$AGENT_TARGET"; then
    echo "DRIFT: agents/travel-hacker.md differs from CLAUDE.md" >&2
    drift=1
  fi
  if [ ! -f "$RULES_TARGET" ] || ! strip_frontmatter "$SOURCE" | cmp -s - "$RULES_TARGET"; then
    echo "DRIFT: rules/AGENTS.md differs from CLAUDE.md (frontmatter stripped)" >&2
    drift=1
  fi
  if [ "$drift" -ne 0 ]; then
    echo "Run: bash scripts/sync-agent.sh" >&2
    exit 1
  fi
  echo "In sync: agents/travel-hacker.md and rules/AGENTS.md match CLAUDE.md"
  exit 0
fi

mkdir -p "$(dirname "$AGENT_TARGET")" "$(dirname "$RULES_TARGET")"
cp "$SOURCE" "$AGENT_TARGET"
strip_frontmatter "$SOURCE" > "$RULES_TARGET"

echo "Synced: $SOURCE -> $AGENT_TARGET"
echo "Synced: $SOURCE -> $RULES_TARGET (frontmatter stripped)"
