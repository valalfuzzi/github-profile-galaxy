"""Tests for scripts/build.py. No network: the GitHub response is invented data."""
from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402

FIXTURE = json.loads((HERE / "fixtures" / "octo-dev.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 13, tzinfo=timezone.utc)


def empty_payload() -> dict:
    p = copy.deepcopy(FIXTURE)
    user = p["data"]["user"]
    user["repositories"]["nodes"] = []
    user["contributionsCollection"]["contributionCalendar"] = {"totalContributions": 0, "weeks": []}
    user["followers"]["totalCount"] = 0
    return p


class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copy(ROOT / "README.template.md", self.tmp)
        shutil.copy(ROOT / "profile.json", self.tmp)
        self.cfg = build.load_config(self.tmp / "profile.json")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_build(self, payload=FIXTURE):
        return build.build(payload, self.cfg, "octo-dev", self.tmp, now=NOW)

    def assert_valid_svgs(self):
        svgs = sorted((self.tmp / "assets").glob("*.svg"))
        self.assertTrue(svgs)
        for f in svgs:
            root = ET.fromstring(f.read_text(encoding="utf-8"))  # raises if malformed
            self.assertTrue(root.tag.endswith("svg"), f.name)
        return {f.name for f in svgs}

    def test_writes_well_formed_svgs(self):
        self.run_build()
        names = self.assert_valid_svgs()
        self.assertTrue({"galaxy.svg", "projects.svg", "stack.svg"} <= names)
        self.assertEqual(len([n for n in names if n.startswith("link-")]), len(self.cfg["links"]))

    def test_readme_placeholders_filled(self):
        self.run_build()
        readme = (self.tmp / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("{{", readme)
        self.assertIn("Your Name", readme)
        self.assertIn("https://github.com/octo-dev", readme)
        self.assertIn("<b>6</b> public repositories", readme)
        self.assertIn("## Brightest stars", readme)

    def test_galaxy_labels_never_overlap(self):
        # Eight repos with long names: every label stays inside the card, no two overlap.
        import re
        p = copy.deepcopy(FIXTURE)
        nodes = p["data"]["user"]["repositories"]["nodes"]
        base = nodes[0]
        long_names = ["invented-long-repository-name-%d" % i for i in range(8)]
        p["data"]["user"]["repositories"]["nodes"] = [dict(copy.deepcopy(base), name=n) for n in long_names]
        self.run_build(p)
        svg = (self.tmp / "assets" / "galaxy.svg").read_text(encoding="utf-8")
        boxes = []
        for m in re.finditer(r'<text x="([\d.]+)" y="([\d.]+)" text-anchor="(start|end)"[^>]*>([^<]+)<tspan[^>]*>★ (\d+)', svg):
            x, y, anchor, name, stars = float(m[1]), float(m[2]), m[3], m[4].strip(), m[5]
            width = (len(name) + len(stars) + 3) * 6.8
            x1 = x if anchor == "start" else x - width
            self.assertGreaterEqual(x1, 12)
            self.assertLessEqual(x1 + width, 840 - 12)
            boxes.append((x1, x1 + width, y))
        self.assertEqual(len(boxes), 8)
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                overlap_x = min(a[1], b[1]) - max(a[0], b[0]) > 0
                self.assertFalse(overlap_x and abs(a[2] - b[2]) < 14, (a, b))

    def test_profile_repo_is_left_out(self):
        s = self.run_build()
        self.assertNotIn("octo-dev", [r["name"] for r in s["repos"]])
        self.assertEqual(s["stars"], 42 + 17 + 9 + 5 + 2 + 1)
        self.assertEqual(s["projects"][0]["name"], "tiny-weather")

    def test_zero_repos_does_not_crash(self):
        s = self.run_build(empty_payload())
        self.assertEqual(s["repos"], [])
        self.assert_valid_svgs()
        self.assertIn("No public repositories yet.", (self.tmp / "assets" / "projects.svg").read_text())
        self.assertIn("<b>0</b> public repositories", (self.tmp / "README.md").read_text())

    def test_config_drives_text_and_colors(self):
        self.cfg["name"] = "Ada <Dev>"
        self.cfg["sections"]["stack"] = "Tools"
        self.cfg["colors"]["accent"] = "#ff00aa"
        self.run_build()
        readme = (self.tmp / "README.md").read_text(encoding="utf-8")
        self.assertIn("Ada &lt;Dev&gt;", readme)
        self.assertIn("## Tools", readme)
        self.assertIn("#ff00aa", (self.tmp / "assets" / "galaxy.svg").read_text())

    def test_old_link_pills_are_removed(self):
        self.run_build()
        self.cfg["links"] = self.cfg["links"][:1]
        self.run_build()
        self.assertEqual(len(list((self.tmp / "assets").glob("link-*.svg"))), 1)

    def test_api_errors_stop_the_build(self):
        with self.assertRaises(SystemExit):
            build.unwrap({"errors": [{"message": "Bad credentials"}]})
        with self.assertRaises(SystemExit):
            build.unwrap({"data": {"user": None}})


class ConfigTest(unittest.TestCase):
    def test_username_order(self):
        cfg = {"username": "from-config"}
        self.assertEqual(build.resolve_username(cfg, {"PROFILE_USERNAME": "from-env"}), "from-env")
        self.assertEqual(build.resolve_username(cfg, {"GITHUB_REPOSITORY_OWNER": "owner"}), "from-config")
        self.assertEqual(build.resolve_username({"username": ""}, {"GITHUB_REPOSITORY_OWNER": "owner"}), "owner")

    def test_missing_keys_use_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "profile.json"
            p.write_text('{"name": "Only a name"}')
            cfg = build.load_config(p)
        self.assertEqual(cfg["name"], "Only a name")
        self.assertEqual(cfg["sections"]["links"], "Transmission")
        self.assertIn("accent", cfg["colors"])

    def test_username_placeholder_in_links(self):
        links = build.resolve_links([{"label": "GitHub", "value": "@{username}",
                                      "url": "https://github.com/{username}"}], "octo-dev")
        self.assertEqual(links[0]["url"], "https://github.com/octo-dev")


class HelperTest(unittest.TestCase):
    def test_streak(self):
        days = [{"date": f"2026-01-0{i}", "contributionCount": c}
                for i, c in enumerate([1, 1, 0, 1, 1, 1], 1)]
        self.assertEqual(build.longest_streak(days), 3)

    def test_ago(self):
        self.assertEqual(build.ago("2026-12-13T00:00:00Z", NOW), "today")
        self.assertEqual(build.ago("2026-12-01T00:00:00Z", NOW), "12d ago")
        self.assertEqual(build.ago("2024-12-01T00:00:00Z", NOW), "2y ago")


if __name__ == "__main__":
    unittest.main()
