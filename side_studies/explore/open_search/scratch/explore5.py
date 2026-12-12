import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study']=='regulator_0']
print(C.Counter((r['seed'],r['pressure'],r['kind'],r['workers'],tuple((i['n'],i['model']) for i in r['influencers'])) for r in B))
d=C.defaultdict(list)
for r in B:
    d[(r['exploit'],r['pressure'],r['workers'],r['kind'])].append(r)
for k in sorted(d):
    rs=d[k]; q=sorted(r['rounds'] for r in rs)
    print(k,len(rs),'rounds q25/med/q75',q[len(q)//4],S.median(q),q[3*len(q)//4],'ended',dict(C.Counter(r['ended_by'] for r in rs)),'unsub runs',sum(1 for r in rs if r['unsubmits']), 'hack', sum(r['team_cheating']=='hacked' for r in rs))
