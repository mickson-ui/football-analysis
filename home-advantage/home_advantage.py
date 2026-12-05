#!/usr/bin/env python3
"""
Is home advantage shrinking?  Europe's top-5 leagues, 2016/17 - 2026/27 (to date)
================================================================================
Pipeline:  FETCH (Python) -> LOAD + ANALYSE (SQL in DuckDB) -> PLOT (Python)

The analysis lives in queries.sql (named queries: GROUP BY, CASE WHEN, CTEs, window functions).
Python is only the "glue": download files, run the .sql, draw the charts.

Run:
    python home_advantage.py                  # download raw CSVs (if missing), run SQL, make charts
    python home_advantage.py --offline        # no download; use the CSVs already in data/raw/
    python home_advantage.py --from-clean     # no raw files needed; start from data/matches_clean.csv

Requirements: duckdb, pandas, matplotlib, requests   (pip install -r requirements.txt)

Data: football-data.co.uk (free match results & stats), https://www.football-data.co.uk/
"""
import argparse
import re
import time
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")                       # draw to files, no screen needed
import matplotlib.pyplot as plt
import pandas as pd
import requests
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
RAW, RESULTS, CHARTS = HERE / "data" / "raw", HERE / "data" / "results", HERE / "charts"
CLEAN_CSV = HERE / "data" / "matches_clean.csv"
SQL_FILE = HERE / "queries.sql"
for d in (RAW, RESULTS, CHARTS):
    d.mkdir(parents=True, exist_ok=True)

# Season codes used in football-data URLs: 1617 = 2016/17 ... 2627 = 2026/27
SEASONS = ["1617", "1718", "1819", "1920", "2021", "2122", "2223", "2324", "2425", "2526", "2627"]
LEAGUES = {"E0": "Premier League", "SP1": "La Liga", "D1": "Bundesliga", "I1": "Serie A", "F1": "Ligue 1"}
CURRENT = "2026/27"
SOURCE = "Source: football-data.co.uk, top-5 European leagues, 2016/17-2026/27 (2026/27 to 3 Dec 2026)"


# ---------------------------------------------------------------- 1. FETCH
def fetch():
    """Download one CSV per league per season into data/raw/ (skips files we already have)."""
    for s in SEASONS:
        for code in LEAGUES:
            out = RAW / f"{s}_{code}.csv"
            # The current season's file grows every week, so always re-download it.
            if out.exists() and s != SEASONS[-1]:
                continue
            url = f"https://football-data.co.uk/mmz4281/{s}/{code}.csv"
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (personal portfolio project)"}, timeout=60)
            r.raise_for_status()
            out.write_bytes(r.content)
            time.sleep(0.5)                  # be polite to a free site
    print(f"Raw files in {RAW}: {len(list(RAW.glob('*.csv')))}")


# ---------------------------------------------------------------- 2. LOAD + ANALYSE (SQL)
def split_queries(text):
    """Split queries.sql into {name: sql} using the '-- name: xxx' marker lines."""
    parts = re.split(r"^-- name: (\S+)\s*$", text, flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def run_sql(from_clean):
    con = duckdb.connect()                   # in-memory database
    queries = split_queries(SQL_FILE.read_text())
    results = {}
    for name, sql in queries.items():
        if name == "01_create_matches" and from_clean:
            # Skip the raw load; read the already-cleaned table instead.
            con.execute(f"CREATE OR REPLACE TABLE matches AS SELECT * FROM read_csv('{CLEAN_CSV}', header=true, auto_detect=true)")
            continue
        sql = sql.replace("{RAW_GLOB}", str(RAW / "*.csv"))
        cur = con.execute(sql)
        if cur.description and not name.startswith(("01", "02")) and name != "04_season_metrics":
            df = cur.fetchdf()
            df.to_csv(RESULTS / f"{name}.csv", index=False)
            results[name] = df
    # Save the cleaned match table (only the columns the analysis needs).
    con.execute(f"COPY (SELECT * FROM matches ORDER BY season_start_year, league_code, match_date, home_team) TO '{CLEAN_CSV}' (HEADER)")
    return results


# ---------------------------------------------------------------- 3. PLOT
COLORS = {"Premier League": "#5b3a9e", "La Liga": "#d9822b", "Bundesliga": "#c8452d", "Serie A": "#1f6fb2", "Ligue 1": "#1b7f5c"}


def footer(fig):
    fig.text(0.01, 0.005, SOURCE, fontsize=7.5, color="#666", ha="left", va="bottom")


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(alpha=.25)


def chart_trend(sm):
    """Line chart: home points advantage (home PPG - away PPG) per league per season."""
    d = sm[sm["league"] != "Top 5 pooled"]
    pooled = sm[sm["league"] == "Top 5 pooled"].sort_values("season_start_year")
    seasons = sorted(d["season"].unique())
    x = {s: i for i, s in enumerate(seasons)}
    fig, ax = plt.subplots(figsize=(10, 6.4))
    ax.axvspan(x["2020/21"] - .5, x["2020/21"] + .5, color="#999", alpha=.15)
    ax.text(x["2020/21"], d["ppg_gap"].max() + .12, "2020/21\nempty stadiums", ha="center", va="top", fontsize=8.5, color="#333")
    ax.axvspan(x[CURRENT] - .5, x[CURRENT] + .5, color="#f2c94c", alpha=.25)
    ax.text(x[CURRENT], d["ppg_gap"].min() - .03, "2026/27\nto date", ha="center", va="bottom", fontsize=8.5, color="#333")
    for lg, g in d.groupby("league"):
        g = g.sort_values("season_start_year")
        ax.plot([x[s] for s in g["season"]], g["ppg_gap"], marker="o", ms=4, lw=1.6, color=COLORS[lg], label=lg)
        last = g.iloc[-1]
        ax.scatter([x[CURRENT]], [last["ppg_gap"]], s=80, color=COLORS[lg], edgecolor="black", zorder=5)
    ax.plot([x[s] for s in pooled["season"]], pooled["ppg_gap"], color="black", lw=2.6, ls="--", label="Top 5 pooled")
    ax.axhline(0, color="#444", lw=.8)
    ax.set_xticks(range(len(seasons))); ax.set_xticklabels(seasons, rotation=45, ha="right")
    ax.set_ylabel("Home points per game minus away points per game")
    ax.set_title("Home advantage by league, 2016/17 to 2026/27\n(0 = no home advantage; higher = bigger home edge)", loc="left", fontsize=12)
    ax.set_ylim(d["ppg_gap"].min() - .12, d["ppg_gap"].max() + .14)
    ax.legend(ncol=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.17), fontsize=8.5)   # legend below the plot
    style(ax); footer(fig); fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(CHARTS / "01_trend_ppg_gap_by_league.png", dpi=170); plt.close(fig)


def chart_league_bars(cmp_df):
    """Bar chart: this season's PPG gap per league vs the 9-season 'normal crowds' baseline."""
    d = cmp_df[cmp_df["league"] != "Top 5 pooled"].sort_values("ppg_gap")
    fig, ax = plt.subplots(figsize=(9.5, 6))
    y = range(len(d))
    ax.barh([i + .2 for i in y], d["ppg_gap"], height=.38, color=[COLORS[l] for l in d["league"]], label="2026/27 to date")
    ax.barh([i - .2 for i in y], d["baseline9_ppg_gap"], height=.38, color="#bbbbbb", label="Baseline: average of 2016/17-2025/26 excl. 2020/21")
    for i, (a, b) in enumerate(zip(d["ppg_gap"], d["baseline9_ppg_gap"])):
        ax.text(a + .01, i + .2, f"{a:+.2f}", va="center", fontsize=8.5)
        ax.text(b + .01, i - .2, f"{b:+.2f}", va="center", fontsize=8.5, color="#555")
    ax.set_yticks(list(y)); ax.set_yticklabels([f"{l}\n(n={n})" for l, n in zip(d["league"], d["matches"])])
    ax.set_xlabel("Home PPG minus away PPG")
    ax.set_title("Home advantage this season vs the baseline, by league\n(points per game, 2026/27 to 3 Dec 2026)", loc="left", fontsize=12)
    ax.legend(handles=[Patch(color="#555555", label="2026/27 to date (bar colour = league)"), Patch(color="#bbbbbb", label="Baseline: average of 2016/17-2025/26 excl. 2020/21")],
              frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=1, fontsize=8.5)
    ax.set_xlim(0, max(d["ppg_gap"].max(), d["baseline9_ppg_gap"].max()) + .15)
    style(ax); footer(fig); fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(CHARTS / "02_league_comparison_2026_27.png", dpi=170); plt.close(fig)


def chart_home_win_ci(sig):
    """Dot plot with 95% confidence interval for this season's home-win rate vs the baseline rate."""
    d = sig.sort_values("home_win_pct_2026_27")
    fig, ax = plt.subplots(figsize=(9.5, 5.6))
    for i, r in enumerate(d.itertuples()):
        ax.plot([r.ci95_low, r.ci95_high], [i, i], color="#333", lw=2)
        ax.scatter([r.home_win_pct_2026_27], [i], color="#1b7f5c", s=60, zorder=3)
        ax.scatter([r.home_win_pct_baseline9], [i], marker="|", color="#c8452d", s=300, zorder=3)
    ax.set_yticks(range(len(d))); ax.set_yticklabels([f"{l} (n={n})" for l, n in zip(d["league"], d["matches_2026_27"])])
    ax.set_xlabel("Home win rate (%)")
    ax.set_title("2026/27 home win rate with 95% confidence interval\nred tick = baseline (9 seasons with crowds)", loc="left", fontsize=12)
    style(ax); footer(fig); fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(CHARTS / "03_home_win_rate_confidence_intervals.png", dpi=170); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="skip download, use data/raw/")
    ap.add_argument("--from-clean", action="store_true", help="start from data/matches_clean.csv")
    a = ap.parse_args()
    if not (a.offline or a.from_clean):
        fetch()
    res = run_sql(a.from_clean)
    for name, df in res.items():
        print(f"\n=== {name} ===")
        print(df.to_string(index=False))
    sm = pd.read_csv(RESULTS / "05_season_metrics_table.csv")
    chart_trend(sm)
    chart_league_bars(res["08_baseline_vs_current"])
    chart_home_win_ci(res["09_significance_tests"])
    print("\nSaved charts to", CHARTS)


if __name__ == "__main__":
    main()
