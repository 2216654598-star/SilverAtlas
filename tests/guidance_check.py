"""Simulate game frames and desktop hotkey messages only inside a private atlas.
No real keyboard bindings, game session, desktop capture or network requests.
"""
import sys,tempfile
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import main,guidance
from main import *
from guidance import bearing,key_pair
from PySide6.QtTest import QTest
q=boot()
for i,xy in enumerate([(0,-10),(10,0),(0,10),(-10,0)]):
    assert bearing((0,0),xy,None)[0]==90*i
    for heading in range(0,360,15):
        angle,direction_distance,_=bearing((0,0),xy,heading)
        assert angle==(90*i-heading)%360 and direction_distance==10
assert bearing((1,1),(1,1),20)[0] is None
assert key_pair(QKeySequence('F6'))==(0x4000,0x75)
assert key_pair(QKeySequence('Ctrl+Alt+G'))==(0x4003,0x47)
for k in ['Ctrl+Alt+F8','Ctrl+Alt+F9','Ctrl+Alt+F10','G','Alt+F4','F12']:
    try:key_pair(QKeySequence(k))
    except ValueError:pass
    else:raise AssertionError(k)
print('96 relative bearings, north-up, arrival and invalid shortcuts PASS')
window=(42,0,0,2560,1440)
post_to_self=bind(user,'SendMessageW',C.c_ssize_t,hwnd,W.UINT,W.WPARAM,W.LPARAM)
def action(code,cooldown=True):
    if cooldown:g.last_action=0
    args=key_pair(QKeySequence(g.keynames[code-704]))
    post_to_self(int(m.winId()),0x0312,code,(args[1]<<16)|(args[0]&7))
    QTest.qWait(20)
def step(result):
    m.result((m.token,window,result,.02,None))
    QTest.qWait(25)
def locate(pos,angle=0.):
    mode,box,fix=mini
    x,y,X,Y=box
    matrix=fix.matrix.copy()
    matrix[:,2]=np.array([(X-x)/2,(Y-y)/2])-matrix[:,:2]@pos
    step((mode,box,replace(fix,matrix=matrix,heading=angle)))
def nearest(rows,pos):
    return min(rows,key=lambda r:math.dist(pos,r['xy']))
with tempfile.TemporaryDirectory(dir=ROOT/'research') as tmp, \
        patch.object(main,'game_rect',return_value=window) as front, \
        patch.object(main,'register',return_value=True),patch.object(main,'unregister'), \
        patch.object(guidance,'register',return_value=True) as register_guide, \
        patch.object(guidance,'unregister') as unregister_guide:
    m=Main(Path(tmp))
    g=m.guide
    m.show()
    QTest.qWait(120)
    try:
        m.tabs.setCurrentWidget(m.guide_tab)
        assert not g.hud.isVisible() and not g.registered
        m.sample(1)
        mini=m.atlas.sample
        origin=m.atlas.pos
        m.sample(3)
        big=m.atlas.sample
        m.local()
        assert not g.target
        m.active=True
        m.last_target=window
        m.change_keys()
        step(mini)
        first=nearest(m.visible,origin)
        assert g.target==first and g.registered=={704,705} and g.hud.isVisible()
        assert g.hud.testAttribute(Qt.WA_TransparentForMouseEvents)
        assert not m.book.done and not g.reply
        post_to_self(int(m.winId()),0x0312,704,(0x48<<16)|3)
        assert not m.book.done
        g.hud.painted_key=None
        action(704)
        assert not m.book.done
        g.last_fix-=2
        action(704)
        assert not m.book.done
        m.busy=True
        m.tick()
        assert not g.hud.isVisible() and not g.registered and g.target==first
        step(mini)
        assert register_guide.call_count==4 and unregister_guide.call_count==2
        register_guide.reset_mock()
        other=next(p for p in m.visible if 150<math.dist(p['xy'],origin)<260)
        locate(other['xy'],80.)
        a=g.hud.display[1]
        locate(other['xy'],170.)
        assert g.target==first and (a-g.hud.display[1])%360==90
        assert not register_guide.called
        step(big)
        assert not g.registered and not g.hud.isVisible() and g.target==first
        action(704)
        action(705)
        assert not m.book.done and not g.skipped
        locate(other['xy'])
        assert g.target==first
        step(None)
        assert g.target==first and not g.hud.isVisible() and not g.registered
        action(704)
        locate(other['xy'])
        assert g.target==first and not m.book.done
        front.return_value=None
        action(704)
        assert not m.book.done
        m.tick()
        assert not g.hud.isVisible() and not g.registered and g.target==first
        front.return_value=window
        m.last_target=window
        locate(other['xy'])
        assert g.target==first and len(g.registered)==2
        print('Movement, stationary turn, map switch, lost fix, refocus and frozen target PASS')
        action(704)
        assert m.book.done==Journal(Path(tmp)).done=={first['id']}
        assert g.target==other and g.hud.display[1] is None
        action(704,False)
        assert m.book.done=={first['id']}
        action(705)
        assert m.book.done=={first['id']} and g.skipped=={other['id']}
        locked=g.target
        assert locked==nearest([p for p in m.visible if p!=other],other['xy'])
        g.reset_skipped()
        m.undo_quick()
        assert not m.book.done and not g.skipped and g.target==locked
        m.record({locked['id']:True},remote=True)
        assert g.target==other
        print('Confirm, double dispatch guard, skip, undo, remote marking PASS')
        plan=m.route
        plan.limit.setCurrentIndex(1)
        plan.start()
        assert g.linked() and g.target==plan.stops[0] and len(plan.stops)==10
        far=plan.stops[-1]
        locate(far['xy'])
        assert g.target==other and plan.stops[0]==other
        action(705)
        assert g.target==far==plan.stops[0] and other['id'] in plan.skipped
        assert other['id'] not in m.book.done and len(plan.stops)==9
        assert np.allclose(plan.xy[0],far['xy'])
        far2=plan.stops[-1]
        locate(far2['xy'])
        action(704)
        assert far['id'] in m.book.done and g.target==far2==plan.stops[0]
        assert len(plan.stops)==8
        plan.skip()
        assert g.target==plan.stops[0] and g.target!=far2
        plan.mark()
        assert g.target==plan.stops[0] and len(plan.stops)==6
        while plan.stops:plan.skip()
        assert not g.hud.isVisible() and not g.registered and not g.target
        g.reset_skipped()
        assert g.hud.isVisible() and g.target==plan.stops[0]
        plan.stop()
        assert g.line_target()==g.target
        g.link.setChecked(False)
        assert not g.line_target()
        print('Nearest route selection, line alignment, batch completion, reset and unlink PASS')
        m.hotkeys.setChecked(False)
        assert not g.registered
        before=m.book.done.copy()
        action(704)
        assert m.book.done==before
        m.hotkeys.setChecked(True)
        locate(origin)
        g.editors[0].setKeySequence(QKeySequence('F6'))
        g.editors[1].setKeySequence(QKeySequence('F6'))
        g.apply_keys()
        assert g.keynames[0]!='F6'
        g.editors[1].setKeySequence(QKeySequence('F7'))
        register_guide.side_effect=lambda h,i,mod,key:i!=704
        g.apply_keys()
        assert g.registered=={705}
        action(704)
        assert m.book.done==before
        register_guide.side_effect=None
        g.apply_keys()
        assert g.registered=={704,705}
        m.mini.setChecked(False)
        locate(origin)
        assert g.hud.isVisible() and not m.overlay.isVisible()
        g.enabled.setChecked(False)
        action(704)
        assert not g.registered and not g.hud.isVisible() and m.book.done==before
        g.enabled.setChecked(True)
        locate(origin)
        g.relative.setChecked(False)
        assert g.hud.display[4]
        print('Duplicate and occupied shortcut rejection, custom keys, independent switches PASS')
        with patch.object(m.net,'get') as get:
            m.search.setText('SF0501')
            assert g.target and g.target['id']=='SF0501'
            g.photo.setChecked(True)
            assert get.call_count==1
            locate(origin)
            assert get.call_count==1
            g.photo.setChecked(False)
            get.return_value.abort.assert_called_once()
            assert not g.reply and not g.photo_key
            m.search.setText('RM0608')
            g.photo.setChecked(True)
            assert get.call_count==1 and not g.reply
            g.photo.setChecked(False)
        m.preset('none')
        assert not g.target and not g.registered
        m.stop()
        g.edit.setChecked(True)
        assert g.preview.isVisible() and not g.hud.isVisible()
        event=Mock()
        event.button.return_value=Qt.LeftButton
        event.globalPosition.return_value=QPointF(g.preview.pos()+QPoint(20,20))
        g.preview.mousePressEvent(event)
        event.globalPosition.return_value=QPointF(g.preview.area.topLeft()+QPoint(50,85))
        g.preview.mouseMoveEvent(event)
        g.preview.mouseReleaseEvent(event)
        expected=(g.xpos.value(),g.ypos.value())
        assert 0<expected[0]<100 and 0<expected[1]<180
        g.preview.mouseDoubleClickEvent(event)
        assert not g.preview.isVisible() and not g.registered
        assert not m.timer.isActive() and not m.hot
    finally:m.close()
    QTest.qWait(80)
    copy=Main(Path(tmp))
    try:
        assert copy.guide.keynames==['F6','F7']
        assert (copy.guide.xpos.value(),copy.guide.ypos.value())==expected
        assert not copy.guide.photo.isChecked() and not copy.guide.link.isChecked()
        assert not copy.guide.hud.isVisible() and not copy.guide.registered
        print('Photo cancellation, dragging, persistence and offline startup PASS')
    finally:copy.close()
