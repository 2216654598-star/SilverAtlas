"""Offline regression tests. No desktop capture and no game process required."""
import sys, tempfile, statistics, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from main import *
from PySide6.QtTest import QTest

def wait(ms):
    until=time.monotonic()+ms*.001
    while time.monotonic()<until:
        q.processEvents()
        time.sleep(.005)
def memory():
    import ctypes
    ps=ctypes.WinDLL('psapi')
    buf=(ctypes.c_uint64*12)()
    if ps.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(buf),ctypes.sizeof(buf)):
        return round(buf[2]/1048576,1)
    return '?'
def timed(f,n=10):
    times=[]
    for i in range(n):
        start=time.monotonic()
        result=f()
        times.append((time.monotonic()-start)*1000)
    return round(statistics.median(times),2)
q=boot()
with tempfile.TemporaryDirectory(dir=ROOT/'research') as tmp:
    m=Main(Path(tmp))
    m.show()
    wait(150)
    print('Idle RSS MB',memory())
    assert not m.active and not m.timer.isActive() and not m.site.running()
    assert len(POINTS)==1568 and sum(p['layer']!='map' for p in POINTS.values())==122
    assert not any(i.isNull() for i in m.art.icons.values())
    m.preset("all")
    m.unverified.setChecked(True)
    assert len(m.visible)==1446
    for i in range(1,8):
        m.layers.setCurrentIndex(i)
        assert len(m.visible)>0
    m.layers.setCurrentIndex(0)
    m.preset("chest")
    m.by_type['explore_LostPackage'].setCheckState(0,Qt.Checked)
    m.unverified.setChecked(False)
    out=ROOT/'预览'
    if '--shots' in sys.argv:
        out.mkdir(exist_ok=True)
        wait(200)
        m.grab().save(str(out/'控制面板.png'))
    for stamp,mode,expected in [('153233','mini',.972),('153157','big',.5),('153213','big',2.08),('153225','big',1.251)]:
        img=decode(Path.home()/'Pictures/Screenshots'/('QQ20261226-'+stamp+'.png'))
        m.local()
        r=m.preview(img)
        assert r and r[0]==mode
        a,box,fix=r
        print(stamp,mode,fix.count,round(fix.zoom,5),round(fix.error,3),'px',memory(),'MB')
        assert abs(fix.zoom-expected)<.005
        if mode=='mini':assert math.dist(m.atlas.pos,(3764,1092))<2
        else:
            assert m.atlas.stale and math.dist(m.atlas.pos,(3764,1092))<2
            u,v=project(fix.matrix,m.atlas.pos)+box[:2]
            if stamp=='153213':assert v<0
            elif stamp=='153157':assert math.dist((u,v),(1404,420))<2
            else:assert math.dist((u,v),(1280,720))<2
        if mode=='big':m.atlas.zoom(1.62)
        wait(60)
        assert m.atlas.pins
        if '--shots' in sys.argv and stamp in ['153233','153225']:
            m.atlas.grab().save(str(out/('小地图.png' if mode=='mini' else '大地图.png')))
        if mode=='mini':
            x,y,items=m.atlas.pins[0]
            QTest.mouseClick(m.atlas,Qt.LeftButton,pos=QPoint(round(x),round(y)))
            assert m.child.rec['id']==items[0]['id']
            m.child.mark.click()
            assert items[0]['id'] in m.book.done
            m.child.mark.click()
            assert items[0]['id'] not in m.book.done
            m.child.mark.click()
            m.child.close()
            wait(50)
        for height in [720,900,1080,1152,1440,2160]:
            resized=cv.resize(img,(round(height*16/9),height),interpolation=cv.INTER_AREA)
            def read(box,c):
                x,y,X,Y=box
                roi=resized[y:Y,x:X]
                return roi if c else cv.cvtColor(roi,cv.COLOR_BGR2GRAY)
            m.tracker.reset()
            result=read_frame(m.tracker,resized.shape[1::-1],{},read,'auto',True)
            assert result and result[0]==mode and abs(result[2].zoom*1440/height-expected)<.01
    print('24 resolution checks PASS')
    path=Path(tmp)/'export.json'
    m.book.export(path)
    copy=Path(tmp)/'copy'
    copy.mkdir()
    book=Journal(copy)
    book.merge(path)
    assert book.done==m.book.done and Journal(copy).done==m.book.done
    print('Progress roundtrip PASS')
    m.local()
    m.atlas.fit()
    m.search.setText("SF0501")
    m.find_first()
    assert m.child.rec['id']=='SF0501'
    m.child.close()
    m.search.clear()
    m.close()
    wait(100)
    del m,img,resized
ref=cv.imread(str(BASE/'map.webp'),0)
t=Tracker()
errors=[]
times=[]
cpu=[]
for i in range(46):
    center=(3764+2.9*i,1092-1.55*i)
    M=cv.getRotationMatrix2D(center,4.5*i,0.972)
    M[:,2]+=np.array([107.,107.])-center
    im=cv.warpAffine(ref,M,(214,214))
    cv.circle(im,(107,107),17,250,-1)
    cv.circle(im,(80,61),9,200,-1)
    start=time.perf_counter()
    ct=time.process_time()
    r=t.locate('mini',im)
    cpu.append(time.process_time()-ct)
    times.append((time.perf_counter()-start)*1000)
    if r:errors.append(math.dist(r.center(214,214),center))
print('Simulated walk',len(errors),'/46, max coordinate error',round(max(errors),2),'median vision ms',round(statistics.median(times),2))
print('Moving, mean CPU ms/frame excluding cold start',round(1000*statistics.mean(cpu[1:]),2),'logical CPUs',os.cpu_count())
assert len(errors)>=44 and max(errors)<2.5
assert t.locate('mini',np.zeros((214,214),np.uint8),True) is None
assert t.locate('big',np.random.default_rng(0).integers(0,255,(800,1450),np.uint8),True) is None
print('Reject blank/noise PASS')
