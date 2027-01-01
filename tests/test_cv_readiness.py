"""Regression cases from the CV-readiness audit; no network access required."""

import itertools
import json
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import analysis
import cards_common
import cards_league
import cards_planning
import chips
import dashboard
import fplapi
import planner
import squadbuilder
import transfers
import ticker
from tests.test_transfers import full_fifteen


def make_reports(pool):
    ctx = analysis.Ctx(boot={})
    positions = {"GKP": 1, "DEF": 2, "MID": 3, "FWD": 4}
    reports, scores = [], {}
    for row in pool:
        el = {"id": row["id"], "element_type": positions[row["pos"]],
              "team": row["club"], "web_name": str(row["id"]),
              "now_cost": round(row["price"] * 10), "status": "a",
              "minutes": 540, "starts": 6, "transfers_in_event": 0}
        ctx.players[el["id"]] = el
        ctx.teams[el["team"]] = {"short_name": el["team"], "name": el["team"]}
        reports.append(SimpleNamespace(element=el, pos=row["pos"], team=row["club"],
                                       price=row["price"], name=str(row["id"])))
        scores[el["id"]] = {"total": row["value"], "opponent": "OPP", "home": True}
    return ctx, reports, scores


class DocumentTests(unittest.TestCase):
    def test_embedded_json_cannot_close_its_script(self):
        name = '</script><script>window.probe=1</script> & "João"'
        data = {"gws": [1, 2, 3, 4, 5], "managers": 2, "series": [
            {"name": name, "mine": False, "points": [1] * 5, "position": [2] * 5},
            {"name": "Normal", "mine": True, "points": [2] * 5, "position": [1] * 5}]}
        html = cards_league.league_position_card(data)
        self.assertEqual(html.count('<script'), 1)
        encoded = cards_common.script_json(data)
        self.assertNotIn('<', encoded)
        self.assertEqual(json.loads(encoded), data)

    @staticmethod
    def _minimal_data(**extra):
        fields = ["pitch", "pick_pitch", "squad_table", "findings", "captaincy", "chip_planner",
                  "ticker", "fixture_runs", "price_watch", "elite", "league_table",
                  "position_chart", "template", "differentials", "watchlist", "rivals",
                  "chips", "scout"]
        data = dict.fromkeys(fields, "")
        data.update(ctx=analysis.Ctx(boot={}), team_name="Test squad", manager="Manager",
                    league_name="League", entry_history={}, gw=6, next_gw=7,
                    generated="14 Oct 2026", source_health={})
        data.update(extra)
        return data

    def test_hosted_output_has_a_real_document_and_metadata(self):
        html = dashboard.render(self._minimal_data(), standalone=True)
        self.assertTrue(html.startswith('<!doctype html>'))
        self.assertIn('lang="en"', html)
        self.assertIn('name="viewport"', html)
        self.assertIn('name="description"', html)
        self.assertIn('<title>FPL Insights', html)

    def test_each_standing_caveat_is_printed_once(self):
        # The copy audit cut these from several places; each must survive once.
        health = {"bookmaker odds": {"ok": False, "detail": "HTTP 503"}}
        html = dashboard.render(self._minimal_data(source_health=health), standalone=True)
        self.assertEqual(html.count("last published squad"), 1)
        self.assertEqual(html.count("Double gameweeks are not planned"), 1)
        self.assertEqual(html.count("Some data is unavailable"), 1)
        # The age lives in the header stamp; the old banner beside it is gone.
        self.assertIn('<span class="data-age">', html)
        self.assertNotIn('class="data-status" role="status" data-generated', html)

    def test_hero_headlines_the_signings_else_the_captain_takes_the_stage(self):
        captain = {"id": 8, "name": "Calafiori", "photo": "cap.webp", "xp": 6.6,
                   "opp": {"name": "Hull City", "short": "HUL", "home": True}}
        figs = {"form": 5.0, "chance": 0.6, "chance_label": "xGI/90"}
        move = {"out_id": 1, "out_name": "Pedro", "out_photo": "", "in_id": 2, "in_name": "Isak",
                "in_photo": "isak.webp", "in_club": "LIV", "in_price": 9.2, "opp": None,
                "out_opp": None, "figs": (figs, figs)}
        action = {"label": "Make 1 transfer", "target": "plan-gw-7", "projected_gain": 4.2, "horizon": 8}
        html = dashboard.render(self._minimal_data(
            brief_moves=[move], next_action=action, captains={"owned": captain}), standalone=True)
        self.assertIn(">Isak in</a></h2>", html)
        self.assertIn('src="isak.webp"', html)
        self.assertNotIn('class="cast cast-cap"', html)  # captain sits on the board instead
        self.assertIn('class="face board-face" src="cap.webp"', html)
        roll = dashboard.render(self._minimal_data(
            next_action={"label": "Roll 1 free transfer", "target": None},
            captains={"owned": captain}), standalone=True)
        self.assertIn('<h2 class="hero-title disp">Roll 1 free transfer</h2>', roll)
        self.assertIn('class="cast cast-cap" data-lineup="owned"', roll)
        self.assertIn('class="hero-cap" data-lineup="owned"', roll)   # named beside his figure
        self.assertNotIn('class="face board-face"', roll)              # and not repeated on the board


class KeepDataTests(unittest.TestCase):
    def test_a_kept_player_swaps_only_the_parts_that_change(self):
        old, new = "data:image/png;base64," + "A" * 80, "data:image/png;base64," + "B" * 80
        week = lambda *m: {"weeks": [{"moves": [{"out": o, "in": i} for o, i in m]}]}
        data = DocumentTests._minimal_data(
            plan=f'<section id="transfer-plan"><img class="cut" src="{old}" alt=""></section>',
            plan_data=week((8, 20)), squad_ids=[8, 9], keeps={(8,): {
                "plan_data": week((9, 21)),
                "plan": f'<section id="transfer-plan"><img src="{new}"><img src="{old}"></section>'}})
        html = dashboard.render(data, standalone=True)
        found = re.search(r'id="keep-data">(.*?)</script>', html).group(1)
        kept = json.loads(found)
        self.assertEqual(kept["plans"][""], {"moves": [[8, 20]], "parts": {}})
        self.assertEqual(kept["plans"]["8"]["moves"], [[9, 21]])
        self.assertEqual(list(kept["plans"]["8"]["parts"]), ["plan"])
        # The portrait already on the page is named, the new one is carried.
        self.assertEqual(kept["images"], [new])
        self.assertNotIn(old, found)
        block = kept["html"][kept["plans"]["8"]["parts"]["plan"]]
        self.assertIn(f"~k{len(old)}-{old[-kept['tail']:]}", block)

    def test_a_block_shared_by_two_plans_is_stored_once(self):
        week = lambda *m: {"weeks": [{"moves": [{"out": o, "in": i} for o, i in m]}]}
        other = {"plan_data": week(), "plan": '<section id="transfer-plan">Roll</section>'}
        data = DocumentTests._minimal_data(plan='<section id="transfer-plan">Sell</section>',
                                           plan_data=week((8, 20)), squad_ids=[8, 9],
                                           keeps={(8,): other, (8, 9): other})
        html = dashboard.render(data, standalone=True)
        kept = json.loads(re.search(r'id="keep-data">(.*?)</script>', html).group(1))
        self.assertEqual(kept["html"], ['<section id="transfer-plan">Roll</section>'])
        self.assertEqual(kept["plans"]["8-9"]["parts"], {"plan": 0})


class SelectionTests(unittest.TestCase):
    def test_owned_selection_matches_exhaustive_maximum_regardless_of_prices(self):
        pool = full_fifteen()
        pool[0].update(price=4, value=100)
        pool[1].update(price=7, value=2)
        exact = max(sum(p["value"] for p in xi) for xi in itertools.combinations(pool, 11)
                    if sum(p["pos"] == "GKP" for p in xi) == 1
                    and tuple(sum(p["pos"] == pos for p in xi)
                              for pos in ("DEF", "MID", "FWD")) in squadbuilder.FORMATIONS)
        chosen = squadbuilder.owned_xi(pool)
        self.assertEqual(chosen["value"], exact)
        self.assertIn(1, {p["id"] for p in chosen["xi"]})
        self.assertEqual(transfers._xi_value(pool), exact)

    def test_pair_gain_is_the_combined_squad_change(self):
        pool = full_fifteen()
        ctx, reports, scores = make_reports(pool)
        for pid, value in ((98, 50), (99, 49)):
            ctx.players[pid] = {"id": pid, "element_type": 3, "team": "NEW",
                                "now_cost": 50, "status": "a", "minutes": 540, "web_name": str(pid)}
            scores[pid] = {"total": value, "opponent": "OPP", "home": True}
        ctx.teams["NEW"] = {"name": "New", "short_name": "NEW"}
        with patch.object(transfers, "case_score", side_effect=lambda el, *a, **k: scores[el["id"]]), \
             patch.object(transfers, "positional_priors", return_value={}):
            pairs = transfers.pair_suggestions(ctx, reports, {}, 7, {}, {}, limit=2)
        self.assertTrue(pairs)
        for pair in pairs:
            sold = {leg["out"].element["id"] for leg in pair["legs"]}
            after = [p for p in pool if p["id"] not in sold]
            after += [transfers._candidate_pool_row(leg["in"], ctx, leg["in_score"]["total"])
                      for leg in pair["legs"]]
            raw = sum(leg["in_score"]["total"] - leg["out_score"]["total"] for leg in pair["legs"])
            expected = transfers._xi_value(after) - transfers._xi_value(pool)
            expected += transfers.BENCH_AUTOSUB_ALLOWANCE * raw
            self.assertAlmostEqual(pair["gain"], expected)
            self.assertAlmostEqual(pair["after_hit"], expected - 4)

    def test_current_price_cannot_fund_a_move_that_sell_price_cannot(self):
        pool = full_fifteen()
        pool[7]["price"] = 6.0
        ctx, reports, scores = make_reports(pool)
        ctx.players[98] = {"id": 98, "element_type": 3, "team": "NEW", "now_cost": 91,
                           "minutes": 540, "status": "a", "web_name": "Incoming"}
        ctx.teams["NEW"] = {"name": "New", "short_name": "NEW"}
        scores[98] = {"total": 50, "opponent": "OPP", "home": True}
        sold = {r.element["id"]: r.price for r in reports}
        sold[reports[7].element["id"]] = 5.5
        with patch.object(transfers, "case_score", side_effect=lambda el, *a, **k: scores[el["id"]]), \
             patch.object(transfers, "positional_priors", return_value={}):
            self.assertTrue(transfers.suggest(ctx, reports, {}, 7, {}, {}, bank=3.1))
            self.assertEqual(transfers.suggest(ctx, reports, {}, 7, {}, {}, bank=3.1, sell_values=sold), [])

    def test_transfer_horizon_is_the_plans(self):
        # The deck and watchlist price a player over the same window as the
        # plan beside them, never over a second span.
        self.assertEqual(transfers.TRANSFER_HORIZON_WEEKS, planner.HORIZON)


class PredictedLineupParseTests(unittest.TestCase):
    def test_page_chrome_before_the_first_club_is_ignored(self):
        # The sidebar's watchlist and app-promo widgets carry player photos
        # and an h2 of their own; they once made Gvardiol a starter for
        # "Download the FFScout app" and so neither starter nor benched.
        photo = 'photos/players/110x140/{}.png'
        html = ('<div><h2>Download the FFScout app</h2>' + photo.format(1) + '</div>'
                '<li class="team-news-item"><h2>Arsenal</h2>' + photo.format(2) + '</li>')
        self.assertEqual(fplapi._parse_ffs_predicted(html), {"2": "Arsenal"})


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.ctx = analysis.Ctx(boot={})
        self.ctx.teams = {1: {"short_name": "ARS", "name": "Arsenal"},
                          2: {"short_name": "NFO", "name": "Nottingham Forest"}}
        self.ctx.fixtures = [{"event": 7, "team_h": 1, "team_a": 2,
                              "kickoff_time": "2026-10-17T15:00:00Z"}]
        self.el = {"id": 1, "team": 1, "element_type": 2, "minutes": 540, "photo": "123.png",
                   "web_name": "Player", "now_cost": 50, "selected_by_percent": "10", "status": "a"}
        self.report = analysis.PlayerReport(self.el, "DEF", "ARS", [], [])
        self.market = {"ARS": {"opp": "NFO", "home": True, "kickoff": "2026-10-17T15:00",
                               "xg": 2, "cs": 40, "total": 3}}

    def test_market_is_not_repeated_into_a_blank_or_double_week(self):
        for score in (lambda gw: analysis.expected_points(self.report, self.ctx, {}, gw, self.market),
                      lambda gw: transfers.candidate_score(self.el, self.ctx, {}, gw, self.market, {})):
            self.assertIsNotNone(score(7))
            self.assertIsNone(score(8))
        self.ctx.fixtures.append(dict(self.ctx.fixtures[0]))
        self.assertEqual(self.ctx.scoring_fixture(self.el, {}, 7, self.market), (None, None))

    def test_wrong_date_or_venue_market_is_rejected(self):
        for changed in ({"home": False}, {"kickoff": "2026-11-17T15:00"}):
            with self.subTest(changed=changed):
                market = {"ARS": {**self.market["ARS"], **changed}}
                self.assertEqual(self.ctx.scoring_fixture(self.el, {}, 7, market), (None, None))

    def test_pick_team_can_render_without_fixture_projections(self):
        self.assertIn('Unavailable', cards_common.pos_fixture_pill('DEF', None, None, 0, 0))
        self.assertIn('Unavailable', ticker.rating_pill(None, None, 0))

    def test_lineup_from_the_old_club_is_unknown(self):
        self.ctx.predicted = {"123": "Aston Villa", "124": "Arsenal"}
        self.assertIsNone(self.ctx.is_predicted(self.el))
        self.ctx.predicted["123"] = "Arsenal"
        self.assertTrue(self.ctx.is_predicted(self.el))
        del self.ctx.predicted["123"]
        self.assertFalse(self.ctx.is_predicted(self.el))

    def test_next_event_does_not_skip_the_upcoming_week_or_invent_gw39(self):
        self.ctx.events = [{"id": 1, "is_next": True}]
        self.assertEqual(self.ctx.next_event(), 1)
        self.ctx.events = [{"id": 38, "finished": True}]
        self.assertIsNone(self.ctx.next_event())


class ChipTests(unittest.TestCase):
    def test_triple_captain_and_timing_copy_are_consistent(self):
        tc = {"player": SimpleNamespace(name="Captain"), "gw": 7, "ep": 8,
              "confidence": "flexible", "series": [(7, 8), (8, 7.9), (9, 2)]}
        html = cards_planning.chip_planner_card(None, tc, None, None, {}, [], [], None, {}, {}, {}, {}, 7)
        # The chip's own figure: what the third multiple adds, one captain's xP.
        self.assertIn('<b>+8.0</b> xP', html)
        self.assertIn('Timing flexible', html)
        self.assertNotIn('clearly ahead', html)

    def test_bench_boost_checks_full_squad_and_proposes_one_move(self):
        ctx, reports, _ = make_reports(full_fifteen())
        sale_values = {r.element["id"]: r.price for r in reports}
        with patch.object(analysis, "expected_points", return_value={"total": 2}), \
             patch.object(transfers, "suggest", return_value=[]) as suggest:
            chips.bench_boost(ctx, reports[-4:], {}, {}, {}, 7, bank=3.1,
                              full_squad=reports, sell_values=sale_values)
        kwargs = suggest.call_args.kwargs
        self.assertEqual(kwargs["limit"], 1)
        self.assertEqual(kwargs["full_squad"], reports)
        self.assertEqual(kwargs["sell_values"], sale_values)

    def test_bench_boost_fixture_pills_use_target_week(self):
        ctx, reports, _ = make_reports(full_fifteen())
        bb = {"gw": 13, "transfers": []}
        with patch.object(cards_planning, "_fixture_pill_for", return_value="") as pill:
            cards_planning.bench_boost_pitch(bb, reports[-4:], ctx, {}, {}, {}, {}, 7)
        self.assertTrue(all(call.args[-1] == 13 for call in pill.call_args_list))


if __name__ == "__main__":
    unittest.main()
