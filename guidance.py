"""A locked exploration target. Consumes only the atlas's existing screen fixes."""
from common import *
from PySide6.QtGui import QFont, QFontMetrics, QLinearGradient
from routes import visit_order

ACTIONS=(704,705)
DEFAULT_KEYS=('Ctrl+Alt+G','Ctrl+Alt+H')

def bearing(pos,xy,heading):
    dx,dy=xy[0]-pos[0],xy[1]-pos[1]
    distance=math.hypot(dx,dy)
    if distance<2:return None,distance,'已到附近'
    angle=(math.degrees(math.atan2(dx,-dy))-(heading or 0))%360
    names=(('北','东北','东','东南','南','西南','西','西北') if heading is None else
           ('前方','右前方','右侧','右后方','后方','左后方','左侧','左前方'))
    return angle,distance,names[int((angle+22.5)//45)%8]

def key_pair(sequence):
    """Translate a single user-entered chord to RegisterHotKey arguments."""
    if sequence.isEmpty():return None
    if sequence.count()!=1:raise ValueError('每项只能设置一组按键')
    item=sequence[0]
    key=item.key().value
    mods=item.keyboardModifiers()
    if mods & ~(Qt.ControlModifier|Qt.ShiftModifier|Qt.AltModifier):
        raise ValueError('请使用 Ctrl、Alt 或 Shift 组合')
    mask=(int(bool(mods&Qt.AltModifier)) | 2*int(bool(mods&Qt.ControlModifier)) |
          4*int(bool(mods&Qt.ShiftModifier)))
    if Qt.Key_F1.value<=key<=Qt.Key_F11.value:
        key=0x70+key-Qt.Key_F1.value
    elif not ((65<=key<=90 or 48<=key<=57) and mask&3):
        raise ValueError('可用 F1–F11 或 Ctrl / Alt 加字母、数字')
    if (mask==3 and key in (0x77,0x78,0x79)) or (mask&1 and key==0x73):
        raise ValueError('该组合键已保留，请换一组')
    return mask|0x4000,key

def description(app,rec):
    note=app.book.saved.get('__notes',{}).get(rec['id'])
    fields=[note,rec.get('note'),rec.get('rewardNote')]
    for obj in (rec,rec.get('catalog',{}),rec.get('errand',{}),rec.get('anecdote',{})):
        fields.extend(obj.get(k) for k in ('hint','place','gate','objective','summary','desc'))
    for s in fields:
        if isinstance(s,str) and s.strip() and not re.match(r'^[a-zA-Z]+\.\w+\.',s):
            return ' '.join(s.split())
    if rec.get('rewards'):
        return '   ·   '.join(f"{i['name']} × {i['count']}" for i in rec['rewards'][:3])
    x,y=rec['xy']
    return f"地图坐标   {x:.0f}, {4096-y if rec['layer']=='map' else y:.0f}"

def play_area(window):
    _,x,y,w,h=window
    center=QPoint(x+w//2,y+h//2)
    for screen in QApplication.screens():
        g=screen.geometry()
        scale=screen.devicePixelRatio()
        if QRect(g.topLeft(),g.size()*scale).contains(center):break
    else:
        screen=QApplication.primaryScreen()
        g=screen.geometry()
        scale=screen.devicePixelRatio()
    offset=g.topLeft()
    return screen,QRect(offset+(QPoint(x,y)-offset)/scale,QSize(w,h)/scale)

class Compass(QWidget):
    """Only the explicitly opened position preview receives pointer input."""
    def __init__(self,guide,editing=False):
        flags=Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint
        if not editing:flags|=Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus
        super().__init__(None,flags)
        self.guide=guide
        self.editing=editing
        self.drag=None
        self.area=QRect()
        self.display=None
        self.painted_key=None
        self.setWindowTitle('白银图鉴 · '+('指示器位置预览' if editing else '探索指示器'))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents,not editing)
        if editing:self.setCursor(Qt.SizeAllCursor)
    def place(self):
        x,y=self.guide.xpos.value(),self.guide.ypos.value()
        offset=QPoint(round(max(0,self.area.width()-self.width())*x/1000),
                      round(max(0,self.area.height()-self.height())*y/1000))
        self.move(self.area.topLeft()+offset)
    def present(self,screen,area,rec,pos,heading):
        g=self.guide
        if self.screen()!=screen:self.setScreen(screen)
        self.area=area
        width=min(area.width(),556 if g.photo.isChecked() else 413)
        if self.size()!=QSize(width,115):self.resize(width,115)
        self.place()
        angle,dist,name=bearing(pos,rec['xy'],heading)
        display=(rec['id'],round(angle,1) if angle is not None else None,round(dist),
                 name,heading is None,g.linked(),g.hot_labels(),g.revision)
        if display!=self.display:
            self.display=display
            self.update()
        if not self.isVisible():self.show()
    def mousePressEvent(self,event):
        if self.editing and event.button()==Qt.LeftButton:
            self.drag=event.globalPosition().toPoint()-self.pos()
    def mouseMoveEvent(self,event):
        if self.drag is None:return
        delta=event.globalPosition().toPoint()-self.drag-self.area.topLeft()
        for slider,n,span in ((self.guide.xpos,delta.x(),self.area.width()-self.width()),
                              (self.guide.ypos,delta.y(),self.area.height()-self.height())):
            slider.setValue(round(1000*n/max(1,span)))
    def mouseReleaseEvent(self,event):
        self.drag=None
    def mouseDoubleClickEvent(self,event):
        if self.editing:self.guide.edit.setChecked(False)
    def hideEvent(self,event):
        self.painted_key=None
        super().hideEvent(event)
    def paintEvent(self,event):
        if not self.display:return
        key,angle,dist,direction,north,linked,keys,_=self.display
        rec=POINTS[key]
        g=self.guide
        p=QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        w=self.width()
        info_right=w-(154 if g.photo.isChecked() else 12)
        green='#70f0d1'
        def write(box,text,color,size=12,bold=False,center=False):
            font=QFont('Microsoft YaHei UI')
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor(color))
            flags=Qt.AlignCenter if center else Qt.AlignVCenter|Qt.AlignLeft
            p.drawText(box,flags,QFontMetrics(font).elidedText(text,Qt.ElideRight,int(box.width())))
        bg=QLinearGradient(0,0,w,100)
        bg.setColorAt(0,QColor(12,36,44,248))
        bg.setColorAt(1,QColor(13,23,34,242))
        p.setPen(QPen(QColor('#6c9c9d' if not self.editing else GOLD),1.3))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(1,1,w-2,113),15,15)
        p.save()
        p.translate(52,47)
        p.setBrush(QColor('#0a1d26'))
        p.setPen(QPen(QColor('#3a6768'),1))
        p.drawEllipse(QPointF(0,0),36,36)
        for i in range(24):
            p.setPen(QPen(QColor(GOLD if i==0 else '#77a8a9'),2 if i%6==0 else 1))
            p.drawLine(0,-34,0,-29 if i%6==0 else -32)
            p.rotate(15)
        p.setBrush(QColor(green))
        p.setPen(Qt.NoPen)
        if angle is None:
            p.drawEllipse(QPointF(0,0),10,10)
        else:
            p.rotate(angle)
            arrow=QPainterPath(QPointF(0,-26))
            arrow.lineTo(16,18)
            arrow.lineTo(0,9)
            arrow.lineTo(-16,18)
            arrow.closeSubpath()
            p.drawPath(arrow)
            arrow=QPainterPath(QPointF(0,-26))
            arrow.lineTo(16,18)
            arrow.lineTo(0,9)
            p.fillPath(arrow,QColor('#31bca8'))
        p.restore()
        write(QRectF(3,85,98,21),direction,green,13,True,True)
        p.setPen(QColor('#39505b'))
        p.drawLine(101,15,101,100)
        start=115
        length=info_right-start
        p.drawPixmap(start,11,23,23,g.app.art.icons[rec['itemId']])
        title=rec.get('title') or rec['name']
        if rec.get('title') and rec.get('region'):title+='  ·  '+rec['region']
        write(QRectF(start+29,8,length-29,27),title,'#fff1d5',16,True)
        basis='北朝上' if north else '角色朝向'
        source='路线' if linked else '锁定'
        kind=TYPES[rec['itemId']][1] if rec.get('title') else key
        where=('范围' if rec.get('range') else source)+' · '+kind
        write(QRectF(start,35,length-150,19),where,green,12,True)
        write(QRectF(start+length-146,35,146,19),f'{basis}   /   图距 {dist}',green,12,True)
        info=description(g.app,rec)
        if rec.get('title'):info=key+'  ·  '+info
        write(QRectF(start,56,length,21),info,'#d4e0e5',13)
        hint='拖动调整位置，双击完成' if self.editing else keys
        write(QRectF(start,81,length,23),hint,GOLD,12,True)
        if g.photo.isChecked():
            box=QRectF(w-145,11,134,93)
            path=QPainterPath()
            path.addRoundedRect(box,9,9)
            p.fillPath(path,QColor('#243946'))
            px=g.cache.get(key)
            if px:
                p.setClipPath(path)
                src=QRectF(px.rect())
                ratio=box.width()/box.height()
                if src.width()>src.height()*ratio:src.setWidth(src.height()*ratio)
                else:src.setHeight(src.width()/ratio)
                src.moveCenter(QRectF(px.rect()).center())
                p.drawPixmap(box,px,src)
            else:
                write(box,g.photo_state,'#bcced6',12,False,True)
        p.end()
        self.painted_key=key

class GuidePanel(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.window_target=None
        self.last_window=None
        self.last_fix=0.
        self.target=None
        self.skipped=set()
        self.registered=set()
        self.key_attempt=False
        self.keynames=list(app.cfg.get('guide_keys',DEFAULT_KEYS))
        if len(self.keynames)!=2 or not all(isinstance(s,str) for s in self.keynames):
            self.keynames=list(DEFAULT_KEYS)
        self.last_action=0.
        self.cache={}
        self.reply=None
        self.photo_key=None
        self.photo_state=''
        self.revision=0
        self.hud=Compass(self)
        self.preview=Compass(self,True)
        box=QVBoxLayout(self)
        box.setContentsMargins(10,10,10,8)
        box.setSpacing(8)
        box.addWidget(label('探索指示器','heading'))
        def option(key,title,default):
            item=check(title,app.cfg.get(key,default))
            app.options[key]=item
            box.addWidget(item)
            return item
        self.enabled=option('guide','探索时显示指示器',True)
        self.link=option('guide_link','联动路线与目标连线',True)
        self.photo=option('guide_photo','显示目标照片（联网）',False)
        self.relative=option('guide_relative','按角色朝向指引',True)
        self.summary=label('等待小地图定位','green',True)
        box.addWidget(self.summary)
        self.details=button('查看详情',self.show_details)
        self.skip=button('跳过',self.skip_target)
        self.reset=button('恢复跳过',self.reset_skipped)
        box.addLayout(row(self.details,self.skip))
        box.addWidget(self.reset)
        box.addWidget(label('先选最近的未获得点。移动、转身或到达不会换目标。联动时优先在路线剩余站点中选择。','muted',True))
        box.addWidget(label('指示器位置','gold'))
        self.edit=QPushButton('预览并拖动位置')
        self.edit.setCheckable(True)
        box.addLayout(row(self.edit,button('复位',self.defaults)))
        def slider(name,value):
            s=QSlider(Qt.Horizontal)
            s.setRange(0,1000)
            s.setValue(value)
            n=label(f'{value/10:.0f}%')
            n.setFixedWidth(40)
            s.valueChanged.connect(lambda v:n.setText(f'{v/10:.0f}%'))
            s.valueChanged.connect(self.position)
            box.addLayout(row(label(name),s,n))
            return s
        self.xpos=slider('水平',app.cfg.get('guide_x',500))
        self.ypos=slider('垂直',app.cfg.get('guide_y',910))
        box.addWidget(label('快捷键','gold'))
        self.editors=[]
        for title,name in zip(('已获得','跳过'),self.keynames):
            ed=QKeySequenceEdit(QKeySequence(name))
            ed.setMaximumSequenceLength(1)
            ed.setClearButtonEnabled(True)
            ed.setToolTip('按下一组快捷键，清空可停用。')
            self.editors.append(ed)
            caption=label(title)
            caption.setFixedWidth(48)
            box.addLayout(row(caption,ed))
        box.addLayout(row(button('应用快捷键',self.apply_keys,'accent'),button('用默认键',self.default_keys)))
        self.key_hint=label('可用 F1–F11，或 Ctrl / Alt 加字母、数字。清空后应用可停用。','muted',True)
        box.addWidget(self.key_hint)
        box.addWidget(label('仅在游戏前台且指示器可见时响应。图距为地图直线单位。朝向不可用时按北朝上显示。','muted',True))
        box.addStretch()
        self.edit.toggled.connect(self.edit_position)
        for cb in (self.enabled,self.link,self.photo,self.relative):
            cb.toggled.connect(self.settings_changed)
    def settings(self):
        return dict(guide_keys=self.keynames,guide_x=self.xpos.value(),guide_y=self.ypos.value())
    def linked(self):
        return self.link.isChecked() and self.app.route.running
    def line_target(self):
        return self.target if self.link.isChecked() and not self.app.route.running and self.app.atlas.pos else None
    def position(self,*_):
        for window in (self.hud,self.preview):
            if window.isVisible():window.place()
    def defaults(self):
        self.xpos.setValue(500)
        self.ypos.setValue(910)
    def edit_position(self,on):
        self.edit.setText('完成位置调整' if on else '预览并拖动位置')
        self.preview.drag=None
        if on:self.preview_card()
        else:
            self.preview.hide()
            self.app.save_settings()
            if not self.window_target:self.load_photo(None)
    def preview_card(self):
        if not self.edit.isChecked():return
        a=self.app.atlas
        rec=self.target
        rows=self.app.route.stops if self.linked() else self.app.visible
        if not rec and a.pos:
            rec=min((r for r in rows if r['id'] not in self.app.book.done and r['id'] not in self.skipped),
                    key=lambda r:math.dist(a.pos,r['xy']),default=None)
        if not rec:
            rec=POINTS['SF0501']
            pos=(3764,1092)
            heading=186.
        else:
            pos=a.pos or rec['xy']
            heading=a.heading
        self.load_photo(rec)
        screen,area=play_area(self.last_window) if self.last_window else (self.app.screen(),self.app.screen().geometry())
        if not screen.geometry().intersects(area):area=screen.geometry()
        self.preview.present(screen,area,rec,pos,heading if self.relative.isChecked() else None)
    def settings_changed(self,*_):
        self.revision+=1
        if not self.enabled.isChecked():self.pause()
        self.reconcile()
        self.preview_card()
        self.app.serial+=1
        self.app.atlas.update()
        self.app.overlay.refresh()
    def default_keys(self):
        for ed,key in zip(self.editors,DEFAULT_KEYS):ed.setKeySequence(QKeySequence(key))
        self.apply_keys()
    def apply_keys(self):
        seqs=[ed.keySequence() for ed in self.editors]
        try:
            pairs=[key_pair(s) for s in seqs]
            if pairs[0] and pairs[0]==pairs[1]:raise ValueError('获得和跳过需要不同的快捷键')
        except ValueError as ex:
            self.key_hint.setText(str(ex))
            return
        self.release_keys()
        self.keynames=[s.toString(QKeySequence.PortableText) for s in seqs]
        self.app.save_settings()
        self.key_hint.setText('已保存。指示器显示时生效。' if self.app.hotkeys.isChecked() else '已保存。请先在「图层」启用组合键。')
        self.present()
    def hot_labels(self):
        if not self.app.hotkeys.isChecked():return '组合键已关闭'
        parts=[]
        for i,key,action in zip(ACTIONS,self.keynames,('已获得','跳过')):
            if key:parts.append((key if i in self.registered else '未启用')+'  '+action)
        return '     /     '.join(parts) or '未设置快捷键'
    def release_keys(self):
        for i in self.registered:unregister(int(self.app.winId()),i)
        self.registered.clear()
        self.key_attempt=False
    def bind_keys(self):
        if self.key_attempt or not self.app.hot or not self.app.hotkeys.isChecked():return
        self.key_attempt=True
        failed=[]
        for i,name in zip(ACTIONS,self.keynames):
            if not name:continue
            try:pair=key_pair(QKeySequence(name))
            except ValueError:pair=None
            if pair and register(int(self.app.winId()),i,*pair):self.registered.add(i)
            else:failed.append(name)
        if failed:self.key_hint.setText('无法注册 '+ '、'.join(failed)+'，请更换快捷键。')
        elif self.registered:self.key_hint.setText('快捷键可用。清空后应用可单独停用。')
    def hotkey(self,code,param):
        if not (code in self.registered and self.hud.isVisible() and self.target and
                self.window_target and self.app.current_target(self.window_target) and
                not self.app.atlas.stale and self.enabled.isChecked()):return
        if self.hud.painted_key!=self.target['id']:return
        mask,vk=key_pair(QKeySequence(self.keynames[code-ACTIONS[0]]))
        if param&15!=mask&15 or (param>>16)&65535!=vk:return
        now=time.monotonic()
        if now-self.last_action<.35 or now-self.last_fix>1.5:return
        self.last_action=now
        key=self.target['id']
        if key in self.app.book.done:
            self.reconcile()
            return
        if code==ACTIONS[0]:
            self.app.mark_one(key)
        else:self.skip_target()
    def skip_target(self):
        if not self.target:return
        key=self.target['id']
        if self.linked():self.app.route.skip(key)
        else:
            self.skipped.add(key)
            self.reconcile()
        self.app.overlay.notify(key+'  已跳过')
    def show_details(self):
        if self.target:self.app.details([self.target])
    def reset_skipped(self):
        self.skipped.clear()
        if self.linked():
            self.app.route.skipped.clear()
            self.app.route.rebuild()
        else:self.reconcile()
    def pause(self):
        self.window_target=None
        self.hud.hide()
        self.release_keys()
        if not self.edit.isChecked():self.load_photo(None)
    def track(self,window):
        if not self.enabled.isChecked():return
        self.last_window=window
        self.last_fix=time.monotonic()
        if self.edit.isChecked():self.edit.setChecked(False)
        if self.window_target!=window:
            self.window_target=window
            self.reconcile()
        elif self.target:self.present()
    def reconcile(self,publishing=False):
        """Reselect on invalidation only. A regular location update just repaints."""
        plan=self.app.route
        active=self.enabled.isChecked()
        linked=self.linked()
        if linked:rows=plan.stops
        else:
            rows=[p for p in self.app.visible if p['id'] not in self.app.book.done and p['id'] not in self.skipped]
        old=self.target
        if not active or (old and old not in rows):self.target=None
        pos=self.app.atlas.pos
        if active and self.window_target and pos and rows and not self.target:
            self.target=min(rows,key=lambda p:math.dist(p['xy'],pos))
        if self.target and linked and pos and self.window_target:
            if plan.stops[0]!=self.target or not plan.uses_player or old!=self.target:
                plan.origin=pos
                plan.uses_player=True
                rest=[r for r in rows if r!=self.target]
                plan.stops=[self.target]+visit_order(rest,self.target['xy'])
                if not publishing:
                    plan.publish()
                    return
        self.details.setEnabled(bool(self.target))
        self.skip.setEnabled(bool(self.target))
        skipped=plan.skipped if linked else self.skipped
        self.reset.setEnabled(bool(skipped))
        self.reset.setText('恢复跳过'+(f' ({len(skipped)})' if skipped else ''))
        if self.target:
            r=self.target
            self.summary.setText(r['id']+'   '+(r.get('title') or r['name']))
        elif not active:self.summary.setText('指示器已关闭')
        elif not rows:self.summary.setText('本批路线已结束' if linked else '没有可指引的未获得点位')
        else:self.summary.setText('等待小地图定位')
        if old!=self.target:
            self.app.serial+=1
            self.app.atlas.update()
            if not publishing:self.app.overlay.refresh()
        self.present()
    def present(self):
        if not self.window_target or not self.target:
            self.hud.hide()
            self.release_keys()
            if not self.edit.isChecked():self.load_photo(None)
            return
        a=self.app.atlas
        self.bind_keys()
        self.load_photo(self.target)
        self.hud.present(*play_area(self.window_target),self.target,a.pos,a.heading if self.relative.isChecked() else None)
    def load_photo(self,rec):
        key=rec['id'] if rec and self.photo.isChecked() else None
        if key==self.photo_key:return
        self.photo_key=key
        self.revision+=1
        if self.reply:
            previous,self.reply=self.reply,None
            previous.abort()
        if not key or key in self.cache:return
        path=rec.get('image','')
        if not path.startswith('./assets/screenshots/') or '..' in path:
            self.photo_state='暂无照片'
            return
        self.photo_state='加载照片…'
        request=QNetworkRequest(QUrl(SITE+path[2:]))
        request.setTransferTimeout(10000)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute,QNetworkRequest.SameOriginRedirectPolicy)
        self.reply=self.app.net.get(request)
        self.reply.finished.connect(self.loaded)
    def loaded(self):
        reply=self.sender()
        reply.deleteLater()
        if reply!=self.reply:return
        self.reply=None
        thumb=QPixmap()
        if reply.error()==QNetworkReply.NoError and thumb.loadFromData(reply.readAll()):
            if len(self.cache)>=8:self.cache.pop(next(iter(self.cache)))
            self.cache[self.photo_key]=thumb.scaled(400,280,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            self.photo_state=''
        else:self.photo_state='照片加载失败'
        for window in (self.hud,self.preview):
            if window.isVisible():window.update()
    def shutdown(self):
        self.edit.setChecked(False)
        self.pause()
        self.hud.close()
        self.preview.close()

