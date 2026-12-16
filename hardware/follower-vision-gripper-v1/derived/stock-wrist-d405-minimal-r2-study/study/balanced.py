import os
for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","TBB_NUM_THREADS"): os.environ[k]="1"
import numpy as np, json, itertools, multiprocessing as mp
from study import *
from search import orients
import csearch as C
from keepout import load_raw
import manifold3d as mf
# framing requirement (operator): pinch (fixed tip, moving tip, gap) in the lower third, near the centre;
# table ahead: tilt <= 40 deg and the image top above the horizon line of the wrist face; roll |r|<=10
HMAX=float(os.environ.get("HMAX","0.45"))
D,U,R,P=orients(np.arange(0,61,2.5),np.arange(15,41,2.5),np.arange(-10,11,5))
def geo(lens):
    eye=lens[None,:]-9.0*R
    pts=np.vstack([FIXED,TIP0,GAP,MOV]); q=pts[None]-eye[:,None]
    z=np.einsum('nkj,nj->nk',q,D); v=0.5-0.5*np.einsum('nkj,nj->nk',q,U)/z/TV; h=np.einsum('nkj,nj->nk',q,R)/z/TH
    m=np.minimum(np.minimum(v,1-v),1-np.abs(h)); m[z<=0]=-1
    rng=np.linalg.norm(q[:,:3],axis=2)
    ok=(m[:,:3]>=MG).all(1)&(rng.min(1)>=70)&(v[:,:3]>=0.667).all(1)&(v[:,:3]<=0.85).all(1)&(np.abs(h[:,2])<=HMAX)
    okm=m[:,3:]>=MG
    fb=np.where(okm.all(1),len(ANG),np.argmin(okm,1))
    th=np.where(ok&(fb>0),ANG[np.maximum(fb-1,0)],-1.0)
    return th,v[:,:3],h[:,:3]
def init():
    C.init(); C.K=C.K ^ mf.Manifold.cube([220,190,200],True).translate([25,-5,50])
def work(lens):
    lens=np.array(lens,float); th,v,h=geo(lens); best=None
    for n,i in enumerate(np.argsort(-th)):
        if th[i]<0 or n>=40 or (best and th[i]<=best["th"]): break
        if (C.cambox(lens,D[i],U[i],R[i])^C.K).volume()>0.5: continue
        t2=C.los_th(lens-9.0*R[i],th[i])
        if t2<0: continue
        c=dict(lens=lens.tolist(),th=float(min(th[i],t2)),th_geom=float(th[i]),pose=P[i].tolist(),v=v[i].round(2).tolist(),h=h[i].round(2).tolist())
        if best is None or c["th"]>best["th"]: best=c
    return best
if __name__=="__main__":
    grid=[(x,y,z) for x in range(-10,41,5) for y in range(-25,16,5) for z in range(20,51,5)]
    out=f"balanced_h{HMAX}.jsonl"
    with mp.Pool(6,initializer=init) as pool, open(out,"w") as f:
        for n,r in enumerate(pool.imap_unordered(work,grid),1):
            if r: f.write(json.dumps(r)+"\n"); f.flush()
            if n%50==0: print(n,"/",len(grid),flush=True)
