"""Use the app's Qt channel and an independent WebView2 test profile."""
import sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from main import *
q=boot()
def wait(test,seconds=20):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        q.processEvents()
        time.sleep(.015)
        if test():return
    raise AssertionError((m.site_msg.text(),m.site.running()))
with tempfile.TemporaryDirectory(dir=ROOT/'research') as tmp:
    m=Main(Path(tmp))
    try:
        m.site.proc.args=['--test']
        m.web_pos.setChecked(True)
        m.web_marks.setChecked(True)
        m.site.open()
        wait(lambda:m.site.synced)
        print('Website',m.site_msg.text())
        m.atlas.pos=(4039.5,1454.4)
        m.site.update_location()
        m.record({'SF0403':True})
        wait(lambda:not m.site.offline,8)
        m.site.proc.write(b'unmark\n')
        wait(lambda:'SF0403' not in m.book.done,6)
        print('Qt progress sync PASS')
        m.record({'SF0403':True})
        wait(lambda:not m.site.offline,8)
        m.site.close()
        wait(lambda:not m.site.ready,10)
        m.record({'SF0403':False})
        assert m.site.offline=={'SF0403':False}
        m.site.open()
        wait(lambda:m.site.synced and not m.site.offline)
        assert 'SF0403' not in m.book.done
        print('Offline reversal PASS')
        m.photos.setChecked(True)
        m.details([POINTS['SF0501']])
        wait(lambda:m.child.photo is not None or '重试' in m.child.preview.text(),16)
        print('Photo',m.child.preview.text(),m.child.photo and m.child.photo.size())
        assert m.child.photo
        m.child.open_site()
        wait(lambda:False if not m.site.ready else True,2)
    finally:
        m.close()
