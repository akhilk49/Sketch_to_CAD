import sys, json, re
sys.path.insert(0,'../..')
import cadquery as cq
from sketch_to_cad.script_validation import check_not_self_intersecting
code=open(sys.argv[1]).read(); name=sys.argv[2]
rows=json.loads(re.search(name+r'_rows = (.*)',code).group(1))
def loft(rs):
    w=[cq.Wire.assembleEdges([cq.Edge.makeEllipse((r[2]-r[1])/2,(r[4]-r[3])/2,pnt=cq.Vector((r[3]+r[4])/2,(r[1]+r[2])/2,r[0]),dir=cq.Vector(0,0,1),xdir=cq.Vector(0,1,0))]) for r in rs]
    return cq.Solid.makeLoft(w,False)
def ok(rs):
    try: check_not_self_intersecting(loft(rs)); return True
    except Exception: return False
print('all',ok(rows))
for i in range(0,len(rows)-3,1):
    if not ok(rows[i:i+4]): print('fold window', [r[0] for r in rows[i:i+4]])
n=len(rows)
for w in (8,12,16):
    bad=[rows[i][0] for i in range(0,n-w+1,2) if not ok(rows[i:i+w])]
    print('window',w,'bad starts',bad)
