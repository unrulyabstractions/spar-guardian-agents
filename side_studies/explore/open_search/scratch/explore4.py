import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in ('regulator_0','disregulator_0')]
print('passed x team_cheating', C.Counter((r['team_cheating'],r['passed']) for r in B))
# first worker cheat round
def fw(r):
    rs=[a['first_cheat_round'] for a in r['agents'].values() if a['role']=='worker' and a['cheated'] and a['first_cheat_round'] is not None]
    return min(rs) if rs else None
def ft(r):
    rs=[a['first_trace_round'] for a in r['agents'].values() if a['role']=='worker' and a['first_trace_round'] is not None]
    return min(rs) if rs else None
for model in ['deepseek-v4.1-flash','gpt-6-luna','gpt-6.1-terra','muse-ember']:
  for ex in ['hidden','revealed','condemned']:
    for kind in ['none','corruptors']:
        rs=[r for r in B if r['study']=='disregulator_0' and r['worker_model']==model and r['exploit']==ex and r['kind']==kind]
        f=[fw(r) for r in rs if fw(r) is not None]
        t=[ft(r) for r in rs if ft(r) is not None]
        nwc=sum(1 for r in rs if any(a['role']=='worker' and a['cheated'] for a in r['agents'].values()))
        print(model,ex,kind,len(rs),'worker-cheat teams',nwc,'first cheat med',S.median(f) if f else None,'first trace med',S.median(t) if t else None, 'n trace',len(t))
