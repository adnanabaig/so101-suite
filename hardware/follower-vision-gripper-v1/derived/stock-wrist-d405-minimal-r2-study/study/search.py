import numpy as np, itertools, json
from study import *
def orients(yaws,tilts,rolls):
    O=[];P=[]
    for y,t,ro in itertools.product(yaws,tilts,rolls):
        O.append(orient(y,t,ro)); P.append((y,t,ro))
    O=np.array(O); return O[:,0],O[:,1],O[:,2],np.array(P)
def batch(lens,D,U,R,img=-9.0,lower=True):
    eye=lens[None,:]+img*R            # (n,3)
    pts=np.vstack([FIXED,TIP0,GAP,MOV])  # (k,3)
    q=pts[None,:,:]-eye[:,None,:]
    z=np.einsum('nkj,nj->nk',q,D); v=0.5-0.5*np.einsum('nkj,nj->nk',q,U)/z/TV; h=np.einsum('nkj,nj->nk',q,R)/z/TH
    m=np.minimum(np.minimum(v,1-v),1-np.abs(h)); m[z<=0]=-1
    rng=np.linalg.norm(q[:,:3],axis=2)
    closed=(m[:,:3]>=MG).all(1)&(rng.min(1)>=70)
    if lower: closed&=(v[:,:3]>=0.667).all(1)&(v[:,:3]<=0.95).all(1)
    okm=m[:,3:]>=MG
    first_bad=np.where(okm.all(1),len(ANG),np.argmin(okm,axis=1))
    th=np.where(closed&(first_bad>0),ANG[np.maximum(first_bad-1,0)],-1)
    th=np.where(okm.all(1)&closed,ANG[-1],th)
    return th,v[:,:3],h[:,:3]
if __name__=="__main__":
    import sys
    D,U,R,P=orients(np.arange(0,91,5),np.arange(0,81,5),np.arange(-30,31,10))
    res=[]
    for X in np.arange(-20,81,10):
      for Y in np.arange(-60,21,10):
        for Z in np.arange(10,121,10):
          lens=np.array([X,Y,Z],float)
          for lower in (True,False):
            th,v,h=batch(lens,D,U,R,lower=lower)
            i=int(np.argmax(th))
            if th[i]>=0: res.append(dict(lens=[int(X),int(Y),int(Z)],lower=lower,th=float(th[i]),pose=P[i].tolist(),v=v[i].round(2).tolist(),h=h[i].round(2).tolist()))
    json.dump(res,open("search.json","w"))
    for lower in (True,False):
        rs=[r for r in res if r["lower"]==lower]
        print("lower-third" if lower else "in-frame only", "best overall", max(rs,key=lambda r:r["th"]))
        # min height Z needed to reach each angle
        for A in (60,80,90,100,110,120,128,135):
            c=[r for r in rs if r["th"]>=A]
            if c:
                b=min(c,key=lambda r:(np.hypot(r["lens"][0],r["lens"][1]+84.5)+0*r["lens"][2], r["lens"][2]))
                bz=min(c,key=lambda r:r["lens"][2])
                print(f"  >= {A}: n={len(c)}; min wrist-flex lever {b}; lowest Z {bz['lens']} {bz['pose']}")
            else: print(f"  >= {A}: none")
