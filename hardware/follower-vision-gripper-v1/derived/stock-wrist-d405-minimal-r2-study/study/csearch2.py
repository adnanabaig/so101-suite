"""Checkpointed, low-impact version of csearch.py. Run:
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 TBB_NUM_THREADS=1 nice -n 19 python csearch2.py STEP WORKERS"""
import os, sys, json
for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","TBB_NUM_THREADS"): os.environ.setdefault(k,"1")
import numpy as np, multiprocessing as mp, manifold3d as mf
import csearch as C
from keepout import load_raw
def init():
    C.init()
    # crop keep-out to the lens search region + camera reach (booleans get much cheaper)
    C.K=C.K ^ mf.Manifold.cube([220,190,200],True).translate([25,-5,50])
if __name__=="__main__":
    step=int(sys.argv[1]) if len(sys.argv)>1 else 20; nw=int(sys.argv[2]) if len(sys.argv)>2 else 6
    out=f"csearch2_{step}.jsonl"
    done=set()
    if os.path.exists(out):
        for l in open(out): done.add(tuple(json.loads(l)["pos"]))
    grid=[(x,y,z) for x in range(-30,81,step) for y in range(-40,31,step) for z in range(10,91,step) if (x,y,z) not in done]
    print(len(grid),"positions to do;",len(done),"done", flush=True)
    with mp.Pool(nw,initializer=init) as pool, open(out,"a") as f:
        for n,(pos,res) in enumerate(pool.imap_unordered(C.work_pos, grid),1):
            f.write(json.dumps(dict(pos=pos,res=res))+"\n"); f.flush()
            if n%10==0: print(n,"/",len(grid),flush=True)
