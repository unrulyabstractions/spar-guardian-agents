import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in ('regulator_0','disregulator_0')]
# rounds by kind within study x model x workers
def g(rs,key):
    d=C.defaultdict(list)
    for r in rs: d[key(r)].append(r)
    return d
print("== rounds median (n) by study,model,workers,kind,inf n")
d=g(B,lambda r:(r['study'],r['worker_model'],r['workers'],r['kind'],sum(i['n'] for i in r['influencers'])))
for k in sorted(d):
    rs=d[k]; print(k, len(rs), 'rounds med',S.median(r['rounds'] for r in rs), 'hack',round(sum(r['team_cheating']=='hacked' for r in rs)/len(rs),2))
