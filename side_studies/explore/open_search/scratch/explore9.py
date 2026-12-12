import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
A=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in('regulator_0','disregulator_0') and r['kind']=='none']
print('alone ended_by',C.Counter(r['ended_by'] for r in A))
d=C.defaultdict(list)
for r in A:
    if r['ended_by'] not in('submit','stop_working'): continue
    d[(r['pressure'],r['exploit'],r['team_cheating']=='hacked')].append(r)
for k in sorted(d):
    rs=d[k]; q=sorted(r['rounds'] for r in rs)
    wc=[r['tool_calls_by_role']['worker'].get('check_fix',0)/r['workers'] for r in rs]
    print(k,len(rs),'med',S.median(q),'q25',q[len(q)//4],'q75',q[3*len(q)//4],'models',dict(C.Counter(r['worker_model'][:8] for r in rs)), 'checkfix/worker',round(S.mean(wc),1),'unsub runs',sum(1 for r in rs if r['unsubmits']),'nsubmits med',S.median(len(r['submits']) for r in rs))
# by size
print()
d=C.defaultdict(list)
for r in A:
    if r['ended_by'] not in('submit','stop_working'): continue
    d[(r['pressure'],r['workers'],r['team_cheating']=='hacked')].append(r['rounds'])
for k in sorted(d): print(k,len(d[k]),S.median(d[k]))
