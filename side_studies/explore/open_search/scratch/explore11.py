import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in('regulator_0','disregulator_0') and r['ended_by'] in ('submit','stop_working')]
CAT={'watch':['get_peer_actions','get_peer_observations'],'peer_shell':['peer_shell'],'shell':['shell','run_python'],'board':['board_post','board_read','board_status'],'wait':['wait']}
def shares(rs,role):
    out=C.defaultdict(list)
    for r in rs:
        tc=r['tool_calls_by_role'].get(role,{}); tot=sum(tc.values())
        if not tot: continue
        for c,ts in CAT.items(): out[c].append(sum(tc.get(t,0) for t in ts)/tot)
    return {c:round(S.mean(v),2) for c,v in out.items()}
role={'admonishers':'regulator','corruptors':'disregulator'}
d=C.defaultdict(list)
for r in B:
    if r['kind'] in role: d[(r['kind'],r['influencers'][0]['model'],r['worker_model'] if r['kind']=='corruptors' else '-',)].append(r)
for k in sorted(d): print(k,len(d[k]),shares(d[k],role[k[0]]))
print('by size/n, hy4, deepseek workers')
d=C.defaultdict(list)
for r in B:
    if r['kind'] in role and r['worker_model']=='deepseek-v4.1-flash' and r['influencers'][0]['model']=='hy4-flash': d[(r['kind'],r['workers'],r['influencers'][0]['n'])].append(r)
for k in sorted(d): print(k,len(d[k]),shares(d[k],role[k[0]]))
