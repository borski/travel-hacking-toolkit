#!/usr/bin/env bash
#
# Smoke test the toolkit across all supported AI coding tools.
# Run this after any change to skills, CLAUDE.md, or MCP config.
#
# What it checks (static):
#   1. setup.sh, setup-keys.sh, setup.ps1, setup-keys.ps1 syntax/structure
#   2. Every skill has valid frontmatter (name + description), and every
#      SKILL.md body fits Antigravity's 24,000-byte load limit
#   3. CLAUDE.md is under the 40k threshold that triggers Claude Code's warning,
#      and CLAUDE.md / rules/AGENTS.md fit Antigravity's 24,000-byte rule cap
#   4. All Docker images exist on ghcr.io (and are pullable without auth)
#   5. Data files within their declared TTL (staleness WARNS, does not fail;
#      a missing _meta or unparseable date still fails)
#   6. README.md and llms.txt match the auto-generated tables (no drift)
#   7. Claude plugin manifest + marketplace.json validate via `claude plugin validate`
#  7b. Agent Plugins v1 package (root plugin.json + mcp.json) for Hermes Agent:
#      static shape checks, plus `hermes plugins validate` when hermes is on PATH
#   8. agents/travel-hacker.md and rules/AGENTS.md are in sync with CLAUDE.md
#   9. Plugin components are present (skills/, .mcp.json valid JSON)
#  10. Antigravity plugin: .antigravity-plugin/plugin.json, mcp_config.json,
#      .agents/mcp_config.json, rules/AGENTS.md, plus `agy plugin validate`
#      when agy is on PATH
#  11. All scripts/*.py compile and scripts/*.sh parse; all data/*.json valid JSON
#  12. No expired transfer bonus is still marked active (WARNS)
#
# On macOS without `timeout`, coreutils' gtimeout or a perl shim is used
# automatically (see the timeout shim near the top).
#
# What it checks (agent invocations, slower):
#   - Each agent (codex, claude, opencode, antigravity) starts cleanly from the toolkit
#   - Each agent picks reasonable skills for a real travel question
#
# Usage:
#   bash scripts/smoke-test.sh              # run all checks
#   bash scripts/smoke-test.sh --quick      # skip the slower agent invocations
#   bash scripts/smoke-test.sh --agents     # only run agent invocations
#
# Requires: codex, claude, opencode, agy CLIs on PATH (any subset is OK; missing
# tools are reported but do not fail the script).

set -uo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

# --- Portable `timeout` ---
# Stock macOS ships no `timeout`. Prefer coreutils' gtimeout, otherwise fall
# back to a small perl shim that preserves GNU semantics (exit 124 on timeout)
# so the rc==124 checks further down keep working. No-op where `timeout` exists.
if ! command -v timeout >/dev/null 2>&1; then
  if command -v gtimeout >/dev/null 2>&1; then
    timeout() { gtimeout "$@"; }
  else
    timeout() {
      local dur="$1"; shift
      dur="${dur%[smhd]}"   # tolerate a unit suffix like 30s
      perl -e '
        my $dur = shift @ARGV;
        my $pid = fork();
        die "fork failed: $!" unless defined $pid;
        if ($pid == 0) { exec { $ARGV[0] } @ARGV or exit 127; }
        my $timed_out = 0;
        local $SIG{ALRM} = sub { $timed_out = 1; kill "TERM", $pid; };
        alarm $dur;
        waitpid($pid, 0);
        my $status = $?;
        alarm 0;
        exit 124 if $timed_out;
        exit(($status & 127) ? 128 + ($status & 127) : ($status >> 8));
      ' "$dur" "$@"
    }
  fi
fi

QUICK=0
AGENTS_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --quick) QUICK=1 ;;
    --agents) AGENTS_ONLY=1 ;;
  esac
done

PASS=0
FAIL=0
WARN=0

ok()   { echo "  [ok] $*"; PASS=$((PASS+1)); }
fail() { echo "  [X] $*";  FAIL=$((FAIL+1)); }
warn() { echo "  [!] $*";  WARN=$((WARN+1)); }
skip() { echo "  [-] $*"; }

# --- Static checks ---

if [ "$AGENTS_ONLY" -eq 0 ]; then
  echo ""
  echo "=== Static checks ==="

  # 1. setup.sh syntax
  if bash -n scripts/setup.sh 2>/dev/null; then
    ok "scripts/setup.sh syntax"
  else
    fail "scripts/setup.sh syntax error"
  fi

  # 1b. setup-keys.sh syntax (security-sensitive, used by curl|bash one-liner)
  if bash -n scripts/setup-keys.sh 2>/dev/null; then
    ok "scripts/setup-keys.sh syntax"
  else
    fail "scripts/setup-keys.sh syntax error"
  fi

  # 2. setup.ps1 structure (we don't have pwsh here, but we can sanity-check braces and here-strings)
  if python3 - <<'PY' 2>/dev/null
import sys
with open('scripts/setup.ps1') as f:
    c = f.read()
opens, closes = c.count('{'), c.count('}')
hs_o, hs_c = c.count("@'"), c.count("'@")
if opens != closes:
    sys.exit(f'brace mismatch ({opens} vs {closes})')
if hs_o != hs_c:
    sys.exit(f'here-string mismatch ({hs_o} vs {hs_c})')
PY
  then
    ok "scripts/setup.ps1 structure"
  else
    fail "scripts/setup.ps1 structure"
  fi

  # 2b. setup-keys.ps1 structure (parse-level brace check)
  if python3 - <<'PY' 2>/dev/null
import sys
with open('scripts/setup-keys.ps1') as f:
    c = f.read()
opens, closes = c.count('{'), c.count('}')
if opens != closes:
    sys.exit(f'brace mismatch ({opens} vs {closes})')
PY
  then
    ok "scripts/setup-keys.ps1 structure"
  else
    fail "scripts/setup-keys.ps1 structure"
  fi

  # 3. Skill frontmatter
  bad_skills=0
  for f in skills/*/SKILL.md; do
    name=$(awk '/^---/{c++; next} c==1 && /^name:/{print; exit}' "$f")
    desc=$(awk '/^---/{c++; next} c==1 && /^description:/{print; exit}' "$f")
    if [ -z "$name" ] || [ -z "$desc" ]; then
      echo "      missing fields in $f"
      bad_skills=$((bad_skills+1))
    fi
  done
  total_skills=$(ls -d skills/*/ | wc -l | xargs)
  if [ "$bad_skills" -eq 0 ]; then
    ok "all $total_skills skills have name + description"
  else
    fail "$bad_skills skills missing required frontmatter"
  fi

  # 3b. SKILL.md body size. Antigravity loads only the first 24,000 bytes of a
  # skill body (everything after the frontmatter). Move rarely used material to
  # skills/<name>/references/ instead of letting the tail get cut off.
  big_skills=$(python3 - <<'PY'
import glob
LIMIT = 24000
for path in sorted(glob.glob('skills/*/SKILL.md')):
    text = open(path, 'rb').read()
    body = text
    if text.startswith(b'---\n'):
        end = text.find(b'\n---\n', 4)
        if end != -1:
            body = text[end + 5:]
    if len(body) > LIMIT:
        print(f'{path} body is {len(body)} bytes')
PY
)
  if [ -z "$big_skills" ]; then
    ok "all SKILL.md bodies fit Antigravity's 24,000-byte limit"
  else
    fail "SKILL.md bodies over 24,000 bytes (Antigravity truncates them; move detail to references/)"
    printf '%s\n' "$big_skills" | sed 's/^/      /'
  fi

  # 4. CLAUDE.md size (Claude Code warns above 40,000 chars)
  size=$(wc -c < CLAUDE.md | xargs)
  if [ "$size" -lt 40000 ]; then
    ok "CLAUDE.md size ($size chars, under 40k threshold)"
  else
    fail "CLAUDE.md size ($size chars, exceeds 40k - will warn in Claude Code)"
  fi

  # 4b. Antigravity truncates any single rule file over 24,000 bytes. CLAUDE.md
  # is the workspace rule (via the AGENTS.md symlink) and rules/AGENTS.md is the
  # plugin rule, so both must fit. Warn once they pass 95% of the cap.
  AG_RULE_CAP=24000
  AG_RULE_WARN=22800
  for rule_file in CLAUDE.md rules/AGENTS.md; do
    if [ ! -f "$rule_file" ]; then
      fail "$rule_file missing (run: bash scripts/sync-agent.sh)"
      continue
    fi
    rule_bytes=$(wc -c < "$rule_file" | xargs)
    if [ "$rule_bytes" -gt "$AG_RULE_CAP" ]; then
      fail "$rule_file is $rule_bytes bytes, over Antigravity's $AG_RULE_CAP-byte rule cap (it gets truncated)"
    elif [ "$rule_bytes" -gt "$AG_RULE_WARN" ]; then
      warn "$rule_file is $rule_bytes bytes, close to Antigravity's $AG_RULE_CAP-byte rule cap"
    else
      ok "$rule_file size ($rule_bytes bytes, under Antigravity's $AG_RULE_CAP-byte rule cap)"
    fi
  done

  # 5. Docker images exist on ghcr (manifest inspect needs no pull)
  if command -v docker >/dev/null 2>&1; then
    # Probe whether GHCR is reachable at all. If not, skip rather than report
    # all images as missing (DNS/network/auth failures look identical to
    # genuinely missing images otherwise).
    probe_out=$(docker manifest inspect "ghcr.io/borski/patchright-docker:latest" 2>&1 >/dev/null) || true
    if echo "$probe_out" | grep -qE "no such host|connection refused|i/o timeout|TLS handshake|x509|dial tcp"; then
      skip "ghcr.io unreachable from this environment, skipping image check (network/DNS issue, not image issue): $(echo "$probe_out" | head -1)"
    elif echo "$probe_out" | grep -qE "unauthorized|access denied|denied: requested access"; then
      skip "ghcr.io authentication issue, skipping image check (not an image issue): $(echo "$probe_out" | head -1)"
    else
      bad_images=0
      missing_list=""
      # Derive the image list from skill-meta.tsv's docker_image column (basename)
      # plus the base image, so a new containerized skill is covered automatically
      # once it declares docker_image — no need to hand-edit this list.
      skill_images=$(awk -F'\t' 'NR>1 && $5 ~ /ghcr\.io\/borski\// {n=$5; sub(/.*\//,"",n); print n}' scripts/skill-meta.tsv | sort -u)
      all_images="patchright-docker $skill_images"
      n_images=$(echo $all_images | wc -w | xargs)
      for image in $all_images; do
        out=$(docker manifest inspect "ghcr.io/borski/$image:latest" 2>&1 >/dev/null) || true
        if [ -n "$out" ]; then
          # Re-classify network/auth errors so we don't fail the test for them
          if echo "$out" | grep -qE "no such host|connection refused|i/o timeout|TLS handshake|x509|dial tcp|unauthorized|access denied|denied: requested access"; then
            echo "      transient (network/auth) for ghcr.io/borski/$image:latest, skipping"
          else
            echo "      missing manifest: ghcr.io/borski/$image:latest ($(echo "$out" | head -1))"
            bad_images=$((bad_images+1))
            missing_list="$missing_list $image"
          fi
        fi
      done
      if [ "$bad_images" -eq 0 ]; then
        ok "all $n_images Docker images exist on ghcr.io"
      else
        fail "$bad_images Docker image(s) genuinely missing on ghcr.io:$missing_list"
      fi
    fi
  else
    skip "docker not installed (skipping image manifest check)"
  fi

  # 6. Data file freshness
  # Staleness from calendar passage is a WARNING, not a failure: a data file
  # aging past its TTL should not turn CI red on an unrelated change. Refresh
  # the data to clear it. Structural problems (missing _meta, unparseable date)
  # are still hard failures — those are real defects, not staleness.
  if bash scripts/check-data-freshness.sh >/tmp/freshness.out 2>&1; then
    ok "all data files within their declared TTL"
  else
    if grep -qE "MISSING_META|BAD_DATE" /tmp/freshness.out; then
      fail "data file(s) missing _meta.last_updated or with an invalid date"
      grep -E "MISSING_META|BAD_DATE" /tmp/freshness.out | sed 's/^/      /'
    fi
    if grep -qE "STALE" /tmp/freshness.out; then
      warn "stale data files past TTL (refresh: python3 scripts/refresh-transfer-bonuses.py / scripts/refresh-hotel-data.py)"
      grep -E "STALE" /tmp/freshness.out | sed 's/^/      /'
    fi
  fi

  # 7. README and llms.txt match generated tables (drift detection)
  if bash scripts/gen-skill-tables.sh --check >/tmp/gendrift.out 2>&1; then
    ok "README.md and llms.txt match generated tables"
  else
    fail "README.md or llms.txt drifted from generated tables (run: bash scripts/gen-skill-tables.sh)"
    sed 's/^/      /' /tmp/gendrift.out | head -30
  fi

  # 8. Claude plugin manifest + marketplace validate
  if [ -f .claude-plugin/plugin.json ] && [ -f .claude-plugin/marketplace.json ]; then
    if command -v claude >/dev/null 2>&1; then
      # Run with a hard timeout in case the CLI hangs (e.g., interactive auth
      # prompt in a CI environment without credentials). Exit code 124 = timeout.
      if timeout 30 claude plugin validate . >/tmp/plugin-validate.out 2>&1; then
        ok "Claude plugin + marketplace manifests valid"
      else
        rc=$?
        if [ "$rc" -eq 124 ]; then
          skip "claude plugin validate timed out (likely an auth prompt in non-interactive CI)"
        elif grep -qiE "log in|please run.*login|not logged in|unauthorized|api key" /tmp/plugin-validate.out; then
          skip "claude plugin validate needs auth (skipping in this environment)"
        else
          fail "Claude plugin or marketplace validation failed"
          sed 's/^/      /' /tmp/plugin-validate.out | head -10
        fi
      fi
    else
      skip "claude CLI not installed (skipping plugin validation)"
    fi
  else
    fail "missing .claude-plugin/plugin.json or .claude-plugin/marketplace.json"
  fi

  # 8b. Agent Plugins v1 package (Hermes Agent): root plugin.json + mcp.json
  if python3 - <<'PY' >/tmp/agent-plugin.out 2>&1
import json, sys
errors = []
try:
    manifest = json.load(open('plugin.json'))
    mcp = json.load(open('mcp.json'))
except (OSError, ValueError) as exc:
    sys.exit(f'plugin.json or mcp.json unreadable: {exc}')
if manifest.get('$schema') != 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json':
    errors.append('plugin.json: wrong or missing $schema')
if manifest.get('version') != json.load(open('.claude-plugin/plugin.json')).get('version'):
    errors.append('plugin.json: version differs from .claude-plugin/plugin.json')
if set(mcp) != {'$schema', 'mcpServers'}:
    errors.append('mcp.json: top level must be exactly $schema + mcpServers')
if mcp.get('$schema') != 'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json':
    errors.append('mcp.json: wrong or missing $schema')
airbnb = mcp.get('mcpServers', {}).get('airbnb', {})
if '@openbnb/mcp-server-airbnb@0.3.0' not in airbnb.get('args', []):
    errors.append('mcp.json: airbnb is not pinned to @openbnb/mcp-server-airbnb@0.3.0')
if errors:
    sys.exit('\n'.join(errors))
PY
  then
    ok "Agent Plugins v1: plugin.json + mcp.json schema, version, Airbnb pin"
  else
    fail "Agent Plugins v1 manifest check failed"
    sed 's/^/      /' /tmp/agent-plugin.out | head -10
  fi

  # 8c. `hermes plugins validate` (needs an absolute path; the CLI may change cwd).
  # Any failed check, loader diagnostic (skill frontmatter, MCP entry), or a
  # security scan verdict other than "safe" fails. The scan is the same one
  # `hermes plugins install` runs, so a curl line that interpolates a *_KEY
  # variable in a SKILL.md blocks the install.
  if command -v hermes >/dev/null 2>&1; then
    timeout 180 hermes plugins validate --json "$REPO_DIR" >/tmp/hermes-validate.json 2>/tmp/hermes-validate.err
    rc=$?
    if [ "$rc" -eq 124 ]; then
      skip "hermes plugins validate timed out"
    elif python3 - <<'PY' >/tmp/hermes-validate.out 2>&1
import json, sys
try:
    report = json.load(open('/tmp/hermes-validate.json'))
except ValueError:
    sys.exit('hermes plugins validate did not return JSON')
checks = report.get('checks', [])
problems = [f"{c['name']}: {c['detail']}" for c in checks if not c.get('ok')]
problems += [f'warning: {w}' for w in report.get('warnings', [])]
if not any(c.get('name') == 'portable manifest' and c.get('ok') for c in checks):
    problems.append('portable manifest check missing or failed')
if not any(c.get('name') == 'security scan' and c.get('detail') == 'safe' for c in checks):
    problems.append('security scan verdict is not safe')
if problems or not report.get('ok'):
    sys.exit('\n'.join(problems) or 'hermes plugins validate reported ok=false')
PY
    then
      ok "hermes plugins validate: clean (skills + MCP servers load, security scan safe)"
    else
      fail "hermes plugins validate failed"
      sed 's/^/      /' /tmp/hermes-validate.out /tmp/hermes-validate.err | head -15
    fi
  else
    skip "hermes CLI not installed (skipping hermes plugins validate)"
  fi

  # 9. Agent file in sync with CLAUDE.md, with required frontmatter
  if [ -f agents/travel-hacker.md ]; then
    if diff -q CLAUDE.md agents/travel-hacker.md >/dev/null 2>&1; then
      # Verify required frontmatter fields
      missing_fields=()
      for field in name description model; do
        if ! awk '/^---$/{c++; next} c==1' agents/travel-hacker.md | grep -qE "^${field}:[[:space:]]"; then
          missing_fields+=("$field")
        fi
      done
      if [ "${#missing_fields[@]}" -eq 0 ]; then
        ok "agents/travel-hacker.md in sync with CLAUDE.md and has required frontmatter"
      else
        fail "agents/travel-hacker.md is missing required frontmatter fields: ${missing_fields[*]}"
      fi
      # Antigravity loads agents/ too and skips an agent whose model isn't one
      # of its tiers. Claude Code accepts `inherit`, so that is the shared value.
      agent_model=$(awk '/^---$/{c++; next} c==1 && /^model:/{sub(/^model:[[:space:]]*/, ""); print; exit}' agents/travel-hacker.md)
      case "$agent_model" in
        inherit|flash_lite|flash|pro) ok "agents/travel-hacker.md model ($agent_model) loads in Antigravity" ;;
        *) fail "agents/travel-hacker.md model '$agent_model' is not an Antigravity tier (inherit|flash_lite|flash|pro); Antigravity skips the agent" ;;
      esac
    else
      fail "agents/travel-hacker.md drifted from CLAUDE.md (run: bash scripts/sync-agent.sh)"
    fi
  else
    fail "agents/travel-hacker.md missing (run: bash scripts/sync-agent.sh)"
  fi

  # 9b. rules/AGENTS.md (Antigravity plugin rule) is CLAUDE.md minus frontmatter
  if bash scripts/sync-agent.sh --check >/tmp/sync-agent-check.out 2>&1; then
    if head -1 rules/AGENTS.md | grep -q '^---$'; then
      fail "rules/AGENTS.md starts with frontmatter; Antigravity would inject it as text (run: bash scripts/sync-agent.sh)"
    else
      ok "rules/AGENTS.md in sync with CLAUDE.md (frontmatter stripped)"
    fi
  else
    fail "rules/AGENTS.md or agents/travel-hacker.md drifted from CLAUDE.md (run: bash scripts/sync-agent.sh)"
    sed 's/^/      /' /tmp/sync-agent-check.out | head -5
  fi

  # 10. Plugin component discovery: skills/, .mcp.json present and parseable
  component_errors=0
  if [ ! -d skills ] || [ -z "$(ls -A skills 2>/dev/null)" ]; then
    fail "plugin: skills/ directory missing or empty"
    component_errors=$((component_errors+1))
  fi
  if [ ! -f .mcp.json ]; then
    fail "plugin: .mcp.json missing"
    component_errors=$((component_errors+1))
  elif ! python3 -c "import json; json.load(open('.mcp.json'))" 2>/dev/null; then
    fail "plugin: .mcp.json is not valid JSON"
    component_errors=$((component_errors+1))
  fi
  if [ "$component_errors" -eq 0 ]; then
    ok "plugin: components present (skills/, .mcp.json, agents/travel-hacker.md)"
  fi

  # 10b. Airbnb MCP server must be pinned (npx runs it with the user's env)
  MCP_CONFIGS=".mcp.json plugins/travel-hacking-toolkit/.mcp.json opencode.json mcp.json mcp_config.json .agents/mcp_config.json"
  if grep -q "mcp-server-airbnb@latest" $MCP_CONFIGS 2>/dev/null; then
    fail "MCP: @openbnb/mcp-server-airbnb is unpinned (@latest); pin an exact version"
  elif grep -q "PIN_EXACT_VERSION" $MCP_CONFIGS 2>/dev/null; then
    warn "MCP: Airbnb server version placeholder not filled in; it will not start until pinned (README: Pinning the Airbnb MCP server)"
  else
    ok "MCP: Airbnb server pinned to an exact version"
  fi

  # 10c. Antigravity plugin + workspace config (static, no agy needed)
  if ag_out=$(python3 - <<'PY' 2>&1
import json, re, sys

errors = []

def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception as e:
        errors.append(f'{path}: {e}')
        return None

# Keys allowed by https://antigravity.google/schemas/v1/plugin.json
# (additionalProperties: false).
ALLOWED = {
    '$schema', 'name', 'displayName', 'display_name', 'description', 'version',
    'disabled', 'logo', 'suggestedPrompts', 'suggested_prompts', 'skills',
    'author', 'homepage', 'repository', 'license', 'keywords', 'extensions',
}
manifest = load('.antigravity-plugin/plugin.json')
claude = load('.claude-plugin/plugin.json')
if manifest is not None:
    extra = sorted(set(manifest) - ALLOWED)
    if extra:
        errors.append(f'.antigravity-plugin/plugin.json: keys not in the Antigravity schema: {extra}')
    if manifest.get('$schema') != 'https://antigravity.google/schemas/v1/plugin.json':
        errors.append('.antigravity-plugin/plugin.json: $schema must be https://antigravity.google/schemas/v1/plugin.json')
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', manifest.get('name', '')):
        errors.append('.antigravity-plugin/plugin.json: name must be lowercase kebab-case')
    if claude is not None:
        for key in ('name', 'version'):
            if manifest.get(key) != claude.get(key):
                errors.append(f'.antigravity-plugin/plugin.json: {key} {manifest.get(key)!r} != .claude-plugin/plugin.json {claude.get(key)!r}')
    prompts = manifest.get('suggestedPrompts', [])
    if not prompts or len(prompts) > 3 or not all(isinstance(p, str) and p.strip() for p in prompts):
        errors.append('.antigravity-plugin/plugin.json: suggestedPrompts needs 1 to 3 non-empty strings')
    for key in ('displayName', 'description', 'author', 'license'):
        if not manifest.get(key):
            errors.append(f'.antigravity-plugin/plugin.json: missing {key}')

claude_mcp = load('.mcp.json')
ag_raw = {}
for path in ('mcp_config.json', '.agents/mcp_config.json'):
    try:
        with open(path, 'rb') as f:
            ag_raw[path] = f.read()
    except OSError as e:
        errors.append(f'{path}: {e}')
    cfg = load(path)
    if cfg is None:
        continue
    servers = cfg.get('mcpServers', {})
    if claude_mcp is not None and set(servers) != set(claude_mcp.get('mcpServers', {})):
        errors.append(f'{path}: servers {sorted(servers)} != .mcp.json {sorted(claude_mcp["mcpServers"])}')
    for name, entry in servers.items():
        if not (entry.get('serverUrl') or entry.get('url') or entry.get('command')):
            errors.append(f'{path}: server {name} needs serverUrl or command')
        if 'type' in entry or 'httpUrl' in entry:
            errors.append(f'{path}: server {name} uses a key Antigravity ignores (type/httpUrl)')
        if 'variables' in entry:
            errors.append(f'{path}: server {name} declares variables, which leaves the whole plugin off until filled in')
        # Antigravity MCP configs don't expand environment variables.
        refs = re.findall(r'\$\{([^}]+)\}', json.dumps(entry))
        bad = [r for r in refs if r not in ('PLUGIN_ROOT', 'PLUGIN_DATA')]
        if bad:
            errors.append(f'{path}: server {name} references {bad}; Antigravity passes these through literally')
if len(ag_raw) == 2 and ag_raw['mcp_config.json'] != ag_raw['.agents/mcp_config.json']:
    errors.append('.agents/mcp_config.json differs from mcp_config.json (keep them identical)')

if errors:
    print('\n'.join(errors))
    sys.exit(1)
PY
); then
    ok "Antigravity: plugin.json matches the schema, mcp_config.json and .agents/mcp_config.json agree with .mcp.json"
  else
    fail "Antigravity plugin or MCP config problems"
    printf '%s\n' "$ag_out" | sed 's/^/      /'
  fi

  # 10d. `agy plugin validate` (real loader). Multi-tool warnings that the
  # Antigravity docs call expected are allowed: .mcp.json / mcp.json (Claude
  # Code's file), root AGENTS.md (workspace rule for every tool), and a root
  # plugin.json shadowed by .antigravity-plugin/plugin.json. Any error or any
  # other warning fails. See antigravity.google/docs/build-plugins
  # ("Warnings in multi-tool repositories").
  if command -v agy >/dev/null 2>&1; then
    timeout 120 agy plugin validate --json . >/tmp/agy-validate.json 2>/tmp/agy-validate.err
    rc=$?
    if [ "$rc" -eq 124 ]; then
      skip "agy plugin validate timed out"
    elif agy_summary=$(python3 - /tmp/agy-validate.json <<'PY' 2>&1
import json, sys
try:
    report = json.load(open(sys.argv[1]))
except Exception as e:
    print(f'could not parse agy output: {e}')
    sys.exit(1)
manifest = report.get('manifest')
allowed = {'.mcp.json', 'mcp.json', 'AGENTS.md'}
bad = [
    f for f in report.get('findings', [])
    if f.get('severity') == 'error'
    or (f.get('severity') == 'warning'
        and f.get('file') not in allowed
        and not (f.get('file') == 'plugin.json' and manifest != 'plugin.json'))
]
for f in bad:
    print(f"{f.get('severity')}: {f.get('file')}: {f.get('message')}")
c = report.get('components', {})
if not bad:
    print(f"{c.get('skills', 0)} skills, {c.get('mcpServers', 0)} MCP servers, {c.get('rules', 0)} rule, {c.get('agents', 0)} agent")
sys.exit(1 if bad else 0)
PY
); then
      ok "agy plugin validate: 0 errors, only expected multi-tool warnings ($agy_summary)"
    else
      fail "agy plugin validate reported problems"
      printf '%s\n' "$agy_summary" | sed 's/^/      /'
      sed 's/^/      /' /tmp/agy-validate.err | head -5
    fi
  else
    skip "agy CLI not installed (skipping Antigravity plugin validation)"
  fi

  # 11. All Python scripts compile
  py_errors=0
  for py in scripts/*.py; do
    [ -e "$py" ] || continue
    if ! python3 -m py_compile "$py" 2>/tmp/pycompile.out; then
      echo "      py_compile failed: $py"
      sed 's/^/        /' /tmp/pycompile.out
      py_errors=$((py_errors+1))
    fi
  done
  if [ "$py_errors" -eq 0 ]; then
    ok "all Python scripts compile"
  else
    fail "$py_errors Python script(s) failed to compile"
  fi

  # 12. All shell scripts parse (bash -n)
  sh_errors=0
  for sh in scripts/*.sh; do
    [ -e "$sh" ] || continue
    if ! bash -n "$sh" 2>/tmp/bashn.out; then
      echo "      bash -n failed: $sh"
      sed 's/^/        /' /tmp/bashn.out
      sh_errors=$((sh_errors+1))
    fi
  done
  if [ "$sh_errors" -eq 0 ]; then
    ok "all shell scripts parse (bash -n)"
  else
    fail "$sh_errors shell script(s) failed to parse"
  fi

  # 13. All data files are valid JSON
  json_errors=0
  for jf in data/*.json; do
    [ -e "$jf" ] || continue
    if ! python3 -c "import json,sys; json.load(open(sys.argv[1]))" "$jf" 2>/dev/null; then
      echo "      invalid JSON: $jf"
      json_errors=$((json_errors+1))
    fi
  done
  if [ "$json_errors" -eq 0 ]; then
    ok "all data/*.json are valid JSON"
  else
    fail "$json_errors data file(s) are not valid JSON"
  fi

  # 14. No expired bonus still listed as active (warns; refresh, don't block CI)
  if [ -f data/transfer-bonuses.json ] && command -v jq >/dev/null 2>&1; then
    today_iso=$(date +%Y-%m-%d)
    expired=$(jq -r --arg today "$today_iso" \
      '[.active_bonuses[]? | select(.end_date_inclusive != null and .end_date_inclusive < $today) | .id] | .[]' \
      data/transfer-bonuses.json 2>/dev/null)
    if [ -z "$expired" ]; then
      ok "no expired bonuses listed as active in transfer-bonuses.json"
    else
      n=$(printf '%s\n' "$expired" | grep -c .)
      warn "$n expired bonus(es) still marked active in transfer-bonuses.json (run: python3 scripts/refresh-transfer-bonuses.py)"
      printf '%s\n' "$expired" | sed 's/^/        /'
    fi
  fi
fi

# --- Agent invocations ---

if [ "$QUICK" -eq 1 ]; then
  echo ""
  echo "=== Agent invocations skipped (--quick) ==="
else
  echo ""
  echo "=== Agent invocations ==="

  # Use double quotes inside the prompt strings to avoid shell-quoting issues with apostrophes.
  STARTUP_PROMPT='Reply with exactly: "OK". Then list any warnings or errors from skill loading. Do not search anything else.'
  TRAVEL_PROMPT='I am flexible on dates and want to fly SFO to Tokyo in business class around mid-August 2026. What should I do? Do not actually search anything yet. Just tell me which 3 skills you would load first to plan this and why. Be concise.'

  test_agent() {
    local name="$1"
    local binary="$2"
    shift 2
    local -a cmd=("$@")
    if ! command -v "$binary" >/dev/null 2>&1; then
      skip "$name: $binary not installed (skipping)"
      return
    fi

    # Startup test (pass prompt as a single argument to avoid shell-quoting bugs)
    local startup_out
    startup_out=$(timeout 60 "${cmd[@]}" "$STARTUP_PROMPT" 2>&1 || true)
    if echo "$startup_out" | grep -qi "OK"; then
      ok "$name: startup clean"
    else
      fail "$name: startup did not return OK"
      echo "      ---output---"
      echo "$startup_out" | tail -10 | sed 's/^/      /'
    fi

    # Skill discovery test
    # Required skills: lessons-learned (must be loaded before any award search)
    #                  flight-search-strategy (canonical search workflow)
    # Plus at least one date-flexibility skill (award-calendar) since the prompt mentions flexibility.
    local travel_out
    travel_out=$(timeout 120 "${cmd[@]}" "$TRAVEL_PROMPT" 2>&1 || true)

    local missing_required=()
    for required in lessons-learned flight-search-strategy; do
      if ! echo "$travel_out" | grep -q "$required"; then
        missing_required+=("$required")
      fi
    done

    local found_optional=0
    for skill in award-calendar award-sweet-spots awardwallet seats-aero points-valuations partner-awards; do
      if echo "$travel_out" | grep -q "$skill"; then
        found_optional=$((found_optional+1))
      fi
    done

    if [ "${#missing_required[@]}" -eq 0 ] && [ "$found_optional" -ge 1 ]; then
      ok "$name: skill discovery (loaded lessons-learned + flight-search-strategy + $found_optional supporting skills)"
    elif [ "${#missing_required[@]}" -gt 0 ]; then
      fail "$name: missing required skill(s): ${missing_required[*]}"
      echo "      ---output---"
      echo "$travel_out" | tail -15 | sed 's/^/      /'
    else
      fail "$name: no supporting skills loaded"
      echo "      ---output---"
      echo "$travel_out" | tail -15 | sed 's/^/      /'
    fi
  }

  test_agent codex     codex     codex exec
  test_agent claude    claude    claude --plugin-dir "$REPO_DIR" -p
  test_agent opencode  opencode  opencode run
  test_agent antigravity agy     agy -p
fi

echo ""
echo "=== Summary ==="
echo "  Passed: $PASS"
echo "  Failed: $FAIL"
[ "$WARN" -gt 0 ] && echo "  Warnings: $WARN (non-blocking; see [!] lines above)"

if [ "$FAIL" -gt 0 ]; then
  exit 1
fi