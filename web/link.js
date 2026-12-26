(() => {
  'use strict';
  if (location.origin !== 'https://gucia-library.pages.dev' || window.top !== window ||
      typeof map === 'undefined' || typeof markerArchive === 'undefined' ||
      typeof POINT_ID_SCHEME === 'undefined' || POINT_ID_SCHEME !== 'region-blocks-v1') return false;
  const api = window.chrome.webview;
  const records = new Map(markerArchive.map(m => [m.id,m]));
  let sync = false, applying = false, dot, tag, recent = '', last = new Set(), lastLayer = '';
  let line, indoorLine, routePath, target, lastPosition, routeLayer = '', stops=[];
  let routeFromPlayer=true;
  const arrow = '<svg class="silver-player" width="42" height="42" viewBox="0 0 42 42" style="display:block;pointer-events:none;filter:drop-shadow(0 1px 2px #071923cc)"><circle cx="21" cy="21" r="19" fill="currentColor" fill-opacity=".19" stroke="currentColor" stroke-width="1.6"/><path d="M21 4 32 33 21 28 10 33Z" fill="currentColor" stroke="#092531" stroke-width="2.8" stroke-linejoin="round"/></svg>';
  function turn(node,heading,stale){
    if(!node)return;
    const svg=node.querySelector('.silver-player');
    if(!svg)return;
    svg.style.color=stale?'#f4c684':Number.isFinite(heading)?'#53f1cf':'#e7f7fc';
    svg.style.transform='rotate('+(Number.isFinite(heading)?heading:0)+'deg)';
    svg.setAttribute('aria-label',stale?'上次位置':Number.isFinite(heading)?'角色朝向':'方向未知');
  }
  function drawRoute(){
    if(line)line.remove();
    if(indoorLine)indoorLine.remove();
    line=indoorLine=routePath=target=null;
    if(!stops.length)return;
    const items=stops.map(k=>records.get(k)).filter(Boolean);
    if(routeLayer==='map'){
      const pts=items.filter(p=>!p.indoor).map(p=>p.pos);
      if(!pts.length)return;
      line=L.layerGroup().addTo(map);
      const style={interactive:false,opacity:.92,weight:2.5,color:'#ffd077'};
      L.polyline(pts,{...style,color:'#152630',weight:5}).addTo(line);
      routePath=L.polyline(pts,style).addTo(line);
      L.circleMarker(pts[0],{...style,fillOpacity:.28,radius:16,color:'#43ffe0',weight:3}).addTo(line);
      target=L.polyline([],{...style,color:'#53f1cf',weight:3,dashArray:'8 6'}).addTo(line);
      connect();
    }else if(IndoorMap.current()?.floorId===routeLayer){
      const world=document.querySelector('.id-world');
      const pts=items.filter(p=>p.indoor?.f===routeLayer).map(p=>[p.indoor.x,p.indoor.y]);
      if(!world || !pts.length)return;
      const ns='http://www.w3.org/2000/svg';
      const svg=indoorLine=document.createElementNS(ns,'svg');
      svg.style.cssText='position:absolute;inset:0;overflow:visible;pointer-events:none;z-index:2;width:100%;height:100%';
      const stroke=(points,color,width)=>{
        const s=document.createElementNS(ns,'polyline');
        s.setAttribute('points',points.join(' '));s.setAttribute('stroke',color);
        s.setAttribute('fill','none');s.setAttribute('stroke-width',width);
        s.setAttribute('vector-effect','non-scaling-stroke');
        svg.appendChild(s);
        return s;
      };
      stroke(pts,'#142330',5);stroke(pts,'#ffd077',2.5);
      const circle=document.createElementNS(ns,'circle');
      circle.setAttribute('cx',pts[0][0]);circle.setAttribute('cy',pts[0][1]);
      circle.setAttribute('r','19');circle.setAttribute('fill','none');
      circle.setAttribute('stroke','#43ffe0');circle.setAttribute('stroke-width',4);
      svg.appendChild(circle);
      target=stroke([],'#53f1cf',3);
      target.dataset.end=pts[0].join(',');
      world.appendChild(svg);
      connect();
    }
  }
  function connect(){
    if(!target)return;
    const pos=routeFromPlayer && lastPosition?.layer===routeLayer?lastPosition:null;
    if(routeLayer==='map'){
      target.setLatLngs(pos?[[4096-pos.y,pos.x],routePath.getLatLngs()[0]]:[]);
    }else target.setAttribute('points',pos?pos.x+','+pos.y+' '+target.dataset.end:'');
  }
  const floorImage=document.querySelector('.id-world img');
  if(floorImage){
    new MutationObserver(()=>{
      if(routeLayer!=='map')drawRoute();
      if(tag)tag.hidden=IndoorMap.current()?.floorId!==lastLayer;
    }).observe(floorImage,{attributes:true,attributeFilter:['src']});
  }
  const send = (data) => api.postMessage(data);
  const current = () => new Set(markerArchive.filter(m=>m.collected).map(m=>m.id));
  function clear() {
    if (dot) dot.remove();
    if (tag) tag.remove();
    window.atlasDot = tag = dot = null;
    lastLayer = '';
    recent='';
    lastPosition=null;
    connect();
  }
  function move({x,y,layer,follow,stale,heading}) {
    if (layer !== lastLayer) clear();
    const label = stale ? '上次位置' : Number.isFinite(heading)?'角色位置':'方向未知';
    if (layer === 'map') {
      if (follow && IndoorMap.isOpen() && !lastLayer) IndoorMap.close();
      const ll = [4096-y,x];
      if (!dot) {
        const icon=L.divIcon({className:'silver-arrow',html:arrow,iconSize:[42,42],iconAnchor:[21,21]});
        window.atlasDot = dot = L.marker(ll,{icon,pane:'tooltipPane',interactive:false,keyboard:false}).addTo(map);
        dot.getElement().style.pointerEvents='none';
        dot.bindTooltip(label,{permanent:true,direction:'right',offset:[21,0],opacity:.91,interactive:false});
      }
      dot.setLatLng(ll);
      turn(dot.getElement(),heading,stale);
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
        tag.style.cssText='position:absolute;pointer-events:none;z-index:999;transform:translate(-50%,-50%) scale(var(--bp-inv));width:42px;height:42px;';
        tag.innerHTML=arrow;
        world.appendChild(tag);
      }
      tag.hidden=false;
      tag.style.left=x+'px'; tag.style.top=y+'px';
      turn(tag,heading,stale);
    }
    recent=label;
    lastLayer=layer;
    lastPosition={x,y,layer};
    connect();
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
      if (m.cmd==='route'){
        stops=m.ids;routeLayer=m.layer;routeFromPlayer=m.fromPlayer!==false;drawRoute();
      }
      if (m.cmd==='checkDisplay'){
        const node=document.querySelector('.silver-player');
        send({rotation:node?.style.transform||'',arrowVisible:!!node?.getClientRects().length,
          path:routePath?.getLatLngs().length||0,indoorPath:!!indoorLine?.isConnected,
          linked:target?.getLatLngs?.().length===2});
      }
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
