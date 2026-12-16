"""Parse Bambu G-code, sample extrusion by feature, map support into installed part frame,
and measure clearance to the two wrist-driver axes (installed x=0, y=+-4.05, along +z)."""
import sys, re, math, json, zipfile, io
import numpy as np
def R(axis,deg):
    a=np.radians(deg);c,s=np.cos(a),np.sin(a)
    return {'z':np.array([[c,-s,0],[s,c,0],[0,0,1]]),'y':np.array([[c,0,s],[0,1,0],[-s,0,c]])}[axis]
DZ=13.161607587837805
RB=R('y',90)@R('z',20); RP=R('y',41)
import os
OFF=np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),'off_inst.npy'))
def bed_to_inst(q, off=OFF):
    p=(q-off)@RB      # inverse of q=p@RB.T+off
    p=p-[0,0,DZ]
    return p@RP
def read(path):
    if path.endswith('.3mf'):
        z=zipfile.ZipFile(path); return z.read('Metadata/plate_1.gcode').decode()
    return open(path).read()
def sample(text, step=0.1):
    x=y=z=0.0; feat=''; out={}
    rel=True
    for line in text.splitlines():
        if line.startswith('; FEATURE:'): feat=line[10:].strip(); continue
        if line.startswith('M82'): rel=False
        if line.startswith('M83'): rel=True
        c=line.split(';',1)[0].strip()
        if not c: continue
        w=c.split(); g=w[0]
        if g not in('G0','G1','G2','G3'): continue
        a={t[0]:float(t[1:]) for t in w[1:] if len(t)>1 and t[0] in 'XYZEIJR'}
        nx=a.get('X',x); ny=a.get('Y',y); nz=a.get('Z',z)
        e=a.get('E',0.0)
        if e>0 and feat and (nx!=x or ny!=y):
            if g in('G2','G3') and 'I' in a:
                cx,cy=x+a['I'],y+a.get('J',0); r=math.hypot(x-cx,y-cy)
                a0=math.atan2(y-cy,x-cx); a1=math.atan2(ny-cy,nx-cx)
                if g=='G3':
                    if a1<=a0: a1+=2*math.pi
                else:
                    if a1>=a0: a1-=2*math.pi
                n=max(2,int(abs(a1-a0)*r/step)+1); t=np.linspace(a0,a1,n)
                pts=np.c_[cx+r*np.cos(t),cy+r*np.sin(t),np.full(n,z)]
            else:
                L=math.hypot(nx-x,ny-y); n=max(2,int(L/step)+1); t=np.linspace(0,1,n)
                pts=np.c_[x+(nx-x)*t,y+(ny-y)*t,np.full(n,z)]
            out.setdefault(feat,[]).append(pts)
        x,y,z=nx,ny,nz
    return {k:np.vstack(v) for k,v in out.items()}
if __name__=='__main__':
    path=sys.argv[1]
    S=sample(read(path))
    print('features:',{k:len(v) for k,v in S.items()})
    sup=np.vstack([v for k,v in S.items() if 'upport' in k]) if any('upport' in k for k in S) else np.zeros((0,3))
    print('support samples',len(sup), 'bed Z range', (sup[:,2].min(), sup[:,2].max()) if len(sup) else None)
    P=bed_to_inst(sup)
    rep={}
    for yy in (-4.05,4.05):
        r=np.hypot(P[:,0],P[:,1]-yy)
        for lim in (3.1,3.6,4.1):
            sel=(r<lim)&(P[:,2]>-1)&(P[:,2]<60)
            if sel.any():
                print(f' axis y={yy:+.2f} r<{lim}: n={sel.sum()} bedZ {sup[sel,2].min():.2f}-{sup[sel,2].max():.2f} inst z {P[sel,2].min():.2f}-{P[sel,2].max():.2f} min r {r[sel].min():.3f}')
            else: print(f' axis y={yy:+.2f} r<{lim}: none')
        sel=(P[:,2]>-1)&(P[:,2]<60)
        print(f'   min r overall (inst z -1..60): {r[sel].min() if sel.any() else None}')
