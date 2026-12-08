#!/usr/bin/env python3
"""Static checks on the MCP server configs (no network).

The Airbnb server is fetched from npm by `npx` on every session and inherits
the user's environment, so it must be pinned to one version (the same in
every config) and must not be told to ignore robots.txt.

Run:
    python3 -m unittest discover -s scripts/tests
"""

import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACKAGE = "@openbnb/mcp-server-airbnb"


def _airbnb_args():
    claude = json.loads((REPO / ".mcp.json").read_text())["mcpServers"]["airbnb"]
    codex = json.loads(
        (REPO / "plugins" / "travel-hacking-toolkit" / ".mcp.json").read_text()
    )["mcpServers"]["airbnb"]
    opencode = json.loads((REPO / "opencode.json").read_text())["mcp"]["airbnb"]
    hermes = json.loads((REPO / "mcp.json").read_text())["mcpServers"]["airbnb"]
    return {
        ".mcp.json": [claude["command"], *claude["args"]],
        "plugins/travel-hacking-toolkit/.mcp.json": [codex["command"], *codex["args"]],
        "opencode.json": list(opencode["command"]),
        "mcp.json": [hermes["command"], *hermes["args"]],
    }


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


if __name__ == "__main__":
    unittest.main()
