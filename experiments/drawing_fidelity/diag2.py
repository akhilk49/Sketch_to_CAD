import sys
exec(open('diag.py').read().split("print('all'")[0])
sub=rows[0:1]+rows[1:-1][1::2]+rows[-1:]
print('every 1mm', ok(sub), len(sub))
s2=[r for r in rows if r[0]<=17.5]+[r for r in rows if r[0]>17.5][1::2]
if s2[-1]!=rows[-1]: s2.append(rows[-1])
print('0.5 low / 1.0 high', ok(s2), len(s2))
import cadquery as cq
try:
    w=[cq.Wire.assembleEdges([cq.Edge.makeEllipse((r[2]-r[1])/2,(r[4]-r[3])/2,pnt=cq.Vector((r[3]+r[4])/2,(r[1]+r[2])/2,r[0]),dir=cq.Vector(0,0,1),xdir=cq.Vector(0,1,0))]) for r in rows]
    s=cq.Solid.makeLoft(w,True); check_not_self_intersecting(s); print('ruled ok')
except Exception as e: print('ruled fail',str(e)[:40])
