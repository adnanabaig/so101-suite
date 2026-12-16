import sys, os, zipfile, io
BASE_OBJ=io.BytesIO(zipfile.ZipFile(os.environ.get('BASE_3MF', os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../../../../so101_workspace/parts/D405_Rear_Screw_Mount_X2D_PETG.3mf'))).read('3D/Objects/object_1.model'))
import sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, trimesh, xml.etree.ElementTree as ET
from gsup import bed_to_inst
ns='{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'
obj=ET.parse(BASE_OBJ).getroot().find(f'.//{ns}object')
V=np.array([[float(v.get(a)) for a in 'xyz'] for v in obj.iter(ns+'vertex')])+[39.1403923,-0.62857151,22.7456608]+[99.10959,128.63265,0]
F=np.array([[int(t.get(k)) for k in ('v1','v2','v3')] for t in obj.iter(ns+'triangle')])
mesh=trimesh.Trimesh(V,F,process=False)
C=mesh.triangles_center; P=bed_to_inst(C); n=mesh.face_normals
ang=np.degrees(np.arcsin(np.clip(-n[:,2],-1,1)))  # degrees the face points downward from vertical wall (90=flat ceiling)
for y,(z0,z1) in ((4.05,(15,30)),(-4.05,(20,32))):
    r=np.hypot(P[:,0],P[:,1]-y); sel=(r<6.5)&(P[:,2]>z0)&(P[:,2]<z1)&(n[:,2]<-0.05)&(C[:,2]>0.3)
    A=mesh.area_faces[sel]
    print(f'y={y:+.2f}: downward faces near mouth area {A.sum():.1f} mm2; overhang-from-vertical max {ang[sel].max():.1f} deg; area >45deg-from-vertical {A[ang[sel]>45].sum():.2f} mm2; >65deg {A[ang[sel]>65].sum():.2f} mm2; bedZ {C[sel,2].min():.1f}-{C[sel,2].max():.1f}')
    big=sel&(ang>45)
    for i in np.where(big)[0][:12]: print(f'    face inst {P[i].round(1)} bedZ {C[i,2]:.1f} area {mesh.area_faces[i]:.2f} ang {ang[i]:.0f} r {r[i]:.2f}')
