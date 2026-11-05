"""Khoá an toàn (Xưởng v2): hash the raw + standard tables and capabilities the loader builds for every REAL shop
(train + public). A loader fix must keep them, or every difference is read and explained.

    python tools/xuong/semhash.py base      # on the code BEFORE the change (git stash), then
    python tools/xuong/semhash.py new       # on the changed code
    python tools/xuong/semhash.py --compare base new
Writes work/xuong/semhash_<tag>.jsonl (resumable: shops already hashed are skipped).
"""
import json,os,sys,hashlib,time,warnings
warnings.filterwarnings('ignore')
import pandas as pd
if '--openpyxl' in sys.argv:   # machines without python-calamine
    sys.argv.remove('--openpyxl')
    _EF=pd.ExcelFile
    pd.ExcelFile=lambda path,engine=None,**k:_EF(path,engine='openpyxl',**k)
root=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..')+os.sep
if sys.argv[1]=='--compare':
    rd=lambda t:{json.loads(l)['shop']:json.loads(l) for l in open(root+f'work/xuong/semhash_{t}.jsonl',encoding='utf-8')}
    a,b=rd(sys.argv[2]),rd(sys.argv[3]); diff=0
    for s in sorted(a):
        for part in ('raw','sem','rows','caps','status','error'):
            if s in b and a[s].get(part)!=b[s].get(part):
                diff+=1; x,y=a[s].get(part) or {},b[s].get(part) or {}
                print(s,part,[k for k in set(x)|set(y) if x.get(k)!=y.get(k)] if isinstance(x,dict) else '*')
    print('shops',len(a),'compared',len(set(a)&set(b)),'differences',diff); sys.exit(0)
sys.path.insert(0,root+'solution')
from datamate import semantic, card, unrecorded
from datamate.loader import load_cached
tag=sys.argv[1]; out=root+f'work/xuong/semhash_{tag}.jsonl'
done=set(json.loads(l)['shop'] for l in open(out,encoding='utf-8')) if os.path.exists(out) else set()
T0=time.time()
shops=[(s,root+'train/train/data/'+s) for s in sorted(os.listdir(root+'train/train/data'))]+[(s,root+'public_test/public_test/data/'+s) for s in sorted(os.listdir(root+'public_test/public_test/data'))]
def h(df):
    if df is None: return None
    try: return hashlib.sha256(pd.util.hash_pandas_object(df.reset_index(drop=True).astype(str),index=True).values.tobytes()+str(list(df.columns)).encode()).hexdigest()[:16]
    except Exception as e: return 'ERR'+str(e)[:40]
with open(out,'a',encoding='utf-8') as f:
    for s,d in shops:
        if s in done: continue
        if time.time()-T0>float(os.environ.get('BUDGET','1e9')): break
        try:
            _,T=load_cached(d,os.path.join(os.environ.get('TEMP','/tmp'),f'semhash_cache_{tag}'))
            rd=open(d+'/README.md',encoding='utf-8').read() if os.path.exists(d+'/README.md') else ''
            S=semantic.build(T,rd); caps,_=card.build(S,T,rd)
            rec={'shop':s,'raw':{k:h(v) for k,v in T.items()},'sem':{k:h(v) for k,v in S.items() if isinstance(v,pd.DataFrame)},
                 'rows':{k:len(v) for k,v in S.items() if isinstance(v,pd.DataFrame)},'caps':{k:bool(v[0]) for k,v in caps.items()},
                 'status':S.get('status')}
        except Exception as e:
            rec={'shop':s,'error':str(e)[:200]}
        f.write(json.dumps(rec,ensure_ascii=False,default=str)+'\n'); f.flush()
print('done',sum(1 for _ in open(out,encoding='utf-8')),'/',len(shops))
