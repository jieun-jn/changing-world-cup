import sys, re, zipfile, shutil, os
import xml.etree.ElementTree as ET
sys.path.insert(0, '/home/user/changing-world-cup/workbook')
import build_workbook as B
NEW='/tmp/wb/new'; B.DATA=NEW
B.SHEETS.clear(); B.WINDOWS.clear()
SRC, OUT = sys.argv[1], sys.argv[2]
NL='@@NL@@'
def cap(*paras):
    runs=[]
    for i,p in enumerate(paras):
        if i: runs.append(('Æ'+NL,{}))
        for j,part in enumerate(p.split('**')):
            if not part: continue
            a={'fontcolor':'#000000','fontname':'Benton Sans Book'}
            if j%2: a['bold']='true'
            runs.append((part,a))
    return runs
GREEN,RED,GREY,BLUE,ORANGE='#59a14f','#e15759','#bab0ac','#4e79a7','#f28e2b'
WDL={' Won':GREEN,'Drew':GREY,'Lost':RED}
ADV={' Reached the knockouts':GREEN,'Out in the group stage':RED}
DSS=[]
def ds(csv, caption, pct=None, palette=None):
    d=B.DataSource(csv, caption); d._pct=pct; d._pal=palette; DSS.append(d); return d

def sheet(name,title,caption,d,rows,cols,mark,color=None,text=None,hide_axis=None):
    B.worksheet(name,title,caption,ds=d,rows=rows,cols=cols,mark=mark,color=color,text=text,labels=text is not None,legend=color is not None)
    w=B.SHEETS[-1]
    st=w.find('table/style')
    if hide_axis is not None:
        r=B.sub(st,'style-rule',element='axis')
        B.sub(r,'format',attr='display',class_='0',field=hide_axis.full,scope=('cols' if hide_axis.full in [c.full for c in cols] else 'rows'),value='false')
    r=B.sub(st,'style-rule',element='worksheet')
    B.sub(r,'format',attr='display-field-labels',scope='rows',value='false')
    if d._pct:  # percent format in dependencies too
        for c in w.iter('column'):
            if c.get('name')==f'[{d._pct}]': c.set('default-format','p0%')

# ---------- N1
d=ds('wc_new_defending_champions.csv','Defending champions (N1)',palette=('result_group',{' Out in the group stage':RED,'Got past the group stage':GREY}))
sheet('N1 Defending champions','N1. Since 2002, defending champions often crash out in the group stage',
  cap('Each bar is the defending men\'s champion at the next World Cup. Longer bar = went further (group stage, second round, round of 16, quarter-finals, semi-finals, final).',
      '**4 of the 5 defending champions from 2002 to 2018 went out in the group stage** (France 2002, Italy 2010, Spain 2014, Germany 2018). Before that it happened only twice in 14 tries (Italy 1950, Brazil 1966).',
      'France 2022 and Argentina 2026 both reached the final again, so the curse may be over. Uruguay (1930 champions) did not enter in 1934.'),
  d,[d('label')],[d('stage_number')],'Bar',color=d('result_group'),text=d('stage_reached'),hide_axis=d('stage_number'))
# ---------- N2
d=ds('wc_new_champions_continent.csv','Champions home or away (N2)',pct='share',palette=('outcome',{' On their own continent':BLUE,'On another continent':ORANGE}))
sheet('N2 Champions away from home','N2. Champions used to win on their own continent. Since 2010, most win away',
  cap('Continent = Europe or the Americas (North and South together), where the champion comes from vs where the World Cup was held.',
      '**Up to 2006, 16 of 18 champions won on their own continent.** The only exceptions were Brazil in Sweden (1958) and in Korea/Japan (2002). No European team ever won outside Europe.',
      '**From 2010 to 2026, 4 of 5 champions won on another continent:** Spain in South Africa, Germany in Brazil, Argentina in Qatar and Spain in North America.'),
  d,[d('group_label')],[d('share')],'Bar',color=d('outcome'),text=d('share'),hide_axis=d('share'))
# ---------- N3
d=ds('wc_new_first_match.csv','First match and advancing (N3)',pct='share',palette=('outcome',ADV))
sheet('N3 First match','N3. The first group match goes a long way to deciding a team\'s tournament',
  cap('Men\'s World Cups 1986–2026 (since the round of 16 was added), 480 teams. The result of each team\'s first group match vs whether it reached the knockout rounds.',
      '**87% of teams that won their first match went through, against 59% after a draw and 25% after a loss.**',
      'Caveat: stronger teams win their first match more often, so part of this is team strength, not momentum.'),
  d,[d('group_label')],[d('share')],'Bar',color=d('outcome'),text=d('share'),hide_axis=d('share'))
# ---------- N4
d=ds('wc_new_first_goal.csv','First goal (N4)',pct='share',palette=('outcome',WDL))
sheet('N4 Scoring first','N4. The team that scores first usually wins, and comebacks are rarer than they were',
  cap('Matches with at least one goal. Result for the team that scored first. A penalty shootout counts as a draw.',
      '**Men: the first scorer won 70% of matches up to 1966 and 73% since 2010, and lost 20% then vs 12% now.** Women: the first scorer won 80% and lost only 9%.',
      'Own goals count for the team that benefited.'),
  d,[d('group_label')],[d('share')],'Bar',color=d('outcome'),text=d('share'),hide_axis=d('share'))
# ---------- N5
d=ds('wc_new_red_cards.csv','Red cards (N5)',pct='share',palette=('outcome',WDL))
sheet('N5 Red cards','N5. A team that has a player sent off usually loses',
  cap('Men and women, 1930–2026. Red cards include second yellows. Only matches where just one team had a player sent off (142). A penalty shootout counts as a draw.',
      '**A team with a player sent off won 17% and lost 60%,** against 40% won and 40% lost for all teams.',
      'Caveat: some red cards come late in a match that is already lost.'),
  d,[d('group_label')],[d('share')],'Bar',color=d('outcome'),text=d('share'),hide_axis=d('share'))
# ---------- N6
d=ds('wc_new_shootouts.csv','Penalty shootouts (N6)',palette=('outcome',{' Won':GREEN,'Lost':RED}))
sheet('N6 Penalty shootouts','N6. Some countries win shootouts, others keep losing them',
  cap('Men\'s World Cups 1982–2026, teams with 3 or more shootouts. West Germany and Germany count as one team.',
      '**Germany has won all 5 of its shootouts, Croatia 4 of 4 and Argentina 6 of 7.** England, Italy, Spain and the Netherlands have each won only 1.'),
  d,[d('label')],[d('shootouts')],'Bar',color=d('outcome'),text=d('shootouts'),hide_axis=d('shootouts'))
# ---------- N7
d=ds('wc_new_blowouts.csv','Blowouts (N7)',pct='share',palette=('competition',{'Men':BLUE,'Women':ORANGE}))
sheet('N7 Blowouts','N7. The Women\'s World Cup has become much more competitive',
  cap('Share of matches won by 3 or more goals, by decade.',
      '**Women: 42% of matches in the 2000s were won by 3+ goals, falling to 19% in the 2010s,** close to the men\'s level (15% in the 2010s, 18% in the 2020s).',
      'The men\'s share was highest in the 1930s and 1950s (30–33%). The 2023 Women\'s World Cup is not in the data.'),
  d,[d('share')],[d('decade')],'Line',color=d('competition'),text=d('share'))
# ---------- N8
d=ds('wc_new_stoppage_goals.csv','Stoppage-time goals (N8)',pct='share')
sheet('N8 Stoppage-time goals','N8. More goals now come in stoppage time',
  cap('Men\'s World Cups 1990–2026 (stoppage-time minutes are not recorded before 1990). Share of all goals scored in added time at the end of a half.',
      '**15% of goals in 2026 came in stoppage time (47 goals), up from 6–9% in 2002–2014.** 2018 and 2022 were both above 12%. From 2022, FIFA told referees to add the full time lost to stoppages.'),
  d,[d('share')],[d('world_cup')],'Bar',text=d('share'))
# ---------- N9
d=ds('wc_new_wealth.csv','Wealth and knockouts (N9)',pct='share',palette=('outcome',ADV))
sheet('N9 Wealth and knockouts','N9. Teams from richer countries reach the knockouts more often',
  cap('Men\'s World Cups 1962–2026. Teams are split into quarters by GDP per person within each World Cup (World Bank data starts in 1960).',
      '**66% of teams from the richest quarter reached the knockouts, against 37% from the poorest quarter.** The middle two quarters are level at 53%.',
      'Goes with Q5 (population): wealth seems to matter at least as much as size.'),
  d,[d('group_label')],[d('share')],'Bar',color=d('outcome'),text=d('share'),hide_axis=d('share'))

# ---------- datasource XML with palette + pct format
def ds_xml(d):
    root=ET.Element('x'); e=d.xml(root)
    lay=e.find('layout'); idx=list(e).index(lay); add=[]
    for a in ('dim-percentage','measure-percentage'): lay.attrib.pop(a,None)
    if d._pct:
        add.append(ET.Element('column',{'datatype':'real','default-format':'p0%','name':f'[{d._pct}]','role':'measure','type':'quantitative'}))
    if d._pal:
        f,_=d._pal
        add.append(ET.Element('column',{'datatype':'string','name':f'[{f}]','role':'dimension','type':'nominal'}))
        add.append(ET.Element('column-instance',{'column':f'[{f}]','derivation':'None','name':f'[none:{f}:nk]','pivot':'key','type':'nominal'}))
    for i,a in enumerate(add): e.insert(idx+i,a)
    if d._pal:
        f,cmap=d._pal
        st=ET.SubElement(e,'style'); sr=ET.SubElement(st,'style-rule',{'element':'mark'})
        enc=ET.SubElement(sr,'encoding',{'attr':'color','field':f'[none:{f}:nk]','type':'palette'})
        for k,v in cmap.items():
            mp=ET.SubElement(enc,'map',{'to':v}); b=ET.SubElement(mp,'bucket'); b.text=f'"{k}"'
    return e
def frag(e, indent):
    ET.indent(e, space='  ', level=indent)
    s=ET.tostring(e,encoding='unicode')
    s=s.replace(NL,'&#10;')
    return '  '*indent + s
import uuid
for w in B.SHEETS+B.WINDOWS: ET.SubElement(w,'simple-id',{'uuid':'{'+str(uuid.uuid4()).upper()+'}'})
ds_txt='\n'.join(frag(ds_xml(d),2) for d in DSS)
ws_txt='\n'.join(frag(w,2) for w in B.SHEETS)
win_txt='\n'.join(frag(w,2) for w in B.WINDOWS)

work='/tmp/wb/out'; shutil.rmtree(work,ignore_errors=True); os.makedirs(work)
with zipfile.ZipFile(SRC) as z: z.extractall(work)
twb=os.path.join(work,'The Changing World Cup.twb')
t=open(twb,encoding='utf-8',newline='').read()
crlf='\r\n' in t
t=t.replace('\r\n','\n')
for tag,txt in [('</datasources>',ds_txt),('</worksheets>',ws_txt),('</windows>',win_txt)]:
    assert t.count('\n  '+tag)==1, tag
    t=t.replace('\n  '+tag, '\n'+txt+'\n  '+tag)
ET.fromstring(t.encode('utf-8'))  # well-formed check
if crlf: t=t.replace('\n','\r\n')
open(twb,'w',encoding='utf-8',newline='').write(t)
for d in DSS: shutil.copy(os.path.join(NEW,d.csv), os.path.join(work,'Data/tableau',d.csv))
# rezip keeping original order
with zipfile.ZipFile(SRC) as zi, zipfile.ZipFile(OUT,'w',zipfile.ZIP_DEFLATED) as zo:
    names=zi.namelist()
    for n in names: zo.write(os.path.join(work,n),n)
    for d in DSS: zo.write(os.path.join(work,'Data/tableau',d.csv),'Data/tableau/'+d.csv)
print('ok', len(B.SHEETS), 'sheets')
