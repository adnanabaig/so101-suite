"""Copy the reviewed slice project and add support-blocker cylinders along both wrist-driver axes.
Usage: make3mf.py SRC.3mf OUT.3mf RADIUS Z0 Z1"""
import sys, zipfile, re, uuid
import numpy as np
import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gsup import R, RB, RP, DZ, OFF
src,out=sys.argv[1],sys.argv[2]; RAD=float(sys.argv[3]); Z0=float(sys.argv[4]); Z1=float(sys.argv[5])
import json
OVR=json.loads(sys.argv[6]) if len(sys.argv)>6 else {}
ITEM=np.array([99.10959,128.63265,0.0])
def inst_to_bed(p): return (p@RP.T+[0,0,DZ])@RB.T+OFF
def cyl(y,n=48):
    a=np.linspace(0,2*np.pi,n,endpoint=False)
    ring=np.c_[RAD*np.cos(a),y+RAD*np.sin(a)]
    V=np.vstack([np.c_[ring,np.full(n,Z0)],np.c_[ring,np.full(n,Z1)],[[0,y,Z0],[0,y,Z1]]])
    F=[]
    for i in range(n):
        j=(i+1)%n
        F+= [(i,j,n+j),(i,n+j,n+i),(2*n,j,i),(2*n+1,n+i,n+j)]
    return inst_to_bed(V)-ITEM, F
def mesh_xml(oid,V,F):
    vs=''.join(f'     <vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>\n' for x,y,z in V)
    ts=''.join(f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>\n' for a,b,c in F)
    return (f'  <object id="{oid}" p:UUID="{uuid.uuid4()}" type="model">\n   <mesh>\n    <vertices>\n{vs}    </vertices>\n'
            f'    <triangles>\n{ts}    </triangles>\n   </mesh>\n  </object>\n')
zin=zipfile.ZipFile(src); files={n:zin.read(n) for n in zin.namelist()}
obj=files['3D/Objects/object_1.model'].decode()
model=files['3D/3dmodel.model'].decode()
cfg=files['Metadata/model_settings.config'].decode()
add_obj=''; add_comp=''; add_part=''
AX=[(-4.05,'blocker_driver_Yneg4p05'),(4.05,'blocker_driver_Ypos4p05')]
import os
if os.environ.get('ONLY'): AX=[a for a in AX if a[0]==float(os.environ['ONLY'])]
for k,(y,name) in enumerate(AX):
    oid=3+k; V,F=cyl(y)
    add_obj+=mesh_xml(oid,V,F)
    add_comp+=f'    <component p:path="/3D/Objects/object_1.model" objectid="{oid}" p:UUID="{uuid.uuid4()}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
    add_part+=(f'    <part id="{oid}" subtype="support_blocker">\n      <metadata key="name" value="{name}"/>\n'
               f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
               f'      <mesh_stat face_count="{len(F)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n    </part>\n')
obj=obj.replace(' </resources>', add_obj+' </resources>',1)
model=model.replace('   </components>', add_comp+'   </components>',1)
cfg=cfg.replace('    </part>\n  </object>','    </part>\n'+add_part+'  </object>',1)
files['3D/Objects/object_1.model']=obj.encode(); files['3D/3dmodel.model']=model.encode(); files['Metadata/model_settings.config']=cfg.encode()
ps=json.loads(files['Metadata/project_settings.config']); ps.update(OVR); files['Metadata/project_settings.config']=json.dumps(ps,indent=4).encode()
# drop stale sliced outputs so the CLI regenerates them
for n in list(files):
    if n.startswith('Metadata/plate_1.gcode') or n in ('Metadata/slice_info.config',): pass
with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
    for n,b in files.items(): z.writestr(n,b)
print('wrote',out)
