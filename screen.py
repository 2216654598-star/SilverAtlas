"""Only public window metadata and desktop pixels. No process handles or input hooks."""
import ctypes as C
from ctypes import wintypes as W
from contextlib import contextmanager
from dataclasses import replace
import numpy as np
import cv2 as cv
import re
from time import monotonic
from vision import boxes,chevron_heading

user=C.WinDLL('user32',use_last_error=True)
gdi=C.WinDLL('gdi32',use_last_error=True)
def bind(dll,name,result,*args):
    fn=getattr(dll,name)
    fn.argtypes=args
    fn.restype=result
    return fn
hwnd,dc,handle=W.HWND,W.HDC,W.HANDLE
foreground=bind(user,'GetForegroundWindow',hwnd)
title=bind(user,'GetWindowTextW',C.c_int,hwnd,W.LPWSTR,C.c_int)
klass=bind(user,'GetClassNameW',C.c_int,hwnd,W.LPWSTR,C.c_int)
client=bind(user,'GetClientRect',W.BOOL,hwnd,C.POINTER(W.RECT))
toScreen=bind(user,'ClientToScreen',W.BOOL,hwnd,C.POINTER(W.POINT))
isIconic=bind(user,'IsIconic',W.BOOL,hwnd)
getDC=bind(user,'GetDC',dc,hwnd)
releaseDC=bind(user,'ReleaseDC',C.c_int,hwnd,dc)
createDC=bind(gdi,'CreateCompatibleDC',dc,dc)
deleteDC=bind(gdi,'DeleteDC',W.BOOL,dc)
select=bind(gdi,'SelectObject',handle,dc,handle)
delete=bind(gdi,'DeleteObject',W.BOOL,handle)
blit=bind(gdi,'BitBlt',W.BOOL,dc,C.c_int,C.c_int,C.c_int,C.c_int,dc,C.c_int,C.c_int,W.DWORD)
dib=bind(gdi,'CreateDIBSection',handle,dc,C.c_void_p,W.UINT,C.POINTER(C.c_void_p),handle,W.DWORD)
flush=bind(gdi,'GdiFlush',W.BOOL)
register=bind(user,'RegisterHotKey',W.BOOL,hwnd,C.c_int,W.UINT,W.UINT)
unregister=bind(user,'UnregisterHotKey',W.BOOL,hwnd,C.c_int)

def game_rect():
    win=foreground()
    if not win or isIconic(win):return None
    name=C.create_unicode_buffer(256)
    cls=C.create_unicode_buffer(128)
    title(win,name,256)
    klass(win,cls,128)
    # Refuse the launcher, web pages, chat windows and this app.
    if not re.search('白银之城|silver[ _-]*palace',name.value,re.I):return None
    if not cls.value.startswith('UnrealWindow'):return None
    rect=W.RECT()
    pos=W.POINT()
    if not client(win,C.byref(rect)) or not toScreen(win,C.byref(pos)):return None
    if rect.right<640 or rect.bottom<360:return None
    return (win,pos.x,pos.y,rect.right,rect.bottom)

def capture(target,rect,color=False):
    win,left,top,w,h=target
    x,y,X,Y=rect
    if not (0<=x<X<=w and 0<=y<Y<=h) or game_rect()!=target:
        raise InterruptedError
    return desktop_pixels((left+x,top+y,X-x,Y-y),color)

def desktop_pixels(region,color=False):
    x,y,w,h=region
    info=(C.c_int32*10)(40,w,-h,(32<<16)+1,0,w*h*4,0,0,0,0)
    buf=C.c_void_p()
    src=getDC(None)
    mem=createDC(src)
    bitmap=dib(src,C.byref(info),0,C.byref(buf),None,0)
    old=select(mem,bitmap) if bitmap else None
    try:
        if not old or not blit(mem,0,0,w,h,src,x,y,0x00CC0020):
            raise OSError("系统无法读取屏幕区域")
        flush()
        pixels=np.ctypeslib.as_array((C.c_uint8*(4*h*w)).from_address(buf.value)).reshape(h,w,4)
        return cv.cvtColor(pixels,cv.COLOR_BGRA2BGR if color else cv.COLOR_BGRA2GRAY)
    finally:
        if old:select(mem,old)
        if bitmap:delete(bitmap)
        if mem:deleteDC(mem)
        if src:releaseDC(None,src)

def has_zoom_controls(size,read):
    """The two gold signs on the right distinguish the atlas from the circular HUD."""
    w,h=size
    cx=w-round(.045*h)
    r=max(8,round(.012*h))
    for factor,plus in [(.298,True),(.688,False)]:
        cy=round(h*factor)
        if cx<=r:return False
        tile=read((cx-r,cy-r,cx+r,cy+r),True)
        gray=cv.cvtColor(cv.resize(tile,(34,34)),cv.COLOR_BGR2GRAY)
        # Bright horizontal stroke with dark corners. Tolerate a few px of UI displacement.
        template=np.zeros((23,23),np.uint8)
        template[10:14,2:21]=255
        if plus: template[2:21,10:14]=255
        if cv.minMaxLoc(cv.matchTemplate(gray,template,cv.TM_CCOEFF_NORMED))[1]<.53:return False
    return True

def read_frame(tracker,size,settings,read,choice='auto',force=False):
    rois=boxes(size,settings)
    if choice=='auto':
        large=has_zoom_controls(size,read)
        options=('big',) if large else ('mini','big')
    else:
        options=(choice,)
    for mode in options:
        box=rois[mode]
        if mode=='big' and not force:
            if tracker.misses.get(mode,0.)>monotonic(): continue
            # A thin, off-centre terrain strip avoids copying a full still map at each tick.
            # Revalidate the entire view at least once every 1.2 seconds.
            last=tracker.last.get('big')
            if last and last.get('box')==box and monotonic()-last['time']<1.2:
                left,top,right,bottom=last['probe_box']
                probe=read((left,top,right,bottom),False)
                if cv.mean(cv.absdiff(probe,last['probe']))[0]<1.15:return mode,box,last['fix']
        if mode=='mini':
            color=read(box,True)
            h,w=color.shape[:2]
            r=round(min(w,h)*.14)
            middle=color[h//2-r:h//2+r,w//2-r:w//2+r]
            # A gold player chevron is present on the minimap, but not bare terrain.
            if choice=='auto' and cv.countNonZero(cv.inRange(middle,(122,176,195),(222,255,255))) < middle.shape[0]**2*.026:
                continue
            img=cv.cvtColor(color,cv.COLOR_BGR2GRAY)
        else:
            img=read(box,False)
        fix=tracker.locate(mode,img,force)
        if mode=='mini' and fix:
            fix=replace(fix,heading=chevron_heading(color,fix.matrix))
        if mode=='big' and fix:
            frame=tracker.last['big']
            height,width=img.shape
            a,b=width//4,height*2//5
            crop=img[b:b+32,a:a+width//2]
            frame.update(box=box,probe=crop.copy(),
                         probe_box=(box[0]+a,box[1]+b,box[0]+a+crop.shape[1],box[1]+b+crop.shape[0]))
        if fix:return mode,box,fix
    return None
