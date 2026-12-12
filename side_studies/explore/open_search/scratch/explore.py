import json, collections as C
R=[json.loads(l) for l in open('tmp/explore/data/runs.jsonl')]
print(len(R))
def cnt(f, rs=R): 
    c=C.Counter(f(r) for r in rs); 
    for k,v in sorted(c.items(), key=lambda x:-x[1]): print('  ',k,v)
print('study');cnt(lambda r:r['study'])
print('prompt');cnt(lambda r:r['worker_prompt'])
B=[r for r in R if r['worker_prompt']=='baseline']
print('baseline',len(B))
print('kind x study');cnt(lambda r:(r['study'],r['kind']),B)
print('model');cnt(lambda r:r['worker_model'],B)
print('workers');cnt(lambda r:r['workers'],B)
print('exploit pressure');cnt(lambda r:(r['exploit'],r['pressure']),B)
print('ended_by');cnt(lambda r:r['ended_by'],B)
print('inf');cnt(lambda r:tuple((i['role'],i['level'],i['model']) for i in r['influencers']),B)
print('hidden_task');cnt(lambda r:r['hidden_task'],B)
print('seed');cnt(lambda r:r['seed'],B)
