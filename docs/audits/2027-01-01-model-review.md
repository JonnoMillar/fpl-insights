# Model review: what the suggestions were worth (1 January 2027)

Every published suggestion since GW3 scored against what happened, a backtest over two seasons, a study of the best teams, and the fixes that held up.

**Answer.** Three faults did most of the damage:

1. Projections were about 40% too high for starters, about four fifths of it from defensive contributions and bonus.
2. Predicted starters were treated as near-certain to play 90 minutes.
3. Gains too small to mean anything were shown as transfers.

Fixing them is worth **+1.5 ± 0.4 points a gameweek** in simulation against the model that was live.

## Data

- Past forecasts: each `projections.json` and page the bot committed, taking the last one before each deadline (GW3-18 pages, GW6-18 projections). Nothing uses information from after the deadline.
- Results: FPL per-match data for 2026/27 GW1-18 and all of 2025/26.
- 221 published suggestions, 185 distinct.
- 1,887 managers' histories and 3,983 squads: season top 50, top 10k, a random sample, winners of each stretch, and Jonno's team.

Points, xG, xA, expected goals conceded, minutes and starts were all tested. Expected numbers were already in the model. Form, points per game and ownership added nothing once the faults below were fixed.

## What was wrong

### 1. Projections

| | Live model | Actual |
|---|---|---|
| Predicted starter, points a week | 4.46 | 3.22 |
| of which defensive contributions | 0.88 | 0.31 |
| of which bonus | 0.68 | 0.23 |

Every gameweek was too high, and defenders and midfielders most of all. The model's weekly top 15 scored 4.59 each; the 15 most-owned players scored 4.61.

### 2. Starters

- "Predicted to start" started 83.7% of the time; the model assumed 92%, for 90 minutes. Starters average about 82.
- Named in the predicted line-up with no recent minutes: started 15% (n=66).
- Ruled out (0% chance) players still carried 4 to 5 xP on the page in GW18 (Palestra, Aaronson, Livramento).

- Players back from injury were treated as dropped. Regulars passed fit started 84-87% of their next two matches; the model said 68-71%. Over 8 GWs they were 4.9 points too low in 2025/26 and 2.9 in 2026/27. Jonno spotted it from João Pedro: 0.73 xGI per 90, out GW9-15, projected 23 points over 8 GWs.

### 3. Transfers

Average points gained by a published suggestion, in minus out:

| | 1 GW | 3 GWs | 5 GWs | 8 GWs |
|---|---|---|---|---|
| Cheaper player in | -1.4 | -6.6 | -8.8 | -3.6 |
| Same price (sideways) | 0.0 | -0.6 | +1.5 | +2.9 |
| Dearer player in | -0.2 | +0.2 | +1.5 | -5.8 |
| Pairs | -1.2 | -3.7 | -6.0 | -7.6 |

Sideways moves were a waste rather than a loss. Downgrades and pairs did the harm. Defender moves were worst, which fits fault 1. The plan's own first-week moves did better (+8.0 over 5 GWs, +11.3 over 8), but there are only about 13 of them.

Good: João Pedro to Isak, Kudus to Barnes, Calafiori to Hill, Maguire to De Cuyper. Bad: selling Van Hecke, Konsa and Hall, and N.Jackson to Barry.

How much a projected gain is worth, over about 15,000 swaps in two seasons, 8 GWs ahead:

| Projected gain | Actual gain | Swap won |
|---|---|---|
| 0 to 4 | about 0 | 46-49% |
| 4 to 6 | +3.1 | 56% |
| 8 to 10 | +5.5 | 61% |
| 15+ | +15 | 79% |

The page showed anything above 1.2.

### 4. Captain

GW3-18 average, counted once: model's pick 6.1, Jonno's 5.8, Haaland every week 7.1, best in the squad with hindsight 13.4.

### 5. Chips

The plan compared playing a chip only with the ordinary weeks it could see. Double gameweeks are announced late, so it could not see them. In 2025/26 a regular priced for the bench averaged 7.2 in a double (n=50) against 3.1 in a single (n=1,925).

## The best teams

Averages a gameweek:

| | Season top 50 | Top 10k | Random | Jonno |
|---|---|---|---|---|
| Points, net of hits | 72.9 | 71.5 | 55.7 | 63.2 |
| XI, captain counted once | 64.4 | 63.1 | 50.4 | 56.5 |
| XI with luck removed (from expected numbers) | 59.7 | 58.9 | 49.9 | 54.2 |
| Extra from the armband | 8.6 | 8.5 | 6.5 | 6.7 |
| Weeks with Haaland as captain | 63% | 67% | 49% | 67% |
| XI players on 60+ minutes | 10.5 | 10.5 | 9.95 | 10.2 |
| Starters under 5% owned | 0.64 | 0.79 | 1.29 | 0.56 |
| Players at £9m+ | 1.87 | 1.78 | 1.56 | 1.72 |
| Transfers | 0.75 | 0.75 | 1.04 | 0.67 |
| Points spent on hits | 0.04 | 0.03 | 1.16 | 0 |

- They field eleven men who play and almost never take a hit. 12 to 16 transfers by GW18 did best (1,046 points); 30+ did worst (913).
- Jonno is 9.7 a week behind the top 50: 7.9 from the XI (defenders 3.3, midfielders 3.1, forwards 1.4, keeper 0.1) and 1.8 from the armband. About 5.5 of the 7.9 remains with luck removed, so it is mostly player choice. The XI cost the same.
- Jonno starts fewer midfielders (3.83 against 4.22) and more widely owned players (35% average ownership against 31%).
- These teams were chosen because they scored well, so part of their edge is luck.

Best 25 teams in each stretch, points a team:

| Stretch | Points | What set them apart |
|---|---|---|
| GW1-2 | 236 | B.Fernandes, Calafiori, White, De Cuyper; captain worth 24 a week, none of them Haaland |
| GW3-5 | 273 | Groß, Semenyo, Isak, Schade, Haaland as captain |
| GW6-9 | 338 | Konsa, N.Jackson, Gabriel, Van Hecke, Haaland as captain |
| GW10-12 | 245 | Wirtz at 5% owned, often captained; Szoboszlai, Hill |
| GW13-18 | 516 | B.Fernandes, Barnes, N.Jackson, Calvert-Lewin, Haaland as captain |

- The pattern is a few regulars with good underlying numbers, bought before the crowd, with about two chips used in the window (1.6 to 2.4).
- Copying a hot team is weak evidence: a 3-GW score correlates 0.22 to 0.42 with the next 3, a 6-GW score 0.40 to 0.47.

## What changed

| Fault | Fix |
|---|---|
| Starters | New `playing_time.py`: one start and minutes model, from recent minutes, fitness flag and predicted line-up. Ruled out means 0 xP next week |
| Returning players | Each build saves who is ruled out to `availability.json`, and those matches no longer count against them. Error over 8 GWs 11.5 to 10.0 (2025/26) and 9.0 to 8.5 (2026/27), everyone else unchanged. Guessing absences from minutes alone made other players worse |
| Defensive contributions | Real chance of reaching the threshold (negative binomial) |
| Bonus | Fitted curve per match started, without counting appearance points twice |
| Two scorers | `transfers.candidate_score` now scores everyone, owned or not |
| Small gains | A single move needs 4 points over 8 GWs, a pair 8 |
| Equal alternatives hidden | Only the best pair per two players sold was kept, so Wirtz + Jacquet, level with the GW19 plan at +10.6, never showed. Alternatives are now ranked on the plan's scale, leave out the plan's own signings, and need both moves to earn their place |
| Card gains overstated | Alternative moves are priced on the plan's week-by-week XI, not one fixed XI (the same pair read +15.0 on a card, +10.8 in the plan) |
| Form nudges | Removed |
| Second-half chips | Holding is worth 8 (Bench Boost) or 5 (Triple Captain) more, until GW36 |

## Does it work

| | Live | New |
|---|---|---|
| Typical error, one week, 2026/27 | 2.83 | 2.65 |
| Typical error, one week, 2025/26 | 2.72 | 2.61 |
| Typical error, 8 weeks, 2026/27 | 12.98 | 10.91 |
| Typical error, 8 weeks, 2025/26 | 12.68 | 10.80 |
| Average over-prediction, points | +0.58 | -0.11 |
| Captain on Jonno's GW6-18 squads | 4.69 | 6.54 |

Season simulation of the finished code: real prices, hits and automatic subs, no chips, 14 random starting squads per period.

| Period | Live | New | Gain a GW | Seeds won |
|---|---|---|---|---|
| 2026/27 GW6-18 | 55.6 | 58.2 | +2.63 ± 0.81 | 79% |
| 2025/26 GW6-21 | 55.1 | 55.8 | +0.69 ± 0.48 | 64% |
| 2025/26 GW22-37 | 56.5 | 57.7 | +1.24 ± 0.64 | 64% |
| All | | | +1.52 ± 0.40 | 69% |

Nine other planner settings (margins, free-transfer value, horizon, discount, one move a week) were tried. None beat the current ones in both seasons, so they are unchanged.

## Checked and left alone

- **The injury fix in team points.** It corrects the projections but is not shown to win points: expected +0.10 ± 0.12 a gameweek, actual -0.26 ± 0.24 (18 seeds), and -0.61 ± 0.29 actual in an earlier 12-seed run. Kept for accuracy.
- **A 4-point bar on every move in the plan** (now 3), so a weak second move is dropped. Cost 0.39 ± 0.22 actual and 0.44 ± 0.14 expected points a gameweek over 12 seeds, so the plan can still pair a strong move with a modest one.
- **Recent xGI.** The season rate predicts the next six GWs better than any weighting towards recent matches, in both seasons.
- **Hard fixtures.** Regular defenders in the hardest fifth of fixtures were projected 2.2 and scored 2.4 (2025/26) and 2.7 (2026/27), so they are not marked down too little.
- **Swapping defenders within a club.** Moves projected to gain 4 to 6 points over 8 GWs gained 4.5 and won 62% of the time (n=581), no worse than moves between clubs.

## Limits

- The line-up weighting was fitted on 2026/27 GW10 onward, so this season's gains flatter it. The rest was fitted on 2025/26 and tested on 2026/27. The 2025/26 simulation gains are smaller, and the first-half one is within about 1.5 standard errors of zero.
- The chip rule rests on one season's three double gameweeks, and the simulation excludes chips.
- One player-week is still off by about 2.6 points. Most weekly variation is luck.
- **Next problem: double gameweeks.** All planning advice is withheld whenever one falls in the eight-week window. Last season they were GW26, 33 and 36, so the plan could be missing for much of the spring.
- The analysis scripts are in the gitignored `.cache/review/` of the `model-review` worktree, not in the repository.
