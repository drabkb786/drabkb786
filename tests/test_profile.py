import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
import xml.etree.ElementTree as xml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import repo_dashboard as repos
import update_profile as art

OWNER = "drabkb786"
PRIVATE = {"private": 4, "verified_on": "2026-12-14"}


def item(name, num, private=False):
    return {"id": num, "owner": {"login": OWNER}, "name": name, "private": private,
            "visibility": "private" if private else "public", "fork": False,
            "created_at": f"2026-12-{num:02}T00:00:00Z"}


def denied(body):
    return HTTPError("https://api.github.com", 403, "Denied", {}, io.BytesIO(json.dumps(body).encode()))


class DashboardTests(unittest.TestCase):
    def test_counts_new_project_and_privacy(self):
        profile, old, new, blocked = item(OWNER, 1), item("Old", 2), item("New", 3), item("Unavailable", 4)
        new["fork"] = True
        listing = [old, profile, new, blocked, new, item("never-publish", 5, True)]
        with patch.object(repos, "api", side_effect=[listing, old, profile, new, denied({"block":{"reason":"tos"}})]):
            data = repos.collect(OWNER, PRIVATE)
        self.assertEqual([3, 4, 1, 8], [data[k] for k in ("public","private","blocked","total")])
        self.assertEqual(["New", "Old"], [p["name"] for p in data["projects"]])
        self.assertNotIn("never-publish", json.dumps(data))
        self.assertNotIn("Unavailable", json.dumps(data))

    def test_rate_limit_is_not_a_block(self):
        with patch.object(repos, "api", side_effect=denied({"message":"rate limit exceeded"})):
            with self.assertRaises(HTTPError):
                repos.accessible(OWNER, item("x", 1))

    def test_visibility_race(self):
        with patch.object(repos, "api", return_value=item("x", 1, True)):
            with self.assertRaises(ValueError):
                repos.accessible(OWNER, item("x", 1))

    def test_pagination(self):
        with patch.object(repos, "api", side_effect=[[item("p"+str(n),n) for n in range(100)], [item("new",100)]]):
            self.assertEqual(len(repos.public_list(OWNER)), 101)

    def test_render_and_removal(self):
        repo = repos.project(item("fresh", 1))
        repo["description"] = 'An <svg> & "title"'
        data = dict(PRIVATE, public=2, total=6, blocked=0, projects=[repo])
        p = json.loads((ROOT/"profile.json").read_text())
        snapshot = json.loads((ROOT/"data/public-github.json").read_text())
        with tempfile.TemporaryDirectory() as d, patch.object(art, "ROOT", Path(d)):
            art.build(p, snapshot, data)
            for path in Path(d, "assets").glob("*.svg"):
                xml.parse(path)
            self.assertIn("/fresh", Path(d, "README.md").read_text())
            self.assertNotIn("sensor-off", Path(d, "README.md").read_text())
            data.update(public=1, total=5, projects=[])
            art.build(p, snapshot, data)
            self.assertNotIn("/fresh", Path(d, "README.md").read_text())
            self.assertFalse(list(Path(d, "assets").glob("*fresh*.svg")))
