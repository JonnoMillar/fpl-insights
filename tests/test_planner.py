"""Worst cases for the transfer plan, on synthetic squads.

Each test is a decision a manager would call obviously wrong if the plan
made it: spending an enabler on a mid-price bench player, buying a player
into his two hardest fixtures, burning a free transfer on a coin flip,
boosting a bench whose keeper never plays.
"""

import re
import unittest
from types import SimpleNamespace

import planner

CAPS = {"GKP": 4.5, "DEF": 4.5, "MID": 5.0, "FWD": 5.0}
H = 8


def flat(v, n=H):
    return [float(v)] * n


def squad():
    """2/5/5/3, one club each. Bench by value: the non-playing keeper,
    the playing cheap defender, the cheap midfielder who does not play,
    and a 6.0 forward as the twelfth man."""
    rows, values = {}, {}

    def add(pid, pos, price, vals):
        rows[pid] = {"pos": pos, "club": f"C{pid}", "price": price}
        values[pid] = vals if isinstance(vals, list) else flat(vals)

    add(1, "GKP", 5.0, 4.0)
    add(2, "GKP", 4.0, 0.0)          # enabler, never plays
    for pid in (3, 4, 5, 6):
        add(pid, "DEF", 5.5, 4.0)
    add(7, "DEF", 4.0, 3.0)          # enabler who plays
    for pid in (8, 9, 10, 11):
        add(pid, "MID", 7.0, 5.0)
    add(12, "MID", 4.5, 0.5)         # enabler
    add(13, "FWD", 8.0, 5.5)
    add(14, "FWD", 8.0, 5.5)
    add(15, "FWD", 6.0, 4.0)         # twelfth man
    return rows, values


def run(rows, values, bank=0.5, ft=1, chips=(), **kw):
    ids = [p for p in range(1, 16)]
    sell = {p: rows[p]["price"] for p in ids}
    p = planner.Planner(rows, values, ids, sell, bank, ft, CAPS, chips, horizon=H, **kw)
    best = p.run()
    gws = list(range(10, 10 + len(values[1])))
    return p, best, planner.describe(p, best, planner.baseline(p), gws)


def moves(plan):
    return [(w["gw"], m["out"], m["in"]) for w in plan["weeks"] for m in w["moves"]]


class StructureTests(unittest.TestCase):
    def test_enablers_are_the_cheap_bench(self):
        p, _best, _plan = run(*squad())
        self.assertEqual(sorted(p.enablers), [2, 7, 12])

    def test_enabler_is_not_spent_on_a_mid_price_player(self):
        # A 6.0 midfielder who would start, affordable by selling the 4.5
        # enabler. Taken alone it benches a 7.0 midfielder: money moved
        # from the XI to the bench. Not allowed without a cheap arrival.
        rows, values = squad()
        rows[100] = {"pos": "MID", "club": "X", "price": 6.0}
        values[100] = flat(6.0)
        _p, _best, plan = run(rows, values, bank=1.5)
        self.assertNotIn(12, [o for _gw, o, i in moves(plan) if i == 100])
        for w in plan["weeks"]:
            for m in w["moves"]:
                if m["out_cheap"] and not m["in_cheap"]:
                    # Only as a restructure: a cheap player arrives the same week.
                    self.assertTrue(any(x["in_cheap"] and not x["out_cheap"]
                                        for x in w["moves"]))

    def test_restructure_happens_for_an_outstanding_player(self):
        # A 6.0 midfielder far better than the 6.0 forward: sell the cheap
        # midfielder for him, and the 6.0 forward for a cheap forward.
        rows, values = squad()
        rows[100] = {"pos": "MID", "club": "X", "price": 6.0}
        values[100] = flat(9.0)
        rows[101] = {"pos": "FWD", "club": "Y", "price": 4.5}
        values[101] = flat(2.0)
        _p, _best, plan = run(rows, values, bank=0.0, ft=2)
        got = moves(plan)
        self.assertIn((10, 12, 100), got)
        self.assertIn((10, 15, 101), got)

    def test_no_restructure_for_a_modest_upgrade(self):
        # Same shape, but the midfielder is only a little better than the
        # forward he effectively replaces: two transfers for one modest
        # upgrade is not worth making.
        rows, values = squad()
        rows[100] = {"pos": "MID", "club": "X", "price": 6.0}
        values[100] = flat(4.5)
        rows[101] = {"pos": "FWD", "club": "Y", "price": 4.5}
        values[101] = flat(2.0)
        _p, _best, plan = run(rows, values, bank=0.0, ft=2)
        self.assertEqual(moves(plan), [])


class TimingTests(unittest.TestCase):
    def test_waits_out_two_hard_fixtures(self):
        # Better than the defender he replaces, but not in the next two
        # weeks. With one free transfer and nothing else to spend it on,
        # buying him now throws away two weeks of the incumbent.
        rows, values = squad()
        rows[100] = {"pos": "DEF", "club": "X", "price": 5.5}
        values[100] = [2.0, 2.0] + [7.0] * (H - 2)
        _p, _best, plan = run(rows, values)
        got = moves(plan)
        self.assertTrue(got, "the upgrade should still be planned")
        self.assertEqual(got[0][0], 12, got)
        waited = plan["weeks"][2]["moves"][0]["waited"]
        self.assertIsNotNone(waited)
        self.assertGreater(waited["loss"], 0)

    def test_rolls_when_nothing_clears_the_margin(self):
        rows, values = squad()
        rows[100] = {"pos": "DEF", "club": "X", "price": 5.5}
        values[100] = flat(4.15)  # 1.2 points over eight weeks
        _p, _best, plan = run(rows, values)
        self.assertEqual(moves(plan), [])
        self.assertAlmostEqual(plan["gain"], 0.0, places=6)

    def test_late_upgrade_is_planned_late(self):
        # Out for six weeks, then far better than the midfielder he
        # replaces until the projections end. The plan's last weeks once
        # rolled by construction: no moves allowed in them, a full margin
        # against discounted gains, and nothing credited past the plan.
        rows, values = squad()
        values = {p: v + [v[-1]] * 4 for p, v in values.items()}
        rows[100] = {"pos": "MID", "club": "X", "price": 7.0}
        values[100] = [0.0] * 6 + [7.0] * 6
        _p, _best, plan = run(rows, values)
        self.assertIn(16, [gw for gw, _o, i in moves(plan) if i == 100], moves(plan))


class AccountingTests(unittest.TestCase):
    def test_bank_club_and_shape_stay_legal(self):
        rows, values = squad()
        # Three great players from one club, one per position; only so many
        # can be signed, and all of them cost money.
        for pid, pos in ((100, "DEF"), (101, "MID"), (102, "FWD"), (103, "MID")):
            rows[pid] = {"pos": pos, "club": "BIG", "price": 7.5}
            values[pid] = flat(8.0)
        rows[3]["club"] = "BIG"   # already own one
        p, best, plan = run(rows, values, bank=1.0, ft=5)
        ids = set(range(1, 16))
        for w in plan["weeks"]:
            for m in w["moves"]:
                ids = (ids - {m["out"]}) | {m["in"]}
            self.assertGreaterEqual(w["bank"], -1e-9)
            clubs = {}
            for pid in ids:
                clubs[rows[pid]["club"]] = clubs.get(rows[pid]["club"], 0) + 1
            self.assertLessEqual(max(clubs.values()), 3)
            shape = sorted(rows[pid]["pos"] for pid in ids)
            self.assertEqual(shape.count("GKP"), 2)
            self.assertEqual(shape.count("DEF"), 5)
            self.assertEqual(shape.count("MID"), 5)
            self.assertEqual(shape.count("FWD"), 3)

    def test_free_transfers_bank_to_five_and_hits_are_charged(self):
        rows, values = squad()
        _p, _best, plan = run(rows, values, ft=4)
        fts = [w["ft_before"] for w in plan["weeks"]]
        self.assertEqual(fts[:3], [4, 5, 5])
        self.assertTrue(all(w["hits"] == 0 for w in plan["weeks"]))

    def test_never_buys_back_or_sells_a_signing(self):
        rows, values = squad()
        rows[100] = {"pos": "DEF", "club": "X", "price": 5.5}
        values[100] = [8.0] * 3 + [1.0] * (H - 3)
        rows[101] = {"pos": "DEF", "club": "Y", "price": 5.5}
        values[101] = [1.0] * 3 + [8.0] * (H - 3)
        _p, _best, plan = run(rows, values, ft=2)
        outs = [o for _gw, o, _i in moves(plan)]
        ins = [i for _gw, _o, i in moves(plan)]
        self.assertFalse(set(outs) & set(ins))
        self.assertEqual(len(ins), len(set(ins)))


class HitTests(unittest.TestCase):
    def test_two_big_upgrades_take_two_weeks_not_a_hit(self):
        # Each upgrade is worth six a week, so the second one made now
        # would beat the four-point hit. Nothing is urgent, though: make
        # one this week and the other next week, both free.
        rows, values = squad()
        for pid in (103, 104):
            rows[pid] = {"pos": "MID", "club": f"N{pid}", "price": 7.0}
            values[pid] = flat(11.0)
        _p, _best, plan = run(rows, values, ft=1)
        self.assertTrue(all(w["hits"] == 0 for w in plan["weeks"]))
        got = moves(plan)
        self.assertEqual(sorted(gw for gw, _o, i in got if i in (103, 104)), [10, 11])

    def test_ruled_out_starters_justify_a_hit(self):
        rows, values = squad()
        for pid, injured in ((103, 8), (104, 9)):
            values[injured] = flat(0.0)
            rows[pid] = {"pos": "MID", "club": f"N{pid}", "price": 7.0}
            values[pid] = flat(10.0)
        _p, _best, calm = run(rows, values, ft=1)
        self.assertTrue(all(w["hits"] == 0 for w in calm["weeks"]))
        _p, _best, plan = run(rows, values, ft=1, urgent={8, 9})
        first = plan["weeks"][0]
        self.assertEqual(first["hits"], 1)
        self.assertEqual({m["out"] for m in first["moves"]}, {8, 9})
        self.assertTrue(all(m["urgent"] == "out" for m in first["moves"]))

    def test_hits_only_in_the_first_week(self):
        p, _best, _plan = run(*squad(), urgent={8})
        self.assertTrue(p.hit_ok([(8, 100)], 0))
        self.assertFalse(p.hit_ok([(8, 100)], 1))
        self.assertFalse(p.hit_ok([(9, 100)], 0))


class KeepTests(unittest.TestCase):
    def squad_with_two_upgrades(self):
        rows, values = squad()
        for pid, pos, v in ((100, "MID", 7.0), (101, "FWD", 7.5)):
            rows[pid] = {"pos": pos, "club": f"C{pid}", "price": rows[8 if pos == "MID" else 13]["price"]}
            values[pid] = flat(v)
        return rows, values

    def test_every_choice_to_keep_a_sold_player_has_its_plan(self):
        rows, values = self.squad_with_two_upgrades()
        p, best, plan = run(rows, values, ft=2)
        keeps = planner.keep_plans(p, best, lambda q, state: {
            o for w in state["weeks"] for o, _ in w["moves"]})
        sold = {o for _gw, o, _i in moves(plan)}
        self.assertTrue(sold)
        self.assertEqual({k[0] for k in keeps if len(k) == 1}, sold)
        for kept, sells in keeps.items():
            self.assertFalse(sells & set(kept))
            # And what that plan sells instead can be kept in turn.
            if len(keeps) < planner.KEEP_PLANS:
                for o in sells:
                    self.assertIn(tuple(sorted({*kept, o})), keeps)

    def test_keeping_a_player_leaves_the_plan_itself_alone(self):
        rows, values = self.squad_with_two_upgrades()
        p, best, _plan = run(rows, values, ft=2)
        planner.keep_plans(p, best, lambda q, state: None)
        self.assertEqual(p.run()["weeks"], best["weeks"])

    def test_the_number_of_plans_is_bounded(self):
        rows, values = self.squad_with_two_upgrades()
        p, best, _plan = run(rows, values, ft=2)
        self.assertEqual(len(planner.keep_plans(p, best, lambda q, state: 1, limit=2)), 2)


class FakeCtx:
    def __init__(self, players, fdr):
        self.players, self.fdr = players, fdr

    def next_fixtures(self, team, count, gw):
        return [(0, True, self.fdr[team], gw)]


class UrgentIdsTests(unittest.TestCase):
    def test_who_counts_as_urgent(self):
        def el(pid, team, xgi, mins=630, status="a", chance=None):
            return {"id": pid, "team": team, "minutes": mins, "status": status,
                    "chance_of_playing_next_round": chance,
                    "expected_goal_involvements_per_90": xgi}
        players = {
            1: el(1, 1, 0.1, status="i", chance=0),      # injured starter
            2: el(2, 1, 0.1, status="i", chance=0),      # injured enabler
            3: el(3, 2, 0.9),                            # elite, hard fixture
            4: el(4, 3, 0.8),                            # elite, fair fixture
            5: el(5, 3, 0.95, mins=250),                 # elite on too little
            6: el(6, 3, 0.38),                           # Neto: good, not elite
        }
        for pid in range(7, 10):                         # three more above him,
            players[pid] = el(pid, 2, 0.4 + pid / 100)   # all facing a hard game
        rows = {p: {"pos": "MID", "price": 7.0} for p in players}
        rows[2]["price"] = 4.5
        got = planner.urgent_ids(FakeCtx(players, {1: 3, 2: 5, 3: 2}),
                                 {1, 2}, rows, CAPS, 10)
        self.assertEqual(got, {1, 4})


def swap(o, i, spend=0.0):
    return {"out": SimpleNamespace(element={"id": o}), "in": {"id": i}, "gain": 99.0,
            "spend": spend}


class DeckPriceTests(unittest.TestCase):
    def options(self, pairs, totals, plan_signs=(), bank=0.0):
        plan = {"compare": {"now": 400.0, **totals},
                "weeks": [{"moves": [{"out": 1, "in": i} for i in plan_signs]}]}
        return [[leg["in"]["id"] for leg in p["legs"]]
                for p in planner.reprice_deck(plan, [], pairs, bank=bank)[1]]

    def test_a_pair_is_not_one_good_move_carrying_a_weak_one(self):
        pair = [{"legs": [swap(3, 100), swap(4, 101)]}]
        totals = {("pair", 0): 409.0, ("leg", 3, 100): 406.9, ("leg", 4, 101): 402.1}
        self.assertEqual(self.options(pair, totals), [])
        # Out of reach on its own, the good move needs the weak one's money.
        funded = [{"legs": [swap(3, 100, spend=1.5), swap(4, 101, spend=-0.5)]}]
        self.assertEqual(self.options(funded, totals, bank=1.0), [[100, 101]])

    def test_the_plans_signings_are_not_offered_again_as_an_alternative(self):
        pairs = [{"legs": [swap(3, 100), swap(4, 101)]}, {"legs": [swap(3, 102), swap(4, 103)]}]
        totals = {("pair", 0): 412.0, ("pair", 1): 411.0}
        self.assertEqual(self.options(pairs, totals), [[100, 101]])
        self.assertEqual(self.options(pairs, totals, plan_signs=[100]), [[102, 103]])

    def test_suggested_moves_are_priced_on_the_plans_scale(self):
        swaps = [swap(3, 100), swap(4, 101)]
        pairs = [{"legs": [swap(3, 100), swap(4, 101)]},
                 {"legs": [swap(5, 102), swap(6, 103)], "tag": "knee-jerk"}]
        squads = planner.deck_squads(range(1, 16), swaps, pairs)
        self.assertEqual(squads["pair", 0], frozenset(range(1, 16)) - {3, 4} | {100, 101})
        plan = {"compare": {"now": 400.0, ("swap", 0): 403.0, ("swap", 1): 406.0,
                            ("pair", 0): 409.0, ("pair", 1): 398.0}}
        singles, both = planner.reprice_deck(plan, swaps, pairs, 4)
        # Three points is below the bar; six is not.
        self.assertEqual([(s["in"]["id"], s["gain"]) for s in singles], [(101, 6.0)])
        self.assertEqual([(p["gain"], p["after_hit"]) for p in both], [(9.0, 5.0), (-2.0, -6.0)])


class BenchBoostTests(unittest.TestCase):
    def chips(self):
        return [{"key": "bboost", "first": 0, "last": H - 1}]

    def test_boost_goes_to_the_best_bench_week_not_the_first(self):
        rows, values = squad()
        values[7] = [3.0, 3.0, 3.0, 3.0, 3.0, 9.0, 3.0, 3.0]
        _p, _best, plan = run(rows, values, chips=self.chips())
        played = [w["gw"] for w in plan["weeks"] if w["chip"] == "bboost"]
        self.assertEqual(played, [15])

    def test_non_playing_keeper_is_replaced_before_the_boost(self):
        # A cheap keeper who starts, at the same money. Worth nothing in
        # normal weeks (a reserve keeper never comes on), but the whole
        # point of Bench Boost week is that he plays.
        rows, values = squad()
        rows[100] = {"pos": "GKP", "club": "X", "price": 4.5}
        values[100] = flat(3.5)
        values[7] = [3.0] * 5 + [9.0] + [3.0] * 2
        _p, _best, plan = run(rows, values, chips=self.chips(), bank=0.5, ft=2)
        boost = next(w for w in plan["weeks"] if w["chip"] == "bboost")
        self.assertIn(100, boost["bench"])
        self.assertNotIn(2, boost["bench"])

    def long(self, rows, values, extra=4):
        for pid in values:
            values[pid] = values[pid] + [values[pid][-1]] * extra
        return [{"key": "bboost", "first": 0, "last": H + extra - 1}]

    def test_bench_keeper_is_left_alone_until_the_boost_is_planned(self):
        # The same playing keeper, but the boost's best week is after the
        # plan ends: in the plan he would only sit on the bench, so the
        # enabler swap is a dormant upgrade and waits for a later plan.
        rows, values = squad()
        rows[100] = {"pos": "GKP", "club": "X", "price": 4.5}
        values[100] = flat(3.5)
        chips = self.long(rows, values)
        values[7][H + 1] = 12.0
        _p, _best, plan = run(rows, values, chips=chips, bank=0.5, ft=2)
        self.assertFalse(any(w["chip"] for w in plan["weeks"]))
        self.assertNotIn(100, [i for _gw, _o, i in moves(plan)])

    def test_flat_bench_holds_the_boost(self):
        # Every week's bench is the same give or take a tenth: no week is a
        # reason to play it, so it is held rather than spent on the noise.
        rows, values = squad()
        chips = self.long(rows, values)
        values[7][0] = 3.1
        _p, _best, plan = run(rows, values, chips=chips)
        self.assertFalse(any(w["chip"] for w in plan["weeks"]))

    def test_boost_waits_for_a_double_gameweek(self):
        # A clearly better week now still loses to the double gameweeks the
        # fixture list cannot show yet, and wins once those are past.
        rows, values = squad()
        chips = self.long(rows, values)
        values[2][0] = 4.0  # the reserve keeper plays this week
        _p, _best, plan = run(rows, values, chips=[{**chips[0], "hold": 8.0, "hold_until": H + 2}])
        self.assertFalse(any(w["chip"] for w in plan["weeks"]))
        self.assertTrue(plan["held_chips"][0]["for_double"])
        _p, _best, plan = run(rows, values, chips=[{**chips[0], "hold": 8.0, "hold_until": -1}])
        self.assertEqual(plan["weeks"][0]["chip"], "bboost")

    def test_only_second_half_chips_wait_for_a_double(self):
        chips = planner.chip_instances(19, {}, 12)
        self.assertEqual([("hold" in c, c["first"]) for c in chips if c["key"] == "bboost"],
                         [(False, 0), (True, 1)])

    def test_chip_held_past_the_plan_is_reported(self):
        rows, values = squad()
        long = H + 4
        for pid in values:
            values[pid] = values[pid] + [values[pid][-1]] * 4
        values[7] = [3.0] * H + [3.0, 12.0, 3.0, 3.0]
        _p, _best, plan = run(rows, values,
                              chips=[{"key": "bboost", "first": 0, "last": long - 1}])
        self.assertFalse(any(w["chip"] for w in plan["weeks"]))
        self.assertEqual(plan["held_chips"][0]["gw"], 10 + H + 1)
        # A roll prepares nothing: only weeks with moves can carry a chip-prep tag.
        self.assertTrue(all(w["chip_prep"] is None for w in plan["weeks"] if not w["moves"]))

    def test_pending_states_do_not_crowd_out_a_finished_plan(self):
        # 4 Nov: states waiting on a Bench Boost outscored everything and
        # filled the beam; "do nothing" was the only finished plan kept
        # beside them, so the plan rolled every week.
        rows, values = squad()
        p = planner.Planner(rows, values, range(1, 16), {i: rows[i]["price"] for i in range(1, 16)},
                            0.5, 1, CAPS, horizon=H)

        def st(n, ev, moved, pending):
            return {"ids": frozenset({n}), "ft": 1, "bank": 0.0, "played": frozenset(),
                    "eval": ev, "moved": moved, "pending": pending}
        states = ([st(n, 100.0 + n, 2, 1) for n in range(planner.BEAM_WIDTH + 5)]
                  + [st(-1, 50.0, 0, 0), st(-2, 60.0, 1, 0)])
        keep = p._select(states)
        self.assertIn(-2, {next(iter(s["ids"])) for s in keep})
        self.assertIn(-1, {next(iter(s["ids"])) for s in keep})


if __name__ == "__main__":
    unittest.main()


class PlanCardRenderTests(unittest.TestCase):
    """The plan's moves use the transfer card, keep the week anchors the
    hero jumps to, and carry the week's gain and bank."""

    class Ctx:
        def __init__(self, rows):
            self.rows = rows
            self.players = {p: {"id": p, "web_name": f"P{p}", "team": p}
                            for p in rows}

        def pos(self, el):
            return self.rows[el["id"]]["pos"]

        def team_name(self, team):
            return f"C{team}"

    def test_moves_render_as_transfer_cards(self):
        import cards_plan
        rows, values = squad()
        rows[100] = {"pos": "DEF", "club": "X", "price": 5.5}
        values[100] = [2.0, 2.0] + [7.0] * (H - 2)
        _p, _best, plan = run(rows, values)
        week = next(w for w in plan["weeks"] if w["moves"])
        move = week["moves"][0]
        html = cards_plan.plan_card(plan, self.Ctx(rows), {}, {})
        self.assertIn(f'id="plan-gw-{week["gw"]}"', html)
        self.assertEqual(html.count('class="move-slot plan-move"'),
                         sum(len(w["moves"]) for w in plan["weeks"]))
        self.assertIn(f"P{move['out']}", html)
        self.assertIn(f"{week['gain']:+.1f}</b> xP", html)
        self.assertIn(f"{week['bank']:.1f}m in the bank", html)
        # One gain per move, in the stage head: no per-leg points in the caption.
        caption = re.search(r'class="move-slot plan-move">(.*?)</li>', html).group(1)
        self.assertNotIn(f"{move['in_pts']:.1f}", caption)
        self.assertIn("waits out", caption)
        # Consecutive rolls (here GW13-17) share one tile.
        self.assertIn('<span class="lab">GW13–17</span>', html)
        self.assertEqual(html.count('class="wk"'), 3)
