"""Build Tableau-ready World Cup tables (1930-2026) for "The Changing World Cup".

Sources (all free and public):
  - Fjelstul World Cup Database  https://github.com/jfjelstul/worldcup  (men's 1930-2022, women's 1991-2019)
  - Worldcup26 (FIFA Training Centre post-match reports)  https://github.com/Alamyy/Worldcup26  (men's 2026)
  - World Bank GDP (NY.GDP.MKTP.CD) and population (SP.POP.TOTL), via the github.com/datasets mirrors
  - FIFA men's world ranking before 2022 and before 2026, from the Kaggle dataset
    "Football - FIFA World Cup, 1930 - 2026" by piterfm
    https://www.kaggle.com/datasets/piterfm/fifa-football-world-cup
    (files fifa_ranking_2022-10-06.csv and fifa_ranking_2026-06-08.csv)
  - Optional: Our World in Data annual surface temperature CSV, if you put it in raw/temperature.csv

Run in Colab or locally:  python build_dataset.py [raw_dir] [out_dir]
It downloads anything missing into raw_dir, then writes flat CSVs into out_dir.
"""
import os
import sys
import urllib.request

import numpy as np
import pandas as pd

RAW = sys.argv[1] if len(sys.argv) > 1 else "raw"
OUT = sys.argv[2] if len(sys.argv) > 2 else "tableau"

FJ = "https://raw.githubusercontent.com/jfjelstul/worldcup/master/data-csv/"
W26 = "https://raw.githubusercontent.com/Alamyy/Worldcup26/main/data/csv/"
SOURCES = {
    **{f"fj/{t}.csv": FJ + f"{t}.csv" for t in [
        "tournaments", "matches", "team_appearances", "goals", "bookings", "substitutions",
        "host_countries", "teams", "tournament_standings", "manager_appointments"]},
    **{f"w26/{t}.csv": W26 + f"{t}.csv" for t in [
        "matches", "match_teams", "player_events", "team_key_stats"]},
    "ctx/pop.csv": "https://raw.githubusercontent.com/datasets/population/main/data/population.csv",
    "ctx/gdp.csv": "https://raw.githubusercontent.com/datasets/gdp/main/data/gdp.csv",
}
# FIFA ranking snapshots from Kaggle: {file: (ranking date, World Cup year it comes before)}.
KAGGLE = "https://www.kaggle.com/api/v1/datasets/download/piterfm/fifa-football-world-cup/"
RANKINGS = {"fifa_ranking_2022-10-06.csv": ("2022-10-06", 2022),
            "fifa_ranking_2026-06-08.csv": ("2026-06-08", 2026)}


def fetch():
    for rel, url in SOURCES.items():
        path = os.path.join(RAW, rel)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            print("downloading", url)
            urllib.request.urlretrieve(url, path)
    for f in RANKINGS:
        path = os.path.join(RAW, "kaggle", f)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                print("downloading", KAGGLE + f)
                urllib.request.urlretrieve(KAGGLE + f, path)
            except Exception as e:  # Kaggle may ask you to sign in
                print(f"  could not download {f} ({e}). Download it from "
                      f"https://www.kaggle.com/datasets/piterfm/fifa-football-world-cup into {os.path.dirname(path)}")


def read(rel):
    return pd.read_csv(os.path.join(RAW, rel))


# ---------------------------------------------------------------- team names
# Worldcup26 uses FIFA codes and FIFA's official names. Map them onto the Fjelstul
# team codes and names so a country has one identity from 1930 to 2026.
W26_TO_FJ = {
    "ALG": "DZA", "CRO": "HRV", "GER": "DEU", "HAI": "HTI", "KSA": "SAU", "NED": "NLD",
    "PAR": "PRY", "POR": "PRT", "RSA": "ZAF", "SUI": "CHE", "URU": "URY",
}
# Teams that first qualified in 2026 and so are not in Fjelstul's teams table.
NEW_TEAMS = pd.DataFrame([
    ("CPV", "Cabo Verde", "Africa", "CAF"),
    ("CUW", "Curaçao", "North America", "CONCACAF"),
    ("JOR", "Jordan", "Asia", "AFC"),
    ("UZB", "Uzbekistan", "Asia", "AFC"),
], columns=["team_code", "team_name", "region_name", "confederation_code"])

# Women's World Cups after Fjelstul's data ends (2019). 2023 was played; 2027 and 2031 are planned:
# 2027 in Brazil with 32 teams, and FIFA approved 48 teams from 2031 (May 2025).
EXTRA_TOURNAMENTS = pd.DataFrame([
    ("WC-2023", 2023, "Women", "Australia, New Zealand", 32, 64, 164, "Spain", 2.56, "Played"),
    ("WC-2027", 2027, "Women", "Brazil", 32, None, None, None, None, "Planned"),
    ("WC-2031", 2031, "Women", "United States, Mexico, Costa Rica, Jamaica", 48, None, None, None, None, "Planned"),
], columns=["tournament_id", "year", "competition", "host_country", "teams", "matches", "goals",
            "champion", "goals_per_match", "status"])

# Country used for GDP and population. Home nations use the UK; defunct states use
# their main successor (flagged in econ_is_proxy so you can filter them out).
ECON_ISO3 = {"ENG": "GBR", "SCO": "GBR", "WAL": "GBR", "NIR": "GBR",
             "SUN": "RUS", "YUG": "SRB", "SCG": "SRB", "CSK": "CZE", "DDR": "DEU"}
NO_ECON = {"TWN"}  # Chinese Taipei is not in World Bank data

STAGES = {  # raw stage label -> (canonical stage, stage_rank)
    "group stage": ("Group stage", 1), "second group stage": ("Second group stage", 2),
    "final round": ("Final round", 5), "round of 32": ("Round of 32", 2),
    "round of 16": ("Round of 16", 3), "quarter-final": ("Quarter-finals", 4),
    "quarter-finals": ("Quarter-finals", 4), "semi-final": ("Semi-finals", 5),
    "semi-finals": ("Semi-finals", 5), "third-place match": ("Third-place match", 5),
    "bronze final": ("Third-place match", 5), "final": ("Final", 6),
}


def stage(label):
    s = str(label).replace("ﬁ", "fi").strip().lower()
    if s.startswith("group "):
        s = "group stage"
    return STAGES[s]


def build_teams():
    t = read("fj/teams.csv")
    t = t.drop_duplicates("team_code")[["team_code", "team_name", "region_name", "confederation_code"]]
    t = pd.concat([t, NEW_TEAMS], ignore_index=True)
    t["econ_iso3"] = t.team_code.map(ECON_ISO3).fillna(t.team_code)
    t.loc[t.team_code.isin(NO_ECON), "econ_iso3"] = None
    t["econ_is_proxy"] = t.team_code.isin(ECON_ISO3)
    return t


def team_name(codes, years, teams):
    """Name as of that year. Fjelstul gives West Germany and Germany the same code (DEU)."""
    names = codes.map(teams.set_index("team_code").team_name)
    return names.where(~((codes == "DEU") & (years < 1991)), "West Germany")


# ------------------------------------------------------------------- matches
def fj_matches():
    m = read("fj/matches.csv")
    tour = read("fj/tournaments.csv")[["tournament_id", "year", "host_country", "count_teams"]]
    m = m.merge(tour, on="tournament_id")
    out = pd.DataFrame({
        "match_id": m.match_id,
        "tournament_id": m.tournament_id,
        "year": m.year,
        "competition": m.tournament_name.str.contains("Women").map({True: "Women", False: "Men"}),
        "teams_in_tournament": m.count_teams,
        "host_country": m.host_country,
        "match_date": pd.to_datetime(m.match_date),
        "kickoff_local": m.match_time,
        "stage_raw": m.stage_name,
        "group_name": m.group_name.replace("not applicable", None),
        "stadium": m.stadium_name, "city": m.city_name, "country": m.country_name,
        "home_code": m.home_team_code, "away_code": m.away_team_code,
        "home_goals": m.home_team_score, "away_goals": m.away_team_score,
        "extra_time": m.extra_time.astype(bool), "penalty_shootout": m.penalty_shootout.astype(bool),
        "home_pens": m.home_team_score_penalties, "away_pens": m.away_team_score_penalties,
        "replay": m.replay.astype(bool),
        "source": "Fjelstul",
    })
    return out


def w26_matches():
    m = read("w26/matches.csv")
    pens = m.penalty_result.str.extract(r"(\d+)-(\d+)").astype(float)
    out = pd.DataFrame({
        "match_id": m.match_id,
        "tournament_id": "WC-2026", "year": 2026, "competition": "Men",
        "teams_in_tournament": 48, "host_country": "Canada, Mexico, United States",
        "match_date": pd.to_datetime(m.date, format="%d %B %Y"),
        "kickoff_local": m.kickoff,
        "stage_raw": m.group,
        "group_name": m.group.where(m.group.str.startswith("Group")),
        "stadium": m.venue, "city": None, "country": None,
        "home_code": m.home_team_id.replace(W26_TO_FJ), "away_code": m.away_team_id.replace(W26_TO_FJ),
        "home_goals": m.home_score, "away_goals": m.away_score,
        # The reports don't flag extra time separately; shootouts imply it.
        "extra_time": m.penalty_result.notna(), "penalty_shootout": m.penalty_result.notna(),
        "home_pens": pens[0], "away_pens": pens[1],
        "replay": False, "source": "Worldcup26",
    })
    return out


def build_matches(teams):
    m = pd.concat([fj_matches(), w26_matches()], ignore_index=True)
    st = m.stage_raw.map(stage)
    m["stage"] = st.str[0]
    m["stage_rank"] = st.str[1]
    m["is_knockout"] = ~m.stage.isin(["Group stage", "Second group stage", "Final round"])
    m["kickoff_hour"] = pd.to_numeric(m.kickoff_local.str.slice(0, 2), errors="coerce")
    m["decade"] = (m.year // 10 * 10).astype(str) + "s"
    m["total_goals"] = m.home_goals + m.away_goals
    m["home_team"] = team_name(m.home_code, m.year, teams)
    m["away_team"] = team_name(m.away_code, m.year, teams)
    # Fjelstul's 2026 match ids don't exist; keep its own ids, 2026 uses Worldcup26 ids.
    return m.drop(columns="stage_raw")


def build_team_matches(matches, teams):
    rows = []
    for side, opp in (("home", "away"), ("away", "home")):
        d = matches[["match_id", "tournament_id", "year", "competition", "match_date", "stage",
                     "stage_rank", "is_knockout", "kickoff_hour", "penalty_shootout"]].copy()
        d["team_code"] = matches[f"{side}_code"]
        d["opponent_code"] = matches[f"{opp}_code"]
        d["goals_for"] = matches[f"{side}_goals"]
        d["goals_against"] = matches[f"{opp}_goals"]
        d["pens_for"] = matches[f"{side}_pens"]
        d["pens_against"] = matches[f"{opp}_pens"]
        rows.append(d)
    tm = pd.concat(rows, ignore_index=True)
    tm["goal_diff"] = tm.goals_for - tm.goals_against
    res = pd.Series("draw", index=tm.index)
    res[tm.goal_diff > 0] = "win"
    res[tm.goal_diff < 0] = "loss"
    shoot = tm.penalty_shootout & (tm.goal_diff == 0)
    res[shoot & (tm.pens_for > tm.pens_against)] = "win (pens)"
    res[shoot & (tm.pens_for < tm.pens_against)] = "loss (pens)"
    tm["result"] = res
    tm["points"] = tm.result.map({"win": 3, "draw": 1, "loss": 0, "win (pens)": 1, "loss (pens)": 1})
    t = teams.set_index("team_code")
    tm["team_name"] = team_name(tm.team_code, tm.year, teams)
    tm["opponent_name"] = team_name(tm.opponent_code, tm.year, teams)
    tm["confederation"] = tm.team_code.map(t.confederation_code)
    tm["is_host"] = tm.apply(lambda r: is_host(r.tournament_id, r.team_code), axis=1)
    # 2026 possession from the FIFA reports
    ks = read("w26/team_key_stats.csv")
    pos = ks[(ks.metric == "Possession") & ks.match_team_id.notna()]
    pos = pos.assign(team_code=pos.team_id.replace(W26_TO_FJ))[["match_id", "team_code", "value"]]
    xg = ks[ks.metric == "xG (Expected Goals)"]
    xg = xg.assign(team_code=xg.team_id.replace(W26_TO_FJ))[["match_id", "team_code", "value"]]
    tm = tm.merge(pos.rename(columns={"value": "possession_pct"}), how="left", on=["match_id", "team_code"])
    tm = tm.merge(xg.rename(columns={"value": "xg"}), how="left", on=["match_id", "team_code"])
    return tm


HOSTS = {}


def is_host(tid, code):
    return code in HOSTS.get(tid, set())


def load_hosts():
    h = read("fj/host_countries.csv")
    for tid, g in h.groupby("tournament_id"):
        HOSTS[tid] = set(g.team_code)
    HOSTS["WC-2026"] = {"USA", "CAN", "MEX"}


# -------------------------------------------------------------------- events
def build_events(matches):
    keep = ["match_id", "tournament_id", "team_code", "player_name", "minute", "stoppage_minute",
            "event_type"]
    g = read("fj/goals.csv")
    g["event_type"] = "goal"
    g.loc[g.penalty == 1, "event_type"] = "penalty goal"
    g.loc[g.own_goal == 1, "event_type"] = "own goal"
    b = read("fj/bookings.csv")
    b["event_type"] = "yellow card"
    b.loc[b.second_yellow_card == 1, "event_type"] = "second yellow"
    b.loc[b.red_card == 1, "event_type"] = "red card"
    s = read("fj/substitutions.csv")
    s = s[s.coming_on == 1].assign(event_type="substitution")
    fj = []
    for d in (g, b, s):
        d = d.assign(player_name=(d.given_name.replace("not applicable", "") + " " + d.family_name).str.strip(),
                     minute=d.minute_regulation, stoppage_minute=d.minute_stoppage)
        fj.append(d[keep])
    fj = pd.concat(fj)
    # In Fjelstul an own goal is credited to the team that benefited (team_code); keep that.
    e = read("w26/player_events.csv")
    e = e[e.event_type != "subbed_off"]
    e = e.assign(
        tournament_id="WC-2026",
        team_code=e.team_id.replace(W26_TO_FJ),
        event_type=e.event_type.map({"goal": "goal", "own_goal": "own goal", "yellow_card": "yellow card",
                                     "red_card": "red card", "subbed_on": "substitution"}),
        stoppage_minute=e.minute_raw.astype(str).str.extract(r"\+(\d+)")[0].astype(float).fillna(0),
        minute=pd.to_numeric(e.minute_raw.astype(str).str.extract(r"^(\d+)")[0], errors="coerce"),
    )
    # Worldcup26 lists an own goal under the player's own team: flip it to the benefiting team.
    opp = pd.concat([matches.set_index("match_id")[["home_code", "away_code"]]])
    og = e.event_type == "own goal"
    hc = e.loc[og, "match_id"].map(opp.home_code)
    ac = e.loc[og, "match_id"].map(opp.away_code)
    e.loc[og, "team_code"] = [a if t == h else h for t, h, a in zip(e.loc[og, "team_code"], hc, ac)]
    ev = pd.concat([fj, e[keep]], ignore_index=True)
    ev = ev.merge(matches[["match_id", "year", "competition", "stage", "decade"]], on="match_id")
    ev["minute_band"] = pd.cut(ev.minute, [0, 15, 30, 45, 60, 75, 90, 200],
                               labels=["1-15", "16-30", "31-45", "46-60", "61-75", "76-90", "ET"])
    ev["is_late"] = ev.minute >= 76
    return ev


# ---------------------------------------------------------- team tournaments
def build_team_tournaments(tm, teams):
    g = tm.groupby(["tournament_id", "year", "competition", "team_code"])
    tt = g.agg(matches=("match_id", "nunique"), wins=("result", lambda r: r.isin(["win", "win (pens)"]).sum()),
               draws=("result", lambda r: (r == "draw").sum()),
               goals_for=("goals_for", "sum"), goals_against=("goals_against", "sum"),
               points=("points", "sum"), best_stage_rank=("stage_rank", "max"),
               is_host=("is_host", "max")).reset_index()
    labels = {1: "Group stage", 2: "Second round / R32", 3: "Round of 16", 4: "Quarter-finals",
              5: "Semi-finals", 6: "Final"}
    tt["stage_reached"] = tt.best_stage_rank.map(labels)
    # Final position 1-4
    st = read("fj/tournament_standings.csv")[["tournament_id", "team_code", "position"]]
    fin = tm[(tm.tournament_id == "WC-2026") & tm.stage.isin(["Final", "Third-place match"])]
    pos26 = []
    for _, r in fin.iterrows():
        won = r.result.startswith("win")
        p = (1 if won else 2) if r.stage == "Final" else (3 if won else 4)
        pos26.append(("WC-2026", r.team_code, p))
    st = pd.concat([st, pd.DataFrame(pos26, columns=st.columns)])
    tt = tt.merge(st.rename(columns={"position": "final_position"}), how="left", on=["tournament_id", "team_code"])
    tt["champion"] = tt.final_position == 1
    tt = tt.sort_values("year")
    tt["appearance_number"] = tt.groupby(["competition", "team_code"]).cumcount() + 1
    tt["prior_appearances"] = tt.appearance_number - 1
    # Manager nationality (Fjelstul only, 1930-2022)
    ma = read("fj/manager_appointments.csv")
    ma = ma.groupby(["tournament_id", "team_code"]).country_name.first().reset_index()
    tt = tt.merge(ma.rename(columns={"country_name": "manager_country"}), how="left", on=["tournament_id", "team_code"])
    t = teams.set_index("team_code")
    tt["team_name"] = team_name(tt.team_code, tt.year, teams)
    tt["confederation"] = tt.team_code.map(t.confederation_code)
    tt["econ_iso3"] = tt.team_code.map(t.econ_iso3)
    tt["econ_is_proxy"] = tt.team_code.map(t.econ_is_proxy)
    home_names = {"England", "Scotland", "Wales", "Northern Ireland"}
    tt["foreign_manager"] = tt.apply(
        lambda r: None if pd.isna(r.manager_country) else
        not (r.manager_country == r.team_name or (r.team_name in home_names and r.manager_country in home_names)
             or (r.team_name == "West Germany" and r.manager_country == "Germany")), axis=1)
    return tt


# ------------------------------------------------------------- country-year
def build_country_year():
    pop = read("ctx/pop.csv").rename(columns={"Country Name": "country", "Country Code": "iso3",
                                              "Year": "year", "Value": "population"})
    gdp = read("ctx/gdp.csv").rename(columns={"Country Name": "country", "Country Code": "iso3",
                                              "Year": "year", "Value": "gdp_usd"})
    cy = pop.merge(gdp[["iso3", "year", "gdp_usd"]], how="outer", on=["iso3", "year"])
    cy["gdp_per_capita_usd"] = cy.gdp_usd / cy.population
    temp_path = os.path.join(RAW, "temperature.csv")
    if os.path.exists(temp_path):  # OWID download, if present
        t = pd.read_csv(temp_path)
        val = [c for c in t.columns if c not in ("entity", "code", "year", "Entity", "Code", "Year")][0]
        t = t.rename(columns={"Code": "code", "Year": "year"}).rename(columns={"code": "iso3", val: "avg_temp_c"})
        cy = cy.merge(t[["iso3", "year", "avg_temp_c"]], how="left", on=["iso3", "year"])
    return cy


# ------------------------------------------------------------- economy window (Q9, Q10)
def build_econ_window(tt, cy, span=4):
    """One row per team-tournament x year from `span` years before to `span` after.
    gdp_pc_index = GDP per capita as % of the tournament year (year 0 = 100)."""
    base = tt[["tournament_id", "year", "competition", "team_code", "team_name", "confederation",
               "econ_iso3", "econ_is_proxy", "is_host", "best_stage_rank", "stage_reached",
               "final_position", "champion"]].dropna(subset=["econ_iso3"])
    rows = base.loc[base.index.repeat(2 * span + 1)].copy()
    rows["years_from_tournament"] = list(range(-span, span + 1)) * len(base)
    rows["calendar_year"] = rows.year + rows.years_from_tournament
    rows = rows.merge(cy[["iso3", "year", "gdp_per_capita_usd", "population"]].rename(
        columns={"iso3": "econ_iso3", "year": "calendar_year"}), how="left", on=["econ_iso3", "calendar_year"])
    y0 = rows[rows.years_from_tournament == 0].set_index(["tournament_id", "team_code"]).gdp_per_capita_usd
    rows["gdp_pc_index"] = (100 * rows.gdp_per_capita_usd /
                            rows.set_index(["tournament_id", "team_code"]).index.map(y0)).round(2)
    fp = rows.final_position
    rows["run_group"] = "Group stage exit"
    rows.loc[rows.best_stage_rank.between(2, 4), "run_group"] = "Knockouts, out before semis"
    rows.loc[rows.best_stage_rank >= 5, "run_group"] = "Semi-finalist"
    rows.loc[fp <= 2, "run_group"] = "Finalist"
    return rows.sort_values(["tournament_id", "team_code", "years_from_tournament"])


# ------------------------------------------------------------- FIFA rankings (Q3)
# FIFA codes that differ from the Fjelstul team codes used everywhere else.
FIFA_TO_FJ = {**W26_TO_FJ,
              "ANG": "AGO", "BUL": "BGR", "CHI": "CHL", "CRC": "CRI", "DEN": "DNK", "EQG": "GNQ",
              "GRE": "GRC", "HON": "HND", "KUW": "KWT", "TOG": "TGO", "TPE": "TWN", "TRI": "TTO",
              "UAE": "ARE"}


def build_fifa_rankings(tt, teams):
    """One row per team per ranking snapshot (2022 and 2026, 211 teams each).
    Teams that played that World Cup carry their results, so one sheet can plot
    pre-tournament rank against points earned. team_name matches wc_team_tournaments."""
    out = []
    for f, (date, year) in RANKINGS.items():
        r = pd.read_csv(os.path.join(RAW, "kaggle", f))
        r = r.rename(columns={"team": "fifa_name", "team_code": "fifa_code", "association": "confederation",
                              "rank": "fifa_rank", "points": "fifa_points", "previous_rank": "fifa_previous_rank"})
        r["team_code"] = r.fifa_code.map(FIFA_TO_FJ).fillna(r.fifa_code)
        r["ranking_date"] = date
        r["world_cup_year"] = year
        wc = tt[(tt.year == year) & (tt.competition == "Men")][
            ["team_code", "team_name", "matches", "wins", "draws", "goals_for", "goals_against",
             "points", "best_stage_rank", "stage_reached", "is_host"]]
        missing = set(wc.team_code) - set(r.team_code)
        assert not missing, f"{year} World Cup teams with no FIFA ranking: {missing}"
        r = r.merge(wc, how="left", on="team_code")
        r["in_world_cup"] = r.team_name.notna()
        # Name outside the World Cup: the dataset's name if the team ever played one, else FIFA's.
        r["team_name"] = r.team_name.fillna(team_name(r.team_code, r.world_cup_year, teams)).fillna(r.fifa_name)
        out.append(r)
    r = pd.concat(out, ignore_index=True)
    w = r.in_world_cup
    r.loc[w, "losses"] = r.matches - r.wins - r.draws
    r.loc[w, "goal_diff"] = r.goals_for - r.goals_against
    r.loc[w, "points_per_match"] = (r.points / r.matches).round(2)
    # Rank among the teams at that World Cup (1 = best ranked) and an underdog flag (bottom half of the field).
    r.loc[w, "rank_in_field"] = r[w].groupby("world_cup_year").fifa_rank.rank(method="min")
    field = r[w].groupby("world_cup_year").team_code.transform("count")
    r.loc[w, "is_underdog"] = r.loc[w, "rank_in_field"] > field / 2
    # Points expected from rank: a straight line of points on FIFA rank, fitted per World Cup.
    for y, g in r[w].groupby("world_cup_year"):
        slope, icept = np.polyfit(g.fifa_rank, g.points, 1)
        r.loc[g.index, "expected_points"] = (icept + slope * g.fifa_rank).round(2)
    r["points_vs_expected"] = (r.points - r.expected_points).round(2)
    r.loc[w, "result_vs_rank"] = "As expected"
    r.loc[r.points_vs_expected >= 2, "result_vs_rank"] = "Overperformed"
    r.loc[r.points_vs_expected <= -2, "result_vs_rank"] = "Underperformed"
    for c in ["rank_in_field", "matches", "wins", "draws", "losses", "goals_for", "goals_against", "goal_diff",
              "points", "best_stage_rank"]:
        r[c] = r[c].astype("Int64")
    cols = ["world_cup_year", "ranking_date", "team_code", "team_name", "fifa_code", "fifa_name", "confederation",
            "fifa_rank", "fifa_points", "fifa_previous_rank", "in_world_cup", "is_host", "rank_in_field",
            "is_underdog", "matches", "wins", "draws", "losses", "goals_for", "goals_against", "goal_diff",
            "points", "points_per_match", "best_stage_rank", "stage_reached", "expected_points",
            "points_vs_expected", "result_vs_rank"]
    return r[cols].sort_values(["world_cup_year", "fifa_rank"])


# ------------------------------------------------------------- manager outcomes (Q17)
def build_manager_outcomes(tt):
    """Men's World Cups with manager data: share of matches won, drawn and lost, by manager origin.
    One row per manager group x outcome, ready for a 100% stacked bar. The leading space in " Won"
    makes Tableau sort the outcomes Won, Drew, Lost."""
    t = tt[(tt.competition == "Men") & tt.foreign_manager.notna()].copy()
    t["manager"] = t.foreign_manager.map({True: "Foreign manager", False: "Home-country manager"})
    g = t.groupby("manager")[["matches", "wins", "draws"]].sum()
    g["losses"] = g.matches - g.wins - g.draws
    rows = []
    for m, r in g.iterrows():
        label = f"{m} ({r.matches:,} matches)"
        for outcome, col in ((" Won", "wins"), ("Drew", "draws"), ("Lost", "losses")):
            rows.append((m, label, outcome, int(r[col]), int(r.matches), round(r[col] / r.matches, 4)))
    return pd.DataFrame(rows, columns=["manager", "manager_label", "outcome", "outcome_matches",
                                       "total_matches", "share"])


# ------------------------------------------------------------- climate (Q6, Q7)
CLIMATE_GROUPS = ["Cooler host (5°C+ colder than home)", "Similar climate (within 5°C)",
                  "Warmer host (5°C+ hotter than home)"]


def build_climate(tt):
    """Home climate vs host climate for every team that was not a host.
    Temperature = Our World in Data average annual surface temperature, averaged over 1991-2020
    (raw/temperature_normals.csv, one value per country). A tournament with several hosts uses their mean.
    Returns the team-level table and a small summary (points per match by climate group) for the charts."""
    temp = read("temperature_normals.csv").set_index("iso3").avg_temp_c_1991_2020
    t = tt.copy()
    t["home_temp_c"] = t.econ_iso3.map(temp)
    host = t[t.is_host].groupby("tournament_id").home_temp_c.mean().rename("host_temp_c")
    t = t.join(host, on="tournament_id")
    t = t[~t.is_host & t.home_temp_c.notna() & t.host_temp_c.notna()].copy()
    t["temp_gap_c"] = (t.host_temp_c - t.home_temp_c).round(2)
    t["climate_group"] = CLIMATE_GROUPS[1]
    t.loc[t.temp_gap_c <= -5, "climate_group"] = CLIMATE_GROUPS[0]
    t.loc[t.temp_gap_c >= 5, "climate_group"] = CLIMATE_GROUPS[2]
    team = t[["tournament_id", "year", "competition", "team_code", "team_name", "confederation", "home_temp_c",
              "host_temp_c", "temp_gap_c", "climate_group", "matches", "wins", "draws", "points"]]
    g = team.groupby(["competition", "climate_group"]).agg(
        teams=("team_code", "size"), matches=("matches", "sum"), points=("points", "sum")).reset_index()
    g["points_per_match"] = (g.points / g.matches).round(2)
    similar = g[g.climate_group == CLIMATE_GROUPS[1]].set_index("competition").points_per_match
    g["change_vs_similar"] = (g.points_per_match / g.competition.map(similar) - 1).round(3)
    return team, g


def climate_outcomes(team):
    """Men's teams: share of matches won, drawn and lost by climate group (for a 100% stacked bar, Q6)."""
    m = team[team.competition == "Men"]
    g = m.groupby("climate_group")[["matches", "wins", "draws"]].sum()
    g["losses"] = g.matches - g.wins - g.draws
    short = {CLIMATE_GROUPS[0]: "Colder host than home (5°C+)", CLIMATE_GROUPS[1]: "Similar climate (within 5°C)",
             CLIMATE_GROUPS[2]: "Warmer host than home (5°C+)"}
    rows = []
    for grp, r in g.iterrows():
        label = f"{short[grp]}, {r.matches:,} matches"
        for outcome, col in ((" Won", "wins"), ("Drew", "draws"), ("Lost", "losses")):
            rows.append((grp, label, outcome, int(r[col]), int(r.matches), round(r[col] / r.matches, 4)))
    return pd.DataFrame(rows, columns=["climate_group", "group_label", "outcome", "outcome_matches",
                                       "total_matches", "share"])


def climate_outcomes_by_sex(team):
    """Men and women: won/drew/lost shares in a similar climate vs a host 5°C+ colder than home (Q7)."""
    t = team[team.climate_group.isin(CLIMATE_GROUPS[:2])]
    g = t.groupby(["competition", "climate_group"])[["matches", "wins", "draws"]].sum()
    g["losses"] = g.matches - g.wins - g.draws
    short = {CLIMATE_GROUPS[0]: "colder host (5°C+)", CLIMATE_GROUPS[1]: "similar climate"}
    rows = []
    for (comp, grp), r in g.iterrows():
        label = f"{comp}, {short[grp]}, {r.matches:,} matches"
        for outcome, col in ((" Won", "wins"), ("Drew", "draws"), ("Lost", "losses")):
            rows.append((comp, grp, label, outcome, int(r[col]), int(r.matches), round(r[col] / r.matches, 4)))
    return pd.DataFrame(rows, columns=["competition", "climate_group", "group_label", "outcome",
                                       "outcome_matches", "total_matches", "share"])


def main():
    fetch()
    os.makedirs(OUT, exist_ok=True)
    load_hosts()
    teams = build_teams()
    matches = build_matches(teams)
    tm = build_team_matches(matches, teams)
    ev = build_events(matches)
    tt = build_team_tournaments(tm, teams)
    cy = build_country_year()
    # Add the economy of the year the tournament was played (World Bank starts in 1960).
    tt = tt.merge(cy[["iso3", "year", "population", "gdp_per_capita_usd"]].rename(columns={"iso3": "econ_iso3"}),
                  how="left", on=["econ_iso3", "year"])
    tours = matches.groupby(["tournament_id", "year", "competition"]).agg(
        host_country=("host_country", "first"), teams=("teams_in_tournament", "first"),
        matches=("match_id", "nunique"), goals=("total_goals", "sum")).reset_index()
    champs = tt[tt.champion][["tournament_id", "team_name"]].rename(columns={"team_name": "champion"})
    tours = tours.merge(champs, how="left", on="tournament_id")
    tours["goals_per_match"] = (tours.goals / tours.matches).round(2)
    tours["status"] = "Played"
    # Women's World Cups not in Fjelstul: 2023 (played) and the next two (planned, team counts set by FIFA).
    tours = pd.concat([tours, EXTRA_TOURNAMENTS], ignore_index=True).sort_values(["year", "competition"])
    tours[["matches", "goals"]] = tours[["matches", "goals"]].astype("Int64")

    out = {"wc_matches": matches, "wc_team_matches": tm, "wc_events": ev,
           "wc_team_tournaments": tt, "wc_tournaments": tours, "wc_teams": teams, "country_year": cy,
           "wc_econ_window": build_econ_window(tt, cy)}
    for name, df in out.items():
        df.to_csv(os.path.join(OUT, f"{name}.csv"), index=False)
        print(f"{name}: {len(df):,} rows x {df.shape[1]} cols")

    mo = build_manager_outcomes(tt)
    mo.to_csv(os.path.join(OUT, "wc_manager_outcomes.csv"), index=False, quoting=2)  # quote text so " Won" keeps its space
    print(f"wc_manager_outcomes: {len(mo):,} rows x {mo.shape[1]} cols")

    if os.path.exists(os.path.join(RAW, "temperature_normals.csv")):
        clim, clim_sum = build_climate(tt)
        clim.to_csv(os.path.join(OUT, "wc_climate.csv"), index=False)
        clim_sum.to_csv(os.path.join(OUT, "wc_climate_summary.csv"), index=False)
        print(f"wc_climate: {len(clim):,} rows; wc_climate_summary: {len(clim_sum)} rows")
        climate_outcomes(clim).to_csv(os.path.join(OUT, "wc_climate_outcomes.csv"), index=False, quoting=2)
        climate_outcomes_by_sex(clim).to_csv(os.path.join(OUT, "wc_climate_outcomes_mw.csv"), index=False, quoting=2)

    fifa = build_fifa_rankings(tt, teams)
    fifa.to_csv(os.path.join(OUT, "fifa_rankings.csv"), index=False)
    print(f"fifa_rankings: {len(fifa):,} rows x {fifa.shape[1]} cols")


if __name__ == "__main__":
    main()
