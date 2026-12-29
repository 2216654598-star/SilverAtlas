"""白银图鉴 · user-initiated screen registration and an independent desktop overlay."""
from common import *
from views import Atlas, Overlay, Record, pick_roi, MarkChoice, MarkBoard
from routes import RoutePanel
from guidance import GuidePanel, ACTIONS
from site_window import Site
from concurrent.futures import ThreadPoolExecutor
from threading import Event

class Work(QObject):
    result=Signal(object)
    def __init__(self):
        super().__init__()
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='AtlasPixels')
        self.cancel=Event()
    def submit(self,token,tracker,target,areas,mode):
        job=self.cancel=Event()
        def read(r,c):
            if job.is_set():raise InterruptedError
            return capture(target,r,c)
        def run():
            start=time.monotonic()
            try:
                output=read_frame(tracker,target[3:],areas,read,mode)
                return token,target,output,time.monotonic()-start,None
            except InterruptedError:return token,target,None,0,None
            except Exception as ex:return token,target,None,0,str(ex)
        self.pool.submit(run).add_done_callback(lambda f:self.result.emit(f.result()))

class Main(QMainWindow):
    def __init__(self,folder=STATE):
        super().__init__()
        self.folder=folder
        self.config=folder/'settings.json'
        self.cfg=read_json(self.config)
        self.book=Journal(folder)
        self.areas=self.cfg.get('areas',{})
        self.layer='map'
        self.serial=0
        self.token=0
        self.active=False
        self.busy=False
        self.session_allowed=False
        self.hot=False
        self.board_key=False
        self.board=None
        self.waiting=None
        self.last_target=None
        self.next_frame=0.
        self.net=QNetworkAccessManager(self)
        self.art=Art()
        self.child=None
        self.quick=None
        self.last_mark=None
        self.bearing_origin=None
        self.site=Site(self)
        self.tracker=Tracker()
        self.worker=Work()
        self.worker.result.connect(self.result)
        self.timer=QTimer(self,interval=33)
        self.timer.timeout.connect(self.tick)
        self.setWindowTitle('白银图鉴   ·   Silver Atlas')
        self.setWindowIcon(QIcon(str(BASE/'app.svg')))
        self.resize(1280,815)
        self.build()
        self.overlay=Overlay(self)
        self.atlas.load('map')
        self.refilter()
        QTimer.singleShot(1,self.atlas.fit)
    def build(self):
        self.root=QWidget()
        self.root.setObjectName("base")
        self.setCentralWidget(self.root)
        v=QVBoxLayout(self.root)
        v.setContentsMargins(19,15,19,11)
        v.setSpacing(13)
        logo=label()
        logo.setPixmap(self.windowIcon().pixmap(43,43))
        self.progress=label('','gold')
        self.live_btn=button('开启实时识别',self.toggle,'accent')
        self.live_btn.setMinimumWidth(134)
        self.live_badge=label('离线浏览  ·  未取图','green')
        self.load_btn=button('读取进度',self.import_save)
        self.save_btn=button('保存进度',self.export_save)
        self.load_btn.setToolTip('读取网站或本机 JSON，可合并或恢复  ·  Ctrl + O')
        self.save_btn.setToolTip('另存为网站兼容的 JSON  ·  Ctrl + S')
        self.load_btn.setShortcut(QKeySequence('Ctrl+O'))
        self.save_btn.setShortcut(QKeySequence('Ctrl+S'))
        v.addLayout(row(logo,label('白银图鉴','brand'),None,self.progress,self.load_btn,self.save_btn,None,self.live_badge,self.live_btn))
        body=QHBoxLayout()
        body.setSpacing(14)
        v.addLayout(body,1)
        side=QFrame()
        side.setObjectName('side')
        side.setFixedWidth(306)
        body.addWidget(side)
        vs=QVBoxLayout(side)
        vs.setContentsMargins(10,6,10,10)
        tabs=self.tabs=QTabWidget()
        vs.addWidget(tabs)
        controls,c=panel()
        tabs.addTab(scroll(controls),'图层')
        self.options={}
        def opt(layout,k,name,default,fn=None,persist=True):
            val=self.cfg.get(k,default) if persist else default
            cb=check(name,val,fn)
            setattr(self,k,cb)
            if persist:self.options[k]=cb
            layout.addWidget(cb)
            return cb
        c.addWidget(label("屏幕识别","gold"))
        self.mode=QComboBox()
        self.mode.addItems(['自动判断大小地图','仅识别小地图','仅识别大地图'])
        self.mode.currentIndexChanged.connect(self.reset_view)
        c.addWidget(self.mode)
        opt(c,'mini','小地图点位',True,self.reset_view)
        opt(c,'big','大地图点位',True,self.reset_view)
        opt(c,'click','大地图图标可点击',True,self.restyle)
        opt(c,'mini_click','小地图图标可点击',False,self.restyle)
        opt(c,'quick_mark','右键快速标记或撤销',True)
        c.addWidget(label('左键查看详情，右键切换已获得。重叠时先选编号。空白和路线穿透。','muted',True))
        opt(c,'local_follow','本地地图跟随角色',True)
        opt(c,'hide_done','隐藏已获得',True,self.refilter)
        opt(c,'stack','合并重叠图标',True,self.refilter)
        opt(c,'dynamic','图标随大地图缩放',True,self.refilter)
        c.addSpacing(4)
        c.addWidget(label('显示与性能','gold'))
        self.freq=QComboBox()
        for f,desc in [(2,"省电"),(5,"均衡"),(8,"流畅"),(12,"高频")]:
            self.freq.addItem(f'{desc}   ·   每秒最多 {f} 次',f)
        self.freq.setCurrentIndex(max(0,self.freq.findData(self.cfg.get('freq',5))))
        c.addWidget(self.freq)
        for name,txt,lo,hi,val in [('opacity','不透明度',30,100,91),('scale','图标大小',65,150,100)]:
            slider=QSlider(Qt.Horizontal)
            slider.setRange(lo,hi)
            slider.setValue(self.cfg.get(name,val))
            setattr(self,name,slider)
            readout=label(str(slider.value())+'%')
            slider.valueChanged.connect(lambda n,w=readout:w.setText(str(n)+'%'))
            slider.valueChanged.connect(self.refilter)
            c.addLayout(row(label(txt),slider,readout))
        opt(c,'hotkeys','启用组合键  ·  仅实时期间',True,self.change_keys)
        c.addWidget(label("Ctrl + Alt + F8   停止识别\nCtrl + Alt + F9   切换大地图点击",'muted',True))
        self.board_hint=label('Ctrl + Alt + F10   大地图定格标记','muted',True)
        c.addWidget(self.board_hint)
        c.addWidget(label('若游戏独占鼠标，在大地图显示点位时用定格标记。按 Esc 关闭独立地图。','muted',True))
        c.addStretch()
        filters,b=panel()
        tabs.addTab(filters,'点位')
        self.search=QLineEdit()
        self.search.setPlaceholderText('搜编号、地点或名称')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refilter)
        self.search.returnPressed.connect(self.find_first)
        b.addWidget(self.search)
        b.addLayout(row(button('全部',lambda:self.preset('all')),button('宝箱',lambda:self.preset('chest')),button('清空',lambda:self.preset('none'))))
        self.tree=QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.setIconSize(QSize(24,24))
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.by_type={}
        parents={}
        for k,(cat,name,_) in TYPES.items():
            if cat not in parents:
                par=QTreeWidgetItem(self.tree,[cat])
                par.setFlags(par.flags()|Qt.ItemIsAutoTristate|Qt.ItemIsUserCheckable)
                parents[cat]=par
            it=QTreeWidgetItem(parents[cat],[name])
            it.setIcon(0,QIcon(self.art.icons[k]))
            it.setToolTip(0,name)
            on=k in self.cfg['kinds'] if 'kinds' in self.cfg else cat=='宝箱' or k=='explore_LostPackage'
            it.setCheckState(0,Qt.Checked if on else Qt.Unchecked)
            self.by_type[k]=it
        self.tree.itemChanged.connect(self.refilter)
        self.tree.expandItem(parents['宝箱'])
        b.addWidget(self.tree,1)
        opt(b,'unverified','显示待核实点位',False,self.refilter)
        b.addWidget(label('搜索会暂时忽略分类和已获得筛选。按回车跳到当前楼层的首个结果。','muted',True))
        online,o=panel()
        tabs.addTab(scroll(online),'副屏')
        o.addWidget(label('Gucia Library','heading'))
        o.addWidget(label('原站使用独立的网页存档。有第二块屏幕时优先在副屏打开。','muted',True))
        self.site_btn=button('打开原站窗口  ↗',lambda:self.site.close() if self.site.running() else self.site.open(),'accent')
        o.addWidget(self.site_btn)
        self.site_msg=label('原站窗口已关闭','green',True)
        o.addWidget(self.site_msg)
        opt(o,'web_pos','在原站显示角色位置',False,self.site.update_location,False)
        opt(o,'web_follow','原站视角跟随角色',True,self.site.update_location)
        opt(o,'web_marks','双向同步已获得标记',False,self.site.refresh)
        opt(o,'photos','打开详情时加载原站照片',False)
        o.addWidget(label('位置联动只把地图坐标和楼层交给该网页。首次同步合并两边已获得的点位，之后的撤销也会同步。','muted',True))
        o.addSpacing(8)
        o.addWidget(label('收集存档','gold'))
        o.addLayout(row(button('存档目录',lambda:self.open_saves(False)),button('读取自动备份',lambda:self.open_saves(True))))
        o.addWidget(label('每次标记都会自动保存。顶部「保存进度」可另存为网站 JSON，「读取进度」可合并或恢复。','muted',True))
        o.addStretch()
        calib,a=panel()
        tabs.addTab(scroll(calib),'校准')
        a.addWidget(label('截图验证','heading'))
        a.addWidget(label('已按 2560 × 1440 样图适配。可直接打开整张游戏截图预览点位，无需运行游戏。','muted',True))
        a.addWidget(button('打开截图并自动识别',self.choose_file,'accent'))
        a.addWidget(button('返回本地地图',self.local))
        self.samples=QComboBox()
        self.samples.addItem('本机样图  ·  选择后预览')
        for stamp,caption in [('153233','小地图  ·  福荣区'),('153157','大地图  ·  远景'),('153225','大地图  ·  中景'),('153213','大地图  ·  近景')]:
            path=Path.home()/'Pictures'/'Screenshots'/('QQ20261226-'+stamp+'.png')
            if path.is_file():self.samples.addItem(caption,str(path))
        self.samples.activated.connect(self.sample)
        if self.samples.count()>1:a.addWidget(self.samples)
        a.addWidget(label('调整取图范围','gold'))
        a.addWidget(label('如果界面比例变化，导入完整游戏截图，框选实际地图区域。设置按窗口比例保存。','muted',True))
        a.addLayout(row(button('框选小地图',lambda:self.choose_file('mini')),button('框选大地图',lambda:self.choose_file('big'))))
        a.addWidget(button('恢复默认范围',self.defaults))
        a.addWidget(label('大地图拖动时只重算点位投影。角色位置来自小地图，旧位置显示为琥珀色。室内请切换到对应楼层。','muted',True))
        a.addWidget(button('使用说明与风险',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'使用说明.txt')))))
        a.addStretch()
        cont=QVBoxLayout()
        body.addLayout(cont,1)
        self.layers=QComboBox()
        for k,layer in LAYERS.items():self.layers.addItem(layer['name'],k)
        self.layers.setMinimumWidth(177)
        self.layers.currentIndexChanged.connect(self.change_layer)
        self.info=label('','green')
        self.atlas=Atlas(self)
        self.route=RoutePanel(self)
        self.route_tab=scroll(self.route)
        tabs.insertTab(2,self.route_tab,'路线')
        self.guide=GuidePanel(self)
        self.guide_tab=scroll(self.guide)
        tabs.insertTab(3,self.guide_tab,'指引')
        cont.addLayout(row(self.layers,self.info,None,button("−",lambda:self.atlas.zoom(.78)),button("＋",lambda:self.atlas.zoom(1.28)),button("全图",self.atlas.fit),button("角色",self.home),button('读截图',self.choose_file)))
        cont.addWidget(self.atlas,1)
        self.hint=label('滚轮缩放  ·  左键详情  ·  右键标记  ·  路线按筛选规划','muted',True)
        self.hint.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.hint.setMinimumHeight(24)
        self.undo_mark=button('撤销快捷标记',self.undo_quick,'flat')
        self.undo_mark.hide()
        cont.addLayout(row(self.hint,self.undo_mark,button('本地地图',self.local,'flat')))
        self.status=label('仅本地浏览。第三方图层未经国服官方确认，无法保证账号零风险。','gold',True)
        self.status.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        v.addLayout(row(self.status,label('地图与点位  ©  Hyperlayer  /  Gucia Library')))
    def selected(self):
        return {k for k,it in self.by_type.items() if it.checkState(0)==Qt.Checked}
    def save_settings(self):
        settings={k:v.isChecked() for k,v in self.options.items()}
        settings.update(self.guide.settings())
        settings.update(kinds=sorted(self.selected()),freq=self.freq.currentData(),opacity=self.opacity.value(),scale=self.scale.value(),areas=self.areas)
        save_json(self.config,settings)
    def preset(self,kind):
        self.tree.blockSignals(True)
        for k,it in self.by_type.items():
            on=kind=='all' or (kind=='chest' and TYPES[k][0]=='宝箱')
            it.setCheckState(0,Qt.Checked if on else Qt.Unchecked)
        self.tree.blockSignals(False)
        self.search.clear()
        self.refilter()
    def refilter(self,*_):
        kinds=self.selected()
        q=self.search.text().strip().lower()
        hidden=self.hide_done.isChecked()
        self.visible=[]
        for p in POINTS.values():
            if p['layer']!=self.layer:continue
            if q:
                if q not in (p['id']+p['name']+p.get('title','')+p.get('note','')).lower():continue
            elif p['itemId'] not in kinds or (hidden and p['id'] in self.book.done) or (p.get('provisional') and not self.unverified.isChecked()):continue
            self.visible.append(p)
        self.visible.sort(key=lambda p:(p['id'] in self.book.done,p['id']))
        self.visible_xy=np.float64([p['xy'] for p in self.visible])
        self.serial+=1
        self.info.setText(f'显示 {len(self.visible):,} 个点位')
        extra=self.book.archived
        suffix=f'   ·   另存 {len(extra)}' if extra else ''
        self.progress.setText(f'已获得   {len(self.book.done):,}  /  {len(POINTS):,}'+suffix)
        tip='标记已自动保存在本机。'
        if extra:tip+='\n以下已获得编号在当前地图中没有点位，保存 JSON 时会完整保留。\n'+', '.join(sorted(extra))
        self.progress.setToolTip(tip)
        self.route.filters()
        self.guide.reconcile()
        self.atlas.update()
    def restyle(self,*_):
        self.serial+=1
        if self.overlay.frame and not self.clickable(self.overlay.frame[1][0]):
            self.close_popups()
        self.overlay.refresh()
        if self.overlay.frame and self.overlay.frame[1][0]=='big':
            self.overlay.notify('大地图  ·  左键详情，右键标记' if self.click.isChecked() and self.quick_mark.isChecked()
                                else '大地图  ·  左键详情' if self.click.isChecked() else '大地图  ·  鼠标穿透')
    def current_target(self,target):
        return self.active and not self.board and self.last_target==target and game_rect()==target
    def clickable(self,mode):
        return (self.click if mode=='big' else self.mini_click).isChecked()
    def quick_click(self,points,over=False):
        if not self.quick_mark.isChecked() or not points:return
        if len(points)==1:
            self.mark_one(points[0]['id'])
            return
        if self.quick:self.quick.close()
        box=self.quick=MarkChoice(self,points,over)
        box.destroyed.connect(lambda: self.release_choice(box))
        g=(self.overlay if over else self).screen().availableGeometry()
        pos=QCursor.pos()
        box.move(max(g.left(),min(pos.x()+8,g.right()-box.width())),
                 max(g.top(),min(pos.y()+8,g.bottom()-box.height())))
        box.show()
    def release_choice(self,box):
        if self.quick is box:self.quick=None
    def mark_one(self,k):
        previous=k in self.book.done
        self.record({k:not previous})
        self.last_mark=(k,previous)
        self.undo_mark.setText('撤销  ·  '+k)
        self.undo_mark.show()
        text=k+('  已取消获得' if previous else '  已标记为已获得')
        self.status.setText(text)
        if self.board:self.board.tip.setText(text)
        self.overlay.notify(text)
    def undo_quick(self):
        if self.last_mark:
            k,old=self.last_mark
            self.record({k:old})
            self.status.setText(k+'  已撤销快捷标记')
    def mark_size(self,mode,zoom,height):
        factor=height/1440
        if mode=='mini':s=22*factor
        elif self.dynamic.isChecked():s=np.clip(32+9*math.log2(zoom/max(.1,factor)),21,47)*factor
        else:s=32*factor
        return max(12,round(s*self.scale.value()/100))
    def details(self,items,over=False):
        if self.child:self.child.close()
        child=Record(self,items,over)
        self.child=child
        def release():
            if self.child is child:self.child=None
        child.destroyed.connect(release)
        if over:
            bounds=self.overlay.screen().availableGeometry()
            x=bounds.right()-child.width()-40 if QCursor.pos().x()<bounds.center().x() else bounds.left()+40
            child.move(x,bounds.center().y()-child.height()//2)
        child.show()
        child.raise_()
        if not over:child.activateWindow()
    def record(self,changes,remote=False):
        self.book.record(changes)
        if self.last_mark and self.last_mark[0] in changes:
            self.last_mark=None
            self.undo_mark.hide()
        self.refilter()
        self.overlay.refresh()
        if self.board:
            self.board.refresh()
            self.board.tip.setText('进度已更新')
        if self.child:self.child.refresh()
        if not remote:self.site.changes(changes)
    def open_saves(self,backups):
        try:
            folder=self.book.backups if backups else self.book.directory
            folder.mkdir(exist_ok=True,parents=True)
            if backups:self.import_save(folder)
            else:QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        except OSError as ex:feedback(self,ex)
    def export_save(self):
        try:
            self.book.directory.mkdir(exist_ok=True,parents=True)
            path,_=QFileDialog.getSaveFileName(self,'保存进度 · 原站兼容 JSON',str(self.book.default_path()),'JSON (*.json)')
            if not path:return
            dest=Path(path)
            if not dest.suffix:dest=dest.with_suffix('.json')
            self.book.export(dest)
            self.status.setText('已保存进度    ·    '+dest.name)
            self.status.setToolTip(str(dest))
        except (ValueError,OSError) as ex:feedback(self,ex)
    def import_save(self,folder=None):
        try:
            self.book.directory.mkdir(exist_ok=True,parents=True)
            path,_=QFileDialog.getOpenFileName(self,'读取进度 · 支持 Gucia Library 存档',str(folder or self.book.directory),'JSON (*.json)')
            if not path:return
            path=Path(path)
            obj=self.book.parse(path)
            choice=self.load_preview(path,obj)
            if choice is None:return
            before=set(self.book.done)
            added=self.book.load_checked(obj,replace=choice)
            self.last_mark=None
            self.undo_mark.hide()
            removed=before-self.book.done
            if self.child:self.child.close()
            self.refilter()
            if choice:
                # Restore every state, including unchecks, if the user opted into sync.
                self.site.changes({k:k in self.book.done for k in POINTS})
            else:self.site.changes({k:True for k in added})
            action='已恢复' if choice else '已合并'
            self.status.setText(f'{action}进度    ·    新增 {len(added)} 个，撤销 {len(removed)} 个    ·    读取前已备份')
            self.status.setToolTip(str(self.book.last_backup))
        except (ValueError,OSError) as ex:feedback(self,ex)
    def load_preview(self,path,obj):
        marks={k for k,v in obj.items() if v is True}
        mapped=marks & POINTS.keys()
        extra=marks-POINTS.keys()
        add=len(mapped-self.book.done)
        remove=len(self.book.done-mapped)
        d=QDialog(self)
        d.setWindowTitle('读取进度')
        d.setFixedWidth(482)
        v=QVBoxLayout(d)
        v.setContentsMargins(22,20,22,20)
        v.setSpacing(14)
        v.addWidget(label('读取收集进度','heading'))
        v.addWidget(label(path.name,'muted',True))
        v.addWidget(label(f'文件中已获得 {len(marks)} 个    ·    可显示 {len(mapped)} 个    ·    备注 {len(obj.get("__notes",{}))} 条','green',True))
        if extra:
            v.addWidget(label(f'另有 {len(extra)} 个已获得编号没有对应点位，导出时会保留。','gold',True))
        v.addWidget(label(f'合并会保留现有标记，新增 {add} 个。同一编号的备注以文件为准。','muted',True))
        v.addWidget(label(f'按文件恢复会替换现有进度和备注，新增 {add} 个并撤销 {remove} 个标记。','muted',True))
        if self.web_marks.isChecked():
            v.addWidget(label('双向同步已开启，恢复后的勾选和撤销也会同步到独立网页窗口。','gold',True))
        v.addWidget(label('两种方式都会先备份。可在「副屏」中读取自动备份。','muted',True))
        cancel=button('取消',d.reject)
        restore=button('按文件恢复',lambda:d.done(2))
        merge=button('合并进度',d.accept,'accent')
        merge.setDefault(True)
        v.addLayout(row(cancel,None,restore,merge))
        result=d.exec()
        return {1:False,2:True}.get(result)
    def find_first(self):
        if not self.visible:return
        self.local()
        self.atlas.z=1.4
        self.atlas.focus(*self.visible[0]['xy'])
        if len(self.visible)==1:self.details(self.visible)
    def change_layer(self,*_):
        self.reset_view()
        self.guide.skipped.clear()
        self.guide.target=None
        self.guide.edit.setChecked(False)
        self.route.game_frame=None
        self.route.stop()
        self.bearing_origin=None
        self.atlas.heading=None
        self.layer=self.layers.currentData()
        self.tracker=Tracker(self.layer)
        self.atlas.load(self.layer)
        self.site.update_location()
        self.refilter()
    def local(self):
        if self.atlas.sample:
            pos,stale=self.atlas.pos,self.atlas.stale
            self.atlas.load(self.layer)
            self.atlas.pos,self.atlas.stale=pos,stale
            self.live_badge.setText('离线浏览  ·  未取图')
            self.status.setText('已返回本地地图。实时功能未开启。')
            self.hint.setText('滚轮缩放  ·  左键详情  ·  右键标记  ·  路线按筛选规划')
        else:self.atlas.fit()
    def home(self):
        pos=self.atlas.pos
        if not pos:
            self.status.setText("还没有角色位置。请先读入一张小地图截图，或在允许的情况下开启识别。")
            return
        self.local()
        self.atlas.z=max(self.atlas.z,1.2)
        self.atlas.focus(*pos)
    def defaults(self):
        self.areas={}
        self.save_settings()
        self.reset_view()
        self.status.setText("已还原默认取图范围")
    def sample(self,index):
        path=self.samples.itemData(index)
        if not path:return
        if self.active:self.stop()
        self.layers.setCurrentIndex(0)
        try:self.preview(decode(path))
        except Exception as ex:feedback(self,ex)
        self.samples.setCurrentIndex(0)
    def choose_file(self,mode=None):
        if self.active:self.stop()
        path,_=QFileDialog.getOpenFileName(self,'选择完整游戏截图',str(Path.home()/'Pictures'/'Screenshots'),'图片 (*.png *.jpg *.jpeg *.webp *.bmp)')
        if not path:return
        try:
            img=decode(path)
            if mode and not pick_roi(self,img,mode):return
            self.preview(img,mode or 'auto')
        except Exception as ex:feedback(self,ex)
    def preview(self,img,mode='auto'):
        def read(r,c):
            x,y,X,Y=r
            part=img[y:Y,x:X]
            return part if c else cv.cvtColor(part,cv.COLOR_BGR2GRAY)
        self.tracker=Tracker(self.layer)
        result=read_frame(self.tracker,img.shape[1::-1],self.areas,read,mode,True)
        if not result:
            self.local()
            self.stale()
            self.status.setText('未识别，未显示叠加。请检查楼层，在「校准」里重新框选。')
            return None
        self.atlas.show_shot(img,result)
        self.route.game_height=img.shape[0]
        self.found(result,False)
        self.live_badge.setText('截图预览  ·  未取图')
        self.status.setText("仅在这张截图上预览。可直接点击点位，点击「本地地图」退出。")
        return result
    def change_keys(self,*_):
        self.guide.release_keys()
        self.board_hint.setText('Ctrl + Alt + F10   大地图定格标记')
        if self.board_key:
            unregister(int(self.winId()),703)
            self.board_key=False
        if self.hot:
            for i in [701,702]:unregister(int(self.winId()),i)
        self.hot=False
        if not self.active or not self.hotkeys.isChecked():return
        for i,key in [(701,0x77),(702,0x78)]:
            if not register(int(self.winId()),i,0x4003,key):
                unregister(int(self.winId()),701)
                self.hotkeys.setChecked(False)
                self.status.setText('组合键被其他程序占用，请用面板开关。')
                return
        self.hot=True
        self.board_key=bool(register(int(self.winId()),703,0x4003,0x79))
        if not self.board_key:self.board_hint.setText('Ctrl + Alt + F10 已占用，定格标记不可用')
    def toggle_board(self):
        if self.board:
            self.board.reject()
            return
        frame=self.overlay.frame
        if not frame or frame[1][0]!='big' or not self.current_target(frame[0]):
            self.status.setText('请在游戏大地图成功显示图标后使用定格标记。')
            return
        self.close_popups()
        self.board=MarkBoard(self,self.overlay)
        self.board.finished.connect(self.board_done)
        self.worker.cancel.set()
        self.token+=1
        self.last_target=None
        self.overlay.clear()
        self.stale()
        self.live_badge.setText('定格标记  ·  暂停取图')
        self.board.show()
        self.board.raise_()
        self.board.activateWindow()
    def board_done(self,*_):
        self.board=None
        self.close_popups()
        self.next_frame=0.
    def nativeEvent(self,eventType,message):
        msg=W.MSG.from_address(int(message))
        if msg.message==0x312 and self.hot:
            if msg.wParam in ACTIONS:self.guide.hotkey(msg.wParam,msg.lParam)
            if msg.wParam==701:self.stop()
            if msg.wParam==702:self.click.toggle()
            if msg.wParam==703 and self.board_key:self.toggle_board()
            return True,0
        return super().nativeEvent(eventType,message)
    def reset_view(self,*_):
        if self.board:self.board.reject()
        self.worker.cancel.set()
        self.token+=1
        self.overlay.clear()
        self.tracker=Tracker(self.layer)
        self.stale()
    def toggle(self):
        if self.active:
            self.stop()
            return
        if not self.session_allowed:
            dlg=QMessageBox(self)
            dlg.setWindowTitle("实时功能未获官方确认")
            dlg.setText('无法保证使用第三方图层不会被处罚。')
            dlg.setInformativeText('如果你要求账号零风险，建议只使用离线浏览和截图预览。请先向国服客服确认这种用法是否允许。\n\n实时模式仅在游戏位于前台时读取屏幕地图区域，显示独立窗口，不操作角色或读取进程内存。原站联动按副屏开关启用。')
            no=dlg.addButton('保持离线',QMessageBox.RejectRole)
            yes=dlg.addButton('了解风险，开启本次识别',QMessageBox.AcceptRole)
            dlg.setDefaultButton(no)
            dlg.exec()
            if dlg.clickedButton()!=yes:return
            self.session_allowed=True
        self.local()
        self.atlas.pos=None
        self.atlas.heading=None
        self.bearing_origin=None
        self.route.game_frame=None
        if self.route.running and self.route.origin_mode.currentIndex()==0:self.route.uses_player=False
        self.reset_view()
        self.site.update_location()
        self.active=True
        self.live_btn.setText('停止实时识别')
        self.live_btn.setObjectName('stop')
        self.live_btn.style().polish(self.live_btn)
        self.change_keys()
        self.live_badge.setText('等待游戏前台')
        self.timer.start()
        self.tick()
    def stop(self):
        self.active=False
        self.close_popups()
        self.timer.stop()
        self.change_keys()
        self.reset_view()
        self.last_target=None
        self.live_badge.setText('离线浏览  ·  未取图')
        self.live_btn.setText('开启实时识别')
        self.live_btn.setObjectName('accent')
        self.live_btn.style().polish(self.live_btn)
        self.status.setText('已停止取图并关闭覆盖层。')
    def stale(self):
        self.guide.pause()
        if self.atlas.pos and not self.atlas.stale:
            self.atlas.stale=True
            self.route.update_label()
            self.atlas.update()
            self.site.update_location()
    def close_popups(self):
        if self.child and self.child.over:self.child.close()
        if self.quick and self.quick.over:self.quick.close()
    def tick(self):
        if not self.active or self.board:return
        target=game_rect()
        if target!=self.last_target:
            self.token+=1
            self.last_target=target
            self.overlay.clear()
            self.close_popups()
            self.stale()
        if not target:
            self.live_badge.setText('已暂停  ·  等待游戏前台')
            self.status.setText('当前未取图。仅识别前台《白银之城》游戏窗口，启动器和其他窗口不匹配。')
            return
        if self.guide.window_target and time.monotonic()-self.guide.last_fix>1.5:
            self.guide.pause()
        if self.busy or time.monotonic()<self.next_frame:return
        self.busy=True
        self.next_frame=time.monotonic()+1/self.freq.currentData()
        self.worker.submit(self.token,self.tracker,target,self.areas.copy(),('auto','mini','big')[self.mode.currentIndex()])
    def result(self,obj):
        self.busy=False
        token,target,result,elapsed,err=obj
        if not self.active or token!=self.token or target!=game_rect():
            self.overlay.clear()
            self.guide.pause()
            return
        if not result:
            self.overlay.clear()
            self.stale()
            self.live_badge.setText('未锁定  ·  图层已隐藏')
            self.status.setText(err or '正在寻找地图。请检查楼层与取图范围，或使用窗口化、无边框窗口。')
            self.next_frame=max(self.next_frame,time.monotonic()+.24)
            return
        if self.overlay.frame and self.overlay.frame[1][0]!=result[0]:
            self.close_popups()
            self.overlay.clear()
        self.route.game_height=target[4]
        self.found(result,True)
        mode=result[0]
        if mode=='mini':self.guide.track(target)
        self.live_badge.setText(('小地图' if mode=='mini' else '大地图')+'  ·  '+('图标可点击' if self.clickable(mode) else '穿透'))
        self.status.setText(f'前台识别中    /    本帧 {elapsed*1000:.0f} ms    /    '+('Ctrl + Alt + F8 停止    ·    Ctrl + Alt + F9 切换点击' if self.hot else '组合键已关闭'))
        if (mode=='mini' and self.mini.isChecked()) or (mode=='big' and self.big.isChecked()):
            self.overlay.sync(target,result)
        else:self.overlay.clear()
    def found(self,result,live):
        mode,(x,y,X,Y),fix=result
        self.route.game_frame=result
        s=f'{fix.source}   ·   {fix.count} 个匹配点   ·   比例 {fix.zoom:.3f}×'
        if mode=='mini':
            a,b=fix.center(X-x,Y-y)
            angle=fix.heading
            old=self.atlas.heading
            if self.bearing_origin is None or not live:
                self.bearing_origin=(a,b)
            elif math.dist(self.bearing_origin,(a,b))>=2.5:
                dx,dy=a-self.bearing_origin[0],b-self.bearing_origin[1]
                if angle is None and math.hypot(dx,dy)<100:angle=math.degrees(math.atan2(dx,-dy))%360
                self.bearing_origin=(a,b)
            if angle is None and live:angle=old
            if live and old is not None and angle is not None and abs((angle-old+180)%360-180)<3:angle=old
            if live and self.atlas.pos and not self.atlas.stale and math.dist(self.atlas.pos,(a,b))<.42 and angle==old:return
            self.atlas.heading=angle
            self.atlas.pos=(float(a),float(b))
            was_stale=self.atlas.stale
            self.atlas.stale=False
            self.route.located()
            if was_stale:self.route.update_label()
            if live and self.local_follow.isChecked():
                self.atlas.z=max(.9,self.atlas.z)
                self.atlas.focus(a,b)
            self.atlas.update()
            self.site.update_location()
            s+=f"   ·   角色 {a:.0f}, {4096-b if self.layer=='map' else b:.0f}"
        else:
            self.stale()
            s+='   ·   拖图不更新角色位置'
        self.hint.setText(s)
    def closeEvent(self,event):
        self.stop()
        self.guide.shutdown()
        self.overlay.close()
        self.overlay.trail.close()
        self.overlay.notice.close()
        if self.child:self.child.close()
        self.worker.pool.shutdown(wait=True)
        self.site.close()
        if self.site.running():self.site.proc.waitForFinished(2200)
        self.save_settings()
        event.accept()

def boot():
    os.chdir(ROOT)
    q=QApplication(sys.argv)
    q.setStyle('Fusion')
    q.setStyleSheet((ROOT/'theme.qss').read_text(encoding='utf8'))
    return q

def start():
    q=boot()
    def report(t,value,tb):
        (STATE/'error.log').write_text(''.join(traceback.format_exception(t,value,tb)),encoding='utf8')
        feedback(None,'发生错误。'+str(value)+'\n记录位于 state/error.log')
    sys.excepthook=report
    if '--self-check' in sys.argv:
        import tempfile
        with tempfile.TemporaryDirectory(dir=STATE) as temp:
            view=Main(Path(temp))
            view.show()
            def check_start():
                try:
                    assert not view.active and not view.timer.isActive()
                    assert view.visible and len(view.atlas.pins)>0
                    assert not view.site.running() and not view.overlay.isVisible()
                    assert not view.guide.hud.isVisible() and not view.guide.registered and not view.guide.reply
                    save_json(STATE/'self-check.json',dict(started=True,points=len(POINTS),screens=len(q.screens()),
                              capture=False,web=False,time=time.strftime('%Y-%m-%d %H:%M:%S')))
                finally:view.close()
            QTimer.singleShot(420,check_start)
            q.exec()
        return
    lock=QLockFile(str(STATE/'atlas.lock'))
    if not lock.tryLock(100):
        feedback(None,"白银图鉴已在运行。")
        return
    main=Main()
    main.show()
    q.exec()
    lock.unlock()
if __name__=='__main__':start()
