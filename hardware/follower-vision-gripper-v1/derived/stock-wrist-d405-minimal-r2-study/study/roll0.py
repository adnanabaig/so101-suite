import os
for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","TBB_NUM_THREADS"): os.environ[k]="1"
import numpy as np, json, multiprocessing as mp
import balanced as B
from search import orients
B.D,B.U,B.R,B.P=orients(np.arange(0,55,1.25),np.arange(20,42.6,1.25),[0.0])
if __name__=="__main__":
    grid=[(x,y,z) for x in range(-5,26,5) for y in range(-25,16,5) for z in range(20,61,5)]
    with mp.Pool(6,initializer=B.init) as pool, open("roll0_v2.jsonl","w") as f:
        for n,r in enumerate(pool.imap_unordered(B.work,grid),1):
            if r: f.write(json.dumps(r)+"\n"); f.flush()
            if n%40==0: print(n,"/",len(grid),flush=True)
