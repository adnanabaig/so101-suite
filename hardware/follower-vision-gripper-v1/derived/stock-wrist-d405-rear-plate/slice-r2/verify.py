import os
import sys, types; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
sys.modules.setdefault('mujoco', types.ModuleType('mujoco'))
from runpy import run_path
import numpy as np, trimesh
from gsup import *
B = run_path('/home/adnan/so101-suite/hardware/follower-vision-gripper-v1/derived/stock-wrist-d405-rear-plate/build_plate.py', run_name='probe')
m=B['m']; cf=B['camera_frame']; ac=B['axial_cylinder']
S=sample(read(sys.argv[1]))
sup=S['Support']; Psup=bed_to_inst(sup)
allpts=np.vstack(list(S.values())); feats=np.concatenate([[k]*len(v) for k,v in S.items()]); Pall=bed_to_inst(allpts)
print('features', {k:len(v) for k,v in S.items()})
for y in (-4.05,4.05):
    r=np.hypot(Psup[:,0],Psup[:,1]-y); sel=(Psup[:,2]>-8)&(Psup[:,2]<70)
    print(f'[driver y={y:+.2f}] support min distance to axis (inst z -8..70): {r[sel].min():.2f} mm; count r<4.1: {(r[sel]<4.1).sum()}')
    ra=np.hypot(Pall[:,0],Pall[:,1]-y); inside=(ra<2.9)&(Pall[:,2]>-0.5)&(Pall[:,2]<70)
    print(f'   any extrusion (any feature) within r<2.9 of axis: {inside.sum()}  features {sorted(set(feats[inside]))}')
    for f in ('Overhang wall','Bridge'):
        if f in S:
            Q=bed_to_inst(S[f]); rr=np.hypot(Q[:,0],Q[:,1]-y); s2=rr<4.6
            if s2.any(): print(f'   {f} within r<4.6: n={s2.sum()} bedZ {S[f][s2,2].min():.1f}-{S[f][s2,2].max():.1f} inst z {Q[s2,2].min():.1f}-{Q[s2,2].max():.1f} min r {rr[s2].min():.2f}')
# camera slots + rear driver/head paths, in installed frame via camera_frame
for y in B['SCREW_Y']:
    vol=cf(B['screw_slot'](y)+ac(y,B['SCREW_ROW_Z'],3.3,B['PLATE_BACK']+0.02,40))
    tm=B['as_mesh'](vol)
    print(f'[camera slot y={y:+.0f}] support pts inside slot/head path: {tm.contains(Psup).sum()}; other extrusion inside: {tm.contains(Pall).sum()}')
# wrist head recess / shank bore region below seat
for y in (-4.05,4.05):
    r=np.hypot(Psup[:,0],Psup[:,1]-y); sel=(Psup[:,2]<0.5)&(r<3.5)
    print(f'[wrist head/shank y={y:+.2f}] support pts r<3.5 below z=0.5: {sel.sum()}')
