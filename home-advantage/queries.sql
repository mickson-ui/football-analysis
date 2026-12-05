-- =====================================================================================
-- Is home advantage shrinking?  Top-5 European leagues, 2016/17 - 2026/27 (to 3 Dec 2026)
-- =====================================================================================
-- Every query below is NAMED with a "-- name: <query_name>" line. The Python script
-- (home_advantage.py) splits this file on those markers, runs each query in DuckDB and
-- saves the result as data/results/<query_name>.csv.  Read top to bottom: later queries
-- build on the `matches` table and on the `season_metrics` view created first.
--
-- Placeholders {RAW_GLOB} and {CLEAN_CSV} are filled in by the Python script.
-- Season labels look like '2016/17'.  Baseline = the 10 completed seasons 2016/17-2025/26.
-- Current season = 2026/27 to date.  2020/21 = (almost) empty stadiums (COVID).
-- =====================================================================================


-- name: 01_create_matches
-- STEP 1 - LOAD + CLEAN.  Read all raw football-data.co.uk CSVs at once.
--   * union_by_name: older files have fewer columns than newer ones; missing ones become NULL.
--   * all_varchar: read everything as text first, then CAST ourselves (dates come in two formats).
--   * filename: DuckDB adds the file path, from which we extract the season and league code.
CREATE OR REPLACE TABLE matches AS
WITH raw AS (
    SELECT *
    FROM read_csv('{RAW_GLOB}', union_by_name = true, filename = true, header = true,
                  all_varchar = true, ignore_errors = true)
    WHERE Div IS NOT NULL AND FTR IN ('H', 'D', 'A')          -- keep only finished matches with a result
),
parsed AS (
    SELECT
        regexp_extract(filename, '(\d{2})(\d{2})_([A-Z0-9]+)\.csv', 1)::INT AS start_yy,
        regexp_extract(filename, '(\d{2})(\d{2})_([A-Z0-9]+)\.csv', 2)::INT AS end_yy,
        Div AS league_code,
        -- Dates are dd/mm/yy in old files and dd/mm/yyyy in new ones.
        CASE WHEN length(Date) = 8 THEN strptime(Date, '%d/%m/%y') ELSE strptime(Date, '%d/%m/%Y') END::DATE AS match_date,
        HomeTeam AS home_team, AwayTeam AS away_team,
        TRY_CAST(FTHG AS INT) AS home_goals, TRY_CAST(FTAG AS INT) AS away_goals, FTR AS result,
        TRY_CAST(HS AS INT) AS home_shots, TRY_CAST("AS" AS INT) AS away_shots,
        TRY_CAST(HF AS INT) AS home_fouls, TRY_CAST(AF AS INT) AS away_fouls,
        TRY_CAST(HY AS INT) AS home_yellows, TRY_CAST(AY AS INT) AS away_yellows,
        TRY_CAST(HR AS INT) AS home_reds, TRY_CAST(AR AS INT) AS away_reds
    FROM raw
)
SELECT
    '20' || lpad(start_yy::VARCHAR, 2, '0') || '/' || lpad(end_yy::VARCHAR, 2, '0') AS season,
    2000 + start_yy AS season_start_year,
    league_code,
    CASE league_code WHEN 'E0' THEN 'Premier League' WHEN 'SP1' THEN 'La Liga'
                     WHEN 'D1' THEN 'Bundesliga'     WHEN 'I1'  THEN 'Serie A'
                     WHEN 'F1' THEN 'Ligue 1' END AS league,
    match_date, home_team, away_team, home_goals, away_goals, result,
    home_shots, away_shots, home_fouls, away_fouls, home_yellows, away_yellows, home_reds, away_reds
FROM parsed;


-- name: 02_helper_macros
-- A small SQL macro: the standard normal CDF (Abramowitz & Stegun 7.1.26 approximation of erf,
-- accurate to about 1e-7).  DuckDB has no built-in erf, and we need it for p-values later.
CREATE OR REPLACE MACRO normal_cdf(z) AS
    0.5 * (1 + sign(z) * (1 - (((((1.061405429 / (1 + 0.3275911 * abs(z) / sqrt(2)) - 1.453152027)
        / (1 + 0.3275911 * abs(z) / sqrt(2)) + 1.421413741) / (1 + 0.3275911 * abs(z) / sqrt(2)) - 0.284496736)
        / (1 + 0.3275911 * abs(z) / sqrt(2)) + 0.254829592) / (1 + 0.3275911 * abs(z) / sqrt(2)))
        * exp(-(z * z) / 2)));


-- name: 03_match_counts
-- Sanity check #1: how many matches do we have per league per season?  (Look for gaps!)
-- PIVOT-style layout using conditional aggregation: one row per season, one column per league.
SELECT season,
       COUNT(*) FILTER (WHERE league_code = 'E0')  AS premier_league,
       COUNT(*) FILTER (WHERE league_code = 'SP1') AS la_liga,
       COUNT(*) FILTER (WHERE league_code = 'D1')  AS bundesliga,
       COUNT(*) FILTER (WHERE league_code = 'I1')  AS serie_a,
       COUNT(*) FILTER (WHERE league_code = 'F1')  AS ligue_1,
       COUNT(*)                                    AS total,
       MAX(match_date)                             AS last_match_date
FROM matches
GROUP BY season
ORDER BY season;


-- name: 04_season_metrics
-- STEP 2 - THE CORE METRICS, one row per league per season (plus a pooled 'Top 5' row per season).
-- CASE WHEN turns each result into points / flags; GROUPING SETS gives per-league AND pooled rows in one pass.
CREATE OR REPLACE VIEW season_metrics AS
WITH flagged AS (
    SELECT *,
           CASE WHEN result = 'H' THEN 3 WHEN result = 'D' THEN 1 ELSE 0 END AS home_pts,
           CASE WHEN result = 'A' THEN 3 WHEN result = 'D' THEN 1 ELSE 0 END AS away_pts,
           (result = 'H')::INT AS home_win,
           (result = 'D')::INT AS draw,
           (result = 'A')::INT AS away_win
    FROM matches
)
SELECT
    season, season_start_year,
    COALESCE(league, 'Top 5 pooled')                       AS league,
    COUNT(*)                                               AS matches,
    SUM(home_win)                                          AS home_wins,
    ROUND(100.0 * AVG(home_win), 2)                        AS home_win_pct,
    ROUND(100.0 * AVG(draw), 2)                            AS draw_pct,
    ROUND(100.0 * AVG(away_win), 2)                        AS away_win_pct,
    ROUND(AVG(home_pts), 3)                                AS home_ppg,
    ROUND(AVG(away_pts), 3)                                AS away_ppg,
    ROUND(AVG(home_pts) - AVG(away_pts), 3)                AS ppg_gap,            -- headline "home advantage" in points
    ROUND(AVG(home_goals) - AVG(away_goals), 3)            AS goal_diff_per_game, -- home goals minus away goals per game
    ROUND(AVG(home_goals), 3)                              AS home_goals_pg,
    ROUND(AVG(away_goals), 3)                              AS away_goals_pg
FROM flagged
GROUP BY GROUPING SETS ((season, season_start_year, league), (season, season_start_year));
-- (the line above creates the view; the SELECT below shows it)

-- name: 05_season_metrics_table
SELECT * FROM season_metrics ORDER BY league, season_start_year;


-- name: 06_trend_with_windows
-- WINDOW FUNCTIONS: for each league, a 3-season rolling average of the PPG gap,
-- the change vs the previous season (LAG), and where this season ranks in that league's history (RANK).
SELECT league, season, matches, home_win_pct, ppg_gap,
       ROUND(AVG(ppg_gap) OVER (PARTITION BY league ORDER BY season_start_year
                                ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 3)       AS ppg_gap_3season_avg,
       ROUND(ppg_gap - LAG(ppg_gap) OVER (PARTITION BY league ORDER BY season_start_year), 3) AS change_vs_prev_season,
       RANK() OVER (PARTITION BY league ORDER BY ppg_gap DESC)                       AS rank_high_to_low,   -- 1 = biggest home edge
       COUNT(*) OVER (PARTITION BY league)                                           AS seasons_in_league
FROM season_metrics
ORDER BY league, season_start_year;


-- name: 07_era_comparison
-- CASE WHEN to label eras, then compare them.  2019/20 is "mixed": the restart (May-Aug 2020) was behind closed doors
-- in every league except Ligue 1, which simply ended early.  2020/21 was played (almost) without fans.
WITH eras AS (
    SELECT *,
           CASE WHEN season IN ('2016/17','2017/18','2018/19')                              THEN '1 Pre-COVID (2016/17-18/19)'
                WHEN season = '2019/20'                                                      THEN '2 COVID restart (2019/20, mixed)'
                WHEN season = '2020/21'                                                      THEN '3 Empty stadiums (2020/21)'
                WHEN season IN ('2021/22','2022/23','2023/24','2024/25','2025/26')           THEN '4 Post-COVID (2021/22-25/26)'
                ELSE '5 Current (2026/27 to date)' END AS era
    FROM season_metrics
)
SELECT era, league,
       SUM(matches)                                       AS matches,
       ROUND(100.0 * SUM(home_wins) / SUM(matches), 2)    AS home_win_pct,   -- pooled over matches, not an average of averages
       ROUND(SUM(ppg_gap * matches) / SUM(matches), 3)    AS ppg_gap,
       ROUND(SUM(goal_diff_per_game * matches) / SUM(matches), 3) AS goal_diff_per_game
FROM eras
GROUP BY era, league
ORDER BY league, era;


-- name: 08_baseline_vs_current
-- Compare 2026/27 with the 10-season baseline (2016/17-2025/26), and ALSO with a "normal crowds" baseline that drops
-- 2020/21 (empty stadiums would drag the baseline down and flatter the current season).
-- A CTE per question keeps each step readable.
WITH base_all AS (
    SELECT league, AVG(home_win_pct) AS home_win_pct, AVG(ppg_gap) AS ppg_gap, AVG(goal_diff_per_game) AS gd,
           STDDEV_SAMP(home_win_pct) AS sd_home_win_pct, STDDEV_SAMP(ppg_gap) AS sd_ppg_gap
    FROM season_metrics WHERE season_start_year BETWEEN 2016 AND 2025 GROUP BY league
),
base_normal AS (          -- 9 seasons with crowds
    SELECT league, AVG(home_win_pct) AS home_win_pct, AVG(ppg_gap) AS ppg_gap, AVG(goal_diff_per_game) AS gd,
           STDDEV_SAMP(home_win_pct) AS sd_home_win_pct, STDDEV_SAMP(ppg_gap) AS sd_ppg_gap
    FROM season_metrics WHERE season_start_year BETWEEN 2016 AND 2025 AND season <> '2020/21' GROUP BY league
),
cur AS (SELECT * FROM season_metrics WHERE season = '2026/27')
SELECT c.league, c.matches,
       c.home_win_pct,   ROUND(a.home_win_pct, 2) AS baseline10_home_win_pct,   ROUND(n.home_win_pct, 2) AS baseline9_home_win_pct,
       c.ppg_gap,        ROUND(a.ppg_gap, 3)      AS baseline10_ppg_gap,        ROUND(n.ppg_gap, 3)      AS baseline9_ppg_gap,
       c.goal_diff_per_game, ROUND(a.gd, 3)       AS baseline10_gd,             ROUND(n.gd, 3)           AS baseline9_gd,
       ROUND(c.home_win_pct - n.home_win_pct, 2)  AS home_win_pct_vs_baseline9,
       ROUND(c.ppg_gap - n.ppg_gap, 3)            AS ppg_gap_vs_baseline9
FROM cur c
JOIN base_all a    USING (league)
JOIN base_normal n USING (league)
ORDER BY CASE WHEN c.league = 'Top 5 pooled' THEN 1 ELSE 0 END, c.ppg_gap DESC;


-- name: 09_significance_tests
-- IS THIS SEASON'S DIFFERENCE BIGGER THAN NORMAL NOISE?  Two checks per league:
--  (1) Two-proportion z-test: current home-win rate vs the pooled home-win rate of the 9 normal-crowd baseline seasons.
--        z = (p1 - p2) / sqrt( p * (1 - p) * (1/n1 + 1/n2) ),   p = pooled rate across both groups.
--      Also a 95% confidence interval for the current home-win rate (normal approximation: p +/- 1.96 * sqrt(p(1-p)/n)).
--  (2) Season-to-season noise: how many standard deviations is the current season from the baseline seasons' mean?
--      (z_vs_seasons = (current - mean of baseline seasons) / SD of baseline seasons).
WITH base AS (
    SELECT league, SUM(matches) AS n2, SUM(home_wins) AS x2,
           AVG(home_win_pct) AS mean_season_rate, STDDEV_SAMP(home_win_pct) AS sd_season_rate
    FROM season_metrics
    WHERE season_start_year BETWEEN 2016 AND 2025 AND season <> '2020/21'
    GROUP BY league
),
cur AS (SELECT league, matches AS n1, home_wins AS x1, home_win_pct FROM season_metrics WHERE season = '2026/27'),
calc AS (
    SELECT c.league, c.n1, b.n2,
           c.x1::DOUBLE / c.n1 AS p1, b.x2::DOUBLE / b.n2 AS p2,
           (c.x1 + b.x2)::DOUBLE / (c.n1 + b.n2) AS p_pool,
           c.home_win_pct, b.mean_season_rate, b.sd_season_rate
    FROM cur c JOIN base b USING (league)
),
z AS (
    SELECT *,
           (p1 - p2) / sqrt(p_pool * (1 - p_pool) * (1.0 / n1 + 1.0 / n2))              AS z_two_prop,
           1.96 * sqrt(p1 * (1 - p1) / n1)                                               AS ci_halfwidth
    FROM calc
)
SELECT league, n1 AS matches_2026_27, n2 AS matches_baseline,
       ROUND(100 * p1, 2)  AS home_win_pct_2026_27,
       ROUND(100 * (p1 - ci_halfwidth), 1) AS ci95_low,
       ROUND(100 * (p1 + ci_halfwidth), 1) AS ci95_high,
       ROUND(100 * p2, 2)  AS home_win_pct_baseline9,
       ROUND(100 * (p1 - p2), 2) AS difference_pts,
       ROUND(z_two_prop, 2)  AS z_two_proportion,
       ROUND(2 * (1 - normal_cdf(abs(z_two_prop))), 3) AS p_value_two_sided,
       ROUND(sd_season_rate, 2)  AS sd_between_seasons,
       ROUND((home_win_pct - mean_season_rate) / sd_season_rate, 2) AS z_vs_season_noise,
       -- crude 95% reading: |z| > 1.96 = "unlikely to be noise alone"
       CASE WHEN abs(z_two_prop) > 1.96 THEN 'beyond noise' ELSE 'within noise' END AS verdict_vs_baseline
FROM z
ORDER BY CASE WHEN league = 'Top 5 pooled' THEN 1 ELSE 0 END, z_two_prop;


-- name: 10_same_calendar_window
-- ROBUSTNESS CHECK.  2026/27 only has ~13-14 matchweeks, while past seasons have 34-38.  If home advantage changes
-- through the season, comparing "part of a season" with "full seasons" would be unfair.  So: for each past season,
-- keep only matches played before 4 December of that season (the same calendar window), then recompute.
WITH window_matches AS (
    SELECT * FROM matches
    WHERE match_date < make_date(season_start_year, 12, 4)
),
per_season AS (
    SELECT season, season_start_year, COUNT(*) AS matches,
           ROUND(100.0 * AVG((result = 'H')::INT), 2) AS home_win_pct,
           ROUND(AVG(CASE WHEN result = 'H' THEN 3 WHEN result = 'D' THEN 1 ELSE 0 END)
               - AVG(CASE WHEN result = 'A' THEN 3 WHEN result = 'D' THEN 1 ELSE 0 END), 3) AS ppg_gap
    FROM window_matches
    GROUP BY season, season_start_year
)
SELECT season, matches, home_win_pct, ppg_gap,
       ROUND(ppg_gap - LAG(ppg_gap) OVER (ORDER BY season_start_year), 3) AS change_vs_prev_season   -- window function again
FROM per_season
ORDER BY season_start_year;


-- name: 11_referee_angle
-- OPTIONAL ANGLE: do home sides get the benefit of the whistle?  Home SHARE of fouls and yellow cards
-- (50% would mean no home/away difference), and home share of shots.  Pooled over all 5 leagues per season.
-- NULLIF protects against dividing by zero.
SELECT season,
       COUNT(*) AS matches,
       ROUND(100.0 * SUM(home_fouls)   / NULLIF(SUM(home_fouls)   + SUM(away_fouls),   0), 2) AS home_foul_share_pct,
       ROUND(100.0 * SUM(home_yellows) / NULLIF(SUM(home_yellows) + SUM(away_yellows), 0), 2) AS home_yellow_share_pct,
       ROUND(100.0 * SUM(home_shots)   / NULLIF(SUM(home_shots)   + SUM(away_shots),   0), 2) AS home_shot_share_pct
FROM matches
WHERE home_fouls IS NOT NULL AND away_fouls IS NOT NULL
GROUP BY season
ORDER BY season;


-- name: 12_pre_vs_post_covid_test
-- IS HOME ADVANTAGE REALLY SHRINKING?  The "long-run" question, answered with the same two-proportion z-test:
-- home-win rate in the 3 pre-COVID seasons (2016/17-2018/19) vs the 5 post-COVID seasons (2021/22-2025/26).
-- 2019/20 and 2020/21 are left out because they were (partly) played without fans.
WITH grp AS (
    SELECT league,
           CASE WHEN season_start_year BETWEEN 2016 AND 2018 THEN 'pre'
                WHEN season_start_year BETWEEN 2021 AND 2025 THEN 'post' END AS period,
           SUM(matches) AS n, SUM(home_wins) AS x,
           SUM(ppg_gap * matches) / SUM(matches) AS ppg_gap
    FROM season_metrics
    GROUP BY league, period
    HAVING period IS NOT NULL
),
wide AS (
    SELECT league,
           MAX(n) FILTER (WHERE period = 'pre')  AS n_pre,  MAX(x) FILTER (WHERE period = 'pre')  AS x_pre,
           MAX(n) FILTER (WHERE period = 'post') AS n_post, MAX(x) FILTER (WHERE period = 'post') AS x_post,
           MAX(ppg_gap) FILTER (WHERE period = 'pre')  AS ppg_gap_pre,
           MAX(ppg_gap) FILTER (WHERE period = 'post') AS ppg_gap_post
    FROM grp GROUP BY league
),
calc AS (
    SELECT *, x_pre::DOUBLE / n_pre AS p_pre, x_post::DOUBLE / n_post AS p_post,
           (x_pre + x_post)::DOUBLE / (n_pre + n_post) AS p_pool
    FROM wide
)
SELECT league, n_pre, n_post,
       ROUND(100 * p_pre, 2)  AS home_win_pct_pre,
       ROUND(100 * p_post, 2) AS home_win_pct_post,
       ROUND(100 * (p_post - p_pre), 2) AS change_pts,
       ROUND(ppg_gap_pre, 3)  AS ppg_gap_pre,
       ROUND(ppg_gap_post, 3) AS ppg_gap_post,
       ROUND((p_post - p_pre) / sqrt(p_pool * (1 - p_pool) * (1.0 / n_pre + 1.0 / n_post)), 2) AS z,
       ROUND(2 * (1 - normal_cdf(abs((p_post - p_pre) / sqrt(p_pool * (1 - p_pool) * (1.0 / n_pre + 1.0 / n_post))))), 4) AS p_value_two_sided
FROM calc
ORDER BY CASE WHEN league = 'Top 5 pooled' THEN 1 ELSE 0 END, z;
