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
stage.resize(1280,720)
stage.move(q.primaryScreen().availableGeometry().center()-stage.rect().center())
stage.show()
q.processEvents()
def wait(ms):
    end=time.monotonic()+ms/1000
    while time.monotonic()<end:
        q.processEvents()
        time.sleep(.009)
def put(stamp):
    global frame
    im=decode(Path.home()/'Pictures/Screenshots'/('QQ20261226-'+stamp+'.png'))
    dpr=stage.devicePixelRatio()
    frame=cv.resize(im,(round(stage.width()*dpr),round(stage.height()*dpr)),interpolation=cv.INTER_AREA)
    stage.setPixmap(QPixmap.fromImage(photo(im)))
    stage.raise_()
    if app.overlay.trail.isVisible():app.overlay.trail.raise_()
    if app.overlay.isVisible():app.overlay.raise_()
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
def read_stage(t,rect,color=False):
    # Never capture unrelated desktop windows if the test stage is covered.
    assert t==target
    x,y,X,Y=rect
    crop=frame[y:Y,x:X]
    return crop.copy() if color else cv.cvtColor(crop,cv.COLOR_BGR2GRAY)
main.capture=read_stage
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
def expect_pin(expected):
    for _ in range(15):
        if app.overlay.pins and pin_target()==expected:return
        # Another topmost window can be raised between the stage and the pins.
        stage.raise_()
        if app.overlay.trail.isVisible():app.overlay.trail.raise_()
        if app.overlay.isVisible():app.overlay.raise_()
        wait(35)
    raise AssertionError(('pin target',pin_target(),expected))
try:
    app.toggle()
    wait_for('mini')
    pt=app.atlas.pos
    print('mini center',pt)
    assert math.dist(pt,(3764,1092))<4
    expect_pin(h)
    assert 170<app.atlas.heading<204
    app.route.start()
    wait(180)
    assert app.overlay.trail.isVisible()
    app.mini_click.setChecked(True)
    wait(150)
    expect_pin(int(app.overlay.winId()))
    app.mini_click.setChecked(False)
    wait(160)
    expect_pin(h)
    app.click.setChecked(False)
    put('153225')
    wait_for('big')
    assert app.atlas.stale and pt==app.atlas.pos
    expect_pin(h)
    app.click.setChecked(True)
    wait_for('big')
    wait(140)
    overlay=app.overlay
    expect_pin(int(overlay.winId()))
    assert window_at(W.POINT(origin.x+100,origin.y+100))==h,'blank pixels'
    assert overlay.trail.isVisible()
    trail=overlay.trail
    projected=project(trail.matrix,app.route.xy)
    for x,y in (projected[1:]+projected[:-1])*.5:
        if not trail.rect().contains(round(x),round(y)) or hit(overlay.pins,QPointF(x,y),overlay.sz):continue
        v=W.POINT(round(x*trail.devicePixelRatio()),round(y*trail.devicePixelRatio()))
        assert toScreen(int(trail.winId()),C.byref(v))
        assert window_at(v)==h,'route should pass through'
        break
    else:raise AssertionError('no testable route midpoint')
    x,y,items=next(p for p in overlay.pins if len(hit(overlay.pins,QPointF(p[0],p[1]),overlay.sz))==1)
    QTest.mousePress(overlay,Qt.RightButton,pos=QPoint(round(x),round(y)))
    QTest.mouseRelease(overlay,Qt.RightButton,pos=QPoint(round(x)+12,round(y)))
    assert not app.book.done
    QTest.mouseClick(overlay,Qt.RightButton,pos=QPoint(round(x),round(y)))
    assert items[0]['id'] in app.book.done and not app.child
    app.undo_quick()
    assert items[0]['id'] not in app.book.done
    app.route.on_game.setChecked(False)
    assert not overlay.trail.isVisible()
    app.route.stop()
    x,y,items=overlay.pins[0]
    QTest.mouseClick(overlay,Qt.LeftButton,pos=QPoint(round(x),round(y)))
    assert app.child and app.child.rec['id']==items[0]['id']
    assert app.child.testAttribute(Qt.WA_ShowWithoutActivating)
    app.child.mark.click()
    assert items[0]['id'] in app.book.done
    app.child.close()
    app.click.setChecked(False)
    for stamp,zoom in [('153157',.50),('153213',2.08),('153225',1.25),('153233',.972)]:
        put(stamp)
        print('replay',stamp)
        wait(820)
        wait_for('mini' if stamp=='153233' else 'big')
        assert abs(samples[-1][2][2].zoom-zoom*target[4]/1440)<.04
    stage.hide()
    wait(230)
    assert not app.overlay.isVisible()
    assert not app.overlay.trail.isVisible()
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
