"""Build "The Changing World Cup.twbx", a Tableau workbook on the CSVs in ../tableau.

    python workbook/build_workbook.py

The workbook packages the CSVs (Data/tableau/*.csv), so it opens in Tableau Desktop or
Tableau Public with no setup. Each worksheet uses one CSV as its own data source, with the
calculated fields it needs. Edit the sheets in Tableau; rerun this script only to start over
from a clean copy (it overwrites the .twbx).
"""
import os
import random
import re
import string
import zipfile
import xml.etree.ElementTree as ET

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "tableau")
OUT = os.path.join(HERE, "The Changing World Cup.twbx")
TWB = "The Changing World Cup.twb"

USER = "http://www.tableausoftware.com/xml/user"
ET.register_namespace("user", USER)
rnd = random.Random(2026)

# Integer columns that read better as dimensions (years, hours, ranks).
DIM_INTS = {"year", "kickoff_hour", "stage_rank", "best_stage_rank", "years_from_tournament",
            "calendar_year", "appearance_number", "prior_appearances", "teams_in_tournament",
            "minute"}
REMOTE = {"string": ("129", "Count", "str"), "integer": ("20", "Sum", "sint64"),
          "real": ("5", "Sum", "double"), "boolean": ("11", "Count", "bool"),
          "date": ("7", "Year", "date")}
PREFIX = {"None": "none", "Sum": "sum", "Avg": "avg", "Median": "med", "CountD": "ctd",
          "Count": "cnt", "User": "usr", "Min": "min", "Max": "max"}
SUFFIX = {"nominal": "nk", "ordinal": "ok", "quantitative": "qk"}


def rid(n=28):
    return "".join(rnd.choice(string.ascii_lowercase + string.digits) for _ in range(n))


def sub(parent, tag, **attrs):
    e = ET.SubElement(parent, tag)
    for k, v in attrs.items():
        k = k.rstrip("_").replace("__", "-")
        if k.startswith("user_"):
            k = "{%s}%s" % (USER, k[5:].replace("_", "-"))
        else:
            k = k.replace("_", "-")
        e.set(k, str(v))
    return e


def text_runs(parent, tag, runs):
    """<tag><formatted-text><run ...>text</run>...</formatted-text></tag>"""
    t = ET.SubElement(parent, tag) if tag else parent
    ft = ET.SubElement(t, "formatted-text")
    for r in runs:
        if isinstance(r, str):
            r = (r, {})
        run = ET.SubElement(ft, "run", {k: str(v) for k, v in r[1].items()})
        run.text = r[0]
    return t


class Field:
    def __init__(self, ds, name, datatype, role, type_, caption=None, formula=None, fmt=None):
        self.ds, self.name, self.datatype, self.role, self.type = ds, name, datatype, role, type_
        self.caption, self.formula, self.fmt = caption, formula, fmt

    def xml(self, parent):
        a = {}
        if self.caption:
            a["caption"] = self.caption
        a["datatype"] = self.datatype
        if self.fmt:
            a["default-format"] = self.fmt
        a.update({"name": f"[{self.name}]", "role": self.role, "type": self.type})
        c = ET.SubElement(parent, "column", a)
        if self.formula is not None:
            ET.SubElement(c, "calculation", {"class": "tableau", "formula": self.formula})
        return c

    def deps(self):
        """Fields this calculated field refers to (recursively)."""
        out = []
        if self.formula:
            for ref in re.findall(r"\[([^\]]+)\]", self.formula):
                f = self.ds.by_name.get(ref)
                if f and f is not self and f not in out:
                    out += [f] + [d for d in f.deps() if d not in out]
        return out


class Ref:
    """A column instance on a shelf, e.g. [federated.x].[avg:total_goals:qk]."""
    def __init__(self, field, deriv="None", type_=None):
        self.field, self.deriv = field, deriv
        self.type = type_ or (field.type if deriv == "None" else "quantitative")
        self.inst = f"{PREFIX[deriv]}:{field.name}:{SUFFIX[self.type]}"
        self.full = f"[{field.ds.name}].[{self.inst}]"


class DataSource:
    def __init__(self, csv, caption):
        self.csv, self.caption = csv, caption
        self.name, self.conn = "federated." + rid(), "textscan." + rid()
        self.table = csv.replace(".csv", "#csv")
        df = pd.read_csv(os.path.join(DATA, csv), low_memory=False)
        self.n_rows = len(df)
        self.physical, self.fields, self.by_name = [], {}, {}
        for col in df.columns:
            s = df[col].dropna()
            if df[col].dtype == bool or (len(s) and set(s.astype(str)) <= {"True", "False"}):
                dt = "boolean"
            elif col.endswith("_date"):
                dt = "date"
            elif pd.api.types.is_integer_dtype(df[col]):
                dt = "integer"
            elif pd.api.types.is_float_dtype(df[col]):
                dt = "real"
            else:
                dt = "string"
            if dt in ("string", "boolean", "date") or (dt == "integer" and col in DIM_INTS):
                role, ty = "dimension", ("ordinal" if dt in ("integer", "date") else "nominal")
            else:
                role, ty = "measure", "quantitative"
            f = Field(self, col, dt, role, ty)
            self.physical.append(f)
            self.fields[col] = f
            self.by_name[col] = f

    def calc(self, caption, formula, datatype, role="measure", type_=None, fmt=None):
        """Add a calculated field. In formulas, refer to other calcs by [Caption]."""
        type_ = type_ or ("quantitative" if role == "measure" else "nominal")
        for cap, f in self.fields.items():
            if f.caption:
                formula = formula.replace(f"[{cap}]", f"[{f.name}]")
        f = Field(self, "Calculation_" + str(rnd.randrange(10**17, 10**18)), datatype, role, type_,
                  caption, formula, fmt)
        self.fields[caption] = f
        self.by_name[f.name] = f
        return f

    def __call__(self, name, deriv=None, type_=None):
        f = self.fields[name]
        if deriv is None:
            deriv = "User" if (f.formula and f.role == "measure" and _is_agg(f.formula)) else (
                "None" if f.role == "dimension" else "Sum")
        return Ref(f, deriv, type_)

    def xml(self, parent):
        d = sub(parent, "datasource", caption=self.caption, inline="true", name=self.name, version="18.1")
        c = sub(d, "connection", class_="federated")
        nc = sub(sub(c, "named-connections"), "named-connection", caption=self.caption, name=self.conn)
        sub(nc, "connection", class_="textscan", directory="Data/tableau", filename=self.csv,
            password="", server="")
        rel = sub(c, "relation", connection=self.conn, name=self.csv, table=f"[{self.table}]", type="table")
        cols = sub(rel, "columns", character_set="UTF-8", header="yes", locale="en_US", separator=",")
        for i, f in enumerate(self.physical):
            sub(cols, "column", datatype=f.datatype, name=f.name, ordinal=i)
        mr = sub(c, "metadata-records")
        cap = sub(mr, "metadata-record", class_="capability")
        for tag, val in [("remote-name", None), ("remote-type", "0"), ("parent-name", f"[{self.csv}]"),
                         ("remote-alias", None), ("aggregation", "Count"), ("contains-null", "true")]:
            ET.SubElement(cap, tag).text = val
        at = ET.SubElement(cap, "attributes")
        for k, v in [("character-set", "UTF-8"), ("collation", "en_US"), ("field-delimiter", ","),
                     ("header-row", "true"), ("locale", "en_US"), ("single-char", "")]:
            ET.SubElement(at, "attribute", {"datatype": "string", "name": k}).text = f'"{v}"'
        for i, f in enumerate(self.physical):
            rt, agg, dbg = REMOTE[f.datatype]
            m = sub(mr, "metadata-record", class_="column")
            for tag, val in [("remote-name", f.name), ("remote-type", rt), ("local-name", f"[{f.name}]"),
                             ("parent-name", f"[{self.csv}]"), ("remote-alias", f.name), ("ordinal", str(i)),
                             ("local-type", f.datatype), ("aggregation", agg), ("contains-null", "true")]:
                ET.SubElement(m, tag).text = val
            if f.datatype == "string":
                ET.SubElement(m, "collation", {"flag": "0", "name": "LEN_RUS"})
            at = ET.SubElement(m, "attributes")
            ET.SubElement(at, "attribute", {"datatype": "string", "name": "DebugRemoteType"}).text = f'"{dbg}"'
        # Physical fields whose default role differs from Tableau's guess, then calcs.
        for f in self.physical:
            if f.datatype == "integer" and f.role == "dimension":
                f.xml(d)
        for f in self.fields.values():
            if f.formula is not None:
                f.xml(d)
        sub(d, "layout", dim_ordering="alphabetic", dim_percentage="0.5", measure_ordering="alphabetic",
            measure_percentage="0.4", show_structure="true")
        return d


def _is_agg(formula):
    outside = re.sub(r"\{[^}]*\}", "", formula)
    return bool(re.search(r"\b(SUM|AVG|MIN|MAX|COUNTD|COUNT|MEDIAN)\s*\(", outside, re.I))


def shelf(refs, op="/"):
    if not refs:
        return None
    if len(refs) == 1:
        return refs[0].full
    return "(" + f" {op} ".join(r.full for r in refs) + ")"


SHEETS, WINDOWS = [], []


def worksheet(name, title, caption, ds=None, rows=(), cols=(), mark="Automatic", color=None, text=None,
              size=None, lod=(), filters=(), rows_op="/", cols_op="/", labels=False, legend=True):
    """filters: list of (Ref, [members]); members are Python values (str, bool)."""
    w = ET.Element("worksheet", {"name": name})
    lo = sub(w, "layout-options")
    text_runs(lo, "title", [(title, {"bold": "true", "fontsize": "13"})])
    text_runs(lo, "caption", caption if isinstance(caption, list) else [caption])
    table = sub(w, "table")
    view = sub(table, "view")
    dss = sub(view, "datasources")
    used = [r for r in list(rows) + list(cols) + [color, text, size] + list(lod) + [f[0] for f in filters] if r]
    if ds:
        sub(dss, "datasource", caption=ds.caption, name=ds.name)
        dep = sub(view, "datasource-dependencies", datasource=ds.name)
        fields = []
        for r in used:
            for f in [r.field] + r.field.deps():
                if f not in fields:
                    fields.append(f)
        for f in sorted(fields, key=lambda f: f.name):
            f.xml(dep)
        seen = set()
        for r in sorted(used, key=lambda r: r.inst):
            if r.inst not in seen:
                seen.add(r.inst)
                sub(dep, "column-instance", column=f"[{r.field.name}]", derivation=r.deriv, name=f"[{r.inst}]",
                    pivot="key", type=r.type)
        for ref, members in filters:
            fl = sub(view, "filter", class_="categorical", column=ref.full)
            vals = [("true" if m is True else "false" if m is False else f'"{m}"') for m in members]
            if len(vals) == 1:
                g = sub(fl, "groupfilter", function="member", level=f"[{ref.inst}]", member=vals[0],
                        user_ui_domain="database", user_ui_enumeration="inclusive", user_ui_marker="enumerate")
            else:
                u = sub(fl, "groupfilter", function="union", user_ui_domain="database",
                        user_ui_enumeration="inclusive", user_ui_marker="enumerate")
                for v in vals:
                    sub(u, "groupfilter", function="member", level=f"[{ref.inst}]", member=v)
        if filters:
            sl = sub(view, "slices")
            for ref, _ in filters:
                ET.SubElement(sl, "column").text = ref.full
    sub(view, "aggregation", value="true")
    sub(table, "style")
    pane = sub(sub(table, "panes"), "pane", selection_relaxation_option="selection-relaxation-allow")
    sub(sub(pane, "view"), "breakdown", value="auto")
    sub(pane, "mark", class_=mark)
    if color or text or size or lod:
        enc = sub(pane, "encodings")
        if color:
            sub(enc, "color", column=color.full)
        if size:
            sub(enc, "size", column=size.full)
        if text:
            sub(enc, "text", column=text.full)
        for r in lod:
            sub(enc, "lod", column=r.full)
    if labels:
        sr = sub(sub(pane, "style"), "style-rule", element="mark")
        sub(sr, "format", attr="mark-labels-show", value="true")
    r_, c_ = shelf(list(rows), rows_op), shelf(list(cols), cols_op)
    ET.SubElement(table, "rows").text = r_
    ET.SubElement(table, "cols").text = c_
    SHEETS.append(w)

    win = ET.Element("window", {"class": "worksheet", "name": name})
    cards = sub(win, "cards")
    left = sub(sub(cards, "edge", name="left"), "strip", size="160")
    for t in ("pages", "filters", "marks"):
        sub(left, "card", type=t)
    top = sub(cards, "edge", name="top")
    for t in ("columns", "rows", "title"):
        sub(sub(top, "strip", size="2147483647"), "card", type=t)
    if color is not None and legend:
        sub(sub(sub(cards, "edge", name="right"), "strip", size="160"), "card",
            pane_specification_id="0", param=color.full, type="color")
    sub(sub(sub(cards, "edge", name="bottom"), "strip", size="2147483647"), "card", type="caption")
    WINDOWS.append(win)


DASHBOARDS = []


def dashboard(name, title, grid, note):
    """grid: list of rows, each a list of sheet names. Fixed 1400 x 900 layout."""
    d = ET.Element("dashboard", {"name": name})
    lo = sub(d, "layout-options")
    text_runs(lo, "title", [(title, {"fontalignment": "0"})])
    sub(d, "style")
    sub(d, "size", maxheight="900", maxwidth="1400", minheight="900", minwidth="1400")
    zones = sub(d, "zones")
    ids = iter(range(1, 1000))
    root = sub(zones, "zone", h="100000", id=next(ids), type="layout-basic", w="100000", x="0", y="0")
    x0, y0, W, H = 800, 1000, 98400, 98000
    vert = sub(root, "zone", h=H, id=next(ids), param="vert", type="layout-flow", w=W, x=x0, y=y0)
    th, nh = 6000, 5000
    sub(vert, "zone", h=th, id=next(ids), type="title", w=W, x=x0, y=y0)
    rh = (H - th - nh) // len(grid)
    y = y0 + th
    for row in grid:
        hz = sub(vert, "zone", h=rh, id=next(ids), param="horz", type="layout-flow", w=W, x=x0, y=y)
        cw = W // len(row)
        for i, s in enumerate(row):
            sub(hz, "zone", h=rh, id=next(ids), name=s, show_title="true", w=cw, x=x0 + i * cw, y=y)
        y += rh
    tz = sub(vert, "zone", h=nh, id=next(ids), type="text", w=W, x=x0, y=y)
    text_runs(tz, None, [(note, {"fontcolor": "#666666", "fontsize": "9"})])
    DASHBOARDS.append(d)
    win = ET.Element("window", {"class": "dashboard", "maximized": "true", "name": name})
    vp = sub(win, "viewpoints")
    for row in grid:
        for s in row:
            sub(vp, "viewpoint", name=s)
    sub(win, "active", id="-1")
    WINDOWS.append(win)


# =========================================================================== data sources
M = DataSource("wc_matches.csv", "Matches")
E = DataSource("wc_events.csv", "Events (goals, cards, subs)")
TM = DataSource("wc_team_matches.csv", "Team matches")
TT = DataSource("wc_team_tournaments.csv", "Team tournaments")
T = DataSource("wc_tournaments.csv", "Tournaments")
W = DataSource("wc_econ_window.csv", "Economy window (GDP around each tournament)")
TEAMS = DataSource("wc_teams.csv", "Teams")
CY = DataSource("country_year.csv", "Country year (GDP, population)")
ALL_DS = [M, E, TM, TT, T, W, TEAMS, CY]

M.calc("Goal margin", "ABS([home_goals] - [away_goals])", "integer")

E.calc("Goal (1/0)", "IIF([event_type] = 'goal' OR [event_type] = 'penalty goal' OR [event_type] = 'own goal', 1, 0)", "integer")
E.calc("Matches with events", "COUNTD([match_id])", "integer")
E.calc("Share of decade's goals", "SUM([Goal (1/0)]) / MIN({FIXED [competition], [decade] : SUM([Goal (1/0)])})", "real", fmt="p0%")
E.calc("Cards per match", "SUM(IIF(CONTAINS([event_type], 'card') OR [event_type] = 'second yellow', 1, 0)) / COUNTD([match_id])", "real")
E.calc("Substitutions per match", "SUM(IIF([event_type] = 'substitution', 1, 0)) / COUNTD([match_id])", "real")
E.calc("Penalty goals per match",
       "// 2026 data has no penalty flag, so it is left out\nIF MIN([year]) = 2026 THEN NULL\nELSE SUM(IIF([event_type] = 'penalty goal', 1, 0)) / COUNTD([match_id]) END", "real")
E.calc("Own goals per match", "SUM(IIF([event_type] = 'own goal', 1, 0)) / COUNTD([match_id])", "real")

TM.calc("Has possession data", "NOT ISNULL([possession_pct])", "boolean", "dimension")

TT.calc("Ever hosted", "{FIXED [team_code], [competition] : MAX(IIF([is_host], 1, 0))} = 1", "boolean", "dimension")
TT.calc("Host status", "IIF([is_host], 'As host', 'Not host')", "string", "dimension")
TT.calc("Points per match", "SUM([points]) / SUM([matches])", "real")
TT.calc("Win rate", "SUM([wins]) / SUM([matches])", "real", fmt="p0%")
TT.calc("Average stage reached (1-6)", "AVG([best_stage_rank])", "real")
TT.calc("Made the knockouts", "[best_stage_rank] >= 2", "boolean", "dimension")
TT.calc("Knockout teams", "SUM(IIF([Made the knockouts], 1, 0))", "integer")
TT.calc("Share of knockout places",
        "[Knockout teams] / MIN({FIXED [tournament_id] : SUM(IIF([Made the knockouts], 1, 0))})", "real", fmt="p0%")
TT.calc("Population band",
        "IF ISNULL([population]) THEN NULL\nELSEIF [population] < 5000000 THEN '1: under 5M'\n"
        "ELSEIF [population] < 20000000 THEN '2: 5M-20M'\nELSEIF [population] < 50000000 THEN '3: 20M-50M'\n"
        "ELSEIF [population] < 100000000 THEN '4: 50M-100M'\nELSE '5: 100M+' END", "string", "dimension", "ordinal")
TT.calc("Has population data", "NOT ISNULL([population])", "boolean", "dimension")
TT.calc("Prior World Cups",
        "IF [prior_appearances] = 0 THEN '0 (debut)'\nELSEIF [prior_appearances] <= 3 THEN '1-3'\n"
        "ELSEIF [prior_appearances] <= 7 THEN '4-7'\nELSEIF [prior_appearances] <= 11 THEN '8-11'\nELSE '12 or more' END",
        "string", "dimension", "ordinal")
TT.calc("Reached the final (rate)", "AVG(IIF(ZN([final_position]) >= 1 AND ZN([final_position]) <= 2, 1, 0))", "real", fmt="p0%")
TT.calc("Won the title (rate)", "AVG(IIF([champion], 1, 0))", "real", fmt="p0%")
TT.calc("Team", "{FIXED [team_code] : MIN([team_name])}", "string", "dimension")
TT.calc("World Cups played", "COUNTD([tournament_id])", "integer")
TT.calc("Manager", "IF ISNULL([foreign_manager]) THEN NULL\nELSEIF [foreign_manager] THEN 'Foreign manager'\nELSE 'Home-country manager' END",
        "string", "dimension")
TT.calc("Has manager data", "NOT ISNULL([foreign_manager])", "boolean", "dimension")
TT.calc("Titles", "SUM(IIF([champion], 1, 0))", "integer")

T.calc("Host won", "CONTAINS([host_country], [champion])", "boolean", "dimension")
T.calc("Host won (label)", "IIF([Host won], 'Host won', 'Host did not win')", "string", "dimension")

W.calc("Host or not", "IIF([is_host], 'Host', 'Every other team')", "string", "dimension")

MEN = lambda ds: (ds("competition"), ["Men"])

# =========================================================================== worksheets
worksheet(
    "Q1a Goals per match", "Q1. Goals per match have fallen since the 1950s",
    "Average goals per match at each World Cup. Men's scoring fell from over 4 goals a match in the 1930s and 1950s "
    "(peak 5.38 in 1954) to a low of 2.21 in 1990, then edged back up to 2.96 in 2026. Women's tournaments began near "
    "3.8 and have settled around 2.8. Source: Fjelstul World Cup Database, Worldcup26.",
    M, rows=[M("total_goals", "Avg")], cols=[M("year", "None", "quantitative")], mark="Line",
    color=M("competition"))

worksheet(
    "Q1b Goal minute by decade", "Q1. More goals now come in the last 15 minutes",
    "Share of each decade's men's goals scored in each 15-minute band (ET = extra time). Goals in minutes 76-90 made up "
    "16-21% of goals in most decades before 1990 and 23-26% since. Set the competition filter to Women to compare.",
    E, rows=[E("decade")], cols=[E("minute_band")], mark="Square",
    color=E("Share of decade's goals"), text=E("Share of decade's goals"), filters=[MEN(E)])

worksheet(
    "Q1c Cards per match", "Q1. Cards rose until 2006, then fell",
    "Yellow and red cards per match (cards began in 1970). Men's cards climbed from 1.6 a match in 1970 to 5.2 in 2006, "
    "then fell to about 3.5 in 2018-2022 and 2.7 in 2026. The women's 1999 tournament has no card or substitution data. "
    "Per match = matches with at least one recorded event.",
    E, rows=[E("Cards per match")], cols=[E("year", "None", "quantitative")], mark="Line", color=E("competition"))

worksheet(
    "Q2a Host advantage", "Q2. Hosts go further at home",
    "Men's teams that have hosted at least once: average stage reached when hosting vs. in other years "
    "(1 = group stage, 6 = final). As hosts they averaged 4.3, about the quarter-finals, against 3.0 in other years, "
    "and earned 2.0 points per match against 1.56.",
    TT, rows=[TT("Team"), TT("Host status")], cols=[TT("Average stage reached (1-6)")], mark="Bar",
    color=TT("Host status"), filters=[MEN(TT), (TT("Ever hosted"), [True])])

worksheet(
    "Q2b Host champions", "Q2. Host champions have become rare",
    "Each tournament, labelled with its champion. Hosts won 6 of the first 16 men's World Cups (1930, 1934, 1966, 1974, "
    "1978, 1998) and none since 1998. In the women's game only the United States (1999) won at home.",
    T, rows=[T("competition")], cols=[T("year", "None", "quantitative")], mark="Circle",
    color=T("Host won (label)"), text=T("champion"), lod=[T("host_country")], labels=True)

worksheet(
    "Q3 Underdogs in 2026 (to do)", "Q3. Did the 48-team format help underdogs? (needs FIFA rankings)",
    "Placeholder. This needs pre-tournament FIFA rankings, which are not in the dataset yet. Add a rankings table, then "
    "plot FIFA rank against points earned in 2026 (wc_team_tournaments, year = 2026).")

worksheet(
    "Q4a Tournament size", "Q4. The Women's World Cup doubled in 24 years",
    "Teams per tournament. The women's tournament grew from 12 teams in 1991 to 24 in 2015; the men's took from 1930 to "
    "1982 to grow from 13 to 24, and reached 48 in 2026. The 2023 Women's World Cup (32 teams) is not in the data yet.",
    T, rows=[T("teams", "Sum")], cols=[T("year", "None", "quantitative")], mark="Line", color=T("competition"))

worksheet(
    "Q4b Goal margin", "Q4. Women's matches are getting closer",
    "Average winning margin (goals) per match. Women's margins fell from 2.5 goals in the 1990s to 1.7 in the 2010s, "
    "closing in on the men's 1.3-1.5. Men's margins were widest before 1960.",
    M, rows=[M("Goal margin", "Avg")], cols=[M("decade")], mark="Line", color=M("competition"))

worksheet(
    "Q5 Population", "Q5. Bigger countries earn more points, up to a point",
    "Men's teams 1962-2026, grouped by population in the tournament year (World Bank, starts 1960). Points per match "
    "rise from 1.04 for countries under 5M to 1.71 for 50-100M, then dip to 1.49 for 100M+. Bar labels show the band.",
    TT, rows=[TT("Points per match")], cols=[TT("Population band")], mark="Bar", text=TT("Points per match"),
    filters=[MEN(TT), (TT("Has population data"), [True])])

worksheet(
    "Q6 Climate (to do)", "Q6. Does climate affect how teams perform? (needs temperature data)",
    "Placeholder. Add OWID average annual surface temperature as raw/temperature.csv and rerun build_dataset.py; "
    "country_year.csv then gets avg_temp_c. Compare each team's home temperature with the host's.")

worksheet(
    "Q7 Women vs men resilience (to do)", "Q7. Are women's teams more resilient to climate? (needs temperature data)",
    "Placeholder. Depends on the temperature data for Q6. Then compare the change in points per match for men's and "
    "women's teams playing in hotter or cooler climates than home.")

worksheet(
    "Q8 Kickoff time", "Q8. Kickoff time makes little difference to scoring",
    "Top: matches by local kickoff hour. Bottom: average goals per match. For hours with 40+ matches, scoring stays "
    "between 2.5 and 3.2 goals with no drop for evening games. Kickoff times are local to the venue.",
    M, rows=[M("match_id", "CountD"), M("total_goals", "Avg")], rows_op="+", cols=[M("kickoff_hour")], mark="Bar")

worksheet(
    "Q9 GDP after a deep run", "Q9. A deep run does not lift a country's GDP",
    "Median GDP per capita (current US$) from 4 years before to 4 years after each men's World Cup, with the tournament "
    "year = 100. Four years on, finalists sit at 122 and group-stage exits at 119: no consistent gap. World Bank data "
    "starts in 1960.",
    W, rows=[W("gdp_pc_index", "Median")], cols=[W("years_from_tournament", "None", "quantitative")], mark="Line",
    color=W("run_group"), filters=[MEN(W)])

worksheet(
    "Q10 GDP and hosting", "Q10. Hosting does not boost GDP growth",
    "Median GDP per capita index around each men's World Cup (tournament year = 100), hosts vs. every other team. "
    "Hosts grew more slowly in the three years after (101-106 vs. 107-114) and were level four years on (117 vs. 118). "
    "16 hosted tournaments have World Bank data.",
    W, rows=[W("gdp_pc_index", "Median")], cols=[W("years_from_tournament", "None", "quantitative")], mark="Line",
    color=W("Host or not"), filters=[MEN(W)])

worksheet(
    "Q11 Experience", "Q11. Experienced nations reach finals far more often",
    "Men's teams grouped by how many World Cups they had played before. Teams with 12 or more earlier appearances "
    "reached the final 23% of the time and won 13%; debutants reached it 5% of the time.",
    TT, rows=[TT("Reached the final (rate)"), TT("Won the title (rate)")], rows_op="+", cols=[TT("Prior World Cups")],
    mark="Bar", filters=[MEN(TT)])

worksheet(
    "Q12 Possession", "Q12. More possession, better results (2026 only)",
    "Each dot is one team in one 2026 match: possession % against goal difference. The correlation is moderate "
    "(r = 0.44). Winners averaged 51% possession, losers 40%. Possession data exists only for 2026.",
    TM, rows=[TM("goal_diff", "Sum")], cols=[TM("possession_pct", "Sum")], mark="Circle", color=TM("result"),
    lod=[TM("match_id"), TM("team_code")], filters=[(TM("Has possession data"), [True])])

worksheet(
    "Q13 Penalties and own goals", "Q13. Penalties and own goals peaked in 2018, the first VAR World Cup",
    "Penalty goals (top) and own goals (bottom) per match, men and women. Men's penalty goals ranged 0.14-0.32 a match "
    "before 2018, then hit 0.34 in 2018; own goals jumped to 0.19. 2026 has no penalty flag, so it shows no penalty value.",
    E, rows=[E("Penalty goals per match"), E("Own goals per match")], rows_op="+",
    cols=[E("year", "None", "quantitative")], mark="Line", color=E("competition"))

worksheet(
    "Q14 Knockout places by confederation", "Q14. Africa and Asia are slowly taking more knockout places",
    "Share of men's knockout-stage places by confederation at each World Cup. UEFA and CONMEBOL still hold most. AFC and "
    "CAF together took 5 of 16 places in 2022, a record, and 11 of 32 in 2026. Early tournaments with no group stage "
    "count every team.",
    TT, rows=[TT("Share of knockout places")], cols=[TT("year")], mark="Bar", color=TT("confederation"),
    filters=[MEN(TT), (TT("Made the knockouts"), [True])])

worksheet(
    "Q15 Appearances vs wins", "Q15. Teams that qualify most also win most",
    "Each dot is a men's national team: World Cups played against total wins (r = 0.89). Brazil leads with 23 "
    "appearances and 82 wins. Germany and West Germany count as one team.",
    TT, rows=[TT("wins", "Sum")], cols=[TT("World Cups played")], mark="Circle", color=TT("confederation"),
    text=TT("Team"), lod=[TT("team_code")], filters=[MEN(TT)])

worksheet(
    "Q16 Substitutions", "Q16. Substitutions jumped with the five-sub rule",
    "Substitutions per match. Men's teams made about 3 a match in the 1970s and 5.5-6 from 1998 to 2018, then 9.2 in "
    "2022 when five subs per team were allowed. The women's 1999 tournament has no substitution data.",
    E, rows=[E("Substitutions per match")], cols=[E("year", "None", "quantitative")], mark="Line",
    color=E("competition"))

worksheet(
    "Q17 Foreign managers", "Q17. Home-country managers win more, and every title",
    "Men's and women's teams 1930-2022 (2026 managers are not in the data). Teams with a home-country manager won 44% "
    "of men's matches against 29% with a foreign manager, and won all 22 men's and all 8 women's titles.",
    TT, rows=[TT("competition"), TT("Manager")], cols=[TT("Win rate"), TT("Average stage reached (1-6)")],
    cols_op="+", mark="Bar", color=TT("Manager"), filters=[(TT("Has manager data"), [True])])

# =========================================================================== dashboards
dashboard("Dashboard: How the game changed", "The Changing World Cup, 1930-2026: how the game changed",
          [["Q1a Goals per match", "Q16 Substitutions"], ["Q4a Tournament size", "Q14 Knockout places by confederation"]],
          "Data: Fjelstul World Cup Database (men 1930-2022, women 1991-2019) and Worldcup26 (FIFA 2026 match reports). "
          "Shelsy Saenz and Jieun Jeong.")
dashboard("Dashboard: Home, money and people", "The Changing World Cup: does home, money or size help?",
          [["Q2a Host advantage", "Q5 Population"], ["Q9 GDP after a deep run", "Q10 GDP and hosting"]],
          "Data: Fjelstul World Cup Database, Worldcup26, World Bank GDP per capita and population (from 1960). "
          "Shelsy Saenz and Jieun Jeong.")


# =========================================================================== write
def build():
    wb = ET.Element("workbook", {"original-version": "18.1", "source-build": "2018.1.0 (20181.18.0213.2045)", "source-platform": "win", "version": "18.1"})
    prefs = sub(wb, "preferences")
    sub(prefs, "preference", name="ui.encoding.shelf.height", value="24")
    sub(prefs, "preference", name="ui.shelf.height", value="26")
    dss = sub(wb, "datasources")
    for ds in ALL_DS:
        ds.xml(dss)
    wss = sub(wb, "worksheets")
    for s in SHEETS:
        wss.append(s)
    dbs = sub(wb, "dashboards")
    for d in DASHBOARDS:
        dbs.append(d)
    wins = sub(wb, "windows", source_height="30")
    for w in WINDOWS:
        wins.append(w)
    ET.indent(wb, "  ")
    xml = ET.tostring(wb, encoding="unicode")
    return "<?xml version='1.0' encoding='utf-8' ?>\n\n" + xml + "\n"


if __name__ == "__main__":
    twb = build()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(TWB, twb)
        for ds in ALL_DS:
            z.write(os.path.join(DATA, ds.csv), f"Data/tableau/{ds.csv}")
    print(f"wrote {OUT}: {len(SHEETS)} worksheets, {len(DASHBOARDS)} dashboards")
