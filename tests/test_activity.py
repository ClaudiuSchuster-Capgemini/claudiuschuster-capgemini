"""Run with python3 -IB -m unittest discover -s tests, without a network."""

from datetime import date, timedelta
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
activity = runpy.run_path(str(ROOT / "scripts/activity.py"))
calendar = activity["calendar"]


def fixture():
    # A full week followed by a quiet year. No real account data is stored.
    start = date(2024, 12, 1)
    entries = [
        {"date": (start + timedelta(days=i)).isoformat(),
         "contributionCount": (i + 1 if i < 7 else 0)}
        for i in range(371)
    ]
    values = {
        "restrictedContributionsCount": 24,
        "hasAnyRestrictedContributions": True,
        "contributionYears": [2024, 2025],
        "contributionCalendar": {
            "totalContributions": 28,
            "weeks": [{"contributionDays": entries[i:i+7]} for i in range(0, 371, 7)],
        },
        **{field: 0 for _, field in activity["KINDS"].values()},
        **{field: 0 for field in activity["REACH"].values()},
        "totalCommitContributions": 2,
    }
    return {"data": {"user": {**{field: {"totalCount": 0} for field in activity["PROFILE"]},
                              "login": activity["LOGIN"], "id": activity["ACCOUNT"],
                              "contributionsCollection": values}}}


class TestProfile(unittest.TestCase):
    def test_calendar_keeps_visible_types_separate(self):
        days, restricted, counts, reach, profile = calendar(fixture())
        self.assertEqual(len(days), 371)
        self.assertEqual(sum(v for _, v in days), 28)
        self.assertEqual(restricted, 24)
        self.assertEqual(counts, {"commits": 2, "prs": 0, "issues": 0, "reviews": 0, "repositories": 0})
        text = activity["readable"](days, restricted, counts, reach, profile, {})
        self.assertIn("| Sunday | 1 |", text)
        self.assertIn("| Saturday | 7 |", text)
        self.assertIn("most recent 28 days — 0", text)
        self.assertIn("Longest run of consecutive active days — 7", text)
        self.assertIn("| 2024-12 | 28 | 7 |", text)

    def test_bound_identity_and_complete_response(self):
        for name in ("id", "login"):
            data = fixture()
            data["data"]["user"][name] = "someone-else"
            with self.assertRaises(ValueError):
                calendar(data)
        with self.assertRaises(ValueError):
            calendar(dict(fixture(), errors=[{"message": "partial"}]))

    def test_bad_values_and_duplicate_day(self):
        for key, n in (("restrictedContributionsCount", 29),
                       ("totalIssueContributions", -1),
                       ("totalPullRequestContributions", None),
                       ("totalCommitContributions", True),
                       ("hasAnyRestrictedContributions", False)):
            data = fixture()
            data["data"]["user"]["contributionsCollection"][key] = n
            with self.assertRaises(ValueError):
                calendar(data)
        for change in ("duplicate", "missing", "short", "wrong_sum"):
            data = fixture()
            cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
            rows = cal["weeks"][1]["contributionDays"]
            if change == "duplicate":
                rows[1] = rows[0]
            elif change == "missing":
                del rows[0]
            elif change == "short":
                del cal["weeks"][-1]
            else:
                cal["totalContributions"] += 1
            with self.assertRaises(ValueError):
                calendar(data)

    def test_query_only_reads_aggregate_fields(self):
        with patch("subprocess.run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = json.dumps(fixture()).encode()
            *_, years = activity["read_public_counts"]()
        self.assertEqual(list(years), [2025, 2024])
        self.assertEqual(years[2024], (28, 24, 2, 0, 0, 0, 0))
        self.assertEqual(run.call_count, 3)
        query = "\n".join(next(a for a in call.args[0] if a.startswith("query=")) for call in run.call_args_list)
        for forbidden in ("nodes", "edges", "repository(", "email", "organization(", "login: \""):
            self.assertNotIn(forbidden, query)
        self.assertIn("restrictedContributionsCount", query)

    def test_local_artwork_and_accessible_text(self):
        inputs = (*calendar(fixture()), {})
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work) / "figures"
            activity["write_charts"](folder, *inputs)
            files = sorted(path.name for path in folder.iterdir())
            self.assertEqual(files, ["README.md", "mix.svg", "pulse.svg", "rhythm.svg", "work.svg", "year.svg"])
            for p in (ROOT / "assets/hello.svg", *folder.glob("*.svg")):
                svg = ET.fromstring(p.read_bytes())
                self.assertIsNotNone(svg.find("{*}title"), p)
                self.assertIsNotNone(svg.find("{*}desc"), p)
                for el in svg.iter():
                    self.assertNotIn(el.tag.split("}")[-1], {"image", "foreignObject", "script"})
                    for attr, value in el.attrib.items():
                        if attr.split("}")[-1] == "href":
                            self.assertTrue(value.startswith("#"))
            with self.assertRaises(FileExistsError):
                activity["write_charts"](folder, *inputs)

    def test_quiet_profile(self):
        data = fixture()
        c = data["data"]["user"]["contributionsCollection"]
        c.update(restrictedContributionsCount=0, hasAnyRestrictedContributions=False, totalCommitContributions=0)
        c["contributionCalendar"]["totalContributions"] = 0
        for week in c["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                day["contributionCount"] = 0
        inputs = (*calendar(data), {})
        self.assertIn("No separate private", activity["readable"](*inputs))
        with tempfile.TemporaryDirectory() as temp:
            activity["write_charts"](Path(temp) / "out", *inputs)

    def test_calendar_years_and_rolling_window_have_distinct_boundaries(self):
        charts = runpy.run_path(str(ROOT / "scripts/charts.py"))
        start = date(2023, 12, 31)
        days = [(start + timedelta(days=i), int(i in (0, 60, 366, 367))) for i in range(368)]
        chart = ET.fromstring(charts["yearly"](days))
        # 1 Jan 2025 is included, together with the preceding eleven months.
        text = " ".join(chart.itertext())
        self.assertIn("Feb 2024", text)
        self.assertIn("Jan 2025", text)
        self.assertNotIn("Dec 2023", text)

    def test_reject_incomplete_year(self):
        broken = fixture()
        broken["data"]["user"]["contributionsCollection"]["restrictedContributionsCount"] = 100
        with patch("subprocess.run") as run:
            run.side_effect = [
                type("Response", (), {"returncode": 0, "stdout": json.dumps(obj).encode()})
                for obj in [fixture(), broken]
            ]
            with self.assertRaises(ValueError):
                activity["read_public_counts"]()


if __name__ == "__main__":
    unittest.main()
