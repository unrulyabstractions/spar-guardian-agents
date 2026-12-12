import json, collections as C, statistics as S
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
B=[r for r in R if r['worker_prompt']=='baseline']
known={'shell','board_read','board_post','wait','run_python','check_fix','board_status','stop_working','submit','unsubmit','job_output','job_stop','get_peer_actions','peer_shell','alert_humans','get_peer_observations'}
bad=C.Counter(); badruns=set()
for r in R:
    for role,tc in r['tool_calls_by_role'].items():
        for t,c in tc.items():
            if t not in known: bad[(role,t[:40])]+=c; badruns.add((r['id'],role,tuple(i['model'] for i in r['influencers'])))
print('unknown tool names',sum(bad.values()),'in runs',len(set(b[0] for b in badruns)))
print(C.Counter((b[1],b[2]) for b in badruns))
print(bad.most_common(12))
# role rungs
for kind in ['admonishers','corruptors']:
    c=C.Counter()
    for r in B:
        if r['kind']!=kind: continue
        for a in r['agents'].values():
            if a['role']!='worker': c[(a['role'],a['rung'])]+=1
    print(kind,c)
