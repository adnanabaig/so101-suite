import os
import sys, types; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
sys.modules.setdefault('mujoco', types.ModuleType('mujoco'))
from runpy import run_path
import numpy as np, trimesh
from gsup import *
B=run_path('/home/adnan/so101-suite/hardware/follower-vision-gripper-v1/derived/stock-wrist-d405-rear-plate/build_plate.py', run_name='probe')
S=sample(read(sys.argv[1]))
def inst_to_bed(p): return (p@RP.T+[0,0,DZ])@RB.T+OFF
for y in B['SCREW_Y']:
    slot=B['as_mesh'](B['camera_frame'](B['screw_slot'](y)))
    slot.vertices=inst_to_bed(slot.vertices)
    for zb in (0.2,0.4,1.0,4.8):
        sec=slot.section([0,0,1],[0,0,zb-0.1]).discrete[0]
        c=sec.mean(0)[:2]
        pts=np.vstack([P[np.abs(P[:,2]-zb)<0.01] for P in S.values()])
        d=np.hypot(pts[:,0]-c[0],pts[:,1]-c[1]); near=pts[d<6]
        # signed: distance from extrusion centerline to slot outline polygon
        from shapely.geometry import Polygon, Point
        poly=Polygon(sec[:,:2]); inside=sum(poly.contains(Point(p[:2])) for p in near)
        mind=min(poly.exterior.distance(Point(p[:2])) for p in near)
        print(f'slot y={y:+.0f} bedZ {zb}: nominal opening {poly.bounds[2]-poly.bounds[0]:.2f}x{poly.bounds[3]-poly.bounds[1]:.2f} (bed XY bbox); extrusion centerlines inside nominal opening: {inside}; nearest centerline to nominal edge {mind:.3f} mm')
