from runpy import run_path
import numpy as np
R3D="/home/adnan/so101-suite/hardware/follower-vision-gripper-v1/derived/stock-wrist-d405-r3-two-part"
SC=run_path(R3D+"/scene_frame.py")["load"]()
a,b=SC["jaw_+0"],SC["jaw_+100"]
print(len(a.vertices),len(b.vertices))
A,B=a.vertices,b.vertices
ca,cb=A.mean(0),B.mean(0)
U,S,Vt=np.linalg.svd((A-ca).T@(B-cb)); R=(U@Vt).T
if np.linalg.det(R)<0: print("refl")
res=np.linalg.norm((A-ca)@R.T+cb-B,axis=1).max(); print("rigid res",res)
w,v=np.linalg.eig(R); ax=np.real(v[:,np.argmin(abs(w-1))]); ang=np.degrees(np.arccos((np.trace(R)-1)/2))
print("axis",ax,"angle",ang)
t=cb-R@ca
p=np.linalg.lstsq(np.eye(3)-R,t,rcond=None)[0]; print("point on axis",p)
# tip def as in verify
def tip(m):
    v=m.vertices; return v[np.argmax(np.hypot(v[:,0]-20.0,v[:,1]+5.0))]
for k in ["jaw_-10","jaw_+0","jaw_+40","jaw_+100"]: print(k,np.round(tip(SC[k]),2), np.round(SC[k].bounds,1).tolist())
fixed=SC["wrist"].vertices[SC["wrist"].vertices[:,1].argmax()]; print("fixed tip",fixed)
np.savez("hinge.npz",ax=ax,p=p)
