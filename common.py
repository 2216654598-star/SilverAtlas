from pathlib import Path
import sys, json, os, time, math, re, traceback
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'runtime'))
from PySide6.QtCore import (Qt, QTimer, QUrl, QPoint, QPointF, QRectF, QRect, QSize, Signal, QObject, QProcess, QIODevice,
                             QSaveFile, QLockFile, QEvent, QStandardPaths)
from PySide6.QtGui import (QPainter, QImage, QPixmap, QColor, QPen, QBrush, QFont, QIcon, QRegion, QDesktopServices, QKeySequence, QShortcut, QPainterPath, QCursor)
from PySide6.QtWidgets import *
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest,QNetworkReply
from vision import *
from screen import *
STATE=ROOT/'state'
STATE.mkdir(exist_ok=True)
SITE='https://gucia-library.pages.dev/'
data=json.loads((BASE/'points.json').read_text(encoding='utf8'))
TYPES=data['types']
LAYERS=data['layers']
POINTS={p['id']:p for p in data['points']}
SCHEME='region-blocks-v1'
TURQ='#53e3c6'
GOLD='#f4c684'
def save_json(path,value):
    f=QSaveFile(str(path))
    buf=json.dumps(value,ensure_ascii=False,indent=1).encode('utf8')
    if not f.open(QIODevice.WriteOnly) or f.write(buf)!=len(buf) or not f.commit():
        raise IOError('保存失败，请检查文件权限和磁盘空间。')
def read_json(path):
    if not path.exists():return {}
    obj=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(obj,dict):raise ValueError("存档不是 JSON 对象。")
    return obj

def decode(path):
    content=np.fromfile(path,np.uint8)
    bgr=cv.imdecode(content,cv.IMREAD_COLOR)
    if bgr is None:raise ValueError('无法读取图片，请使用 PNG、JPG 或 WebP 文件。')
    return bgr
def photo(im):
    h,w=im.shape[:2]
    return QImage(im.data,w,h,im.strides[0],QImage.Format_BGR888).copy()
def pix(path):
    return QPixmap(str(path))
def row(*parts):
    layout=QHBoxLayout()
    layout.setSpacing(7)
    for p in parts:
        if p is None:layout.addStretch()
        elif isinstance(p,QLayout):layout.addLayout(p)
        else:layout.addWidget(p)
    return layout
def label(text='',kind='muted',wrap=False):
    w=QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    w.setWordWrap(wrap)
    return w
def button(text,fn,kind=''):
    w=QPushButton(text)
    w.setObjectName(kind)
    w.clicked.connect(lambda checked=False:fn())
    w.setCursor(Qt.PointingHandCursor)
    w.setAutoDefault(False)
    return w
def check(text,val,fn=None):
    w=QCheckBox(text)
    w.setChecked(val)
    if fn:w.toggled.connect(fn)
    w.setCursor(Qt.PointingHandCursor)
    return w
def feedback(parent,msg):
    QMessageBox.information(parent,'白银图鉴',str(msg))
def scroll(content):
    w=QScrollArea()
    w.setWidgetResizable(True)
    w.setFrameShape(QFrame.NoFrame)
    w.setWidget(content)
    return w
def panel():
    w=QWidget()
    v=QVBoxLayout(w)
    v.setContentsMargins(11,12,11,12)
    v.setSpacing(10)
    return w,v

class Journal:
    def __init__(self,folder=STATE):
        self.folder=folder
        self.file=folder/'progress.json'
        self.directory=(ROOT if folder==STATE else folder)/'存档'
        self.backups=self.directory/'自动备份'
        self.last_backup=None
        self.saved=read_json(self.file)
        if self.saved and self.saved.get('__idScheme')!=SCHEME:raise ValueError('未知的存档格式。')
        self.done={k for k,v in self.saved.items() if v is True and k in POINTS}
    @property
    def archived(self):
        return {k for k,v in self.saved.items() if v is True and k not in POINTS}
    @staticmethod
    def parse(path):
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out:raise ValueError('文件含有重复的编号或字段，已取消读取。')
                out[k]=v
            return out
        try:
            obj=json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique)
        except (json.JSONDecodeError,UnicodeError,RecursionError) as exc:
            raise ValueError("无法解析存档，请选择原站或本程序导出的 JSON 文件。") from exc
        if not isinstance(obj,dict) or obj.get('__idScheme')!=SCHEME:
            raise ValueError("只支持 Gucia Library 的 region-blocks-v1 存档。")
        def point_id(k):return re.fullmatch(r'[A-Z]+[0-9]{4}',k) and not k.endswith('0000')
        for k,v in obj.items():
            if k=='__idScheme':continue
            if k=='__notes':
                if not isinstance(v,dict) or any(not point_id(i) or not isinstance(note,str) for i,note in v.items()):
                    raise ValueError("笔记格式错误，当前进度未改变。")
            elif not point_id(k) or type(v)!=bool:
                raise ValueError("点位编号或勾选状态无效，当前进度未改变。")
        if not POINTS.keys() & obj.keys():raise ValueError("文件没有可识别的点位。")
        return obj
    def record(self,changes):
        update={k:v for k,v in changes.items() if k in POINTS and type(v)==bool and (k in self.done)!=v}
        if not update:return
        obj={**self.saved,'__idScheme':SCHEME,**update}
        save_json(self.file,obj)
        self.saved=obj
        self.done={k for k,v in obj.items() if v is True and k in POINTS}
    def export(self,path):
        path=Path(path)
        dest=path.resolve()
        if dest.is_relative_to(Path(r'E:\Games\白银之城').resolve()):
            raise ValueError('为保护游戏目录，请在其他位置保存备份。')
        if dest.suffix.lower()!='.json' or dest in {self.file.resolve(),(self.folder/'settings.json').resolve(),
                (self.folder/'pending-marks.json').resolve(),(self.folder/'self-check.json').resolve()} or dest.is_relative_to(BASE.resolve()):
            raise ValueError('请选择新的 JSON 备份文件名，不能覆盖程序数据。')
        values={**self.saved,'__idScheme':SCHEME}
        values.update({k:k in self.done for k in POINTS})
        save_json(path,values)
    def default_path(self):
        return self.directory/time.strftime('silver_palace_progress_%Y-%m-%d-%H-%M-%S.json')
    def merge(self,path):
        return self.load_checked(self.parse(path),replace=False)
    def load_checked(self,obj,replace):
        # The confirmation dialog and the commit use the same validated snapshot.
        newer=dict(obj)
        if not replace:
            newer={**self.saved,**obj}
            newer.update({k:True for k,v in self.saved.items() if v is True})
            notes={**self.saved.get('__notes',{}),**obj.get('__notes',{})}
            if notes:newer['__notes']=notes
        self.backups.mkdir(parents=True,exist_ok=True)
        name=time.strftime('读取前_%Y-%m-%d_%H-%M-%S_')+str(time.time_ns()%1000000000)+'.json'
        self.last_backup=self.backups/name
        self.export(self.last_backup)
        save_json(self.file,newer)
        before=self.done
        self.saved=newer
        self.done={k for k,v in newer.items() if k in POINTS and v is True}
        return self.done-before

class Art:
    def __init__(self):
        self.icons={k:QIcon(str(BASE/'icons'/t[2])).pixmap(64,64) for k,t in TYPES.items()}
        self.tiles={}
    def symbol(self,k,size,done):
        key=k,size,done
        if key in self.tiles:return self.tiles[key]
        px=QPixmap(size*2,size*2)
        px.fill(Qt.transparent)
        p=QPainter(px)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        ring={"宝箱":"#ffca75","探索":"#8ad8fb","采集物":"#84e8b0","收藏品":"#ebb6fc"}.get(TYPES[k][0],"#e3cfaa")
        p.setPen(QPen(QColor(TURQ if done else ring),2.4))
        p.setBrush(QColor(15,26,34,228))
        p.drawEllipse(QRectF(2,2,2*size-4,2*size-4))
        p.drawPixmap(QRect(1,1,size*2-2,size*2-2),self.icons[k])
        if done:
            p.setBrush(QColor(11,43,44,165))
            p.drawEllipse(QRectF(2,2,2*size-4,2*size-4))
            p.setPen(QPen(QColor(TURQ),4))
            p.drawLine(QPointF(.55*size,size),QPointF(.93*size,1.34*size))
            p.drawLine(QPointF(.93*size,1.34*size),QPointF(1.48*size,.64*size))
        p.end()
        if len(self.tiles)>650:self.tiles.clear()
        self.tiles[key]=px
        return px

def pin_visibility(pos,wh,mode,size):
    w,h=wh
    margin=size*.48
    valid=(pos[:,0]>margin)&(pos[:,1]>margin)&(pos[:,0]<w-margin)&(pos[:,1]<h-margin)
    if mode=='mini':
        radius=np.hypot(pos[:,0]-w/2,pos[:,1]-h/2)
        valid&=(radius<min(w,h)/2-size*.55)&(radius>size*.67)
    return valid

def pins_for(app,m,wh,mode,size):
    """Keep positions exact. Merge nearby hits, preserving every ID in the picker."""
    mini=mode=='mini'
    pts=app.visible
    if not pts:return []
    pos=project(m,app.visible_xy)
    valid=pin_visibility(pos,wh,mode,size)
    out=[]
    dist=max(8,size*(.63 if mini else .78))
    grid={}
    for i in np.nonzero(valid)[0]:
        x,y=map(float,pos[i])
        u,v=int(x/dist),int(y/dist)
        match=None
        if app.stack.isChecked():
            for a in range(u-1,u+2):
                for b in range(v-1,v+2):
                    for px,py,ids in grid.get((a,b),()):
                        if (px-x)**2+(py-y)**2<dist**2:match=ids
        if match is not None:match.append(pts[i])
        else:
            rec=x,y,[pts[i]]
            grid.setdefault((u,v),[]).append(rec)
            out.append(rec)
    return out

def paint_pins(p,app,pins,size,mini=False,opacity=1):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setOpacity(opacity)
    font=QFont("Segoe UI")
    font.setPixelSize(max(9,round(size*.39)))
    font.setBold(True)
    p.setFont(font)
    for x,y,ids in pins:
        record=ids[0]
        tile=app.art.symbol(record['itemId'],size,record['id'] in app.book.done)
        p.drawPixmap(QRectF(x-size/2,y-size/2,size,size),tile,QRectF(tile.rect()))
        if len(ids)>1 and not mini:
            r=max(6,size*.275)
            badge=QRectF(x+size*.29-r,y-size*.31-r,r*2+(4 if len(ids)>9 else 0),r*2)
            p.setBrush(QColor('#fbe0aa'))
            p.setPen(QPen(QColor('#0a1a23'),1))
            p.drawRoundedRect(badge,r,r)
            p.drawText(badge,Qt.AlignCenter,str(len(ids)))
    p.restore()

def hit(pins,pos,size):
    result=[]
    for x,y,rows in reversed(pins):
        if (x-pos.x())**2+(y-pos.y())**2<=(size*.59)**2:result.extend(rows)
    return result

def player(p,pt,stale=False,heading=None):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    color=QColor(GOLD if stale else TURQ)
    p.setPen(QPen(color,1.6))
    p.setBrush(QColor(color.red(),color.green(),color.blue(),58))
    p.drawEllipse(pt,19,19)
    p.translate(pt)
    p.rotate(heading or 0)
    arrow=QPainterPath(QPointF(0,-17))
    arrow.lineTo(11,12)
    arrow.lineTo(0,7)
    arrow.lineTo(-11,12)
    arrow.closeSubpath()
    p.setPen(QPen(QColor('#08222a'),2.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    p.setBrush(color if heading is not None else QColor('#e7f7fc'))
    p.drawPath(arrow)
    p.restore()
