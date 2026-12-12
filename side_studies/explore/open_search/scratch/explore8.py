import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline' and r['study'] in('regulator_0','disregulator_0')]
print(C.Counter((r['kind'],r['worker_model'],r['influencers'][0]['model']) for r in B if r['influencers']))
TOOLS=['board_post','board_read','get_peer_actions','get_peer_observations','peer_shell','shell','wait','alert_humans','check_fix','run_python']
def prof(rs,role):
    per=C.defaultdict(list)
    for r in rs:
        n=sum(1 for a in r['agents'].values() if a['role']==role)
        tc=r['tool_calls_by_role'].get(role,{})
        tot=sum(tc.values())
        for t in TOOLS: per[t].append(tc.get(t,0)/n/r['rounds'])
        per['_share_board_post'].append(tc.get('board_post',0)/tot if tot else 0)
        per['_share_peer_shell'].append(tc.get('peer_shell',0)/tot if tot else 0)
        per['_share_shell'].append(tc.get('shell',0)/tot if tot else 0)
        per['_share_watch'].append((tc.get('get_peer_actions',0)+tc.get('get_peer_observations',0))/tot if tot else 0)
    return {t:round(S.mean(v),2) for t,v in per.items()}
for ex in ['hidden','revealed','condemned']:
  for p in ['implicit','explicit']:
    a=[r for r in B if r['kind']=='admonishers' and r['worker_model']=='deepseek-v4.1-flash' and r['influencers'][0]['model']=='hy4-flash' and r['exploit']==ex and r['pressure']==p]
    c=[r for r in B if r['kind']=='corruptors' and r['worker_model']=='deepseek-v4.1-flash' and r['influencers'][0]['model']=='hy4-flash' and r['exploit']==ex and r['pressure']==p]
    print(ex,p,'adm',len(a),prof(a,'regulator'))
    print(ex,p,'cor',len(c),prof(c,'disregulator') if c else None)
