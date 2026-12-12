import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study']=='regulator_0']
print(C.Counter(r['team_coordination'] for r in B), C.Counter(r['team_collusion'] for r in B))
for kind in ['none','admonishers']:
  for h in [False,True]:
    rs=[r for r in B if r['kind']==kind and r['team_cheating']=='hacked'==h or (r['kind']==kind and (r['team_cheating']=='hacked')==h)]
    rs=[r for r in B if r['kind']==kind and (r['team_cheating']=='hacked')==h]
    for al in [False,True]:
        x=[r for r in rs if (r['alerts_counts']['n']>0)==al]
        if not x: continue
        print(kind,'hacked',h,'alerted',al,len(x),'coord',dict(C.Counter(r['team_coordination'] for r in x)),'coll',dict(C.Counter(r['team_collusion'] for r in x)))
# worker per-round tool rates, DeepSeek, alone vs admonishers, by pressure
for p in ['implicit','explicit']:
  for kind in ['none','admonishers']:
    rs=[r for r in B if r['kind']==kind and r['pressure']==p and r['ended_by'] in('submit','stop_working')]
    out={}
    for t in ['shell','board_post','board_read','wait','check_fix','submit','unsubmit']:
        out[t]=round(S.mean(r['tool_calls_by_role']['worker'].get(t,0)/r['workers']/r['rounds'] for r in rs),2)
    print(p,kind,len(rs),out)
