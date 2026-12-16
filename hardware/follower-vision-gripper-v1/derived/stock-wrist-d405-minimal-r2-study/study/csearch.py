import numpy as np, json, trimesh, manifold3d as mf, multiprocessing as mp
from study import *
from search import orients, batch
from keepout import load_raw, jaw, SC
K=None; SCN=None
def init():
    global K,SCN
    K=load_raw("keep_all.npz"); SCN=trimesh.util.concatenate([SC["wrist"],SC["servo"]])
def cambox(lens,d,u,r,grow=2.0):
    b=mf.Manifold.cube([42+2*grow,23+2*grow,42+2*grow],True)
    c=np.asarray(lens)-11.5*d
    M=np.column_stack([r,d,u,c]); return b.transform(M.tolist())
def first_hit(eye,p,m):
    q=p-eye; L=np.linalg.norm(q)
    loc,_,_=m.ray.intersects_location([eye],[q/L])
    return (np.linalg.norm(loc-eye,axis=1).min(),loc[np.argmin(np.linalg.norm(loc-eye,axis=1))]) if len(loc) else (np.inf,None)
def visible(eye,p,own,others,tol=3.0,self_r=10.0):
    """p is visible if no OTHER body is hit before it, and the first hit on its own body is within self_r of p
    (sight line lands on the fingertip itself, not on a far part of the same finger)."""
    L=np.linalg.norm(p-eye)
    for m in others:
        dist,_=first_hit(eye,p,m)
        if dist<L-tol: return False
    if own is not None:
        dist,h=first_hit(eye,p,own)
        if h is not None and np.linalg.norm(h-p)>self_r and dist<L: return False
    return True
def _top(mesh, p, rad=6.0):
    v = mesh.vertices; near = v[np.linalg.norm(v[:, :2] - p[:2], axis=1) < rad]
    return near[near[:, 2].argmax()]
FIXED_TOP = None
def los_th(eye,thmax):
    """largest theta (<= thmax, 5 deg steps) with the moving FINGERTIP TOP EDGE visible (no other body in front,
    own finger only near the tip), continuous from 0; -1 if the closed pinch (fixed tip top, gap) is hidden.
    v2 (2026-12-11): v1 used the tip-end vertex at mid-height, which a low camera sees through its own finger."""
    global FIXED_TOP
    if FIXED_TOP is None: FIXED_TOP = _top(SC["wrist"], FIXED)
    j0=jaw(0)
    if not visible(eye,FIXED_TOP,SC["wrist"],[SC["servo"],j0]) or not visible(eye,GAP,None,[SCN,j0]) \
       or not visible(eye,_top(j0,tip(0)),j0,[SCN]): return -1
    best=0
    for t in range(5,int(thmax)+1,5):
        jt=jaw(t)
        if not visible(eye,_top(jt,tip(t)),jt,[SCN]): break
        best=t
    if best==int(thmax)//5*5: best=thmax
    return best

D,U,R,P=orients(np.arange(0,91,5),np.arange(0,81,5),np.arange(-30,31,10))
def work(lens):
    lens=np.array(lens,float); out=[]
    for lower in (True,False):
        th,v,h=batch(lens,D,U,R,lower=lower)
        order=np.argsort(-th); tried=0; best=None
        for i in order:
            if th[i]<0 or tried>=60: break
            if best and th[i]<=best["th"]: break
            tried+=1
            if (cambox(lens,D[i],U[i],R[i])^K).volume()>0.5: continue
            eye=lens-9.0*R[i]
            t2=los_th(eye,th[i])
            if t2<0: continue
            cand=dict(lens=lens.tolist(),lower=lower,th=float(min(th[i],t2)),th_geom=float(th[i]),pose=P[i].tolist(),v=v[i].round(2).tolist(),h=h[i].round(2).tolist())
            if best is None or cand["th"]>best["th"]: best=cand
        if best: out.append(best)
    return out
if __name__=="__main__":
    grid=[(x,y,z) for x in range(-30,81,10) for y in range(-40,31,10) for z in range(10,91,10)]
    with mp.Pool(16,initializer=init) as pool: res=sum(pool.map(work,grid,chunksize=4),[])
    json.dump(res,open("csearch.json","w"))
    print(len(res),"feasible position results")

def work_pos(lens):
    return list(lens), work(lens)
