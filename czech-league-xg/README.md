# Who's beating their xG in the Czech top flight? (Czech First League 2026/27, to 4 Dec 2026)

Season used: **2026/27, season to date** (16 matches per team, 128 league matches, all competition matches before any split).
Source: **xgEdge** https://xg-edge.com/czech-first-league/table (free, public; xG from its licensed shot-data provider).
Cross-check source: predictstats.com https://predictstats.com/en/stats/czech-first-league/xg (data to 29 Nov 2026; different xG numbers).

## Reproduce
    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python czech_xg_analysis.py            # fetch live + rebuild
    .venv/bin/python czech_xg_analysis.py --offline  # re-run from the raw page saved by an earlier online run

## Files
- czech_xg_analysis.py : fetch -> clean -> analyse -> plot (commented)
- data/xgedge_table_raw.html : the raw page, saved locally on each online run (not committed to the repo; the cleaned CSV is)
- data/czech_first_league_2026_27_xg.csv : tidy per-team table
- charts/01..04 *.png : scatter, attack diverging bars, defence diverging bars, points vs xPts

## Method (for a junior analyst)
- xG (expected goals): every shot gets a probability of being a goal (from where/how it was taken); summing them gives how many goals the chances were "worth".
- G - xG > 0 means a team scored more than its chances suggest; GA - xGA < 0 means it conceded fewer than the chances it allowed.
- Why gaps regress: shot finishing and goalkeeping are noisy over a small number of shots. Over 16 matches a gap of a few goals is often luck, and tends to shrink towards zero as the sample grows. Some gap can be real skill (elite finishers, a great keeper), so treat it as a flag to investigate, not a verdict.
- xPts: points a team's match-by-match xG would be worth on average (the source's model).
- Limitations: small sample (16 matches); different xG providers give different numbers (xgEdge vs predictstats differ by up to about 1-2 xG per team); xG ignores who shoots and defensive context; the league-wide total of goals (361) is 20.6 below total xG (381.6), so on average teams "under-perform" by about 1.3 goals each, so read gaps relative to that; the table counts all league matches and its tie-break order is the site's.
