import pandas as pd, numpy as np, sys
D=sys.argv[1]; OUT=sys.argv[2]
m=pd.read_csv(D+'wc_matches.csv'); tm=pd.read_csv(D+'wc_team_matches.csv'); ev=pd.read_csv(D+'wc_events.csv')
tt=pd.read_csv(D+'wc_team_tournaments.csv'); tr=pd.read_csv(D+'wc_tournaments.csv')
W,DR,L=' Won','Drew','Lost'
def wdl(r): return W if r=='win' else L if r=='loss' else DR   # shootouts count as draws
def outcomes(df, label_col, outcome_col, order, unit):
    rows=[]
    for lab,g in df.groupby(label_col, sort=False):
        n=len(g)
        for o in order:
            k=int((g[outcome_col]==o).sum())
            rows.append(dict(group=lab, group_label=f"{lab} ({n:,} {unit})", outcome=o, count=k, total=n, share=round(k/n,4)))
    return pd.DataFrame(rows)
res={}
# N1 defending champion
men=tt[tt.competition=='Men']
champs=men[men.champion].sort_values('year')[['year','team_code','team_name']]
years=sorted(men.year.unique()); rows=[]
for _,c in champs.iterrows():
    nxt=[y for y in years if y>c.year]
    if not nxt: continue
    ny=nxt[0]; t=men[(men.year==ny)&(men.team_code==c.team_code)]
    if t.empty: continue  # Uruguay skipped 1934
    t=t.iloc[0]
    name=t.team_name
    rows.append(dict(world_cup=ny, label=f"{ny}: {name} ({c.year} champions)", stage_rank=int(t.best_stage_rank),
        stage_reached=t.stage_reached, result_group=' Out in the group stage' if t.best_stage_rank==1 else 'Got past the group stage'))
res['wc_new_defending_champions.csv']=pd.DataFrame(rows)
# N2 champions home/away continent
region={'UEFA':'Europe','CONMEBOL':'Americas','CONCACAF':'Americas','AFC':'Asia','CAF':'Africa'}
hc=tt[tt.is_host].groupby('tournament_id').confederation.first()
c=men[men.champion].copy(); c['host_region']=c.tournament_id.map(hc).map(region); c['champ_region']=c.confederation.map(region)
c['where']=np.where(c.host_region==c.champ_region,' On their own continent','On another continent')
c['era']=np.where(c.year<=2006,'1930–2006','2010–2026')
res['wc_new_champions_continent.csv']=outcomes(c.sort_values('year'),'era','where',[' On their own continent','On another continent'],'titles')
# N3 first group match -> advanced
g1=tm[(tm.stage_rank==1)&(tm.year>=1986)].sort_values('match_date').groupby(['tournament_id','team_code']).first().reset_index()
g1=g1.merge(tt[['tournament_id','team_code','best_stage_rank']],on=['tournament_id','team_code'])
g1['first']=g1.result.map({'win':' Won first match','draw':'Drew first match','loss':'Lost first match'})
g1['adv']=np.where(g1.best_stage_rank>1,' Reached the knockouts','Out in the group stage')
g1['first']=pd.Categorical(g1['first'],[' Won first match','Drew first match','Lost first match']); g1=g1.sort_values('first')
res['wc_new_first_match.csv']=outcomes(g1,'first','adv',[' Reached the knockouts','Out in the group stage'],'teams')
# N4 first goal
goals=ev[ev.event_type.str.contains('goal')].copy(); goals['t']=goals.minute*100+goals.stoppage_minute.fillna(0)
fg=goals.sort_values('t').groupby('match_id').first().reset_index()[['match_id','team_code']]
x=tm.merge(fg,on=['match_id','team_code']); x['o']=x.result.map(wdl)
x['era']=np.select([x.competition=='Women',x.year<=1966,x.year<=1986,x.year<=2006],['Women 1991–2019','Men 1930–1966','Men 1970–1986','Men 1990–2006'],'Men 2010–2026')
x=x.sort_values('era')
res['wc_new_first_goal.csv']=outcomes(x,'era','o',[W,DR,L],'matches')
# N5 red cards
rc=ev[ev.event_type.isin(['red card','second yellow'])][['match_id','team_code']].drop_duplicates()
cnt=rc.groupby('match_id').size(); one=cnt[cnt==1].index
r=tm.merge(rc[rc.match_id.isin(one)],on=['match_id','team_code']); r['grp']=' Team with a player sent off'
b=tm.copy(); b['grp']='All teams in all matches'
y=pd.concat([r,b]); y['o']=y.result.map(wdl)
res['wc_new_red_cards.csv']=outcomes(y,'grp','o',[W,DR,L],'team-matches')
# N6 shootouts (men)
so=tm[tm.penalty_shootout&(tm.competition=='Men')].copy()
s=so.groupby('team_code').agg(team=('team_name','last'),n=('result','size'),won=('result',lambda q:(q=='win (pens)').sum())).reset_index()
s=s[s.n>=3]; rows=[]
for _,t in s.iterrows():
    lab=f"{t.team} ({t.won} of {t.n} won)"
    rows+= [dict(team=t.team,label=lab,outcome=' Won',shootouts=int(t.won),total=int(t.n)),dict(team=t.team,label=lab,outcome='Lost',shootouts=int(t.n-t.won),total=int(t.n))]
res['wc_new_shootouts.csv']=pd.DataFrame(rows)
# N7 blowouts
m['blow']=(m.home_goals-m.away_goals).abs()>=3
bl=m.groupby(['competition','decade']).agg(matches=('match_id','size'),blowouts=('blow','sum')).reset_index()
bl['share']=(bl.blowouts/bl.matches).round(4)
res['wc_new_blowouts.csv']=bl
# N8 stoppage time goals, men 1990+
gm=goals[(goals.competition=='Men')&(goals.year>=1990)].copy(); gm['st']=gm.stoppage_minute.fillna(0)>0
st=gm.groupby('year').agg(goals=('st','size'),stoppage_goals=('st','sum')).reset_index()
st['share']=(st.stoppage_goals/st.goals).round(4); st['world_cup']=st.year.astype(str)
res['wc_new_stoppage_goals.csv']=st[['world_cup','goals','stoppage_goals','share']]
# N9 wealth
t=men[men.gdp_per_capita_usd.notna()].copy()
t['q']=t.groupby('year').gdp_per_capita_usd.rank(pct=True)
t['band']=pd.cut(t.q,[0,.25,.5,.75,1],labels=['1st quarter (poorest)','2nd quarter','3rd quarter','4th quarter (richest)']).astype(str)
t['adv']=np.where(t.best_stage_rank>1,' Reached the knockouts','Out in the group stage'); t=t.sort_values('band')
res['wc_new_wealth.csv']=outcomes(t,'band','adv',[' Reached the knockouts','Out in the group stage'],'teams')
for k,v in res.items():
    v.to_csv(OUT+k,index=False); print('==',k); print(v.to_string(max_rows=60))
