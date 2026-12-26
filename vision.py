"""Image-only registration. M always maps top-left atlas pixels to ROI pixels."""
from dataclasses import dataclass
import math
from time import monotonic
from functools import lru_cache
import numpy as np
import cv2 as cv
from indexer import BASE

cv.setNumThreads(2)
cv.ocl.setUseOpenCL(False)

@dataclass
class Fix:
    matrix: np.ndarray
    count: int
    error: float
    source: str
    heading: float | None = None
    def center(self,w,h):
        return tuple(cv.invertAffineTransform(self.matrix) @ (w*.5,h*.5,1.))
    @property
    def zoom(self):
        return math.hypot(*self.matrix[0,:2])

def project(m, p):
    return np.asarray(p) @ m[:,:2].T + m[:,2]

@lru_cache(maxsize=1)
def arrow_templates():
    """Match the V and its separate tail, rather than the brightness of nearby pins."""
    mask=np.zeros((53,53),np.uint8)
    cv.fillPoly(mask,[np.int32([[26,6],[40,36],[35,36],[26,18],[17,36],[12,36]]),
                      np.int32([[26,24],[32,36],[26,46],[20,36]])],255)
    templates=[]
    for zoom in (.88,1.,1.12):
        for deg in range(0,360,5):
            a=cv.warpAffine(mask,cv.getRotationMatrix2D((26,26),-deg,zoom),(53,53))
            a=cv.GaussianBlur(a.astype('float32'),(7,7),1.25)
            a=cv.resize(a,(27,27),interpolation=cv.INTER_AREA)
            templates.append(a/np.linalg.norm(a))
    return np.stack(templates)

def chevron_heading(bgr,matrix):
    """Return map-relative clockwise degrees from north, or None if the glyph is obscured."""
    h,w=bgr.shape[:2]
    radius=max(5,round(.124*min(w,h)))
    patch=bgr[h//2-radius:h//2+radius,w//2-radius:w//2+radius]
    a=cv.resize(patch,(53,53))
    b,g,r=cv.split(a)
    mask=(cv.inRange(a,(130,169,180),(225,255,255)) &
          cv.inRange(cv.subtract(g,b),24,86) & cv.inRange(cv.subtract(r,g),0,30))
    if not 95<cv.countNonZero(mask)<830:return None
    a=cv.GaussianBlur(mask.astype('float32'),(7,7),1.25)
    # The player pivot is offset by a few pixels on some UI scales.
    a=cv.resize(a,(27,27),interpolation=cv.INTER_AREA)
    shifted=np.lib.stride_tricks.sliding_window_view(np.pad(a,2),(27,27))
    scores=cv.gemm(arrow_templates().reshape(216,-1),np.ascontiguousarray(shifted.reshape(25,-1)),
                   1./float(np.linalg.norm(a)),None,0,flags=cv.GEMM_2_T).reshape(3,72,25).max(axis=(0,2))
    i=int(scores.argmax())
    if scores[i]<.69:return None
    if max(np.roll(scores,-i)[8:-7])>scores[i]-.058:return None
    low,high=scores[i-1],scores[(i+1)%72]
    sub=.5*(high-low)/max(1e-6,2*scores[i]-low-high)
    return float(((i+sub)*5-math.degrees(math.atan2(matrix[1,0],matrix[0,0])))%360)

def by_two(src,dst):
    a,b=np.array(src,dtype=float)
    c,d=np.array(dst,dtype=float)
    if np.linalg.norm(b-a)<5 or np.linalg.norm(d-c)<12:
        raise ValueError("两处地标太近，请重新选择间隔更远的地标。")
    z=complex(*(d-c))/complex(*(b-a))
    mat=np.array([[z.real,-z.imag],[z.imag,z.real]])
    return np.column_stack((mat,c-mat@a))

def boxes(size, settings):
    w,h=size
    result={}
    for mode in ('mini','big'):
        r=settings.get(mode)
        if r:
            a,b,c,d=r
            x,y,X,Y=round(a*w),round(b*h),round(c*w),round(d*h)
        elif mode=='mini':
            cx,cy,rad=round(.1764*h),round(.13195*h),round(.0743*h)
            x,y,X,Y=cx-rad,cy-rad,cx+rad,cy+rad
        else:
            x,y,X,Y=round(.035*w),round(.105*h),round(.952*w),round(.949*h)
        result[mode]=(max(x,0),max(y,0),min(w,X),min(h,Y))
    return result

class Features:
    def __init__(self, layer, name):
        with np.load(BASE/(layer+'_'+name+'.npz')) as f:
            self.p,self.d=f['p'],f['d']
        self.index=None
    def lookup(self,d,center=None,radius=420):
        if center is not None:
            x,y=center
            subset=(np.abs(self.p[:,0]-x)<radius)&(np.abs(self.p[:,1]-y)<radius)
            if subset.sum()<5: return None
            train=self.d[subset].astype('float32')
            pts=self.p[subset]
        else:
            train=None
            pts=self.p
        if train is not None or len(self.d)<6000:
            pairs=cv.BFMatcher().knnMatch(d,train if train is not None else self.d.astype('float32'),k=2)
        else:
            if self.index is None:
                self.index=cv.FlannBasedMatcher(dict(algorithm=1,trees=3),dict(checks=64))
                self.index.add([self.d.astype('float32')])
                self.index.train()
            pairs=self.index.knnMatch(d,k=2)
        return pts,pairs

class Tracker:
    def __init__(self,layer='map'):
        self.layer=layer
        self.db={}
        self.models={}
        self.mini_sift=cv.SIFT_create(480,contrastThreshold=.025)
        self.big_sift=cv.SIFT_create(1450,contrastThreshold=.032)
        self.last={}
        self.misses={}
    def features(self,key):
        if key not in self.db:
            self.db[key]=Features(self.layer,key)
        return self.db[key]
    def reset(self):
        self.last.clear()
        self.misses.clear()
    def prepare(self,mode,img):
        h,w=img.shape
        mini=mode=='mini'
        f=min(2,184/min(h,w)) if mini else min(1.,1000/w,740/h)
        im=cv.resize(img,None,fx=f,fy=f,interpolation=cv.INTER_AREA if f<1 else cv.INTER_LINEAR)
        mask=None
        if mini:
            H,W=im.shape
            mask=np.zeros_like(im)
            cv.circle(mask,(W//2,H//2),round(min(W,H)*.463),255,-1)
            cv.circle(mask,(W//2,H//2),round(min(W,H)*.094),0,-1)
        return im,mask,f
    def detect(self,mode,img,mask):
        k,d=(self.mini_sift if mode=='mini' else self.big_sift).detectAndCompute(img,mask)
        return np.float32([a.pt for a in k]),d
    def teach(self,mode,gray,m):
        """Hold manually registered landmark descriptors only for this session."""
        im,mask,f=self.prepare(mode,gray)
        pts,d=self.detect(mode,im,mask)
        if len(pts)<12: raise ValueError("此处纹理过少，请换一处街道或建筑密集的画面。")
        self.models[mode]=(project(cv.invertAffineTransform(m),pts/f).astype('float32'),d)
        self.reset()
    def fit(self,mode,pts,pairs,q,shape,f,src):
        mini=mode=='mini'
        threshold=7 if mini else 11
        good=[a for a,b in pairs if a.distance<(.846 if mini else .78)*b.distance]
        if len(good)<threshold:return None,None
        unique={a.trainIdx:a.queryIdx for a in sorted(good,key=lambda a:-a.distance)}
        if len(unique)<threshold:return None,None
        return self.solve(mode,pts[list(unique)],q[list(unique.values())],shape,f,src,threshold)
    def solve(self,mode,x,y,shape,f,src,threshold):
        mini=mode=='mini'
        m,inside=cv.estimateAffinePartial2D(x,y,method=cv.RANSAC,ransacReprojThreshold=2.9,
                                         confidence=.998,maxIters=3000,refineIters=10)
        if m is None:return None,None
        keep=inside.ravel().astype(bool)
        n=int(keep.sum())
        if n<threshold or n<.075*len(x):return None,None
        x,y=x[keep],y[keep]
        h,w=shape
        if cv.contourArea(cv.convexHull(np.float32(y)))<h*w*(.025 if mini else .006):
            return None,None
        error=float(np.median(np.linalg.norm(project(m,x)-y,axis=1)))
        fix=Fix(m/f,n,error/f,src)
        if not (.045<fix.zoom<12.) or error>1.95:return None,None
        if not mini and abs(math.atan2(m[1,0],m[0,0]))>.13:return None,None
        if mini and not .0008<fix.zoom/min(w/f,h/f)<.032:return None,None
        return fix,(x,y)
    def locate(self,mode,img,force=False):
        now=monotonic()
        mini=mode=='mini'
        im,mask,f=self.prepare(mode,img)
        last=self.last.get(mode)
        center=None
        if last and last['im'].shape==im.shape:
            delta=cv.absdiff(last['im'],im)
            if not force and cv.mean(delta,mask=mask)[0]<.75 and now-last['time']<1.8:
                return last['fix']
            if mini:
                center=last['fix'].center(img.shape[1],img.shape[0])
            elif not force and now-last['time']<1.25 and len(last['xy'][0])>=16:
                # Track only inlier landmarks from the last verified map frame.
                x,y=last['xy']
                stride=max(1,len(y)//180)
                y2,ok,err=cv.calcOpticalFlowPyrLK(last['im'],im,y[::stride].copy(),None,winSize=(19,19),maxLevel=3)
                good=(ok.ravel()==1)&(err.ravel()<20)
                if good.sum()>=12:
                    fix,xy=self.solve(mode,x[::stride][good],y2[good],im.shape,f,'连续跟踪',12)
                    if fix and fix.count>=.47*good.sum():
                        self.last[mode]=dict(fix=fix,im=im,time=last['time'],xy=xy)
                        return fix
        miss=self.misses.get(mode,0.)
        if not force and now<miss:return None
        q,d=self.detect(mode,im,mask)
        if d is not None and len(d)>=7:
            def matches():
                if mini and center is not None:
                    yield '附近匹配',self.features('near').lookup(d,center,max(320,im.shape[0]/f/last['fix'].zoom))
                if mode in self.models:
                    p,desc=self.models[mode]
                    yield '手动地标', (p,cv.BFMatcher().knnMatch(d,desc,k=2))
                for name in (('near','wide') if mini else ('wide','near')):
                    yield '全图匹配',self.features(name).lookup(d)
            for src,result in matches():
                if result is None:continue
                fix,xy=self.fit(mode,*result,q,im.shape,f,src)
                if fix:
                    # Once a local fix is available the full near-map FLANN tree is idle.
                    # Keep only compact descriptors for subsequent neighbourhood searches.
                    if 'near' in self.db:self.db['near'].index=None
                    self.last[mode]=dict(fix=fix,im=im,time=now,xy=xy)
                    self.misses.pop(mode,None)
                    return fix
        self.misses[mode]=now+(.36 if mini else .52)
        self.last.pop(mode,None)
        return None
