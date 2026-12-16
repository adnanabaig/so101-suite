import numpy as np, itertools, sys
from math import radians
H=np.load("hinge.npz"); HUB=H["p"][:2]
TIP0=np.array([9.74,81.57,-24.4]); FIXED=np.array([-7.96,81.045,-24.2])
TH=np.tan(radians(87/2)); TV=np.tan(radians(58/2)); MG=0.05
def tip(th):
    a=np.radians(-th); c,s=np.cos(a),np.sin(a); q=TIP0[:2]-HUB
    return np.array([HUB[0]+c*q[0]-s*q[1],HUB[1]+s*q[0]+c*q[1],TIP0[2]])
ANG=np.arange(0,136,1.0); MOV=np.array([tip(a) for a in ANG])
assert np.allclose(tip(100),[103.42,-2.91,-24.4],atol=0.1), tip(100)
GAP=(TIP0+FIXED)/2
def orient(yaw,tilt,roll):
    t,ps,ro=map(np.radians,(tilt,yaw,roll))
    d=np.array([0,np.cos(t),-np.sin(t)]); u=np.array([0,np.sin(t),np.cos(t)]); r=np.array([1.,0,0])
    r,u=np.cos(ro)*r-np.sin(ro)*u, np.sin(ro)*r+np.cos(ro)*u
    Rz=np.array([[np.cos(ps),np.sin(ps),0],[-np.sin(ps),np.cos(ps),0],[0,0,1]])
    return Rz@d,Rz@u,Rz@r
def proj(eye,d,u,r,P):
    q=P-eye; z=q@d; v=0.5-0.5*(q@u)/z/TV; h=(q@r)/z/TH
    m=np.minimum(np.minimum(v,1-v),1-np.abs(h)); m[z<=0]=-1
    return v,h,z,m
def evaluate(lens,yaw,tilt,roll,imager=-9.0):
    d,u,r=orient(yaw,tilt,roll); eye=np.asarray(lens,float)+imager*r
    v,h,z,m=proj(eye,d,u,r,np.vstack([FIXED,TIP0,GAP]))
    vm,hm,zm,mm=proj(eye,d,u,r,MOV)
    ok=(mm>=MG)
    thmax=ANG[np.argmin(ok)-1] if not ok.all() else ANG[-1]
    if not ok[0]: thmax=-1
    # fixed tip must remain in frame while open (it does not move) - already checked at closed
    return dict(v=v,h=h,z=z,m=m,thmax=thmax)
if __name__=="__main__":
    print("tip at 96%~128deg", np.round(tip(128),1))
