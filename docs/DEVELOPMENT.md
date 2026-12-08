# Development Guide

How the toolkit is built, the conventions that hold it together, and how to reason about a change. Read this before you modify skills, data, scripts or `CLAUDE.md`. It's written so a future session, possibly on a smaller model, can follow the reasoning and not just the facts.

`CONTRIBUTING.md` covers the mechanics of a pull request (frontmatter fields, the metadata TSV, the hard rules). This file covers the architecture and the design principles behind it.

## What this repo is

There's no application here. The product is **prompt-ware** that runs inside several agent runtimes: OpenCode, Claude Code, Codex and Antigravity, plus Hermes Agent through the Agent Plugins package.

| Layer | Location | What it is |
|-------|----------|------------|
| Runtime prompt | `CLAUDE.md` | The agent's mindset, proactive behaviors and output rules. Source of truth for every runtime. |
| Runtime aliases | `AGENTS.md` (symlink to `CLAUDE.md`) | OpenCode, Codex and Antigravity (in a clone) read `AGENTS.md` as project instructions. Never edit the symlink, edit `CLAUDE.md`. |
| Plugin agent mirror | `agents/travel-hacker.md` | Byte-for-byte copy of `CLAUDE.md` for the Claude Code plugin. Antigravity loads it too, so its `model` must stay `inherit`. Plugin agents must be real files, so symlinks don't work. Regenerate with `bash scripts/sync-agent.sh`. |
| Plugin rule mirror | `rules/AGENTS.md` | `CLAUDE.md` with the frontmatter stripped, for the Antigravity plugin (plugins load rules only from `rules/`, and `AGENTS.md` takes no frontmatter). `bash scripts/sync-agent.sh` writes it along with the agent mirror. |
| Skills | `plugins/travel-hacking-toolkit/skills/*/SKILL.md` | On-demand knowledge modules. This is the real directory. Root `skills/` is a symlink to it, and `.claude/skills`, `.opencode/skills` and `.agents/skills` are symlinks to `skills/`. Create files in the real directory once. |
| Skill metadata | `scripts/skill-meta.tsv` | Source of truth for the managed frontmatter fields (`category`, `summary`, `api_key`, `docker_image`). `scripts/sync-skill-frontmatter.py` writes them into each `SKILL.md`. |
| Reference data | `data/*.json` | Cached facts with freshness metadata. The agent reads these instead of re-deriving stable facts. |
| Personal overlay | `data/*.local.json`, `CLAUDE.local.md` | One user's wallet, boosters and preferences. Gitignored. Never commit them and never copy their contents into shared files. Shipped `data/*.example.json` files show the shape. |
| Scripts | `scripts/` | Deterministic math and lookups (`calc_distance.py`, `data_status.py`, `best-card.py`), scrapers (`refresh-*.py`, `statusmatcher.py`), infrastructure (`smoke-test.sh`, `gen-skill-tables.sh`, `sync-agent.sh`). |
| Unit tests | `scripts/tests/`, `skills/*/tests/` | Offline `unittest` suites. `bash scripts/run-unit-tests.sh` runs all of them. |
| MCP config | `opencode.json`, `.mcp.json`, `plugins/travel-hacking-toolkit/.mcp.json`, `mcp.json`, `mcp_config.json`, `.agents/mcp_config.json` | One file per runtime (OpenCode, Claude Code, Codex plugin, Hermes, Antigravity plugin, Antigravity clone). The two Antigravity files are identical. A server change goes into all of them. Hermes and Antigravity don't expand `${VAR}`, so LiteAPI is left out of `mcp.json` and ships disabled in the Antigravity files. |
| Plugin manifests | `.claude-plugin/`, `.agents/plugins/`, `plugins/travel-hacking-toolkit/.codex-plugin/`, `plugin.json`, `.antigravity-plugin/plugin.json` | Claude Code, Codex, Hermes and Antigravity install paths. The Claude and Antigravity manifest descriptions state the skill count. `.antigravity-plugin/plugin.json` takes precedence over the root `plugin.json` in Antigravity. |
| Generated docs | Skill tables in `README.md` and `llms.txt` | Generated from skill frontmatter by `bash scripts/gen-skill-tables.sh`. Never hand-edit between the `BEGIN`/`END` markers. |
| Git hook | `scripts/hooks/pre-commit` | Re-syncs the agent and rule mirrors when `CLAUDE.md` is staged. `bash scripts/install-hooks.sh` installs it, and `setup.sh` runs that for you. |
| CI | `.github/workflows/` | `smoke-test.yml` runs the quick smoke test and the unit tests on every PR. `refresh-data.yml` refreshes the scriptable data files weekly. |

## Design principles

**1. Every stored number is a cache. Reality is the source of truth.**
Loyalty data rots fast. Transfer bonuses end on a date, card categories change overnight and partnerships end. Any skill that stores a number must also say when and how to re-verify it live. Any data file that stores a number must carry `_meta.last_updated` and `_meta.staleness_days`.

**2. Deterministic math lives in scripts. Judgment lives in skills.**
A script computes (distance, cents per point, expiry status). The `SKILL.md` tells the agent when to trust the script, what to verify first and how to present the result. Never make a skill recompute by hand what a script already does. Never bury a judgment call inside a script.

**3. Fail closed on data. Fail open on UX.**
Refresh scripts never fabricate. A value is written only when it parses next to an explicit unit, and if nothing parses the script exits nonzero and writes nothing. The agent, on the other hand, degrades gracefully. A missing API key silently drops that source and the search continues. Don't interrogate the user about keys.

**4. Enforcement beats instruction.**
If a rule matters, encode it in three places: the data (`_meta` freshness fields, explicit end dates), the skill (a mandatory gate step) and a check that fails loudly (`smoke-test.sh` or a unit test). Prompts get skipped under context pressure. Tests don't.

**5. Confidence is explicit.**
Data entries carry `VERIFIED`, `LIKELY` or `UNVERIFIED` and a source. VERIFIED means read on the program's or issuer's own page on the stated date. LIKELY means several secondary sources agree. UNVERIFIED means one secondary source or an inference. When you add a fact you couldn't fully confirm, label it. Don't launder uncertainty into confident-looking JSON.

## Conventions

### Data files

- Every `data/*.json` has `_meta.last_updated` (ISO date) and `_meta.staleness_days` (TTL). `scripts/check-data-freshness.sh` reports files past their TTL. The smoke test warns on staleness and fails on a missing or unparseable date.
- When you correct a fact, bump `last_updated` and record what you checked, with the date, in `_meta`. A future session needs to know what "updated" covered.
- Time-bounded facts (a bonus end date, a scheduled ratio change, an alliance exit) go in the data with the date, plus a note telling the agent what to do once it passes.
- Skills quote the as-of date next to any value they take from a file. `python3 scripts/data_status.py age data/<file>.json` prints it with a warning when the file is past its TTL.
- Committed data has to work for any user. Personal data goes in `*.local.json`.

### Skills

- Frontmatter needs `name` (matches the directory), `description` and the managed fields from `scripts/skill-meta.tsv`. The description is how auto-loading works, so pack it with literal trigger phrases.
- No colons, quotes or backticks in frontmatter values. OpenCode's parser breaks on them, and `sync-skill-frontmatter.py` refuses them.
- After adding or renaming a skill, or editing a summary: update the TSV, run `python3 scripts/sync-skill-frontmatter.py`, then `bash scripts/gen-skill-tables.sh`. Update the skill count in `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` and `.antigravity-plugin/plugin.json`.
- Keep each `SKILL.md` body (everything after the frontmatter) at or under 24,000 bytes. Antigravity drops the rest, and the smoke test fails on it. Move rarely needed material to `skills/<name>/references/` and point to it, as `seats-aero` does.
- Write skills as ordered decision sequences ("run these steps in order, each can end the analysis"), not essays. A smaller model executes numbered gates reliably and improvises badly from prose.
- Negative knowledge is as valuable as positive. "These programs do NOT allow stopovers" stops the agent from inventing the happy path.
- Only reference tools the toolkit ships. A skill that calls an MCP server or script that isn't in this repo fails for every other user.
- If a skill must fire proactively and not just on request, it also needs a trigger in the Proactive Behaviors section of `CLAUDE.md`. Skills auto-load on topic. `CLAUDE.md` drives the always-do-this workflows.

### CLAUDE.md

- It's the runtime prompt for every tool. Keep it under 24,000 bytes, Antigravity's per-file rule cap, which is tighter than Claude Code's 40k-character warning (the smoke test enforces both and warns past 22,800 bytes). Deep knowledge goes in skills. `CLAUDE.md` holds orientation, proactive triggers and pointers.
- It starts with YAML frontmatter, which the plugin agent mirror needs. After any edit, run `bash scripts/sync-agent.sh` and commit all three files (`CLAUDE.md`, `agents/travel-hacker.md`, `rules/AGENTS.md`) together. The pre-commit hook does this for you once installed.

### Scripts

- Python is standard library only. There are no pip dependencies anywhere in the repo.
- Bash must pass `bash -n`. macOS has no `timeout` binary, so reuse the shim in `smoke-test.sh`.
- Anything that touches the network bounds its time and never blocks session start.
- New logic gets an offline unit test in `scripts/tests/` (or `skills/<name>/tests/` for skill-local scripts). Load the script with `importlib` like the existing tests do, and pass file paths in rather than reading the user's real files.

## How to think through a change

Expired transfer bonuses are the template. A bonus listed as active after its end date leads the agent to promise a ratio the user won't get.

1. **Symptom.** `transfer-bonuses.json` lists a bonus as active after it ended.
2. **Ask why it was possible, not just what's wrong.** The file is a snapshot, nothing checked expiry at read time, and nothing asserted "active means not expired."
3. **Fix every layer, not just the instance.** The data gets refreshed weekly by `refresh-data.yml`. `scripts/data_status.py bonuses` treats any past end date as expired at read time. The smoke test warns on any past-dated active bonus.
4. **Leave the lesson where the next agent will trip over it.** The skill's gate step states the rule, so it reads as earned, not arbitrary.

Use the same shape for any bug. Patch the instance, then ask which convention or check would have caught the whole class, and add it.

## Testing

- `bash scripts/smoke-test.sh --quick` runs the static checks: setup script syntax, skill frontmatter, `CLAUDE.md` size, data freshness, table drift, plugin manifests, agent and rule mirror sync, the Antigravity manifest and MCP files (plus `agy plugin validate` when `agy` is installed), Python compile, `bash -n` and JSON validity. Run it after every change. It's fast.
- `bash scripts/run-unit-tests.sh` runs every offline unit test suite. CI runs it next to the quick smoke test.
- `bash scripts/smoke-test.sh` (full) also starts codex, claude, opencode and agy with a real travel question and checks that each picks sensible skills. Missing CLIs are skipped. Run it before opening a PR.

## Where the earn side lives

Most of the toolkit is about redeeming points. The earn side answers which card to get, which card to use and what to stack on a purchase.

- **Swipe optimization:** the `best-card-for-spend` skill, `scripts/best-card.py` and the user's `data/my-cards.local.json` (template in `data/my-cards.example.json`). Category parents and merchant names live in `data/merchant-categories.json`, not in the script. Tests are in `scripts/tests/test_best_card.py`.
- **Acquisition:** the `card-strategy` skill (Year 1 and Year 2 ROI, keep, downgrade or cancel) and `data/issuer-rules.json`, which holds each issuer's application and bonus rules with a confidence label and sources per rule. `scripts/tests/test_issuer_rules.py` checks every rule is labeled and each issuer's label is its weakest rule.
- **Stacking:** the checklist in `best-card-for-spend`, with the user's portals and promo sources in `data/earn-stack.local.json` (template in `data/earn-stack.example.json`). No rates are stored there. They're looked up live.

Keep the split when extending it: personal facts in `*.local.*`, reasoning in skills, math in scripts, and an explicit live-check step for anything that changes.

## Sharp edges

- **Seats.aero data is cached, not live.** Check `ComputedLastSeen`.
- **SerpAPI inflates flight prices.** Duffel is GDS truth. The full source hierarchy lives in the `lessons-learned` skill.
- **LiteAPI's sort param is an array of objects.** Passing `top_picks` explicitly gets rejected because it's the default only. Details are in the hotels section of `CLAUDE.md`.
- **`python3 -m py_compile` leaves `__pycache__/` behind.** It's gitignored and harmless.
- **`check-data-freshness.sh` skips `data/*.local.json`.** Personal files aren't shipped data, so their age never fails the smoke test. Example files are checked like any other data file.
- **Each runtime has its own MCP file.** Fix a server in one and forget the other two, and only one runtime gets the fix.
