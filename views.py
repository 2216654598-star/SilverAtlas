from common import *
from routes import draw_route
from PySide6.QtGui import QTransform

class Atlas(QWidget):
    """Zoomable local atlas, and a second mode for testing a screenshot offline."""
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.pic=QImage()
        self.lastlayer=None
        self.pins=[]
        self.z=0
        self.drag=None
        self.setMinimumSize(360,300)
        self.setMouseTracking(True)
        self.setCursor(Qt.OpenHandCursor)
        self.sample=None
        self.pos=None
        self.heading=None
        self.stale=False
        self.lastdraw=0
        self.levels={}
        self.over=None
        self.raster=1
    def load(self,layer):
        if self.lastlayer!=layer or self.sample:
            self.lastlayer=layer
            self.sample=None
            # Keep the full logical coordinate system, but a lighter display bitmap.
            self.raster=2 if layer=='map' else 1
            self.pic=QImage(str(BASE/LAYERS[layer]['path']))
            if self.raster>1:
                self.pic=self.pic.scaledToWidth(self.pic.width()//self.raster,Qt.SmoothTransformation)
            self.pos=None
            self.levels.clear()
            self.fit()
    def fit(self):
        if self.pic.isNull():return
        self.z=min(self.width()/self.pic.width(),self.height()/self.pic.height())/self.raster
        self.zmin=self.z*.65
        self.focus(self.pic.width()*self.raster/2,self.pic.height()*self.raster/2)
    def focus(self,x,y):
        self.offset=QPointF(self.width()*.5-x*self.z,self.height()*.5-y*self.z)
        self.update()
    def resizeEvent(self,e):
        if e.oldSize().width()<1 or not self.z:self.fit()
        else:
            self.offset+=QPointF((e.size().width()-e.oldSize().width())/2,(e.size().height()-e.oldSize().height())/2)
    def zoom(self,a,at=None):
        if not self.z:return
        pt=at if at is not None else QPointF(self.width()/2,self.height()/2)
        before=self.z
        self.z=max(self.zmin,min(8,self.z*a))
        self.offset=pt-(pt-self.offset)*(self.z/before)
        self.update()
    def wheelEvent(self,e):
        self.zoom(1.2**(e.angleDelta().y()/120),e.position())
    def mousePressEvent(self,e):
        if e.button()==Qt.RightButton and self.pins:
            self.app.quick_click(hit(self.pins,e.position(),self.sz))
            return
        if e.button()==Qt.LeftButton:
            self.drag=e.position(),self.offset
            self.setCursor(Qt.ClosedHandCursor)
    def mouseMoveEvent(self,e):
        if self.drag:
            self.offset=self.drag[1]+e.position()-self.drag[0]
            self.update()
            return
        points=hit(self.pins,e.position(),self.sz) if self.pins else []
        self.setCursor(Qt.PointingHandCursor if points else Qt.OpenHandCursor)
        self.setToolTip('\n'.join(f'{p["id"]}   {p["name"]}' for p in points[:6]))
    def mouseReleaseEvent(self,e):
        if not self.drag:return
        delta=e.position()-self.drag[0]
        self.drag=None
        self.setCursor(Qt.OpenHandCursor)
        if delta.manhattanLength()<5 and self.pins:
            pts=hit(self.pins,e.position(),self.sz)
            if pts:self.app.details(pts)
        elif delta.manhattanLength()>=5 and self.app.active:self.app.local_follow.setChecked(False)
    def pin_size(self):
        return int(np.clip(21+5*math.log2(max(.3,self.z)),17,34))
    def show_shot(self,img,solution):
        self.raster=1
        self.pic=photo(img)
        self.sample=solution
        self.levels.clear()
        self.fit()
        mode,(x,y,X,Y),fix=solution
        if mode=='mini':
            self.z=min(self.width()/(X-x),self.height()/(Y-y))*.86
            self.focus((x+X)/2,(y+Y)/2)
    def paintEvent(self,e):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor('#101922'))
        if not self.z or self.pic.isNull():p.end();return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        ox,oy=self.offset.x(),self.offset.y()
        dst=QRectF(ox,oy,self.pic.width()*self.z*self.raster,self.pic.height()*self.z*self.raster)
        level=4 if self.z*self.raster<.26 else 2 if self.z*self.raster<.53 else 1
        if level not in self.levels:
            self.levels[level]=self.pic.scaledToWidth(self.pic.width()//level,Qt.SmoothTransformation) if level>1 else self.pic
        im=self.levels[level]
        p.drawImage(dst,im)
        v=np.float64([[self.z,0,ox],[0,self.z,oy]])
        self.sz=self.pin_size()
        if self.sample:
            mode,(x,y,X,Y),fix=self.sample
            a=self.app.mark_size(mode,fix.zoom,self.pic.height())
            raw=pins_for(self.app,fix.matrix,(X-x,Y-y),mode,a)
            self.pins=[((x+u)*self.z+ox,(y+v)*self.z+oy,items) for u,v,items in raw]
            self.sz=max(11,min(74,round(self.z*a)))
            matrix=self.z*fix.matrix
            matrix[:,2]+=[ox+self.z*x,oy+self.z*y]
            draw_route(p,self.app,matrix,QRectF(ox+x*self.z,oy+y*self.z,(X-x)*self.z,(Y-y)*self.z),mode=='mini',self.sz)
            paint_pins(p,self.app,self.pins,self.sz,mode=='mini',self.app.opacity.value()*.01)
        else:
            draw_route(p,self.app,v,QRectF(self.rect()),size=self.sz)
            self.pins=pins_for(self.app,v,(self.width(),self.height()),'atlas',self.sz)
            paint_pins(p,self.app,self.pins,self.sz)
            if self.pos:
                pt=QPointF(*project(v,self.pos))
                player(p,pt,self.stale,self.heading)
                p.setPen(QColor('#13232c'))
                p.setBrush(QColor(GOLD if self.stale else TURQ))
                if self.stale or self.heading is None or not self.app.route.stops:
                    for dx,dy in ((23,-13),(-99,-13),(-38,23),(-38,-49)):
                        r=QRectF(pt.x()+dx,pt.y()+dy,76,26)
                        if not QRectF(self.rect()).contains(r):continue
                        margin=self.sz*.6
                        reserved=r.adjusted(-margin,-margin,margin,margin)
                        if any(reserved.contains(x,y) for x,y,_ in self.pins):continue
                        p.drawRoundedRect(r,7,7)
                        p.drawText(r,Qt.AlignCenter,'上次位置' if self.stale else ('方向未知' if self.heading is None else '角色位置'))
                        break
        p.end()

class Trail(QWidget):
    """A wholly click-through window, separate from the clickable pin mask."""
    def __init__(self,app):
        super().__init__(None,Qt.FramelessWindowHint|Qt.Tool|Qt.WindowStaysOnTopHint|
                         Qt.WindowDoesNotAcceptFocus|Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.app=app
        self.setWindowTitle('白银图鉴 · 路线')
    def paintEvent(self,e):
        p=QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(),Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setOpacity(self.app.opacity.value()*.01)
        draw_route(p,self.app,self.matrix,QRectF(self.rect()),self.mini,self.sz)
        p.end()

class MarkerClicks:
    """Commit once, on release over the same marker(s), and never after a drag."""
    pressed=None
    def begin_click(self,button,pos):
        self.pressed=None
        if button not in (Qt.LeftButton,Qt.RightButton) or not self.can_click():return
        if button==Qt.RightButton and not self.app.quick_mark.isChecked():return
        rows=hit(self.pins,pos,self.sz)
        if rows:self.pressed=(button,pos,{r['id'] for r in rows},time.monotonic())
    def end_click(self,button,pos):
        pressed,self.pressed=self.pressed,None
        if not pressed or not self.can_click():return
        original,start,keys,at=pressed
        if button!=original or (pos-start).manhattanLength()>6 or time.monotonic()-at>1.8:return
        rows=hit(self.pins,pos,self.sz)
        if keys!={r['id'] for r in rows}:return
        if button==Qt.LeftButton:self.app.details(rows,True)
        else:self.app.quick_click(rows,True)
    def mousePressEvent(self,e):
        self.begin_click(e.button(),e.position())
    def mouseReleaseEvent(self,e):
        self.end_click(e.button(),e.position())

class Overlay(MarkerClicks,QWidget):
    """A native, non-activating desktop window. Only marker circles can accept clicks."""
    def __init__(self,app):
        super().__init__(None,Qt.FramelessWindowHint|Qt.Tool|Qt.WindowStaysOnTopHint|
                         Qt.WindowDoesNotAcceptFocus|Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setWindowTitle('白银图鉴 · 独立图层')
        self.app=app
        self.accepting=False
        self.pressed=None
        self.pins=[]
        self.key=None
        self.frame=None
        self.trail=Trail(app)
        self.notice=QLabel(None,Qt.FramelessWindowHint|Qt.Tool|Qt.WindowStaysOnTopHint|
                          Qt.WindowDoesNotAcceptFocus|Qt.WindowTransparentForInput)
        self.notice.setAttribute(Qt.WA_ShowWithoutActivating)
        self.notice.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.notice.setStyleSheet('background:#10232e;color:#86f3d8;border:1px solid #58c6b6;'
                                  'padding:7px 16px;font-weight:600')
        self.notice_timer=QTimer(self,singleShot=True,interval=1550)
        self.notice_timer.timeout.connect(self.notice.hide)
    def notify(self,message):
        if not self.frame or not self.app.current_target(self.frame[0]):return
        self.notice.setText(message)
        self.notice.adjustSize()
        self.notice.setScreen(self.screen())
        rect=self.geometry()
        screen=self.screen().availableGeometry()
        x=rect.center().x()-self.notice.width()//2
        y=rect.bottom()+10 if self.mini else rect.top()-self.notice.height()-8
        self.notice.move(max(screen.left(),min(x,screen.right()-self.notice.width())),max(screen.top(),y))
        self.notice.show()
        self.notice_timer.start()
    def can_click(self):
        return (self.accepting and self.isVisible() and self.frame is not None and
                self.app.current_target(self.frame[0]))
    def clear(self):
        self.pressed=None
        self.notice.hide()
        self.notice_timer.stop()
        self.hide()
        self.trail.hide()
        self.frame=None
        self.key=None
        self.pins=[]
    def refresh(self):
        if self.frame and self.app.active:self.sync(*self.frame)
    def sync(self,target,result):
        mode,(x,y,X,Y),fix=result
        app=self.app
        click=app.clickable(mode)
        self.mini=mode=='mini'
        self.frame=(target,result)
        left,top=target[1]+x,target[2]+y
        screen=None
        for s in QApplication.screens():
            g=s.geometry()
            if QRect(g.topLeft(),g.size()*s.devicePixelRatio()).contains(QPoint(left+(X-x)//2,top+(Y-y)//2)):
                screen=s;break
        screen=screen or QApplication.primaryScreen()
        dpr=screen.devicePixelRatio()
        origin=screen.geometry().topLeft()
        key=(target,mode,click,dpr,tuple(fix.matrix.ravel().round(5)),app.serial)
        if key==self.key:return
        self.key=key
        if click!=self.accepting:
            self.pressed=None
            self.hide()
            self.setWindowFlag(Qt.WindowTransparentForInput,not click)
            self.setAttribute(Qt.WA_TransparentForMouseEvents,not click)
            self.accepting=click
        self.setScreen(screen)
        self.setGeometry(origin.x()+round((left-origin.x())/dpr),origin.y()+round((top-origin.y())/dpr),
                         round((X-x)/dpr),round((Y-y)/dpr))
        sz=app.mark_size(mode,fix.zoom,target[4])
        self.sz=max(9,round(sz/dpr))
        if (app.route.stops or app.guide.line_target()) and app.route.on_game.isChecked():
            trail=self.trail
            trail.matrix=fix.matrix/dpr
            trail.mini=self.mini
            trail.sz=self.sz
            trail.setScreen(screen)
            trail.setGeometry(self.geometry())
            if not trail.isVisible():
                trail.show()
                if self.isVisible():self.raise_()
            trail.update()
        else:self.trail.hide()
        raw=pins_for(app,fix.matrix,(X-x,Y-y),mode,sz)
        self.pins=[(u/dpr,v/dpr,items) for u,v,items in raw]
        if not self.pins:
            self.pressed=None
            self.hide()
            return
        if click:
            region=QRegion()
            r=math.ceil(self.sz*.57)
            for u,v,items in self.pins:
                region=region.united(QRegion(round(u)-r,round(v)-r,2*r,2*r,QRegion.Ellipse))
            self.setMask(region)
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.clearMask()
        if not self.isVisible():
            self.show()
            # Qt may keep WS_EX_TRANSPARENT when it reuses our own layered HWND.
            # Only ever adjust this widget's window style.
            own=int(self.winId())
            get_style=bind(user,'GetWindowLongW',W.LONG,W.HWND,C.c_int)
            set_style=bind(user,'SetWindowLongW',W.LONG,W.HWND,C.c_int,W.LONG)
            style=get_style(own,-20)
            set_style(own,-20,(style & ~0x20) if click else (style | 0x20))
        self.update()
    def paintEvent(self,e):
        p=QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(),Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        paint_pins(p,self.app,self.pins,self.sz,self.mini,self.app.opacity.value()*.01)
        p.end()
    def nativeEvent(self,eventType,message):
        # Only this widget's own Windows messages. A non-activating layered HWND
        # can get button messages which Qt never turns into widget mouse events.
        msg=W.MSG.from_address(int(message))
        code=msg.message
        if code==0x0021:return True,3  # WM_MOUSEACTIVATE -> MA_NOACTIVATE
        if code==0x001F:self.pressed=None  # WM_CANCELMODE
        if self.accepting and code in (0x0201,0x0202,0x0203,0x0204,0x0205,0x0206):
            pos=QPointF(C.c_short(msg.lParam).value,C.c_short(msg.lParam>>16).value)/self.devicePixelRatio()
            button=Qt.LeftButton if code<=0x0203 else Qt.RightButton
            if code in (0x0201,0x0204):self.begin_click(button,pos)
            elif code in (0x0202,0x0205):self.end_click(button,pos)
            else:self.pressed=None  # Do not undo the first mark with a double-click.
            return True,0  # Avoid a second dispatch and WM_CONTEXTMENU on right release.
        return super().nativeEvent(eventType,message)

class MarkBoard(MarkerClicks,QDialog):
    """A regular foreground window using the last projection and local artwork."""
    bar=49
    def __init__(self,app,overlay):
        super().__init__(None,Qt.Window|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.app=app
        self.setWindowTitle('白银图鉴 · 定格标记')
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setScreen(overlay.screen())
        rect=overlay.geometry().adjusted(0,-self.bar,0,0)
        if rect.top()<self.screen().availableGeometry().top():
            rect.moveTop(self.screen().availableGeometry().top())
        self.setGeometry(rect)
        self.setMouseTracking(True)
        self.toolbar=QFrame(self)
        self.toolbar.setGeometry(0,0,self.width(),self.bar)
        tools=QHBoxLayout(self.toolbar)
        tools.setContentsMargins(12,5,10,5)
        tools.addWidget(label('定格标记','green'))
        hint='左键详情  ·  右键标记' if app.quick_mark.isChecked() else '左键详情  ·  右键标记已关闭'
        tools.addWidget(label(hint+'   /   取图已暂停'))
        self.tip=label('','gold')
        tools.addWidget(self.tip,1)
        tools.addWidget(button('关闭  ·  Esc',self.reject))
        target,(_,box,fix)=overlay.frame
        self.wh=box[2]-box[0],box[3]-box[1]
        self.dpr=overlay.devicePixelRatio()
        self.sz=overlay.sz
        self.raw_size=app.mark_size('big',fix.zoom,target[4])
        self.fix=fix
        self.matrix=fix.matrix/self.dpr
        self.matrix[1,2]+=self.bar
        self.map_image=app.atlas.pic
        self.raster=app.atlas.raster
        self.refresh()
    def can_click(self):
        return self.isVisible() and self.app.board is self
    def changeEvent(self,event):
        if event.type()==QEvent.ActivationChange and self.isVisible() and not self.isActiveWindow():
            QTimer.singleShot(0,self.close_if_inactive)
        super().changeEvent(event)
    def close_if_inactive(self):
        if self.isVisible() and not self.isActiveWindow() and not QApplication.activePopupWidget():
            self.reject()
    def refresh(self):
        raw=pins_for(self.app,self.fix.matrix,self.wh,'big',self.raw_size)
        self.pins=[(x/self.dpr,y/self.dpr+self.bar,rows) for x,y,rows in raw]
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor('#101f29'))
        area=QRectF(self.rect()).adjusted(0,self.bar,0,0)
        p.setClipRect(area)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        (a,b,x),(c,d,y)=self.matrix
        r=self.raster
        p.save()
        p.setTransform(QTransform(a*r,c*r,b*r,d*r,x,y))
        p.drawImage(0,0,self.map_image)
        p.restore()
        if self.app.route.on_game.isChecked():
            draw_route(p,self.app,self.matrix,area,size=self.sz)
        paint_pins(p,self.app,self.pins,self.sz)
        p.end()
    def mouseMoveEvent(self,e):
        over=hit(self.pins,e.position(),self.sz)
        self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)

class Picker(QWidget):
    def __init__(self,im,mode,box):
        super().__init__()
        self.im=im
        self.mode=mode
        self.box=box
        self.begin=None
        self.setMinimumSize(440,275)
        self.setCursor(Qt.CrossCursor)
    def paintEvent(self,e):
        p=QPainter(self)
        w,h=self.im.width(),self.im.height()
        p.fillRect(self.rect(),QColor('#101922'))
        self.f=min(self.width()/w,self.height()/h)
        self.off=QPointF((self.width()-w*self.f)/2,(self.height()-h*self.f)/2)
        p.translate(self.off)
        p.scale(self.f,self.f)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(0,0,self.im)
        p.setPen(QPen(QColor(TURQ),2/self.f))
        p.setBrush(QColor(0,210,160,26))
        x,y,X,Y=self.box
        r=QRectF(x,y,X-x,Y-y)
        if self.mode=='mini':
            p.drawEllipse(r)
            p.drawLine(r.center()+QPointF(-10,0),r.center()+QPointF(10,0))
            p.drawLine(r.center()+QPointF(0,-10),r.center()+QPointF(0,10))
        else:p.drawRect(r)
        p.end()
    def pt(self,e):
        q=(e.position()-self.off)/self.f
        return np.array([np.clip(q.x(),0,self.im.width()),np.clip(q.y(),0,self.im.height())])
    def mousePressEvent(self,e):
        self.begin=self.pt(e)
    def mouseMoveEvent(self,e):
        if self.begin is None:return
        q=self.pt(e)
        if self.mode=='mini':
            x,y=self.begin
            radius=min(np.linalg.norm(q-self.begin),x,y,self.im.width()-x,self.im.height()-y)
            self.box=tuple(map(round,(x-radius,y-radius,x+radius,y+radius)))
        else:self.box=tuple(map(round,(*np.minimum(q,self.begin),*np.maximum(q,self.begin))))
        self.update()
    def mouseReleaseEvent(self,e):
        self.mouseMoveEvent(e)
        self.begin=None

def pick_roi(app,img,mode):
    d=QDialog(app)
    d.setWindowTitle("地图校准")
    d.resize(1110,735)
    l=QVBoxLayout(d)
    w,h=img.shape[1::-1]
    picker=Picker(photo(img),mode,boxes((w,h),app.areas)[mode])
    l.addWidget(label('按住小地图的圆心，拖到地图内圈边缘。十字应对准角色中心。' if mode=='mini' else '从左上拖到右下，框住地图纹理，尽量排除边缘菜单、缩放条和 UID。','heading'))
    l.addWidget(picker,1)
    def accept():
        x,y,X,Y=picker.box
        if min(X-x,Y-y)<64:
            feedback(d,'选区过小，请重新拖动。')
            return
        app.areas[mode]=[x/w,y/h,X/w,Y/h]
        app.save_settings()
        app.tracker.reset()
        d.accept()
    l.addLayout(row(label(f'{w} × {h}   /   保存比例，不保存截图'),None,button('取消',d.reject),button('保存并验证',accept,'accent')))
    return d.exec()==QDialog.Accepted

def popup_settings(dialog,over):
    dialog.over=over
    dialog.setAttribute(Qt.WA_DeleteOnClose)
    if over:
        dialog.setWindowFlags(Qt.Tool|Qt.WindowStaysOnTopHint|Qt.WindowDoesNotAcceptFocus|Qt.WindowCloseButtonHint|Qt.WindowTitleHint)
        dialog.setAttribute(Qt.WA_ShowWithoutActivating)

class MarkChoice(QDialog):
    def __init__(self,app,rows,over):
        super().__init__(None if over else app)
        popup_settings(self,over)
        self.setWindowTitle('选择要标记的点位')
        self.resize(370,min(460,74+len(rows)*48))
        v=QVBoxLayout(self)
        box,items=panel()
        items.setContentsMargins(2,2,2,2)
        for rec in rows:
            key=rec['id']
            action='撤销' if key in app.book.done else '获得'
            b=button(f'{action}   {key}    {rec["name"]}',lambda k=key:self.choose(app,k))
            b.setIcon(QIcon(app.art.icons[rec['itemId']]))
            items.addWidget(b)
        items.addStretch()
        v.addWidget(scroll(box))
        v.addWidget(button('取消',self.close,'flat'))
    def choose(self,app,key):
        app.mark_one(key)
        self.close()

class Record(QDialog):
    def __init__(self,app,rows,over):
        super().__init__(None if over else app)
        self.app=app
        self.rows=rows
        popup_settings(self,over)
        self.setWindowTitle("点位详情 · 白银图鉴")
        self.resize(450,550)
        self.v=QVBoxLayout(self)
        self.v.setContentsMargins(16,15,16,15)
        self.v.setSpacing(12)
        self.choice=QComboBox()
        for rec in rows:
            self.choice.addItem(rec['id']+'   '+rec['name'])
        self.choice.setVisible(len(rows)>1)
        self.choice.currentIndexChanged.connect(self.show_rec)
        self.v.addWidget(self.choice)
        self.head=label('','heading',True)
        self.v.addWidget(self.head)
        self.meta=label('','gold',True)
        self.v.addWidget(self.meta)
        self.preview=QPushButton('查看原站点位照片')
        self.preview.setMinimumHeight(48)
        self.preview.clicked.connect(self.fetch)
        self.v.addWidget(self.preview)
        self.notes=QTextBrowser()
        self.v.addWidget(self.notes,1)
        self.mark=button('',self.toggle,'accent')
        self.v.addLayout(row(button('网站详情',self.open_site),self.mark,button('关闭',self.close)))
        self.photo=None
        self.reply=None
        self.show_rec(0)
    def show_rec(self,index):
        rec=self.rec=self.rows[index]
        x,y=rec['xy']
        self.head.setText(rec.get('title') or rec['name'])
        self.meta.setText(f"{rec['id']}    ·    {rec['name']}    ·    {x:.0f}, {4096-y if rec['layer']=='map' else y:.0f}")
        self.preview.setVisible(rec.get('image','').startswith('./assets/screenshots/'))
        self.preview.setText('加载原站照片  ↗')
        self.preview.setIcon(QIcon())
        self.preview.setIconSize(QSize(1,1))
        self.photo=None
        guide=[]
        if rec.get('range'):guide.append('范围线索，图标位于参考区域中心。')
        if rec.get('provisional'):guide.append('原站标为待核实点位。')
        if rec.get('indoor'):guide.append(LAYERS[rec['layer']]['name'])
        seen=set()
        for obj in [rec,rec.get('catalog',{}),rec.get('errand',{}),rec.get('anecdote',{})]:
            if not isinstance(obj,dict):continue
            for k in ('note','rewardNote','objective','place','gate','speakers','opening','summary','desc','hint'):
                text=obj.get(k)
                if isinstance(text,str) and text.strip() and text not in seen:
                    guide.append(text.strip())
                    seen.add(text)
        note=self.app.book.saved.get('__notes',{}).get(rec['id'],'')
        if note and note not in seen:guide.append('存档笔记\n'+note)
        if rec.get('rewards'):
            guide.append('奖励\n'+'\n'.join(f"{item['name']}  × {item['count']}" for item in rec['rewards']))
        if not guide:guide.append('此点位没有附加文字说明。可在原站查看完整档案。')
        self.notes.setPlainText('\n\n'.join(guide))
        self.refresh()
        if self.app.photos.isChecked() and not self.preview.isHidden():self.fetch()
    def open_site(self):
        self.app.site.open(self.rec['id'])
    def fetch(self):
        if self.photo:
            dialog=QDialog(self)
            dialog.setWindowTitle(self.rec['name'])
            l=QVBoxLayout(dialog)
            lab=QLabel()
            lab.setPixmap(self.photo.scaled(self.screen().availableSize()*.8,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            l.addWidget(lab)
            dialog.exec()
            return
        rec=self.rec
        path=rec.get('image','')
        if not path.startswith('./assets/screenshots/') or '..' in path[2:]:return
        self.preview.setText('正在读取原站照片…')
        req=QNetworkRequest(QUrl(SITE+path[2:]))
        req.setTransferTimeout(12000)
        req.setAttribute(QNetworkRequest.RedirectPolicyAttribute,QNetworkRequest.SameOriginRedirectPolicy)
        reply=self.app.net.get(req)
        self.reply=reply
        reply.finished.connect(self.loaded)
    def loaded(self):
        reply=self.sender()
        reply.deleteLater()
        if self.reply!=reply or reply.url()!=QUrl(SITE+self.rec.get('image','')[2:]):return
        px=QPixmap()
        if reply.error()!=QNetworkReply.NoError or not px.loadFromData(reply.readAll()):
            self.preview.setText('照片未加载，点击重试')
            return
        self.photo=px
        self.preview.setText('')
        self.preview.setIcon(QIcon(px))
        self.preview.setIconSize(QSize(379,211))
    def toggle(self):
        k=self.rec['id']
        self.app.record({k:k not in self.app.book.done})
        self.refresh()
    def refresh(self):
        self.mark.setText('已获得  ·  撤销' if self.rec['id'] in self.app.book.done else '标记为已获得')
