import tempfile
import unittest
from pathlib import Path
from unittest import mock

import analysis
import cards_top10k
import elite
import fplapi


def ctx(gw, final):
    events = [{"id": i, "deadline_time": "2026-08-01T00:00:00Z", "is_current": i == gw,
               "finished": i < gw or final, "data_checked": i < gw or final}
              for i in range(1, gw + 2)]
    els = [{"id": i, "web_name": f"P{i}", "team": 1, "element_type": 3,
            "now_cost": 50, "selected_by_percent": "10.0"} for i in range(1, 5)]
    return analysis.Ctx(boot={}, events=events, players={e["id"]: e for e in els},
                        teams={1: {"id": 1, "short_name": "ARS"}})


def standings(_league, page=1, **_):
    rows = [{"entry": (page - 1) * 50 + i} for i in range(50)]
    return {"standings": {"results": rows}}


def picks(_entry, gw, **_):
    return {"active_chip": "3xc", "picks": [
        {"element": 1, "is_captain": True}, {"element": 2 if gw == 5 else 3, "is_captain": False}]}


class TopTenKTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "top10k.json"

    def update(self, gw, final, read=picks):
        with mock.patch.object(fplapi, "league_standings", standings), \
                mock.patch.object(fplapi, "entry_picks", side_effect=read) as calls:
            result = elite.update(ctx(gw, final), size=20, path=self.path)
        return result, calls.call_count

    def test_saved_sample_is_read_for_the_next_gameweek(self):
        first, _ = self.update(5, final=True)
        self.assertEqual((first["gw"], first["cohort_gw"], first["n"]), (5, 5, 20))
        live, calls = self.update(6, final=False)
        self.assertEqual((live["gw"], live["cohort_gw"], calls), (6, 5, 20))
        again, calls = self.update(6, final=False)
        self.assertEqual((again, calls), (live, 0))
        done, calls = self.update(6, final=True)
        self.assertEqual((done, calls), (live, 0))  # new sample saved, not yet read
        self.assertEqual(elite.load(self.path)["cohort"]["gw"], 6)

    def test_outage_keeps_the_last_counts_and_stops_early(self):
        good, _ = self.update(5, final=True)

        def down(*_a, **_k):
            raise fplapi.FplError("503")

        kept, calls = self.update(6, final=False, read=down)
        self.assertEqual((kept, calls), (good, elite.MAX_STREAK))

    def test_comparison_and_card(self):
        result, _ = self.update(5, final=True)
        res = elite.compare(ctx(5, True), [4], result)
        self.assertEqual([r["id"] for r in res["elite_edge"]], [1, 2])
        self.assertEqual([r["id"] for r in res["against"]], [])  # 10% gap is noise at n=20
        self.assertIn(4, [r["id"] for r in res["rows"]])  # mine, owned by none
        self.assertEqual(res["chips"], {"3xc": 100})
        html = cards_top10k.section(res, {1: "data:x", 2: "data:y"})
        self.assertIn("2 top-10k favourites you don&rsquo;t own", html)
        self.assertIn('data-player="1"', html)
        self.assertIn("GW5 &middot; 20 managers", html)
        self.assertEqual(cards_top10k.section(None, {}), "")


if __name__ == "__main__":
    unittest.main()
