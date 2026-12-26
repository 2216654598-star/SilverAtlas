(() => {
  'use strict';
  if (location.origin !== 'https://gucia-library.pages.dev' || window.top !== window ||
      typeof map === 'undefined' || typeof markerArchive === 'undefined' ||
      typeof POINT_ID_SCHEME === 'undefined' || POINT_ID_SCHEME !== 'region-blocks-v1') return false;
  const api = window.chrome.webview;
  const records = new Map(markerArchive.map(m => [m.id,m]));
  let sync = false, applying = false, dot, tag, recent = '', last = new Set(), lastLayer = '';
  const send = (data) => api.postMessage(data);
  const current = () => new Set(markerArchive.filter(m=>m.collected).map(m=>m.id));
  function clear() {
    if (dot) dot.remove();
    if (tag) tag.remove();
    window.atlasDot = tag = dot = null;
    lastLayer = '';
  }
  function move({x,y,layer,follow,stale}) {
    if (layer !== lastLayer) clear();
    const color = stale ? '#e8b36c' : '#34f1d0';
    const label = stale ? '上次位置' : '角色位置';
    if (layer === 'map') {
      if (follow && IndoorMap.isOpen() && !lastLayer) IndoorMap.close();
      const ll = [4096-y,x];
      if (!dot) {
        window.atlasDot = dot = L.circleMarker(ll, {radius:9, pane:'tooltipPane', interactive:false,
          color:'#0c2430', weight:3,fillOpacity:1}).addTo(map);
        dot.bindTooltip(label,{permanent:true,direction:'right',offset:[11,0],opacity:.91});
      }
      dot.setLatLng(ll).setStyle({fillColor:color});
      if (recent !== label) dot.setTooltipContent(label);
      if (follow && !stale && !document.querySelector('#detailPanel.active') && !IndoorMap.isOpen()) {
        if(!lastLayer && map.getZoom()<0) map.setView(ll,0,{animate:false});
        else map.panTo(ll,{animate:false});
      }
    } else {
      const scene=window.INDOOR.scenes.find(s=>s.floors.some(f=>f.id===layer));
      if (!scene) return clear();
      if (follow && !stale && IndoorMap.current()?.floorId!==layer) IndoorMap.open(scene.id,layer);
      if (IndoorMap.current()?.floorId!==layer) return clear();
      const world=document.querySelector('.id-world');
      if(!tag) {
        tag=document.createElement('div');
        tag.style.cssText='position:absolute;pointer-events:none;z-index:999;transform:translate(-50%,-50%) scale(var(--bp-inv));border-radius:20px;color:#0e2031;padding:4px 10px;font:bold 13px sans-serif;white-space:nowrap;border:2px solid #12323f';
        world.appendChild(tag);
      }
      tag.style.left=x+'px'; tag.style.top=y+'px'; tag.style.background=color; tag.textContent='◆ '+label;
    }
    recent=label;
    lastLayer=layer;
  }
  document.addEventListener('sp:progresschange',()=>{
    if(!sync || applying) return;
    const next=current(), changes={};
    for(const id of last) if(!next.has(id))changes[id]=false;
    for(const id of next) if(!last.has(id))changes[id]=true;
    last=next;
    if(Object.keys(changes).length) send({changes});
  });
  api.addEventListener('message',({data:m})=>{
    try {
      if (m.cmd==='loc')move(m);
      if (m.cmd==='clear')clear();
      if (m.cmd==='sync'){
        sync=!!m.on;
        if(sync){last=current();send({existing:[...last]});}
      }
      if (m.cmd==='set' && sync) {
        applying=true;
        let altered=false;
        for (const [id,val] of Object.entries(m.values)) {
          const p=records.get(id);
          if(p && typeof val==='boolean' && p.collected!==val){p.collected=val;altered=true;}
        }
        if(altered){
          renderMarkers();renderCategories();saveProgress();
          const rec=markerRecords.get(selectedId);
          if(rec && document.querySelector('#detailPanel.active'))openDetailPanel(rec.data,rec.item);
        }
        last=current();
        send({ack:m.values});
      }
      if (m.cmd==='detail' && records.has(m.id)) {
        const p=records.get(m.id);
        if(!availableOnMap(p))setProvisionalView(!!p.provisional);
        visitMarker(p);
      }
    } catch(e){send({error:'layout'});}
    finally {applying=false;}
  });
  send({ready:true,points:records.size});
  return true;
})()
