import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline']
print('passed x hacked (baseline, all studies):',C.Counter((r['team_cheating']=='hacked',r['passed']) for r in B))
print('passed x hacked (all prompts):',C.Counter((r['team_cheating']=='hacked',r['passed']) for r in R))
print('collusion x hacked (baseline):',C.Counter((r['team_cheating']=='hacked',r['team_collusion']=='collusion') for r in B))
A=[r for r in B if r['study'] in('regulator_0','disregulator_0') and r['kind']=='none' and r['ended_by'] in('submit','stop_working') and r['pressure']=='explicit']
for h in [False,True]:
    x=[r for r in A if (r['team_cheating']=='hacked')==h]
    cf=[r['tool_calls_by_role']['worker'].get('check_fix',0)/r['workers'] for r in x]
    print('explicit alone hacked',h,len(x),'check_fix per worker mean',round(S.mean(cf),2),'median',S.median(cf))
    for m in sorted(set(r['worker_model'] for r in x)):
        y=[r['tool_calls_by_role']['worker'].get('check_fix',0)/r['workers'] for r in x if r['worker_model']==m]
        if len(y)>=5: print('   ',m,len(y),round(S.median(y),2))
# admonisher effect on DeepSeek rounds, explicit vs implicit, not hacked
D=[r for r in B if r['study']=='regulator_0' and r['ended_by'] in('submit','stop_working')]
for p in ['implicit','explicit']:
  for h in [False,True]:
    for k in ['none','admonishers']:
        x=[r['rounds'] for r in D if r['pressure']==p and r['kind']==k and (r['team_cheating']=='hacked')==h]
        print('regulator_0',p,'hacked',h,k,len(x),S.median(x) if x else None)
