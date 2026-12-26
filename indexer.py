from pathlib import Path
import json, time
import numpy as np
import cv2 as cv
BASE = Path(__file__).resolve().parent/"assets"

def make_index(layer, path):
    t0=time.perf_counter()
    img=cv.imread(str(BASE/path),cv.IMREAD_GRAYSCALE)
    for name,scale,limit in [('near',1.,3200),('wide',0.38,3800)]:
        u=cv.resize(img,None,fx=scale,fy=scale,interpolation=cv.INTER_AREA) if scale!=1 else img
        pts,ds=[],[]
        sift=cv.SIFT_create(limit,contrastThreshold=0.032)
        h,w=u.shape
        for y in range(0,h,768):
            for x in range(0,w,768):
                a,b=max(0,x-48),max(0,y-48)
                blk=u[b:y+816,a:x+816]
                if blk.std()<4: continue
                kp,d=sift.detectAndCompute(blk,None)
                if d is None: continue
                xy=np.float32([k.pt for k in kp])+[a,b]
                keep=(xy[:,0]>=x)&(xy[:,0]<x+768)&(xy[:,1]>=y)&(xy[:,1]<y+768)
                pts.append((xy[keep]+.5)/scale-.5)
                ds.append(d[keep])
        p=np.vstack(pts).astype('float32')
        d=np.vstack(ds).astype('uint8')
        np.savez(BASE/(layer+'_'+name+'.npz'),p=p,d=d)
        print(layer,name,len(p),round(time.perf_counter()-t0,2),flush=True)

if __name__=='__main__':
    cv.setNumThreads(3)
    for k,v in json.loads((BASE/"points.json").read_text(encoding="utf-8"))['layers'].items():
        make_index(k,v['path'])
