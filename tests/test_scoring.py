"""The scorer behind every projection: playing time, bonus, defensive
contributions, and the bar a suggested swap has to clear. Reference figures
are measured in docs/audits/2027-01-01-model-review.md."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import analysis
import playing_time
import transfers
from playing_time import start_chance


class Ctx:
    """Two clubs; gameweeks 1-9 played, 10 next."""
    def __init__(self, predicted=None, log=None, els=()):
        self.predicted, self.match_log = predicted, log
        self.players = {e["id"]: e for e in els}
        self.fixtures = [{"event": g, "team_h": 1, "team_a": 2, "done": g < 10}
                         for g in range(1, 19)]

    def pos(self, el):
        return analysis.POS_SHORT[el["element_type"]]

    def team_name(self, tid):
        return {1: "Home", 2: "Away"}[tid]

    def next_event(self):
        return 10

    def is_predicted(self, el):
        return self.predicted

    @staticmethod
    def _is_played(fx):
        return fx["done"]

    def scoring_fixture(self, el, proj, gw, market):
        home = el["team"] == 1
        return {"g": 1.45, "cs": 30, "opp": "Away" if home else "Home",
                "ven": "H" if home else "A"}, None


def player(pid=1, kind=3, **over):
    return {"id": pid, "team": 1, "element_type": kind, "now_cost": 70, "minutes": 720,
            "starts": 9, "expected_goals": "2.5", "expected_assists": "1.5",
            "goals_scored": 3, "assists": 1, "clean_sheets": 2, "bps": 160, "saves": 0,
            "yellow_cards": 1, "defensive_contribution": 60, "status": "a",
            "chance_of_playing_next_round": None, **over}


NAILED = [(90, True)] * 9
RESERVE = [(0, False)] * 9


def score(el, gw=10, predicted=None, log=NAILED):
    ctx = Ctx(predicted, {el["id"]: log} if log is not None else None, [el])
    return transfers.candidate_score(el, ctx, {}, gw, {}, {})


class StartChanceTests(unittest.TestCase):
    def test_a_predicted_regular_is_likely_not_certain(self):
        self.assertAlmostEqual(start_chance(1.0, predicted=True), 0.92, delta=0.02)

    def test_a_line_up_is_not_enough_for_a_man_who_has_not_been_playing(self):
        self.assertLess(start_chance(0.0, predicted=True), 0.3)
        self.assertTrue(0.4 < start_chance(0.2, predicted=True) < 0.65)

    def test_the_line_up_only_speaks_for_the_next_match(self):
        self.assertGreater(start_chance(0.5, predicted=True), start_chance(0.5, predicted=False))
        self.assertEqual(start_chance(0.5, predicted=True, lead=2),
                         start_chance(0.5, predicted=False, lead=2))

    def test_a_ruled_out_regular_returns_slowly(self):
        weeks = [start_chance(1.0, chance=0, lead=k) for k in range(6)]
        self.assertEqual(weeks[0], 0.0)
        self.assertTrue(0.3 < weeks[1] < 0.6)   # 53% of them started
        self.assertEqual(weeks, sorted(weeks))
        self.assertLess(weeks[5], start_chance(1.0, lead=5))

    def test_a_doubt_matters_less_later(self):
        gap = [start_chance(1.0, lead=k) - start_chance(1.0, chance=50, lead=k) for k in (0, 5)]
        self.assertGreater(gap[0], gap[1])
        self.assertGreater(gap[1], 0)

    def test_recent_matches_count_most(self):
        self.assertGreater(playing_time.recent_share([0, 0, 90, 90]),
                           playing_time.recent_share([90, 90, 0, 0]))


class PlayingTimeTests(unittest.TestCase):
    def estimate(self, log, predicted=None, **over):
        el = player(**over)
        return playing_time.estimate(el, Ctx(predicted, {1: log}), 10)

    def test_a_reserve_who_never_plays_stays_a_reserve(self):
        self.assertLess(self.estimate(RESERVE).start, 0.05)
        self.assertLess(self.estimate(RESERVE).minutes, 7)

    def test_minutes_per_start_ignore_substitute_appearances(self):
        mixed = self.estimate([(80, True)] * 5 + [(10, False)] * 4)
        self.assertAlmostEqual(mixed.start_minutes, 80.0)

    def test_season_totals_stand_in_when_there_is_no_match_log(self):
        el = player()
        got = playing_time.estimate(el, Ctx(None, None), 10)
        logged = playing_time.estimate(el, Ctx(None, {1: [(80, True)] * 9}), 10)
        self.assertAlmostEqual(got.start, logged.start)
        self.assertAlmostEqual(got.start_minutes, logged.start_minutes)

    def test_a_match_not_yet_played_is_not_a_match_missed(self):
        ctx = Ctx(els=[player()])
        row = lambda gw, minutes, status: {"gw": gw, "minutes": minutes, "status": status}
        live = {1: [row(9, 90, "started"), row(10, 0, "unplayed")]}
        self.assertEqual(playing_time.match_log(ctx, live), {1: [(90, True)]})

    def test_a_match_missed_injured_is_not_a_match_he_was_dropped_for(self):
        row = lambda gw, minutes, status: {"gw": gw, "minutes": minutes, "status": status}
        live = {1: [row(7, 90, "started"), row(8, 0, "unused"), row(9, 0, "unused")]}
        absences = {8: {1}}
        back = Ctx(els=[player()])
        self.assertEqual(playing_time.match_log(back, live, absences),
                         {1: [(90, True), (0, False)]})
        # Still out: the matches he has missed say how far off he is.
        still = Ctx(els=[{**player(), "chance_of_playing_next_round": 0}])
        self.assertEqual(len(playing_time.match_log(still, live, absences)[1]), 3)

    def test_each_build_records_who_is_ruled_out(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "availability.json"
            ctx = Ctx(els=[player(), {**player(), "id": 2, "status": "i"},
                           {**player(), "id": 3, "chance_of_playing_next_round": 25}])
            ctx.events = [{"deadline_time": "2026-08-21T17:30:00Z"}]
            path.write_text('{"season":"2026","out":{"9":[1]}}', encoding="utf-8")
            expected = {9: {1}, 10: {2, 3}}
            self.assertEqual(playing_time.record_absences(ctx, path), expected)
            self.assertEqual(playing_time.record_absences(ctx, path), expected)
            path.write_text('{"season":"2025","out":{"9":[1]}}', encoding="utf-8")
            self.assertEqual(playing_time.record_absences(ctx, path), {10: {2, 3}})


class CurveTests(unittest.TestCase):
    def test_bonus_matches_what_single_matches_pay(self):
        self.assertLess(analysis.bonus_from_bps(15), 0.1)
        self.assertAlmostEqual(analysis.bonus_from_bps(31), 1.5)
        self.assertGreater(analysis.bonus_from_bps(45), 2.8)

    def test_an_ordinary_match_earns_next_to_no_bonus(self):
        self.assertLess(analysis.expected_bonus("MID", 0.1, 0.1, 0.3, 12), 0.35)

    def test_a_goal_threat_earns_bonus_a_grafter_does_not(self):
        self.assertGreater(analysis.expected_bonus("FWD", 0.8, 0.1, 0.0, 8),
                           analysis.expected_bonus("FWD", 0.1, 0.1, 0.0, 12))

    def test_defcon_chance_is_a_tail_not_a_ratio(self):
        # The old (rate / threshold) squared gave these 0.49 and 1.0.
        self.assertLess(analysis.defcon_chance(7, 10), 0.30)
        self.assertTrue(0.4 < analysis.defcon_chance(10, 10) < 0.6)
        self.assertEqual(analysis.defcon_chance(0, 10), 0.0)


class ScorerTests(unittest.TestCase):
    def test_nobody_ruled_out_projects_points(self):
        out = score(player(chance_of_playing_next_round=0, status="i"))
        self.assertEqual(out["total"], 0.0)

    def test_squad_player_and_target_get_the_same_number(self):
        el = player()
        ctx = Ctx(True, {1: NAILED}, [el])
        report = analysis.PlayerReport(element=el, pos="MID", team="Home", history=[], past=[])
        self.assertEqual(analysis.expected_points(report, ctx, {}, 10)["total"],
                         transfers.candidate_score(el, ctx, {}, 10, {}, {})["total"])

    def test_parts_add_up(self):
        out = score(player(kind=2))
        parts = ("goals", "assists", "defence", "appearance", "defcon", "bonus", "gc", "saves", "cards")
        self.assertAlmostEqual(out["total"], sum(out[k] for k in parts))

    def test_a_dropped_player_projects_below_the_same_player_starting(self):
        dropped = NAILED[:6] + [(0, False)] * 3
        self.assertLess(score(player(), log=dropped)["total"], 0.7 * score(player())["total"])


class SwapBarTests(unittest.TestCase):
    """A swap that gains less than MIN_CASE_GAIN over the window is noise."""
    def suggested(self, gain):
        els = [player(i, team=i, status="a") for i in (1, 2)]
        ctx = Ctx(els=els)
        ctx.is_predicted = lambda el: None
        mine = SimpleNamespace(element=els[0], pos="MID", team="Home", price=7.0, name="Mine")
        totals = {1: 30.0, 2: 30.0 + gain}
        with patch.object(transfers, "case_score",
                          side_effect=lambda el, *a, **k: {"total": totals[el["id"]]}):
            return transfers.suggest(ctx, [mine], {}, 10, {}, {}, xi_based=False)

    def test_sideways_moves_are_not_suggested(self):
        self.assertEqual(self.suggested(transfers.MIN_CASE_GAIN - 0.1), [])
        self.assertEqual(len(self.suggested(transfers.MIN_CASE_GAIN + 0.1)), 1)


if __name__ == "__main__":
    unittest.main()
