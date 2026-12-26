"""Exercise the save/load controls with isolated data. Do not change the active journal."""
import sys, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import main
from main import *
from PySide6.QtTest import QTest
from unittest.mock import patch
q=boot()
src=Path.home()/'Downloads'/'silver_palace_progress_2026-12-26-07-35-20.json'
raw=src.read_bytes()
obj=Journal.parse(src)
assert sum(v is True for v in obj.values())==240
assert len(obj['__notes'])==79
with tempfile.TemporaryDirectory(dir=ROOT/'research') as tmp:
    base=Path(tmp)
    m=Main(base)
    m.show()
    QTest.qWait(130)
    m.record({'BC0501':True})
    before=m.book.file.read_bytes()
    def load(file,option,grab=False):
        def choose():
            dialog=q.activeModalWidget()
            if not dialog:return
            if grab:dialog.grab().save(str(ROOT/'预览'/'读取进度.png'))
            for b in dialog.findChildren(QPushButton):
                if b.text()==option:
                    b.click()
                    return
            dialog.reject()
        with patch.object(QFileDialog,'getOpenFileName',return_value=(str(file),'JSON')):
            QTimer.singleShot(100,choose)
            m.load_btn.click()
        QTest.qWait(30)
    load(src,'取消')
    assert m.book.file.read_bytes()==before and not m.book.last_backup
    load(src,'合并进度','--shots' in sys.argv)
    assert len(m.book.done)==239 and m.book.archived=={'DZ0202','HR0202'}
    assert m.book.saved=={**obj,'BC0501':True}
    assert m.book.last_backup.exists()
    premerge=m.book.last_backup
    assert Journal.parse(premerge)['BC0501']
    if '--shots' in sys.argv:
        m.grab().save(str(ROOT/'预览'/'控制面板.png'))
    export=base/'save.json'
    with patch.object(QFileDialog,'getSaveFileName',return_value=(str(export),'JSON')):
        m.save_btn.click()
    assert Journal.parse(export)=={**obj,'BC0501':True}
    load(src,'按文件恢复')
    assert len(m.book.done)==238 and 'BC0501' not in m.book.done
    assert Journal(base).saved==obj
    m.book.export(export)
    assert Journal.parse(export)==obj
    load(m.book.last_backup,'按文件恢复')
    assert len(m.book.done)==239
    load(premerge,'按文件恢复')
    assert m.book.done=={'BC0501'} and not m.book.archived
    assert len(list(m.book.backups.glob('*.json')))==4
    last=m.book.file.read_bytes()
    for txt in ['[]','{','{"BC0501":true}','{"__idScheme":"region-blocks-v1","BC0501":0}',
                '{"__idScheme":"region-blocks-v1","BC0501":true,"__notes":{"BC0501":12}}',
                '{"__idScheme":"region-blocks-v1","BC0501":true,"BC0501":false}']:
        bad=base/'bad.json'
        bad.write_text(txt,encoding='utf8')
        try:m.book.merge(bad)
        except ValueError: pass
        else:raise AssertionError('unsafe input accepted')
        assert m.book.file.read_bytes()==last
    assert src.read_bytes()==raw
    m.close()
    print('PASS: cancel, merge, JSON roundtrip, replace, restore backup, malformed files, original preserved')
