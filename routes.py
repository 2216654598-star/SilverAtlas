"""Visit-order planning in map coordinates. No game input or terrain inference."""
from common import *
from PySide6.QtGui import QPolygonF

def visit_order(records,origin,limit=0):
    """Nearest neighbour with bounded open-path 2-opt. Keep the nearest stop first."""
    if not records:return []
    xy=np.asarray([p['xy'] for p in records],dtype=np.float64)
    indices=np.arange(len(xy))
    at=np.asarray(origin)
    order=[]
    for _ in range(min(limit or len(xy),len(xy))):
        delta=xy[indices]-at
        j=np.einsum('ij,ij->i',delta,delta).argmin()
        k=indices[j]
        order.append(k)
        at=xy[k]
        indices[j]=indices[-1]
        indices=indices[:-1]
    order=np.asarray(order)
    # Compute improvements for all equal-length windows together. Only commit disjoint edits.
    for _ in range(2):
        pts=xy[order]
        for span in range(2,min(32,len(pts)-1)):
            a,b,c,d=pts[:-span-1],pts[1:-span],pts[span:-1],pts[span+1:]
            dist=lambda v:np.hypot(v[:,0],v[:,1])
            gain=dist(a-b)+dist(c-d)-dist(a-c)-dist(b-d)
            end=0
            for j in np.flatnonzero(gain>.05):
                if j<end:continue
                end=j+span+1
                order[j+1:end]=order[j+1:end][::-1]
                pts[j+1:end]=pts[j+1:end][::-1]
    return [records[i] for i in order]

class RoutePanel(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.running=False
        self.stops=[]
        self.xy=np.empty((0,2))
        self.skipped=set()
        self.area=None
        self.game_frame=None
        self.game_height=1440
        self.uses_player=False
        self.origin=None
        self.version=0
        self.last_candidates=None
        v=QVBoxLayout(self)
        v.setContentsMargins(10,11,10,10)
        v.setSpacing(9)
        v.addWidget(label('收集路线','heading'))
        self.scope=QComboBox()
        self.scope.addItems(['当前楼层 · 全部筛选结果','仅本地地图当前视野','仅最近一次游戏地图画面'])
        self.scope.setToolTip('范围在规划时确定。拖动、缩放后可重新规划。')
        v.addWidget(self.scope)
        self.origin_mode=QComboBox()
        self.origin_mode.addItems(['从角色位置出发','从当前视野中心出发'])
        v.addWidget(self.origin_mode)
        self.limit=QComboBox()
        for n in [0,10,20,50,100]:
            self.limit.addItem('全部未获得点位' if not n else f'附近 {n} 个未获得点位',n)
        v.addWidget(self.limit)
        self.run=button('规划路线',self.start,'accent')
        self.end=button('结束',self.stop)
        v.addLayout(row(self.run,self.end))
        self.info=label('','green',True)
        self.desc=label('','gold',True)
        v.addWidget(self.info)
        v.addWidget(self.desc)
        self.actions=[button('定位',self.focus),button('详情',self.details),button('跳过',self.skip)]
        v.addLayout(row(*self.actions))
        self.collect=button('已获得，前往下一站',self.mark)
        v.addWidget(self.collect)
        self.list=QListWidget()
        self.list.setIconSize(QSize(22,22))
        self.list.setMinimumHeight(106)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(lambda item:self.focus(self.list.row(item)))
        self.list.itemDoubleClicked.connect(lambda item:self.details(self.list.row(item)))
        v.addWidget(self.list,1)
        self.on_game=check('在游戏图层显示路线',app.cfg.get('route_overlay',True),self.redraw)
        self.on_web=check('在原站窗口显示路线',False,self.redraw)
        self.on_web.setToolTip('将路线上的点位编号交给网页。角色位置使用副屏中的独立开关。')
        app.options['route_overlay']=self.on_game
        v.addWidget(self.on_game)
        v.addWidget(self.on_web)
        v.addWidget(label('只规划未获得点位，重叠图标逐个计算。连线表示访问顺序，未考虑道路、高差和障碍。','muted',True))
        for combo in [self.scope,self.origin_mode,self.limit]:
            combo.currentIndexChanged.connect(self.changed)
    def changed(self,*_):
        if self.running:self.start()
        else:self.render()
    def game_mask(self,xy,result,height):
        mode,(x,y,X,Y),fix=result
        size=self.app.mark_size(mode,fix.zoom,height)
        return pin_visibility(project(fix.matrix,xy),(X-x,Y-y),mode,size)
    def frame_mask(self,xy):
        a=self.app.atlas
        if self.scope.currentIndex()==2:
            return self.game_mask(xy,self.game_frame,self.game_height)
        if a.sample:
            _,(x,y,X,Y),fix=a.sample
            pts=project(fix.matrix,xy)+[x,y]
            keep=self.game_mask(xy,a.sample,a.pic.height())
            p=pts*a.z+[a.offset.x(),a.offset.y()]
            return keep&(p[:,0]>=0)&(p[:,0]<a.width())&(p[:,1]>=0)&(p[:,1]<a.height())
        p=xy*a.z+[a.offset.x(),a.offset.y()]
        return pin_visibility(p,(a.width(),a.height()),'atlas',a.pin_size())
    def center(self):
        a=self.app.atlas
        if self.scope.currentIndex()==2 and self.game_frame:
            _,(x,y,X,Y),fix=self.game_frame
            return fix.center(X-x,Y-y)
        xy=((a.width()/2-a.offset.x())/a.z,(a.height()/2-a.offset.y())/a.z)
        if not a.sample:return xy
        _,(x,y,X,Y),fix=a.sample
        return cv.invertAffineTransform(fix.matrix)@(xy[0]-x,xy[1]-y,1.)
    def start(self):
        a=self.app.atlas
        if self.scope.currentIndex()==2 and not self.game_frame:
            self.stop()
            self.info.setText('还没有游戏地图画面，请先读取截图或完成定位。')
            return
        self.area=None
        if self.scope.currentIndex():
            rows=[p for p in POINTS.values() if p['layer']==self.app.layer]
            self.area={p['id'] for p,ok in zip(rows,self.frame_mask(np.float64([p['xy'] for p in rows]))) if ok}
        self.running=True
        self.skipped.clear()
        self.uses_player=self.origin_mode.currentIndex()==0 and bool(a.pos)
        self.origin=a.pos if self.uses_player else self.center()
        self.rebuild()
    def candidates(self):
        return [p for p in self.app.visible if p['id'] not in self.app.book.done and
                p['id'] not in self.skipped and (self.area is None or p['id'] in self.area)]
    def filter_signature(self):
        return (self.app.layer,self.app.selected(),self.app.search.text().strip().lower(),
                self.app.unverified.isChecked())
    def rebuild(self):
        self.signature=self.filter_signature()
        rows=self.candidates()
        self.last_candidates={p['id'] for p in rows}
        self.stops=visit_order(rows,self.origin,self.limit.currentData())
        self.publish()
    def filters(self):
        if not self.running:
            self.render()
            return
        if self.signature!=self.filter_signature():
            if self.uses_player and self.app.atlas.pos:self.origin=self.app.atlas.pos
            self.rebuild()
            return
        available={p['id'] for p in self.candidates()}
        if available==self.last_candidates:return
        if not available.issubset(self.last_candidates):
            self.rebuild()
            return
        # A mark advances this batch without shuffling every other stop.
        self.last_candidates=available
        old=self.stops
        self.stops=[p for p in old if p['id'] in available]
        if len(old)!=len(self.stops):self.publish()
    def located(self):
        if self.running and self.origin_mode.currentIndex()==0 and not self.uses_player:
            self.origin=self.app.atlas.pos
            self.uses_player=True
            self.rebuild()
    def update_label(self):
        if not self.stops:return
        text='角色位置' if self.uses_player else '视野中心'
        if self.uses_player and self.app.atlas.stale:text='上次位置'
        self.info.setText(f'从{text}出发  ·  剩余 {len(self.stops)} 站')
    def publish(self):
        self.app.guide.reconcile(publishing=True)
        self.xy=np.asarray([p['xy'] for p in self.stops],dtype=float).reshape(-1,2)
        self.render()
        self.redraw()
    def redraw(self,*_):
        self.version+=1
        self.app.serial+=1
        self.app.atlas.update()
        self.app.overlay.refresh()
        self.app.site.update_route()
    def render(self):
        self.run.setText('重新规划' if self.running else '规划路线')
        self.end.setEnabled(self.running)
        for b in [*self.actions,self.collect]:b.setEnabled(bool(self.stops))
        self.list.clear()
        self.desc.setText('')
        if not self.running:
            self.info.setText(f'当前筛选有 {len(self.candidates())} 个未获得点位')
            self.desc.setText('未定位时采用视野中心。更改筛选后路线随之更新。')
        elif not self.stops:
            self.info.setText('本批没有剩余点位' if self.last_candidates or self.skipped else '所选范围没有未获得点位')
            self.desc.setText('可更改筛选或重新规划。')
        else:
            self.update_label()
            p=self.stops[0]
            self.desc.setText(f'下一站   {p["id"]}   {p["name"]}')
            for i,rec in enumerate(self.stops[:50]):
                title=f'{i+1:02d}   {rec["id"]}  {TYPES[rec["itemId"]][1]}'
                item=QListWidgetItem(QIcon(self.app.art.icons[rec['itemId']]),title)
                item.setToolTip(rec['name']+'  ·  单击定位，双击详情')
                self.list.addItem(item)
            self.list.setCurrentRow(0)
            self.list.setToolTip('列出接下来的 50 站，标记后自动补充。' if len(self.stops)>50 else '单击定位，双击详情')
    def stop(self):
        self.running=False
        self.stops=[]
        self.skipped.clear()
        self.area=None
        self.uses_player=False
        self.origin=None
        self.publish()
    def mark(self):
        if self.stops:self.app.record({self.stops[0]['id']:True})
    def skip(self,key=None):
        if not self.stops:return
        index=0 if key is None else next((i for i,r in enumerate(self.stops) if r['id']==key),None)
        if index is None:return
        self.skipped.add(self.stops.pop(index)['id'])
        self.last_candidates.difference_update(self.skipped)
        self.publish()
    def focus(self,i=0):
        if not 0<=i<len(self.stops):return
        a=self.app.atlas
        if a.sample:self.app.local()
        if self.app.active:self.app.local_follow.setChecked(False)
        a.z=max(.95,a.z)
        a.focus(*self.stops[i]['xy'])
    def details(self,i=0):
        if 0<=i<len(self.stops):self.app.details([self.stops[i]])

def draw_route(p,app,matrix,clip,mini=False,size=22):
    plan=app.route
    guide=app.guide.line_target()
    if not plan.stops and not guide:return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    path=QPainterPath()
    if mini:
        # Keep the live compass glyph legible, even when the route crosses it.
        path.setFillRule(Qt.OddEvenFill)
        path.addEllipse(clip)
        radius=min(clip.width(),clip.height())*.108
        path.addEllipse(clip.center(),radius,radius)
    else:path.addRect(clip)
    p.setClipPath(path,Qt.IntersectClip)
    route_xy=[guide['xy']] if guide else plan.xy
    stops=project(matrix,route_xy[:4] if mini else route_xy)
    # Markers sit above this layer. All route pixels let mouse events through.
    if len(stops)>1:
        line=QPolygonF([QPointF(float(x),float(y)) for x,y in stops])
        for color,width in [('#ac14202c',4.5),('#f7cf82',2.)]:
            p.setPen(QPen(QColor(color),width,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.drawPolyline(line)
    pos=app.atlas.pos if (guide or plan.uses_player) and app.atlas.pos else plan.origin
    start=QPointF(*project(matrix,pos))
    end=QPointF(*stops[0])
    p.setPen(QPen(QColor('#122f34'),5,Qt.SolidLine,Qt.RoundCap))
    p.drawLine(start,end)
    p.setPen(QPen(QColor(TURQ),2.6,Qt.DashLine,Qt.RoundCap))
    p.drawLine(start,end)
    vec=end-start
    if vec.manhattanLength()>36:
        unit=vec/math.hypot(vec.x(),vec.y())
        arrow=start+unit*min(math.hypot(vec.x(),vec.y())*.56,clip.width()*.32)
        side=QPointF(-unit.y(),unit.x())*5
        p.setPen(QPen(QColor('#15303b'),1.2))
        p.setBrush(QColor(TURQ))
        p.drawPolygon(QPolygonF([arrow+unit*7,arrow-unit*5+side,arrow-unit*5-side]))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor('#0b2931'),5))
    r=size/2+3
    p.drawEllipse(end,r,r)
    p.setPen(QPen(QColor(TURQ),2.5))
    p.drawEllipse(end,r,r)
    p.restore()
