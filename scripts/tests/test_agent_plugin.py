#!/usr/bin/env python3
"""Static checks on the Agent Plugins v1 package (root plugin.json + mcp.json).

Hermes Agent installs the repo as a portable Agent Plugins v1 package. Its
loader rejects unknown mcp.json keys and unknown server fields, and it does
not expand ${VAR} in remote headers, so keyed servers stay out of mcp.json.

Run:
    python3 -m unittest discover -s scripts/tests
"""

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
PLUGIN_FIELDS = {"$schema", "name", "version", "description", "author", "homepage",
                 "repository", "license", "keywords", "extensions"}
NAME_RE = re.compile(r"^(?!.*(?:--|\.\.))[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?$")


def _load(path):
    return json.loads((REPO / path).read_text())


class PluginManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = _load("plugin.json")

    def test_schema_and_fields(self):
        self.assertEqual(self.manifest.get("$schema"), PLUGIN_SCHEMA)
        self.assertLessEqual(set(self.manifest), PLUGIN_FIELDS)
        self.assertRegex(self.manifest["name"], NAME_RE)
        self.assertLessEqual(set(self.manifest["author"]), {"name", "email", "url"})

    def test_matches_claude_manifest(self):
        claude = _load(".claude-plugin/plugin.json")
        for field in ("name", "version", "license", "homepage", "repository"):
            self.assertEqual(self.manifest[field], claude[field], field)


class McpConfigTests(unittest.TestCase):
    def setUp(self):
        self.config = _load("mcp.json")
        self.servers = self.config["mcpServers"]

    def test_top_level_shape(self):
        self.assertEqual(set(self.config), {"$schema", "mcpServers"})
        self.assertEqual(self.config["$schema"], MCP_SCHEMA)

    def test_server_fields(self):
        for name, server in self.servers.items():
            if server.get("type") == "stdio":
                self.assertLessEqual(set(server), {"type", "command", "args", "env", "cwd"}, name)
            else:
                self.assertEqual(server.get("type"), "streamable-http", name)
                self.assertLessEqual(set(server), {"type", "url", "headers"}, name)
                self.assertTrue(server["url"].startswith("https://"), name)

    def test_no_env_placeholders(self):
        # Hermes passes remote headers through verbatim; a ${VAR} would be sent literally.
        self.assertNotIn("${", (REPO / "mcp.json").read_text())

    def test_same_servers_as_claude_config_minus_keyed(self):
        claude = _load(".mcp.json")["mcpServers"]
        keyless = {name for name, server in claude.items() if "headers" not in server}
        self.assertEqual(set(self.servers), keyless)
        for name in keyless:
            if "url" in claude[name]:
                self.assertEqual(self.servers[name]["url"], claude[name]["url"], name)


if __name__ == "__main__":
    unittest.main()
