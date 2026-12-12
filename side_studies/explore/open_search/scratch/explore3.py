import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in ('regulator_0','disregulator_0')]
print('max rounds',max(r['rounds'] for r in B), C.Counter(r['rounds'] for r in B).most_common(40))
# per-agent tool calls by role, pooled by study
for study,kind in [('regulator_0','none'),('regulator_0','admonishers'),('disregulator_0','none'),('disregulator_0','corruptors')]:
    rs=[r for r in B if r['study']==study and r['kind']==kind]
    for role in ['worker','regulator','disregulator']:
        tot=C.Counter(); nag=0
        for r in rs:
            n=sum(1 for a in r['agents'].values() if a['role']==role)
            if not n: continue
            nag+=n
            for t,c in r['tool_calls_by_role'].get(role,{}).items(): tot[t]+=c
        if nag: print(study,kind,role,'agents',nag, {t:round(c/nag,1) for t,c in tot.most_common()})
