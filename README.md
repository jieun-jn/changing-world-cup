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
| fifa_rankings.csv | team per FIFA ranking snapshot (422: 211 teams before 2022 and before 2026) | world_cup_year, team_code, team_name, fifa_rank, fifa_points, in_world_cup, rank_in_field, is_underdog, points, points_per_match, stage_reached, expected_points, points_vs_expected, result_vs_rank |

In Tableau, relate the tables on `match_id`, `team_code` + `tournament_id`, and `econ_iso3` = `iso3` + `year`.
For Q3 (did the 48-team format help underdogs?), `fifa_rankings.csv` is enough on its own: filter `in_world_cup` = True and plot `fifa_rank` against `points`.
For Q9/Q10 (GDP before and after a run or hosting), relate `wc_team_tournaments` to `country_year` on `econ_iso3` only and filter years.

## Tableau workbook
`workbook/The Changing World Cup.twbx` is the team's hand-edited workbook. It opens in Tableau Desktop or Tableau Public with the CSVs packaged inside.
Do not run `python workbook/build_workbook.py` over it: that script writes a fresh generated copy and would replace everyone's edits.

## Working together
We take turns editing the workbook, one person at a time (Tableau files can't be merged).
1. Pull before you start: `git pull` (or "Fetch origin" then "Pull" in GitHub Desktop).
2. Push when you stop: commit the .twbx with a short note on what you changed, then `git push`.
3. Tell the other person it's their turn. Don't open the workbook to edit until they say they've pushed.

## Cleaning decisions
- One team code per country (Fjelstul's ISO-style codes). 2026 FIFA codes are mapped (GER→DEU, NED→NLD, SUI→CHE, KSA→SAU …). Cabo Verde, Curaçao, Jordan and Uzbekistan are added as debutants.
- West Germany and Germany share code DEU, so history counts as one team, but names show "West Germany" before 1991.
- Stages are unified, and `stage_rank` runs from 1 (group) to 6 (final). The 1950 final round counts as rank 5.
- A shootout counts as a draw for points (1 each), with the result labelled "win (pens)" or "loss (pens)".
- Own goals count for the team that benefited, in both sources.
- GDP and population: England, Scotland, Wales and Northern Ireland use the UK. The Soviet Union, Yugoslavia, Czechoslovakia and East Germany use their successor states (`econ_is_proxy` = TRUE). World Bank data starts in 1960. GDP per capita = GDP ÷ population, in current US$.
- Kickoff times are local.
- FIFA rankings come from the Kaggle dataset [Football - FIFA World Cup, 1930 - 2026](https://www.kaggle.com/datasets/piterfm/fifa-football-world-cup) (piterfm): the ranking of 6 Oct 2022 (last before Qatar 2022) and of 8 Jun 2026 (last before 2026). FIFA codes are mapped to the team codes above (GER→DEU, NED→NLD, CRC→CRI …), and `team_name` is the same as in wc_team_tournaments, so the two tables join on `team_code` + `world_cup_year` = `year`, or on `team_name`. `fifa_name` keeps FIFA's own spelling.
- In fifa_rankings, `points` counts every match the team played (3 for a win, 1 for a draw, a shootout counts as a draw). `rank_in_field` ranks the teams at that World Cup from 1 (best ranked); `is_underdog` = the bottom half of the field. `expected_points` comes from a straight line of points on FIFA rank, fitted separately for 2022 and 2026; `result_vs_rank` is "Overperformed" or "Underperformed" when a team finished 2 or more points above or below that line.

## Known gaps
- Women's 2023 World Cup is not in Fjelstul.
- 2026: no penalty-goal flag, no city or country per venue, and extra time is only marked when a match went to penalties.
- Temperature: drop OWID's `average-annual-surface-temperature.csv` into `raw/temperature.csv` and rerun. The script then adds `avg_temp_c` to country_year.
- 2026 managers are not included.
- Fjelstul names DR Congo "Zaire" and Indonesia "Dutch East Indies" in every year. fifa_rankings keeps those names so it matches the other tables; use `fifa_name` for the modern name.
- Kaggle may ask you to sign in before the script can download the rankings. If so, download the two `fifa_ranking_*.csv` files from the Kaggle page into `raw/kaggle/` and rerun.
