import os
import sys; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from scipy.spatial import cKDTree
from gsup import bed_to_inst
a=np.load(sys.argv[1]); b=np.load(sys.argv[2])
t=cKDTree(b[:,:3]); d,i=t.query(a[:,:3])
okb=b[i,3]>0
lost=(a[:,3]>0)&~okb&(d<0.5)
gain=(a[:,3]==0)&okb&(d<0.5)
for name,mask in (('LOST',lost),('GAINED',gain)):
    pts=a[mask,:3]; P=bed_to_inst(pts); print(name,len(pts))
    if len(pts)>1:
        from scipy.cluster.hierarchy import fcluster, linkage
        lab=fcluster(linkage(P,'single'),2.0,'distance')
        for c in np.unique(lab):
            q=P[lab==c]; z=pts[lab==c]
            print(f'  n={len(q):3d} inst x[{q[:,0].min():.1f},{q[:,0].max():.1f}] y[{q[:,1].min():.1f},{q[:,1].max():.1f}] z[{q[:,2].min():.1f},{q[:,2].max():.1f}] bedZ[{z[:,2].min():.1f},{z[:,2].max():.1f}]')
