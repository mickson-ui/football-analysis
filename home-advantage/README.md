# Is home advantage shrinking? Europe's top-5 leagues, 2016/17 to 2026/27

A SQL-first (DuckDB) analysis of 18,545 matches in the Premier League, La Liga, Bundesliga, Serie A and Ligue 1: has home advantage shrunk, and is 2026/27 different?

Season used for "now": **2026/27 to date** (608 matches played up to 3 Dec 2026). Baseline: the 10 completed seasons 2016/17-2025/26, with 2020/21 (empty stadiums) treated as a natural experiment.
Source: **football-data.co.uk** https://www.football-data.co.uk/ (free match results and stats, one CSV per league per season, e.g. https://www.football-data.co.uk/mmz4281/2627/E0.csv).

## Key findings
1. **There has been a step down since before COVID, but 2026/27 has not shrunk further.** Across the top 5 leagues the home win rate was 46.24% in 2016/17-2018/19 and 43.53% in 2021/22-2025/26 (-2.71 points, z = -3.17, p = 0.0015, so unlikely to be noise). Home PPG minus away PPG fell from 0.508 to 0.374.
2. **2026/27 looks like a normal post-COVID season.** Pooled home win rate is 44.90% (95% CI 40.9% to 48.9%) against 44.52% in the baseline seasons with crowds (z = 0.19, p = 0.851). The PPG gap is 0.390, against 0.392 for the 10-season average.
3. **League differences so far are within noise.** La Liga has the smallest edge (0.213 PPG, 41.13% home wins; baseline 0.534 and 45.94%), Bundesliga the biggest (0.606; 48.48% home wins). With only 99-141 matches per league, none of the five differs significantly from its own baseline (all |z| < 1.96).
4. **The 2020/21 natural experiment is clear.** With empty stadiums the pooled home win rate dropped to 39.87% and the PPG gap to 0.156, the lowest in the 11 seasons.

![Trend by league](charts/01_trend_ppg_gap_by_league.png)
![League comparison this season](charts/02_league_comparison_2026_27.png)
![Confidence intervals](charts/03_home_win_rate_confidence_intervals.png)

## Reproduce
    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python home_advantage.py              # download raw CSVs, run the SQL, make charts
    .venv/bin/python home_advantage.py --offline    # use the CSVs already in data/raw/
    .venv/bin/python home_advantage.py --from-clean # no raw files needed: start from data/matches_clean.csv

## Files
- `queries.sql`: named SQL queries (CTEs, CASE WHEN, GROUP BY / GROUPING SETS, window functions LAG / RANK / rolling AVG, a two-proportion z-test written in SQL, a normal-CDF macro)
- `home_advantage.py`: fetch (requests), load and run the SQL (DuckDB), plot (matplotlib); commented for learners
- `data/matches_clean.csv`: cleaned match table (one row per match, only the columns the analysis needs)
- `data/results/*.csv`: output of each named query
- `data/raw/`: raw downloads (gitignored, rebuilt by the script)
- `charts/`: the three PNGs

None of the `data/` files are in this repo. They are created locally when you run the script.

## Method (for a junior analyst)
- **Home advantage** is measured several ways: home win %, draw %, away win %, home points per game (PPG) minus away PPG, and home goals minus away goals per game. A win is 3 points, a draw 1.
- **Baseline.** Seasons 2016/17-2025/26. Because 2020/21 had no fans, the main comparison uses the 9 seasons with crowds, and the 10-season average is reported alongside.
- **Is it noise?** A season is a sample of matches, so its home win rate wobbles by luck. I use (a) a 95% confidence interval for this season's home win rate, p +/- 1.96 x sqrt(p(1-p)/n), and (b) a two-proportion z-test comparing this season with the baseline's pooled rate. |z| above 1.96 means the gap is unlikely to be noise alone (p < 0.05).
- **Fair window check.** 2026/27 has only about 14 matchweeks, so I also recompute every past season using only matches before 4 December of that season (query 10).
- **Referee angle.** Home share of fouls and yellow cards (query 11): home sides commit slightly fewer fouls and get fewer yellows, but the gaps are small and stable.

## Limitations
- Small sample: 99-141 matches per league this season. A 95% confidence interval for one league's home win rate is about +/- 8-10 points, so only big changes can be detected.
- Five leagues are tested at once, so one "surprising" result in five is expected by chance.
- 2019/20 is mixed: the restart was behind closed doors, and Ligue 1 ended early after 279 matches. 2020/21 was almost entirely without fans, though some crowds were admitted in some places.
- League sizes differ: the Bundesliga has 18 teams, and Ligue 1 went from 20 to 18 in 2023/24, so a season has 306 matches there, not 380.
- Matches are not identical across seasons (different teams, promotions, rules such as VAR), so a drop is not proof of one cause.
- Season-to-season SD in the query 09 column `z_vs_season_noise` uses full seasons, which are less noisy than a 100-140 match sample, so read it as a rough guide only.

## Credit
Match data: football-data.co.uk (free to use; check the site's terms before reuse).
