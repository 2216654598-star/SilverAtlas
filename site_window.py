from common import *
import subprocess,threading

class Pipe(QObject):
    inbound=Signal(bytes)
    finished=Signal()
    def __init__(self):
        super().__init__()
        self.child=None
        self.args=[]
    def running(self):
        return self.child is not None and self.child.poll() is None
    def start(self):
        self.child=child=subprocess.Popen([str(ROOT/'web'/'AtlasWeb.exe'),*self.args],
            cwd=ROOT/'web',stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        def collect():
            try:
                for line in child.stdout:
                    if self.child is child:self.inbound.emit(line)
            finally:
                child.wait()
                if self.child is child:self.finished.emit()
        threading.Thread(target=collect,daemon=True).start()
    def write(self,data):
        if self.running():
            try:
                self.child.stdin.write(data)
                self.child.stdin.flush()
            except (OSError,ValueError):pass
    def closeWriteChannel(self):
        try:self.child.stdin.close()
        except (OSError,ValueError):pass
    def waitForFinished(self,ms):
        try:self.child.wait(ms/1000)
        except subprocess.TimeoutExpired:pass

class Site(QObject):
    def __init__(self,app):
        super().__init__(app)
        self.app=app
        self.proc=Pipe()
        self.proc.inbound.connect(self.read)
        self.proc.finished.connect(self.finished)

        self.ready=False
        self.pending=None
        self.last=None
        self.last_route=None
        self.synced=False
        self.pending_file=app.folder/"pending-marks.json"
        self.offline={k:v for k,v in read_json(self.pending_file).items() if k in POINTS and type(v)==bool}
    def running(self):return self.proc.running()
    def status(self,s):
        self.app.site_msg.setText(s)
    def open(self,point=None):
        self.pending=point
        if not self.running():
            self.status("正在连接 Gucia Library…")
            self.app.site_btn.setText("关闭原站窗口")
            try:self.proc.start()
            except OSError:
                self.finished()
                self.status("网页窗口未启动，请检查 WebView2。")
        elif self.ready and point:
            self.send(cmd='detail',id=point)
            self.pending=None
    def send(self,**data):
        if self.ready and self.running():self.proc.write((json.dumps(data)+'\n').encode())
    def close(self):
        if self.running():
            self.proc.write(b'exit\n')
            self.proc.closeWriteChannel()
    def finished(self,*_):
        self.ready=False
        self.synced=False
        self.last=None
        self.last_route=None
        self.app.site_btn.setText('打开原站窗口  ↗')
        self.status("原站窗口已关闭")
    def read(self,packet):
        for line in packet.splitlines():
            if len(line)>50000:continue
            try:msg=json.loads(line)
            except (ValueError,UnicodeError):continue
            if not isinstance(msg,dict):continue
            if msg.get("ready"):
                self.ready=True
                self.status("已连接  ·  原站 "+str(msg.get('points','?'))+" 点")
                self.refresh()
                self.last_route=None
                self.update_route()
                if self.pending:self.send(cmd="detail",id=self.pending)
                self.pending=None
            if msg.get('error'):
                self.status("网站未就绪或结构已变，关闭重试。离线地图可继续用。")
            if not self.app.web_marks.isChecked():continue
            if isinstance(msg.get("ack"),dict):
                for k,v in msg["ack"].items():
                    if k in self.offline and self.offline[k] is v:self.offline.pop(k)
                save_json(self.pending_file,self.offline)
            if isinstance(msg.get("existing"),list):
                ids={k for k in msg['existing'] if isinstance(k,str) and k in POINTS}
                self.app.record({k:True for k in ids if k not in self.offline},remote=True)
                self.synced=True
                changes={k:True for k in self.app.book.done-ids}
                changes.update({k:k in self.app.book.done for k in self.offline})
                self.changes(changes)
            if self.synced and isinstance(msg.get("changes"),dict):
                update={k:v for k,v in msg["changes"].items() if k in POINTS and type(v)==bool}
                if self.offline.keys() & update.keys():
                    for k in update:self.offline.pop(k,None)
                    save_json(self.pending_file,self.offline)
                self.app.record(update,remote=True)
    def changes(self,delta):
        if not delta or not self.app.web_marks.isChecked():return
        self.offline.update(delta)
        save_json(self.pending_file,self.offline)
        if self.synced:self.send(cmd='set',values=delta)
    def refresh(self,*_):
        self.synced=False
        self.send(cmd='sync',on=self.app.web_marks.isChecked())
        self.last=None
        self.update_location()
    def update_location(self,*_):
        if not self.ready:return
        app=self.app
        if not app.web_pos.isChecked() or not app.atlas.pos:
            if self.last is not None:self.send(cmd='clear')
            self.last=None
            return
        x,y=app.atlas.pos
        angle=app.atlas.heading
        params=dict(cmd='loc',x=round(float(x),1),y=round(float(y),1),layer=app.layer,
                    heading=None if angle is None else round(float(angle),1),
                    follow=app.web_follow.isChecked(),stale=app.atlas.stale)
        if params!=self.last:
            self.send(**params)
            self.last=params
    def update_route(self):
        if not self.ready:return
        plan=self.app.route
        key=(self.app.layer,plan.version) if plan.on_web.isChecked() and plan.stops else None
        if self.last_route==key:return
        self.send(cmd='route',layer=self.app.layer,fromPlayer=plan.uses_player,
                  ids=[r['id'] for r in plan.stops] if key else [])
        self.last_route=key
