from common import *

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
        self.sz=int(np.clip(21+5*math.log2(max(.3,self.z)),17,34))
        if self.sample:
            mode,(x,y,X,Y),fix=self.sample
            a=self.app.mark_size(mode,fix.zoom,self.pic.height())
            raw=pins_for(self.app,fix.matrix,(X-x,Y-y),mode,a)
            self.pins=[((x+u)*self.z+ox,(y+v)*self.z+oy,items) for u,v,items in raw]
            self.sz=max(11,min(74,round(self.z*a)))
            paint_pins(p,self.app,self.pins,self.sz,mode=='mini',self.app.opacity.value()*.01)
        else:
            self.pins=pins_for(self.app,v,(self.width(),self.height()),'atlas',self.sz)
            paint_pins(p,self.app,self.pins,self.sz)
            if self.pos:
                pt=QPointF(*project(v,self.pos))
                player(p,pt,self.stale)
                p.setPen(QColor('#13232c'))
                p.setBrush(QColor(GOLD if self.stale else TURQ))
                r=QRectF(pt.x()+15,pt.y()-13,76,26)
                p.drawRoundedRect(r,7,7)
                p.drawText(r,Qt.AlignCenter,'上次位置' if self.stale else '角色位置')
        p.end()

class Overlay(QWidget):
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
        self.pins=[]
        self.key=None
    def clear(self):
        self.hide()
        self.key=None
        self.pins=[]
    def sync(self,target,result):
        mode,(x,y,X,Y),fix=result
        app=self.app
        click=mode=='big' and app.click.isChecked()
        self.mini=mode=='mini'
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
            self.hide()
            self.setWindowFlag(Qt.WindowTransparentForInput,not click)
            self.setAttribute(Qt.WA_TransparentForMouseEvents,not click)
            self.accepting=click
        self.setScreen(screen)
        self.setGeometry(origin.x()+round((left-origin.x())/dpr),origin.y()+round((top-origin.y())/dpr),
                         round((X-x)/dpr),round((Y-y)/dpr))
        sz=app.mark_size(mode,fix.zoom,target[4])
        self.sz=max(9,round(sz/dpr))
        raw=pins_for(app,fix.matrix,(X-x,Y-y),mode,sz)
        self.pins=[(u/dpr,v/dpr,items) for u,v,items in raw]
        if not self.pins:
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
    def mousePressEvent(self,e):
        if self.accepting and e.button()==Qt.LeftButton:
            ids=hit(self.pins,e.position(),self.sz)
            if ids:self.app.details(ids,True)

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

class Record(QDialog):
    def __init__(self,app,rows,over):
        super().__init__(None if over else app)
        self.app=app
        self.rows=rows
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("点位详情 · 白银图鉴")
        if over:self.setWindowFlag(Qt.WindowStaysOnTopHint)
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
