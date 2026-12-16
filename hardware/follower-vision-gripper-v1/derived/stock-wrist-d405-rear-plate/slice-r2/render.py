import sys, os, zipfile, io
BASE_OBJ=io.BytesIO(zipfile.ZipFile(os.environ.get('BASE_3MF', os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../../../../so101_workspace/parts/D405_Rear_Screw_Mount_X2D_PETG.3mf'))).read('3D/Objects/object_1.model'))
import sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, trimesh, xml.etree.ElementTree as ET, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from gsup import *
W=os.environ.get('SLICE_DIR','.')+'/'; OUT=sys.argv[1]
ns='{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'
obj=ET.parse(BASE_OBJ).getroot().find(f'.//{ns}object')
V=np.array([[float(v.get(a)) for a in 'xyz'] for v in obj.iter(ns+'vertex')])+[39.1403923,-0.62857151,22.7456608]+[99.10959,128.63265,0]
F=np.array([[int(t.get(k)) for k in ('v1','v2','v3')] for t in obj.iter(ns+'triangle')])
mesh=trimesh.Trimesh(V,F,process=False)
def inst_to_bed(p): return (p@RP.T+[0,0,DZ])@RB.T+OFF
def cyl_section(y,rad,zb):
    # driver cylinder (installed axis x=0,y, along z) intersected with bed plane zb
    a=np.linspace(0,2*np.pi,200); out=[]
    o=inst_to_bed(np.array([[0,y,0.]]))[0]; d=inst_to_bed(np.array([[0,y,1.]]))[0]-o
    u=inst_to_bed(np.array([[1,y,0.]]))[0]-o; v=inst_to_bed(np.array([[0,y+1,0.]]))[0]-o
    pts=[]
    for t in a:
        base=o+rad*(np.cos(t)*u+np.sin(t)*v); s=(zb-base[2])/d[2]; pts.append(base+s*d)
    return np.array(pts)
COL={'Support':'red','Outer wall':'#444','Inner wall':'#999','Bridge':'orange','Overhang wall':'magenta','Bottom surface':'#6a6','Top surface':'#6a6'}
def layer(ax,S,zb,xl,yl,title,axes=(-4.05,4.05),slots=False):
    for f,P in S.items():
        s=np.abs(P[:,2]-zb)<0.01
        if s.any(): ax.plot(P[s,0],P[s,1],',',color=COL.get(f,'#bbb'),ms=1)
    sec=mesh.section([0,0,1],[0,0,zb-0.1])
    if sec is not None:
        for e in sec.discrete: ax.plot(e[:,0],e[:,1],'k-',lw=0.4)
    for y in axes:
        c=cyl_section(y,3.1,zb); ax.plot(c[:,0],c[:,1],'b--',lw=0.8)
    ax.set_xlim(*xl); ax.set_ylim(*yl); ax.set_aspect('equal'); ax.set_title(title,fontsize=7); ax.tick_params(labelsize=5)
base=sample(read(W+'baseline_reslice.3mf')); new=sample(read(W+sys.argv[2]))
# 1) passage layers
Z=[1.0,4.0,8.0,10.0,13.0,16.0,18.0]
fig,axs=plt.subplots(2,len(Z),figsize=(3*len(Z),6.5))
for j,zb in enumerate(Z):
    o=cyl_section(-4.05,0,zb).mean(0); o2=cyl_section(4.05,0,zb).mean(0); c=(o+o2)/2
    xl=(c[0]-14,c[0]+14); yl=(c[1]-12,c[1]+12)
    layer(axs[0,j],base,zb+0.0,xl,yl,f'BASELINE r1  bed Z {zb:.1f}')
    layer(axs[1,j],new,zb,xl,yl,f'R2  bed Z {zb:.1f}')
fig.suptitle('Wrist-driver passages: blue dashed = Ø6.2 driver envelope at layer plane (Y=-4.05 lower, Y=+4.05 upper); red = support; black = model section',fontsize=9)
fig.tight_layout(); fig.savefig(OUT+'_passages.png',dpi=130); plt.close(fig)
# 2) screw seats: first layers (camera screw head bearing face) and wrist seat layers
fig,axs=plt.subplots(1,4,figsize=(16,4.5))
for ax,zb in zip(axs[:2],(0.2,0.4)):
    layer(ax,new,zb,(98,180),(106,150),f'R2 bed Z {zb} (rear plate, camera screw head face)',axes=())
for ax,zb in zip(axs[2:],(29.0,31.0)):
    layer(ax,new,zb,(100,135),(115,145),f'R2 bed Z {zb} (wrist screw seats)',axes=(-4.05,4.05))
fig.tight_layout(); fig.savefig(OUT+'_seats.png',dpi=130); plt.close(fig)
# 3) side projection in installed frame
fig,axs=plt.subplots(1,2,figsize=(11,5),sharey=True)
for ax,S,t in ((axs[0],base,'BASELINE r1'),(axs[1],new,'R2 support-safe')):
    P=bed_to_inst(S['Support']); ax.plot(P[:,0],P[:,2],',',color='red')
    M=mesh.vertices; Mi=bed_to_inst(M); ax.plot(Mi[:,0],Mi[:,2],',',color='#aaa')
    ax.axvspan(-3.1,3.1,color='b',alpha=0.15)
    ax.set_title(f'{t}: support (red) in installed X-Z; blue = both driver envelopes (x=0, r=3.1; axes at y=+-4.05)',fontsize=8); ax.set_xlabel('installed X mm (driver axes at X=0)'); ax.set_ylabel('installed Z mm')
fig.tight_layout(); fig.savefig(OUT+'_projection.png',dpi=130); plt.close(fig)
print('ok')
