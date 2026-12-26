"""Replay the four supplied screenshots inside a private Qt window. Does not open a game."""
import sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import screen,main
from main import *
from PySide6.QtTest import QTest

q=boot()
tmp=tempfile.TemporaryDirectory(dir=ROOT/'research')
app=Main(Path(tmp.name))
assert not app.active and not app.timer.isActive()
stage=QLabel()
stage.setWindowTitle('Silver Atlas off-line validation')
stage.setWindowFlags(Qt.FramelessWindowHint|Qt.Tool|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus)
stage.setScaledContents(True)
stage.setGeometry(36,42,1280,720)
stage.show()
q.processEvents()
def wait(ms):
    end=time.monotonic()+ms/1000
    while time.monotonic()<end:
        q.processEvents()
        time.sleep(.009)
def put(stamp):
    im=decode(Path.home()/'Pictures/Screenshots'/('QQ20261226-'+stamp+'.png'))
    stage.setPixmap(QPixmap.fromImage(photo(im)))
    stage.repaint()
    wait(140)
put('153233')
h=int(stage.winId())
client_rect=W.RECT()
origin=W.POINT(0,0)
assert client(h,C.byref(client_rect)) and toScreen(h,C.byref(origin))
target=(h,origin.x,origin.y,client_rect.right,client_rect.bottom)
print('Test stage',target,flush=True)
window_at=bind(user,'WindowFromPoint',hwnd,W.POINT)
original_at=window_at(W.POINT(origin.x+30,origin.y+30))
print('Stage visible',original_at==h)
assert original_at==h
def fake_target():
    return target if stage.isVisible() else None
screen.game_rect=main.game_rect=fake_target
app.session_allowed=True
app.hotkeys.setChecked(False)
samples=[]
app.worker.result.connect(lambda obj:samples.append(obj))
def wait_for(mode,timeout=4):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        wait(40)
        if samples and samples[-1][2] and samples[-1][2][0]==mode and app.overlay.isVisible():
            print(mode, samples[-1][2][2].zoom,len(app.overlay.pins),'pins',app.overlay.geometry(),flush=True)
            return
    raise RuntimeError(str((app.live_badge.text(),app.status.text(),[(s[2] is not None,s[-1]) for s in samples[-5:]])))
def pin_target():
    p=app.overlay
    x,y,items=p.pins[0]
    v=W.POINT(round(x*p.devicePixelRatio()),round(y*p.devicePixelRatio()))
    assert toScreen(int(p.winId()),C.byref(v))
    return window_at(v)
try:
    app.toggle()
    wait_for('mini')
    pt=app.atlas.pos
    print('mini center',pt)
    assert math.dist(pt,(3764,1092))<4
    assert pin_target()==h,'small overlay should pass through'
    put('153225')
    wait_for('big')
    assert app.atlas.stale and pt==app.atlas.pos
    assert pin_target()==h,'pass-through big overlay'
    app.click.setChecked(True)
    wait_for('big')
    wait(140)
    overlay=app.overlay
    print('style',hex(user.GetWindowLongW(int(overlay.winId()),-20)),overlay.accepting,overlay.pins[0][:2],overlay.mask().boundingRect(),overlay.mask().contains(QPoint(*map(round,overlay.pins[0][:2]))),overlay.isVisible(),overlay.windowFlags())
    print('hit test',pin_target(),int(overlay.winId()),window_at(W.POINT(origin.x+100,origin.y+100)),h)
    assert pin_target()==int(overlay.winId()),'click big overlay'
    assert window_at(W.POINT(origin.x+100,origin.y+100))==h,'blank pixels'
    x,y,items=overlay.pins[0]
    QTest.mouseClick(overlay,Qt.LeftButton,pos=QPoint(round(x),round(y)))
    assert app.child and app.child.rec['id']==items[0]['id']
    app.child.mark.click()
    assert items[0]['id'] in app.book.done
    app.child.close()
    app.click.setChecked(False)
    for stamp,zoom in [('153157',.50),('153213',2.08),('153225',1.25),('153233',.972)]:
        put(stamp)
        print('replay',stamp,window_at(W.POINT(origin.x+100,origin.y+100)),app.active,stage.isVisible(),has_zoom_controls(target[3:],lambda r,c:capture(target,r,c)))
        wait(820)
        print('status',app.status.text(),app.live_badge.text(),window_at(W.POINT(origin.x+100,origin.y+100)))
        wait_for('mini' if stamp=='153233' else 'big')
        assert abs(samples[-1][2][2].zoom-zoom*target[4]/1440)<.04
    stage.hide()
    wait(230)
    assert not app.overlay.isVisible()
    app.stop()
    wait(350)
    n=len(samples)
    wait(380)
    assert n==len(samples) and not app.timer.isActive()
    print("Desktop PASS",len(samples),"frames")
finally:
    app.close()
    stage.close()
    tmp.cleanup()
