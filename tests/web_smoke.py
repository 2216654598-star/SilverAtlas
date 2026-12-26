from pathlib import Path
import subprocess, json, threading, queue, time
web=Path(__file__).resolve().parents[1]/"web"
out=queue.Queue()
p=subprocess.Popen([str(web/'AtlasWeb.exe'),'--test'],stdin=-1, stdout=-1,encoding='utf8',cwd=web)
def collect():
    for line in p.stdout:
        print(line.strip(),flush=True)
        out.put(json.loads(line))
    out.put({'error':'stopped'})
threading.Thread(target=collect,daemon=True).start()
def send(msg):
    print(msg if isinstance(msg,str) else json.dumps(msg),file=p.stdin,flush=True)
try:
    assert out.get(timeout=32).get('ready')
    send(dict(cmd="sync",on=True))
    assert 'existing' in out.get(timeout=4)
    send(dict(cmd="set",values={"SF0403":True}))
    assert out.get(timeout=5)['ack']=={'SF0403':True}
    send(dict(cmd="loc",x=4039.5,y=1454.4,layer="map",heading=135,follow=True,stale=False))
    send(dict(cmd="route",layer="map",ids=["SF0403","BC0501","FC0501"]))
    time.sleep(.7)
    send('test')
    r=out.get(timeout=6)
    assert r['checked'] and r["lat"]==2641.6 and r["lng"]==4039.5
    send(dict(cmd="checkDisplay"))
    g=out.get(timeout=5)
    assert g['rotation']=='rotate(135deg)' and g['arrowVisible'] and g['path']==3 and g['linked']
    send(dict(cmd="loc",x=4039.5,y=1454.4,layer="map",heading=259,follow=False,stale=False))
    send(dict(cmd="checkDisplay"))
    assert out.get(timeout=5)['rotation']=='rotate(259deg)'
    send(dict(cmd="route",layer="map",ids=["SF0403","BC0501","FC0501"],fromPlayer=False))
    send(dict(cmd="checkDisplay"))
    g=out.get(timeout=5)
    assert not g['linked'] and g['arrowVisible'] and g['path']==3
    send(dict(cmd="clear"))
    send(dict(cmd="checkDisplay"))
    g=out.get(timeout=5)
    assert not g['arrowVisible'] and not g['linked'] and g['path']==3
    send("unmark")
    assert out.get(timeout=5)["changes"]=={"SF0403":False}
    send(dict(cmd="loc",x=350,y=2000,layer="floor_11601",heading=45,follow=True,stale=False))
    send(dict(cmd="route",layer="floor_11601",ids=["BC1201","SF1205"]))
    time.sleep(.7)
    send("test")
    assert out.get(timeout=5)['floor']=='floor_11601'
    send(dict(cmd="checkDisplay"))
    g=out.get(timeout=5)
    assert g['rotation']=='rotate(45deg)' and g['indoorPath'] and not g['path']
    send(dict(cmd="route",layer="floor_11601",ids=[]))
    send(dict(cmd="checkDisplay"))
    assert not out.get(timeout=5)['indoorPath']
    print("PASS")
finally:
    if p.poll() is None:
        send("exit")
        p.wait(6)
