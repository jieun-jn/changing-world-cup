# The Changing World Cup: Tableau data

`build_dataset.py` downloads the public sources and writes the flat CSVs in `tableau/`.
In Colab: upload the script, then run `!python build_dataset.py raw tableau`.

## Tables (one row per ...)
| File | Grain | Key columns |
|---|---|---|
| wc_matches.csv | match (1,352: men 1930–2026, women 1991–2019) | match_id, year, competition, stage, stage_rank, is_knockout, kickoff_hour, home/away team, goals, extra_time, penalty_shootout |
| wc_team_matches.csv | team per match (2,704) | match_id, team_code, goals_for/against, result, points, is_host, confederation, possession_pct + xg (2026 only) |
| wc_events.csv | goal, card or substitution (13,515) | match_id, team_code, event_type, minute, minute_band, is_late |
| wc_team_tournaments.csv | team per tournament (673) | stage_reached, final_position, champion, is_host, prior_appearances, foreign_manager (to 2022), population, gdp_per_capita_usd (tournament year) |
| wc_tournaments.csv | tournament (31) | host, teams, matches, goals_per_match, champion |
| wc_teams.csv | team (91) | team_code, confederation, econ_iso3, econ_is_proxy |
| wc_econ_window.csv | team per tournament × year, 4 years before to 4 after (6,048) | years_from_tournament, gdp_per_capita_usd, gdp_pc_index (tournament year = 100), run_group, is_host |
| country_year.csv | country per year, 1960–2025 | iso3, year, population, gdp_usd, gdp_per_capita_usd |

In Tableau, relate the tables on `match_id`, `team_code` + `tournament_id`, and `econ_iso3` = `iso3` + `year`.
For Q9/Q10 (GDP before and after a run or hosting), relate `wc_team_tournaments` to `country_year` on `econ_iso3` only and filter years.

## Tableau workbook
`workbook/The Changing World Cup.twbx` opens in Tableau Desktop or Tableau Public with the CSVs packaged inside.
It has one worksheet per research question (Q3, Q6 and Q7 are placeholders until FIFA rankings and temperature data are added),
each with a title and a caption that states the takeaway, plus two dashboards.
Each sheet uses one CSV as its own data source. `python workbook/build_workbook.py` rebuilds a clean copy (it overwrites the .twbx).

## Cleaning decisions
- One team code per country (Fjelstul's ISO-style codes). 2026 FIFA codes are mapped (GER→DEU, NED→NLD, SUI→CHE, KSA→SAU …). Cabo Verde, Curaçao, Jordan and Uzbekistan are added as debutants.
- West Germany and Germany share code DEU, so history counts as one team, but names show "West Germany" before 1991.
- Stages are unified, and `stage_rank` runs from 1 (group) to 6 (final). The 1950 final round counts as rank 5.
- A shootout counts as a draw for points (1 each), with the result labelled "win (pens)" or "loss (pens)".
- Own goals count for the team that benefited, in both sources.
- GDP and population: England, Scotland, Wales and Northern Ireland use the UK. The Soviet Union, Yugoslavia, Czechoslovakia and East Germany use their successor states (`econ_is_proxy` = TRUE). World Bank data starts in 1960. GDP per capita = GDP ÷ population, in current US$.
- Kickoff times are local.

## Known gaps
- Women's 2023 World Cup is not in Fjelstul.
- 2026: no penalty-goal flag, no city or country per venue, and extra time is only marked when a match went to penalties.
- Temperature: drop OWID's `average-annual-surface-temperature.csv` into `raw/temperature.csv` and rerun. The script then adds `avg_temp_c` to country_year.
- 2026 managers are not included.
