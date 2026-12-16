"""Overhang support coverage: for downward faces needing support (normal z < -cos(thr)),
sample points on them; mark supported if support extrusion exists within xy 1.2 mm and 0-1.0 mm below."""
import sys, os, zipfile, io
BASE_OBJ=io.BytesIO(zipfile.ZipFile(os.environ.get('BASE_3MF', os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../../../../so101_workspace/parts/D405_Rear_Screw_Mount_X2D_PETG.3mf'))).read('3D/Objects/object_1.model'))
import sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, trimesh
from scipy.spatial import cKDTree
from gsup import *
import xml.etree.ElementTree as ET
ns='{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'
root=ET.parse(BASE_OBJ).getroot()
obj=root.find(f'.//{ns}object')
V=np.array([[float(v.get(a)) for a in 'xyz'] for v in obj.iter(ns+'vertex')])+[39.1403923,-0.62857151,22.7456608]+[99.10959,128.63265,0]
F=np.array([[int(t.get(k)) for k in ('v1','v2','v3')] for t in obj.iter(ns+'triangle')])
mesh=trimesh.Trimesh(V,F,process=False)
thr=float(sys.argv[2]) if len(sys.argv)>2 else 25
need=(mesh.face_normals[:,2]< -np.cos(np.radians(thr)))&(mesh.triangles_center[:,2]>0.3)
sub=mesh.submesh([np.where(need)[0]],append=True)
pts,fi=trimesh.sample.sample_surface_even(sub,4000,radius=0.4) if sub.area>0 else (np.zeros((0,3)),[])
S=sample(read(sys.argv[1])); sup=S.get('Support',np.zeros((0,3)))
tree=cKDTree(sup[:,:2])
ok=np.zeros(len(pts),bool)
for i,p in enumerate(pts):
    idx=tree.query_ball_point(p[:2],1.2)
    if idx:
        dz=p[2]-sup[idx,2]; ok[i]=np.any((dz>-0.05)&(dz<1.0))
P=bed_to_inst(pts)
print(f'overhang area needing support {sub.area:.1f} mm2, samples {len(pts)}, supported {ok.mean()*100:.1f}%')
# cluster unsupported by installed coordinates
un=P[~ok]; 
if len(un):
    from scipy.cluster.hierarchy import fcluster, linkage
    lab=fcluster(linkage(un,'single'),2.0,'distance') if len(un)>1 else np.array([1])
    for c in np.unique(lab):
        q=un[lab==c]; b=pts[~ok][lab==c]
        if len(q)<4: continue
        print(f'  unsupported cluster n={len(q):4d} inst x[{q[:,0].min():.1f},{q[:,0].max():.1f}] y[{q[:,1].min():.1f},{q[:,1].max():.1f}] z[{q[:,2].min():.1f},{q[:,2].max():.1f}]  bedZ[{b[:,2].min():.1f},{b[:,2].max():.1f}]')
np.save(sys.argv[1]+'.cov.npy',np.c_[pts,ok])
