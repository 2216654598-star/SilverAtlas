"""Measure the current process in a replay at 2560x1440. No game or user desktop is sampled."""
import sys,tempfile,time,statistics
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import main,screen
from main import *
def rss():
    buf=(C.c_uint64*12)()
    ps=C.WinDLL('psapi')
    assert ps.GetProcessMemoryInfo(C.c_void_p(-1),C.byref(buf),C.sizeof(buf))
    return round(buf[2]/1048576,1)
q=boot()
tmp=tempfile.TemporaryDirectory(dir=ROOT/'research')
app=Main(Path(tmp.name))
app.show()
stage=QLabel()
stage.setScaledContents(True)
stage.setWindowTitle("Silver Atlas · Screen test")
stage.setWindowFlags(Qt.FramelessWindowHint|Qt.Tool|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
stage.setGeometry(0,0,2048,1152)
def wait(sec):
    until=time.perf_counter()+sec
    while time.perf_counter()<until:
        q.processEvents()
        time.sleep(.01)
def put(stamp):
    stage.setPixmap(QPixmap.fromImage(photo(decode(Path.home()/'Pictures/Screenshots'/('QQ20261226-'+stamp+'.png')))))
    stage.show()
    stage.repaint()
    wait(.15)
wait(.35)
print('desktop atlas RSS',rss(),flush=True)
put('153233')
h=int(stage.winId())
rect=W.RECT()
origin=W.POINT()
assert client(h,C.byref(rect)) and toScreen(h,C.byref(origin))
target=(h,origin.x,origin.y,rect.right,rect.bottom)
assert rect.right==2560 and rect.bottom==1440
def fake_target():return target if stage.isVisible() else None
screen.game_rect=main.game_rect=fake_target
app.session_allowed=True
app.hotkeys.setChecked(False)
samples=[]
app.worker.result.connect(lambda obj:samples.append(obj))
def measure(name,sec):
    samples.clear()
    start=time.process_time()
    wall=time.perf_counter()
    wait(sec)
    total=time.perf_counter()-wall
    util=100*(time.process_time()-start)/total/os.cpu_count()
    times=[obj[3]*1000 for obj in samples if obj[2]]
    assert len(times)==len(samples) and (times or name=="stopped")
    print(name,'frames',len(times),'hz',round(len(samples)/total,2),'CPU %',round(util,3),'wall/frame ms',
          round(statistics.median(times),1) if times else 0,'RSS MB inc. test window',rss(),flush=True)
try:
    app.toggle()
    wait(1.2)
    measure('still mini',3)
    put('153225')
    wait(.8)
    measure('still big',3)
    app.stop()
    wait(.35)
    measure('stopped',1.2)
finally:
    app.close()
    stage.close()
    tmp.cleanup()
