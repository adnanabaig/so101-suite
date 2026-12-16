import numpy as np, mujoco
R3D="/home/adnan/so101-suite/hardware/follower-vision-gripper-v1/derived/stock-wrist-d405-r3-two-part"
XML="/home/adnan/so101-suite/src/so101/simulation/assets/robotstudio_so101/so101.xml"
S2N=np.load(R3D+"/scene/sim_to_native.npy")
HOLE_MID_X, HOLE_Z, FACE_Y = (-5.00 + 3.12) / 2, 24.33, -24.2
N2R = np.array([[1,0,0,-HOLE_MID_X],[0,0,1,-HOLE_Z],[0,-1,0,FACE_Y],[0,0,0,1.0]])
G2I = np.array([[0,0,1000,23.4085],[1000,0,0,-4.051],[0,1000,0,-28.4],[0,0,0,1.0]])
G2R = N2R@S2N@G2I
m=mujoco.MjModel.from_xml_path(XML); d=mujoco.MjData(m); mujoco.mj_forward(m,d)
gid=m.body("gripper").id
Wg=np.eye(4); Wg[:3,:3]=d.xmat[gid].reshape(3,3); Wg[:3,3]=d.xpos[gid]
W2R=G2R@np.linalg.inv(Wg)   # world(m) -> R3(mm)
out={}
for j in ["shoulder_pan","shoulder_lift","elbow_flex","wrist_flex","wrist_roll","gripper"]:
    jid=m.joint(j).id
    p=W2R@np.r_[d.xanchor[jid],1]; a=W2R[:3,:3]@d.xaxis[jid]; a/=np.linalg.norm(a)
    out[j]=(p[:3],a); print(j,np.round(p[:3],1),np.round(a,3))
g=W2R[:3,:3]@np.array([0,0,-1.0]); print("gravity dir in R3 at qpos0",np.round(g/np.linalg.norm(g),3))
np.savez("joints.npz",**{k+"_p":v[0] for k,v in out.items()},**{k+"_a":v[1] for k,v in out.items()},g=g/np.linalg.norm(g))
