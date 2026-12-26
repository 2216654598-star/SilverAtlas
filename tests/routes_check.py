"""No game or network needed. The only journal writes use a temporary directory."""
import sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from main import *
from routes import visit_order
from PySide6.QtTest import QTest
from dataclasses import replace
q=boot()

def add_degrees(a,b):
    return abs((a-b+180)%360-180)
def smoke():
    im=decode(Path.home()/'Pictures/Screenshots/QQ20261226-153233.png')
    mini=im[83:297,147:361]
    for deg in range(0,360,15):
        transform=cv.getRotationMatrix2D((107,107),deg,1.)
        image=cv.warpAffine(mini,transform,(214,214))
        assert add_degrees(chevron_heading(image,transform),187)<5
        assert add_degrees(chevron_heading(image,np.eye(2)),187-deg)<5
    assert chevron_heading(np.zeros_like(mini),np.eye(2)) is None
    print('Heading PASS, 24 angles with and without map rotation.')
    with tempfile.TemporaryDirectory(dir=ROOT/'research') as tmp:
        m=Main(Path(tmp))
        m.show()
        try:
            QTest.qWait(80)
            m.tabs.setCurrentWidget(m.route_tab)
            plan=m.route
            assert not plan.running
            m.preset('all')
            m.unverified.setChecked(True)
            start=time.perf_counter()
            plan.start()
            print('All surface',len(plan.stops),'planning ms',round(1000*(time.perf_counter()-start)))
            assert len(plan.stops)==1446 and {p['id'] for p in plan.stops}=={p['id'] for p in m.visible}
            assert not plan.uses_player
            m.sample(1)
            assert plan.uses_player
            pos=m.atlas.pos
            mode,box,fix=m.atlas.sample
            m.local_follow.setChecked(False)
            m.found((mode,box,replace(fix,heading=90.)),True)
            assert m.atlas.heading==90.
            m.found((mode,box,replace(fix,heading=275.)),True)
            assert m.atlas.heading==275. and m.atlas.pos==pos
            m.preset('chest')
            assert all(p['categoryId']=='chest' for p in plan.stops)
            plan.limit.setCurrentIndex(1)
            assert len(plan.stops)==10
            # Narrow a limited batch to a point that previously wasn't in the batch.
            outside=next(p for p in m.visible if p not in plan.stops)
            m.search.setText(outside['id'])
            assert outside in plan.stops
            m.search.clear()
            assert len(plan.stops)==10
            packets=[]
            m.site.ready=True
            m.site.send=lambda **kw:packets.append(kw)
            m.site.update_route()
            m.site.update_location()
            assert not packets
            plan.on_web.setChecked(True)
            assert packets[-1]['ids']==[p['id'] for p in plan.stops] and 'x' not in packets[-1]
            m.web_pos.setChecked(True)
            assert packets[-1]['cmd']=='loc' and packets[-1]['heading']==275.
            m.web_pos.setChecked(False)
            assert packets[-1]['cmd']=='clear'
            plan.on_web.setChecked(False)
            assert packets[-1]['ids']==[]
            m.site.ready=False
            assert math.dist(plan.stops[0]['xy'],pos)==min(math.dist(r['xy'],pos) for r in m.visible)
            first,second,third=plan.stops[:3]
            plan.mark()
            assert first['id'] in m.book.done and plan.stops[0]==second
            plan.skip()
            assert plan.stops[0]==third and second['id'] not in m.book.done
            m.hide_done.setChecked(False)
            assert first not in plan.stops and second not in plan.stops
            plan.start()
            assert second in plan.stops and first not in plan.stops
            plan.scope.setCurrentIndex(2)
            assert 0<len(plan.stops)<10
            QTest.qWait(55)
            assert {p['id'] for x,y,rows in m.atlas.pins for p in rows}-m.book.done=={p['id'] for p in plan.stops}
            plan.scope.setCurrentIndex(1)
            assert plan.stops
            m.local()
            m.home()
            m.atlas.zoom(1.4)
            plan.limit.setCurrentIndex(0)
            plan.start()
            QTest.qWait(60)
            on_screen={p['id'] for x,y,rows in m.atlas.pins for p in rows}
            assert on_screen-m.book.done=={p['id'] for p in plan.stops}
            assert len(plan.stops)<len(m.visible)
            plan.focus()
            QTest.qWait(60)
            x,y,ids=next((x,y,ids) for x,y,ids in m.atlas.pins if len(hit(m.atlas.pins,QPointF(x,y),m.atlas.sz))==1)
            done=m.book.done.copy()
            QTest.mouseClick(m.atlas,Qt.RightButton,pos=QPoint(round(x),round(y)))
            assert done ^ m.book.done=={ids[0]['id']}
            m.undo_quick()
            assert done==m.book.done
            m.quick_click([second,third],False)
            assert m.quick and done==m.book.done
            m.quick.choose(m,third['id'])
            assert m.book.done==done|{third['id']}
            m.quick_mark.setChecked(False)
            m.quick_click([second])
            assert second['id'] not in m.book.done
            m.search.setText('BC0501')
            assert all(p['id']=='BC0501' for p in plan.stops)
            m.layers.setCurrentIndex(1)
            assert not plan.running and plan.game_frame is None
            m.search.clear()
            m.preset('all')
            plan.scope.setCurrentIndex(0)
            plan.start()
            assert plan.stops and all(p['layer']==m.layer for p in plan.stops)
            m.preset('none')
            assert not plan.stops
            plan.stop()
            print('Routes, filters, scope, advance, skip, undo, grouped selection, right-click, indoor PASS')
        finally:m.close()
smoke()
