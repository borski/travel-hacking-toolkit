#!/usr/bin/env python3
"""Static checks on the MCP server configs (no network).

The Airbnb server is fetched from npm by `npx` on every session and inherits
the user's environment, so it must be pinned to one version (the same in
every config) and must not be told to ignore robots.txt.

Antigravity reads its own `mcp_config.json` (plugin root) and
`.agents/mcp_config.json` (workspace), so those must list the same servers as
the other tools' configs and must not rely on environment variable expansion,
which Antigravity MCP configs don't do.

Run:
    python3 -m unittest discover -s scripts/tests
"""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACKAGE = "@openbnb/mcp-server-airbnb"
ANTIGRAVITY_CONFIGS = ("mcp_config.json", ".agents/mcp_config.json")
ANTIGRAVITY_SCHEMA = "https://antigravity.google/schemas/v1/plugin.json"
# Top-level keys allowed by the Antigravity plugin manifest schema
# (additionalProperties: false).
ANTIGRAVITY_MANIFEST_KEYS = {
    "$schema", "name", "displayName", "display_name", "description", "version",
    "disabled", "logo", "suggestedPrompts", "suggested_prompts", "skills",
    "author", "homepage", "repository", "license", "keywords", "extensions",
}


def _load(rel):
    return json.loads((REPO / rel).read_text())


def _airbnb_args():
    claude = _load(".mcp.json")["mcpServers"]["airbnb"]
    codex = _load("plugins/travel-hacking-toolkit/.mcp.json")["mcpServers"]["airbnb"]
    opencode = _load("opencode.json")["mcp"]["airbnb"]
    hermes = _load("mcp.json")["mcpServers"]["airbnb"]
    args = {
        ".mcp.json": [claude["command"], *claude["args"]],
        "plugins/travel-hacking-toolkit/.mcp.json": [codex["command"], *codex["args"]],
        "opencode.json": list(opencode["command"]),
        "mcp.json": [hermes["command"], *hermes["args"]],
    }
    for rel in ANTIGRAVITY_CONFIGS:
        entry = _load(rel)["mcpServers"]["airbnb"]
        args[rel] = [entry["command"], *entry["args"]]
    return args


def _package_spec(argv):
    specs = [a for a in argv if a.startswith(PACKAGE)]
    return specs[0] if specs else None


class AirbnbMcpConfigTests(unittest.TestCase):
    def test_package_is_version_pinned(self):
        for name, argv in _airbnb_args().items():
            spec = _package_spec(argv)
            self.assertIsNotNone(spec, name)
            version = spec[len(PACKAGE):].lstrip("@")
            self.assertTrue(version, f"{name}: {spec} has no version")
            self.assertNotEqual(version, "latest", f"{name}: {spec} is unpinned")

    def test_same_version_everywhere(self):
        specs = {name: _package_spec(argv) for name, argv in _airbnb_args().items()}
        self.assertEqual(len(set(specs.values())), 1, specs)

    def test_robots_txt_is_respected(self):
        for name, argv in _airbnb_args().items():
            self.assertNotIn("--ignore-robots-txt", argv, name)


class AntigravityMcpConfigTests(unittest.TestCase):
    def test_workspace_and_plugin_configs_are_identical(self):
        plugin = (REPO / "mcp_config.json").read_bytes()
        workspace = (REPO / ".agents" / "mcp_config.json").read_bytes()
        self.assertEqual(plugin, workspace)

    def test_same_servers_as_other_tools(self):
        expected = set(_load(".mcp.json")["mcpServers"])
        self.assertEqual(expected, set(_load("opencode.json")["mcp"]))
        for rel in ANTIGRAVITY_CONFIGS:
            self.assertEqual(set(_load(rel)["mcpServers"]), expected, rel)

    def test_remote_urls_match_claude_config(self):
        claude = _load(".mcp.json")["mcpServers"]
        for rel in ANTIGRAVITY_CONFIGS:
            for name, entry in _load(rel)["mcpServers"].items():
                if "url" in claude[name]:
                    self.assertEqual(entry.get("serverUrl"), claude[name]["url"], f"{rel}: {name}")

    def test_entries_use_antigravity_keys(self):
        for rel in ANTIGRAVITY_CONFIGS:
            for name, entry in _load(rel)["mcpServers"].items():
                self.assertTrue(entry.get("serverUrl") or entry.get("command"), f"{rel}: {name}")
                self.assertNotIn("type", entry, f"{rel}: {name}")
                self.assertNotIn("httpUrl", entry, f"{rel}: {name}")

    def test_no_environment_variable_references(self):
        # Antigravity passes ${VAR} through literally unless it's a declared
        # plugin variable, and declared variables switch the whole plugin off
        # until filled in. Only the plugin path variables are expanded.
        for rel in ANTIGRAVITY_CONFIGS:
            for name, entry in _load(rel)["mcpServers"].items():
                self.assertNotIn("variables", entry, f"{rel}: {name}")
                refs = re.findall(r"\$\{([^}]+)\}", json.dumps(entry))
                extra = [r for r in refs if r not in ("PLUGIN_ROOT", "PLUGIN_DATA")]
                self.assertEqual(extra, [], f"{rel}: {name}")

    def test_liteapi_ships_disabled(self):
        # LiteAPI needs a key that Antigravity can't read from the environment.
        for rel in ANTIGRAVITY_CONFIGS:
            self.assertIs(_load(rel)["mcpServers"]["liteapi"].get("disabled"), True, rel)


class AntigravityManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = _load(".antigravity-plugin/plugin.json")
        self.claude = _load(".claude-plugin/plugin.json")

    def test_only_schema_keys(self):
        self.assertEqual(set(self.manifest) - ANTIGRAVITY_MANIFEST_KEYS, set())
        self.assertEqual(self.manifest["$schema"], ANTIGRAVITY_SCHEMA)

    def test_name_and_version_match_claude_plugin(self):
        self.assertRegex(self.manifest["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertEqual(self.manifest["name"], self.claude["name"])
        self.assertEqual(self.manifest["version"], self.claude["version"])

    def test_listing_fields(self):
        prompts = self.manifest["suggestedPrompts"]
        self.assertTrue(1 <= len(prompts) <= 3, prompts)
        self.assertTrue(all(p.strip() for p in prompts))
        self.assertTrue(120 <= len(self.manifest["description"]) <= 160,
                        len(self.manifest["description"]))
        author = self.manifest["author"]
        self.assertEqual(set(author) - {"name", "email", "url"}, set())
        self.assertTrue(author["url"].startswith("https://"))


class AntigravityRuleTests(unittest.TestCase):
    def test_rule_is_claude_md_without_frontmatter(self):
        source = (REPO / "CLAUDE.md").read_text()
        rule = (REPO / "rules" / "AGENTS.md").read_text()
        self.assertTrue(source.startswith("---\n"))
        self.assertFalse(rule.startswith("---"))
        body = source.split("\n---\n", 1)[1].lstrip("\n")
        self.assertEqual(rule, body)

    def test_rule_fits_antigravity_cap(self):
        for rel in ("CLAUDE.md", "rules/AGENTS.md"):
            self.assertLessEqual((REPO / rel).stat().st_size, 24000, rel)

    def test_agent_model_is_portable(self):
        # Antigravity accepts inherit|flash_lite|flash|pro and skips the agent
        # otherwise. Claude Code accepts inherit too.
        agent = (REPO / "agents" / "travel-hacker.md").read_text()
        frontmatter = agent.split("\n---\n", 1)[0]
        self.assertIn("\nmodel: inherit", frontmatter)


if __name__ == "__main__":
    unittest.main()
