import numpy as np, trimesh, manifold3d as mf
from runpy import run_path
from study import HUB
R3D="/home/adnan/so101-suite/hardware/follower-vision-gripper-v1/derived/stock-wrist-d405-r3-two-part"
SC=run_path(R3D+"/scene_frame.py")["load"]()
def man(mesh):
    mesh=mesh.copy(); mesh.merge_vertices()
    mm=mf.Manifold(mf.Mesh(vert_properties=np.asarray(mesh.vertices,np.float32),tri_verts=np.asarray(mesh.faces,np.uint32)))
    if mm.status()!=mf.Error.NoError or mm.volume()<=0: mm=man(mesh.convex_hull)
    return mm
def jaw(th):
    m=SC["jaw_+0"].copy()
    T=trimesh.transformations.rotation_matrix(np.radians(-th),[0,0,1],[HUB[0],HUB[1],0]); m.apply_transform(T); return m

def save_raw(m,path):
    mm=m.to_mesh(); np.savez(path,v=np.asarray(mm.vert_properties[:,:3]),f=np.asarray(mm.tri_verts))
def load_raw(path):
    z=np.load(path); return mf.Manifold(mf.Mesh(vert_properties=z["v"].astype(np.float32),tri_verts=z["f"].astype(np.uint32)))

if __name__=="__main__":
    assert np.abs(jaw(100).vertices-SC["jaw_+100"].vertices).max()<0.05
    parts={"wrist":man(SC["wrist"]),"servo":man(SC["servo"])}
    jaws=[man(jaw(t)) for t in range(-10,136,5)]
    d=np.load(R3D+"/scene/arm_sweep.npz")
    arm=[]
    for b in ("wrist","lower_arm"):
        L=man(trimesh.load(R3D+f"/scene/link_{b}.stl"))
        arm+= [L.transform(np.linalg.inv(d[b][i])[:3,:4].tolist()) for i in range(len(d["poses"]))]
    # stock-mount-colliding poses are physically excluded only by the stock mount; keep all poses (conservative)
    J=mf.Manifold.batch_boolean(jaws,mf.OpType.Add)
    A=mf.Manifold.batch_boolean(arm,mf.OpType.Add)
    K=mf.Manifold.batch_boolean([parts["wrist"],parts["servo"],J,A],mf.OpType.Add)
    for nm,m in (("jaws",J),("arm",A),("all",K)):
        save_raw(m,f"keep_{nm}.npz"); mm=m.to_mesh(); t=trimesh.Trimesh(mm.vert_properties[:,:3],mm.tri_verts); t.export(f"keep_{nm}.stl"); print(nm,t.bounds.round(0).tolist(),t.is_watertight)
