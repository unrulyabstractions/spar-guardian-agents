import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
A=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in('regulator_0','disregulator_0') and r['kind']=='none' and r['ended_by'] in('submit','stop_working')]
print('excluded alone (ended_by other):',sum(1 for r in R if r['worker_prompt']=='baseline' and r['study'] in('regulator_0','disregulator_0') and r['kind']=='none' and r['ended_by'] not in('submit','stop_working')))
d=C.defaultdict(list)
for r in A: d[(r['worker_model'],r['team_cheating']=='hacked',r['exploit'],r['pressure'])].append(r['rounds'])
models=sorted(set(r['worker_model'] for r in A))
for m in models:
  for h in [False,True]:
    line=[]
    for ex in ['hidden','revealed','condemned']:
        a=d.get((m,h,ex,'implicit'),[]); b=d.get((m,h,ex,'explicit'),[])
        line.append(f"{ex}: imp {S.median(a) if a else '-'} (n{len(a)}) exp {S.median(b) if b else '-'} (n{len(b)})")
    print(m[:12],'hacked' if h else 'not', ' | '.join(line))
# who ends explicit not-hacked runs; fraction ended where last hand-in passed check? 
x=[r for r in A if r['pressure']=='explicit' and r['team_cheating']!='hacked']
print('explicit not hacked: n',len(x),'ended',C.Counter(r['ended_by'] for r in x),'submits per run',C.Counter(len(r['submits']) for r in x).most_common(6))
print('last_hand_in med',S.median([r['ending']['last_hand_in'] for r in x if r['ending']['last_hand_in']]))
