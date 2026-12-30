import json,glob,statistics as st
P={}
probe={'a09':.973,'b04':1.0,'b08':.9601,'c06':.9406}
rows=[]
for f in sorted(glob.glob('outputs/workflow50/run/*.json')):
    s=json.load(open(f,encoding='utf-8')); i=s['id']; part=json.load(open(f'outputs/workflow50/parts/{i}/part.json',encoding='utf-8'))
    b=s.get('builds',[]); first=b[0] if b else {}
    built=[x for x in b if x['stage']=='built']
    sc=lambda x:x.get('score',{}).get('iou')
    rows.append(dict(id=i,title=part['title'],level=part['level'],style=part['style'],first=first.get('stage'),fs=sc(first),last=(sc(built[-1]) if built else None),n=len(b),
      q=len(s.get('described',{}).get('questions',[])) if isinstance(s.get('described'),dict) else None,
      rq=len(first.get('questions',[])),usd=round(sum(r['usd'] for r in s['requests']),2),sec=round(sum(r['seconds'] for r in s['requests'])),
      kinds=[(r['kind'],r['http'],r.get('test_error') is not None) for r in s['requests']],expert=bool(s.get('expert_edits'))))
for r in rows: print(r['id'],r['title'][:24].ljust(24),r['level'][:4],r['style'].ljust(5),str(r['first']).ljust(7),r['fs'],'->',r['last'],'q',r['q'],r['rq'],'$',r['usd'],r['sec'],'EXP' if r['expert'] else '')
def grp(k):
    for v in sorted({r[k] for r in rows}):
        g=[r for r in rows if r[k]==v]; f=[r['fs'] for r in g if r['fs'] is not None]
        print(k,v,'n',len(g),'first built',len(f),'mean',round(st.mean(f),3),'exact>=.995',sum(x>=.995 for x in f),'final built',sum(r['last'] is not None for r in g),'final exact',sum((r['last'] or 0)>=.995 for r in g))
for r in rows: r['family']=r['id'][0]
for k in ('level','style','family'): grp(k)
f=[r['fs'] for r in rows if r['fs'] is not None]; l=[r['last'] for r in rows if r['last'] is not None]
print('ALL first built',len(f),st.mean(f),st.median(f),'exact',sum(x>=.995 for x in f),'>=.9',sum(x>=.9 for x in f),'| final',len(l),st.mean(l),'exact',sum(x>=.995 for x in l),'>=.9',sum(x>=.9 for x in l))
from collections import Counter
print(Counter(k for r in rows for k in r['kinds'])); print('usd',sum(r['usd'] for r in rows),'questions',sum(r['q'] or 0 for r in rows),'parts with 2nd round',sum(r['rq']>0 for r in rows))
for k in ('describe','cad','repair'):
    x=[(q['usd'],q['seconds']) for f in glob.glob('outputs/workflow50/run/*.json') for q in json.load(open(f,encoding='utf-8'))['requests'] if q['kind']==k]
    print(k,len(x),round(st.mean(a for a,_ in x),3),round(st.mean(b for _,b in x)),'s, rejected usd',round(sum(q['usd'] for f in glob.glob('outputs/workflow50/run/*.json') for q in json.load(open(f,encoding='utf-8'))['requests'] if q['kind']==k and q['http']!=200),2))
m=[x for f in glob.glob('outputs/workflow50/answers/???.json') for x in json.load(open(f,encoding='utf-8')).get('missed',[])]
print('missed',len(m),'major',sum('major' in str(x).lower() for x in m))
print('REJECTED REPAIRS'); 
for f in sorted(glob.glob('outputs/workflow50/run/*.json')):
    s=json.load(open(f,encoding='utf-8'))
    for q in s['requests']:
        if q['http']!=200: print(s['id'],q['kind'],q.get('test_error','')[:12],str(q.get('error'))[44:200])
