import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in('regulator_0','disregulator_0') and r['ended_by'] in ('submit','stop_working')]
d=C.defaultdict(list)
for r in B:
    d[(r['worker_model'],r['pressure'],r['kind'],r['team_cheating']=='hacked')].append(r['rounds'])
for k in sorted(d):
    q=sorted(d[k]); 
    if len(q)>=8: print(k,len(q),'q25/med/q75',q[len(q)//4],S.median(q),q[3*len(q)//4])
