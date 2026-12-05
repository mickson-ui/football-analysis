#!/usr/bin/env python3
"""
Who's beating their xG in the Czech top flight?  (Czech First League 2026/27, to date)
=========================================================================================
One script, four stages: FETCH -> CLEAN -> ANALYSE -> PLOT.

Run:  python czech_xg_analysis.py            (fetches live data, then rebuilds everything)
      python czech_xg_analysis.py --offline  (re-uses raw HTML saved in data/ by an earlier online run)

Requirements: pandas, matplotlib, requests, lxml   (pip install pandas matplotlib requests lxml)

Data source: xgEdge (https://xg-edge.com/czech-first-league/table). Free, public, no login.
xG itself comes from xgEdge's licensed sports-data provider (shot-level xG model).
We do NOT invent or estimate any number: every figure comes straight from that page.
"""
import argparse
import datetime as dt
import io
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                     # draw to files, no screen needed
import matplotlib.pyplot as plt
import pandas as pd
import requests

HERE = Path(__file__).resolve().parent
DATA, CHARTS = HERE / "data", HERE / "charts"
DATA.mkdir(exist_ok=True); CHARTS.mkdir(exist_ok=True)

URL = "https://xg-edge.com/czech-first-league/table"
RAW_HTML = DATA / "xgedge_table_raw.html"
CSV_OUT = DATA / "czech_first_league_2026_27_xg.csv"
SEASON = "2026/27"
SOURCE_TXT = "Source: xgEdge (xg-edge.com), Czech First League 2026/27, all competition matches to 4 Dec 2026"

# ------------------------------------------------------------------ 1. FETCH
def fetch(offline: bool) -> str:
    """Download the league table page once and keep the raw HTML, so the analysis can be re-run later."""
    if offline:
        return RAW_HTML.read_text(encoding="utf-8")
    r = requests.get(URL, headers={"User-Agent": "Mozilla/5.0 (personal portfolio project)"}, timeout=30)
    r.raise_for_status()
    RAW_HTML.write_text(r.text, encoding="utf-8")
    return r.text

# ------------------------------------------------------------------ 2. CLEAN
def clean(html: str) -> pd.DataFrame:
    """Turn the HTML table into a tidy DataFrame with proper numeric types."""
    raw = pd.read_html(io.StringIO(html))[0]
    # The site's headers contain extra words ("sort descending"), so we rename by position instead.
    cols = ["table_pos", "team", "matches", "W", "D", "L", "G", "GA", "GD", "points", "xG", "xGA", "xGD", "xPts", "pts_minus_xPts"]
    raw = raw.iloc[:, :len(cols)]
    raw.columns = cols
    df = raw.copy()
    # Typographic minus (U+2212) -> normal '-', so pandas can parse negatives.
    for c in df.columns[2:]:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace("\u2212", "-", regex=False).str.replace("+", "", regex=False))
    # Team names come with a 3-letter code glued on the end (e.g. "SK Slavia Praha SKS"); strip it.
    df["team"] = df["team"].str.replace(r"\s+[A-Z]{3}$", "", regex=True).str.strip()
    # Short display names for chart labels.
    short = {"SK Slavia Praha": "Slavia Praha", "FC Slovan Liberec": "Liberec", "Mladá Boleslav": "Mladá Boleslav",
             "AC Sparta Praha": "Sparta Praha", "FK Teplice": "Teplice", "Viktoria Plzeň": "Plzeň",
             "SK Sigma Olomouc": "Olomouc", "FK Jablonec": "Jablonec", "Bohemians Praha 1905": "Bohemians",
             "FC Zbrojovka Brno": "Brno", "FK Pardubice": "Pardubice", "FC Hradec Králové": "Hradec Králové",
             "SK Líšeň": "Líšeň", "Baník Ostrava": "Baník Ostrava", "1. FC Slovácko": "Slovácko", "FC Zlín": "Zlín"}
    df["team_short"] = df["team"].map(short).fillna(df["team"])
    return df

# ------------------------------------------------------------------ 3. ANALYSE
def analyse(df: pd.DataFrame) -> pd.DataFrame:
    """Add the over/under-performance columns."""
    # Sanity checks - fail loudly if the scrape is wrong (a good habit for any analyst).
    assert len(df) == 16, "expected 16 teams"
    assert (df["W"] * 3 + df["D"] == df["points"]).all(), "points != 3W + D"
    assert (df["G"] - df["GA"] == df["GD"]).all(), "GD mismatch"
    assert df["G"].sum() == df["GA"].sum(), "league goals for must equal goals against"
    assert ((df["points"] - df["xPts"]).round(2) - df["pts_minus_xPts"]).abs().max() < 0.011, "pts-xPts differs from the site's own column"

    df = df.copy()
    df["G_minus_xG"] = (df["G"] - df["xG"]).round(2)         # >0: scoring more than chances suggest (finishing hot)
    df["GA_minus_xGA"] = (df["GA"] - df["xGA"]).round(2)     # >0: conceding MORE than expected (bad); <0: better than expected
    df["G_minus_xG_per_match"] = (df["G_minus_xG"] / df["matches"]).round(3)
    df["GA_minus_xGA_per_match"] = (df["GA_minus_xGA"] / df["matches"]).round(3)
    df["GD_minus_xGD"] = (df["GD"] - df["xGD"]).round(2)     # total goal-difference luck/skill
    df["pts_per_match"] = (df["points"] / df["matches"]).round(2)
    df["xPts_pos"] = df["xPts"].rank(ascending=False, method="min").astype(int)   # where they'd be on xPts
    df["pos_minus_xPts_pos"] = df["xPts_pos"] - df["table_pos"]                    # >0: table position better than xPts position
    cols = ["table_pos", "team", "team_short", "matches", "W", "D", "L", "points", "xPts", "pts_minus_xPts", "xPts_pos",
            "pos_minus_xPts_pos", "G", "xG", "G_minus_xG", "G_minus_xG_per_match", "GA", "xGA", "GA_minus_xGA",
            "GA_minus_xGA_per_match", "GD", "xGD", "GD_minus_xGD", "pts_per_match"]
    return df[cols]

# ------------------------------------------------------------------ 4. PLOT
GOOD, BAD, NEUTRAL = "#1b7f5c", "#c8452d", "#444444"

def footer(fig):
    fig.text(0.01, 0.005, SOURCE_TXT + ".", fontsize=7.5, color="#666", ha="left", va="bottom")

def scatter_xg(df):
    fig, ax = plt.subplots(figsize=(9, 7.2))
    lo, hi = df[["xG", "G"]].min().min() - 2, df[["xG", "G"]].max().max() + 2
    ax.plot([lo, hi], [lo, hi], ls="--", color="#999", lw=1, label="Goals = xG")
    colors = [GOOD if d > 0 else BAD for d in df["G_minus_xG"]]
    ax.scatter(df["xG"], df["G"], c=colors, s=70, zorder=3, edgecolor="white")
    # Several teams sit almost on top of each other, so some labels get a hand-picked offset (dx, dy, alignment).
    offsets = {"Brno": (-6, 6, "right"), "Slovácko": (-6, -12, "right"), "Bohemians": (0, -13, "center"),
               "Jablonec": (6, -12, "left"), "Hradec Králové": (-6, 6, "right"), "Pardubice": (6, 5, "left"),
               "Mladá Boleslav": (-6, 5, "right"), "Teplice": (6, 5, "left"), "Olomouc": (-6, 5, "right"),
               "Líšeň": (-8, -3, "right"), "Liberec": (6, -3, "left")}
    for _, r in df.iterrows():
        dx, dy, ha = offsets.get(r["team_short"], (6, 4, "left"))
        ax.annotate(r["team_short"], (r["xG"], r["G"]), xytext=(dx, dy), textcoords="offset points", fontsize=8.5, ha=ha)
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi); ax.set_aspect("equal")
    ax.set_xlabel("Expected goals (xG)"); ax.set_ylabel("Actual goals scored (G)")
    ax.set_title("Czech First League 2026/27: goals scored vs expected goals\nabove the line = scoring more than their chances suggest", loc="left", fontsize=12)
    ax.grid(alpha=.25); ax.legend(loc="upper left", frameon=False)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    footer(fig); fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(CHARTS / "01_scatter_xg_vs_goals.png", dpi=170); plt.close(fig)

def diverging(df, col, title, xlabel, fname, positive_is_good, note):
    d = df.sort_values(col, ascending=positive_is_good)   # best performers at the top
    fig, ax = plt.subplots(figsize=(9, 7))
    colors = [(GOOD if (v > 0) == positive_is_good else BAD) for v in d[col]]
    ax.barh(d["team_short"], d[col], color=colors, zorder=3)
    ax.axvline(0, color=NEUTRAL, lw=1)
    for y, v in enumerate(d[col]):
        ax.text(v + (0.25 if v >= 0 else -0.25), y, f"{v:+.1f}", va="center", ha="left" if v >= 0 else "right", fontsize=8.5)
    m = d[col].abs().max() + 2.5
    ax.set_xlim(-m, m)
    ax.set_xlabel(xlabel); ax.set_title(title + "\n" + note, loc="left", fontsize=12)
    ax.grid(axis="x", alpha=.25, zorder=0)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    footer(fig); fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(CHARTS / fname, dpi=170); plt.close(fig)

def points_chart(df):
    d = df.sort_values("pts_minus_xPts")   # most over-performing at the top (barh draws first row at the bottom)
    fig, ax = plt.subplots(figsize=(9, 7))
    ax.barh(d["team_short"], d["pts_minus_xPts"], color=[GOOD if v > 0 else BAD for v in d["pts_minus_xPts"]], zorder=3)
    ax.axvline(0, color=NEUTRAL, lw=1)
    for y, v in enumerate(d["pts_minus_xPts"]):
        ax.text(v + (0.25 if v >= 0 else -0.25), y, f"{v:+.1f}", va="center", ha="left" if v >= 0 else "right", fontsize=8.5)
    m = d["pts_minus_xPts"].abs().max() + 2.5; ax.set_xlim(-m, m)
    ax.set_xlabel("Points minus expected points (xPts)")
    ax.set_title("Points vs expected points (xPts)\ngreen = more points than their chances were worth", loc="left", fontsize=12)
    ax.grid(axis="x", alpha=.25, zorder=0)
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    footer(fig); fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(CHARTS / "04_points_vs_xpts.png", dpi=170); plt.close(fig)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
    html = fetch(a.offline)
    df = analyse(clean(html))
    df.insert(0, "season", SEASON)
    df["data_fetched"] = dt.date.today().isoformat() if not a.offline else "see raw html"
    df.to_csv(CSV_OUT, index=False)
    print(df.drop(columns=["team_short"]).to_string(index=False))
    scatter_xg(df)
    diverging(df, "G_minus_xG", "Attack: goals minus expected goals (G - xG), 2026/27",
              "G - xG (goals above/below expectation)", "02_diverging_g_minus_xg.png", True,
              "green = scoring more than chances suggest")
    diverging(df, "GA_minus_xGA", "Defence: goals against minus xGA (GA - xGA), 2026/27",
              "GA - xGA (negative = conceding fewer than expected)", "03_diverging_ga_minus_xga.png", False,
              "green = conceding fewer goals than the chances they allowed")
    points_chart(df)
    print("\nSaved:", CSV_OUT, "and charts in", CHARTS)

if __name__ == "__main__":
    main()
