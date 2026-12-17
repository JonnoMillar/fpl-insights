import json
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

import widget_feed


def report(name, status="a", chance=None, news=""):
    return SimpleNamespace(element={"web_name": name, "status": status,
                                    "chance_of_playing_next_round": chance, "news": news})


class WidgetFeedTest(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(events=[{"id": 16, "deadline_time": "2026-12-19T11:00:00Z"}])
        self.xi = [report("Saka"), report("Isak", "d", 50, "Groin injury - 50% chance of playing"),
                   report("Palmer", "i", 0, "Knee injury - Expected back 03 Jan")]
        self.bench = [report("Raya"), report("Mbeumo", "d", 75, "Knock")]
        self.action = {"label": "Make 1 transfer", "projected_gain": 2.345, "chip": None,
                       "moves": [{"out": report("Palmer"), "in": {"web_name": "Semenyo"}}]}
        self.captains = {"owned": {"name": "Haaland", "xp": 7.86,
                                   "opp": {"short": "BUR", "home": True, "crest": "data:image/png;base64,AAAA"}}}
        self.pw = {"risers": [{"name": "Saka", "pct": 87.4, "price": 10.1, "owned_by_you": True},
                              {"name": "Other", "pct": 99, "price": 5.0, "owned_by_you": False}],
                   "fallers": [{"name": "Isak", "pct": -102.2, "price": 8.4, "owned_by_you": True}]}

    def build(self, **kw):
        args = dict(ctx=self.ctx, next_gw=16, action=self.action, captains=self.captains,
                    xi=self.xi, bench=self.bench, price_watch=self.pw,
                    now=datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc))
        args.update(kw)
        return widget_feed.export(**args)

    def test_shape_and_values(self):
        d = self.build()
        self.assertEqual(d["gw"], 16)
        self.assertEqual(d["deadline"], "2026-12-19T11:00:00Z")
        self.assertEqual(d["generated"], "2026-12-17T09:00:00Z")
        self.assertEqual(d["action"], {"label": "Make 1 transfer", "gain": 2.3, "chip": None,
                                       "moves": [{"out": "Palmer", "in": "Semenyo"}]})
        self.assertEqual(d["captain"], {"name": "Haaland", "opp": "BUR", "home": True, "xp": 7.9})

    def test_flags_starters_first_then_least_likely(self):
        names = [f["name"] for f in self.build()["flags"]]
        self.assertEqual(names, ["Palmer", "Isak", "Mbeumo"])
        self.assertNotIn("Saka", names)

    def test_prices_only_owned_biggest_first(self):
        self.assertEqual(self.build()["prices"], [
            {"name": "Isak", "dir": "down", "pct": -102, "price": 8.4},
            {"name": "Saka", "dir": "up", "pct": 87, "price": 10.1}])

    def test_no_crest_or_picture_leaks_into_feed(self):
        text = json.dumps(self.build())
        self.assertNotIn("data:image", text)
        self.assertLess(len(text), 4000)

    def test_missing_advice_degrades_to_nulls(self):
        d = self.build(next_gw=None, action=None, captains={}, price_watch=None)
        self.assertIsNone(d["deadline"])
        self.assertIsNone(d["captain"])
        self.assertEqual(d["action"]["moves"], [])
        self.assertEqual(d["prices"], [])


if __name__ == "__main__":
    unittest.main()
