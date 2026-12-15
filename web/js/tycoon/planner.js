/* Ground-level map controls. Prices and valid lots are always checked again by the engine. */
window.ValleyPlan = (() => {
  const canvas=document.getElementById("world-canvas"), tools=document.getElementById("vp-tools");
  const sides=["south","west","north","east"], labels=["南","西","北","东"];
  const directions=[[0,1],[-1,0],[0,-1],[1,0]];
  const surface=t=>["cobble","stone_tile","wood_floor"].includes(t);
  const soil=t=>["grass","flower_grass","sand"].includes(t);
  const k=(x,y)=>x+","+y;
  const same=(a,b)=>a && b && a.x===b.x && a.y===b.y;
  const control=(action,text,cls="")=>`<button class="px-btn ${cls}" data-vp="${action}">${text}</button>`;
  let draft=null, signature="", lastSpace="", committed=false;
  const allowed=s=>s?.tycoon?.land && s.space.space_id===s.tycoon.realm_id && state.uiMode==="play" && state.view==="world";
  const active=()=>!!draft;

  function view(name, focus) {
    const s=state.snap, wrap=el("stage-wrap");
    if (s?.space.valley_seed==null || state.view!=="world") return;
    const sp=s.space;
    if(name==="opening" && s.tycoon?.village) return TownLife.frame();
    if(name==="plan") {
      fitCanvasToViewport({silent:true});
      return;
    }
    state.autoFit=false;
    const large=!!s.street_view;
    // At small window sizes the minimap and objective share the left edge.
    // Frame the initial buildings in the space to their right. Manual camera
    // moves, parcel selection and subsequent walkthroughs keep their centers.
    const guide=el("tg-task");
    const inset=name==="opening" && large && !guide.hidden && window.innerWidth<=1100
      ? guide.offsetWidth+24 : 0;
    const width=wrap.clientWidth-inset;
    if (name==="opening" && large && sp.buildings.length===1) {
      const home=sp.buildings[0];
      const left=Math.min(home.x,sp.width/2-8),right=Math.max(home.x+home.w,sp.width/2+8);
      const top=home.y, bottom=sp.height/2+4;
      const scale=Math.max(.3,Math.min(.95,(width-(inset?36:100))/((right-left+3)*TILE),
        (wrap.clientHeight-86)/((bottom-top+2)*TILE)));
      setZoom(scale,{manual:false});
      scrollToCell((left+right-1)/2-inset/(2*TILE*scale),(top+bottom-1)/2,false);
      return;
    }
    if (name==="opening") name=large?"business":"life";
    const settlement=large && !focus && name==="business" && sp.buildings.some(b=>b.y+b.h>sp.height/2+12);
    const target=focus || {x:sp.width/2-.5,y:sp.height/2+(name==="life"?-1:settlement?3:0)};
    // Management pins become hidden below 26% zoom.
    const scale=name==="life" ? 1 : Math.max(inset ? .26 : .28,Math.min(.8,(width-70)/((large?42:34)*TILE),
      (wrap.clientHeight-86)/((settlement?33:large?26:20)*TILE)));
    setZoom(scale,{manual:false});
    scrollToCell(target.x-inset/(2*TILE*scale),target.y+(inset && settlement ? .5 : 0),false);
  }

  function refresh() {
    signature="";
    window.CafeUI?.readingChanged?.();
    renderViewport();
  }

  async function begin(mode, guided=false, offer=null, moving="") {
    closeModal();
    const rid=state.snap.tycoon?.realm_id;
    if(state.snap.space.space_id!==rid) await enterWorld(rid);
    if (state.uiMode==="roam") setUiMode("play");
    const snap=state.snap;
    if (!allowed(snap) || snap.tycoon.realm_id!==rid) return;
    const site=snap.tycoon.sites[mode];
    draft={mode, rid, angle:0, fixed:null, hover:null, from:null, vertical:false,guided, offer, moving, connect:false, shown:[]};
    if (site) draft.angle=Math.max(0,sides.indexOf(site.entrance_side));
    if (site) draft.fixed={x:site.ext_x+Math.floor(site.ext_w/2),y:site.ext_y+Math.floor(site.ext_h/2)};
    if(moving){
      const b=TownRooms.map(snap)?.lots.get(moving);
      if(!b){draft=null;return toast("暂时找不到原来的房屋");}
      draft.angle=sides.indexOf(b.entrance_side);
      draft.fixed={x:b.x+Math.floor(b.w/2),y:b.y+Math.floor(b.h/2)};
      if(!findLot(snap))draft.fixed=null;
    }else if(site && snap.tycoon.village && !snap.tycoon.development.project.key && preview(snap).reason){
      // Starter parcels are suggestions. A second cabin should not open on top of the first.
      findLot(snap);
    }
    if (mode==="buy_land") view("plan");
    else view("business",draft.fixed);
    refresh();
  }

  // Rank nearby vacant plots, preferring different blocks with a street
  // frontage. Check actual walking routes only for the best few candidates.
  // Only a player's explicit confirmation can clear trees or pay for paving.
  function findLot(snap){
    const d=draft, {land,development:dev}=snap.tycoon, sp=snap.space;
    if(!dev || dev.project.key || (!d.moving&&sp.buildings.length>=24))return false;
    const [a,b]=directions[d.angle], [sw,sh]=land.footprints[d.mode];
    const w=a?sh:sw,h=a?sw:sh, W=sp.width,H=sp.height, stride=W+1;
    const anchor=d.fixed||d.hover||{x:land.centre[0],y:land.centre[1]};
    const owned=new Set(land.owned), free=new Uint8Array(W*H),sum=new Int32Array(stride*(H+1));
    const previous=d.fixed,connected=d.connect;
    const avoid=previous?[...d.shown,previous]:d.shown;
    for(let y=0;y<H;y++)for(let x=0;x<W;x++){
      const t=sp.tiles[k(x,y)];
      if(surface(t))free[y*W+x]=2;
      else if(soil(t)&&owned.has(Math.floor(x/land.size)+Math.floor(y/land.size)*land.cols))free[y*W+x]=1;
    }
    for(const e of snap.entities)if(e.z>=0){
      const [u,v]=e.footprint||[1,1];
      for(let j=0;j<v;j++)for(let i=0;i<u;i++)free[(e.y+j)*W+e.x+i]=0;
    }
    for(const e of snap.actors)if(e.space_id===sp.space_id)free[e.y*W+e.x]=0;
    for(const [x,y] of Object.values(dev.nodes))free[y*W+x]=0;
    for(const [x,y] of snap.tycoon.outdoors?.no_build||[])free[y*W+x]=0;
    for(const e of sp.buildings){
      const [u,v]=directions[sides.indexOf(e.entrance_side)];
      free[(e.door_y+v)*W+e.door_x+u]=0;
    }
    for(let y=0;y<H;y++){
      let occupied=0;
      for(let x=0;x<W;x++){
        if(free[y*W+x]!==1)occupied++;
        sum[(y+1)*stride+x+1]=sum[y*stride+x+1]+occupied;
      }
    }
    const options=[];
    for(let j=0;j<=H-h;j++)for(let i=0;i<=W-w;i++){
      const p=j*stride+i,q=p+h*stride;
      if(sum[q+w]-sum[q]-sum[p+w]+sum[p])continue;
      const x=i+Math.floor(w/2),y=j+Math.floor(h/2);
      const u=a<0?i-1:a?i+w:x,v=b<0?j-1:b?j+h:y;
      if(u<0||u>=W||v<0||v>=H||!free[v*W+u]||same(previous,{x,y}))continue;
      const near=avoid.some(c=>Math.abs(c.x-x)<w&&Math.abs(c.y-y)<h);
      const score=Math.abs(x-anchor.x)+Math.abs(y-anchor.y)+(free[v*W+u]===2?0:7)+(near?W+H:0);
      options.push({x,y,score});
    }
    options.sort((m,n)=>m.score-n.score);
    d.connect=false;
    for(const {x,y} of options.slice(0,20)){
      d.fixed={x,y};
      if(!preview(snap).reason){
        d.shown=avoid.slice(-12);
        return true;
      }
    }
    d.fixed=previous;d.connect=connected;
    return false;
  }

  function route(a,b,vertical) {
    if (!a) return [];
    let {x,y}=a;
    const out=[{x,y}];
    for(const axis of (vertical?["y","x"]:["x","y"])) {
      if(axis==="x") while(x!==b.x){x+=Math.sign(b.x-x); out.push({x,y});}
      else while(y!==b.y){y+=Math.sign(b.y-y); out.push({x,y});}
    }
    return out;
  }

  function linked(sp,origin,occupied,add,targets) {
    const paved=new Set(add.map(p=>k(p.x,p.y)));
    const seen=new Set([k(...origin)]), pending=[origin];
    for(const [x,y] of pending) {
      for(const [dx,dy] of directions) {
        const u=x+dx, v=y+dy, id=k(u,v);
        if(seen.has(id) || occupied.has(id) || (!paved.has(id) && !surface(sp.tiles[id]))) continue;
        if(canStepElevLocal(sp,x,y,u,v)) {
          seen.add(id);
          pending.push([u,v]);
        }
      }
    }
    return targets.every(p=>seen.has(k(p.x,p.y)));
  }

  // Mirror the server's flood fill without allocating 12,288 strings per
  // pointer move. Rebuild the static adjacency only when terrain changes.
  const grids=new WeakMap();
  function grid(sp) {
    if(grids.has(sp))return grids.get(sp);
    const w=sp.width,n=w*sp.height,links=new Uint8Array(n),paths=new Uint8Array(n);
    const moves=[w,-1,-w,1];
    for(let i=0;i<n;i++){
      const x=i%w,y=Math.floor(i/w),t=sp.tiles[k(x,y)];
      if(surface(t))paths[i]=1;
      if(!soil(t)&&!paths[i]&&!state.tileMap.get(t)?.walkable)continue;
      for(const [j,[dx,dy]] of directions.entries()){
        const u=x+dx,v=y+dy;
        if(u<0||v<0||u>=w||v>=sp.height)continue;
        const tile=sp.tiles[k(u,v)];
        if((soil(tile)||surface(tile)||state.tileMap.get(tile)?.walkable) && canStepElevLocal(sp,x,y,u,v))
          links[i]|=1<<j;
      }
    }
    const data={links,paths,moves,w,n};
    grids.set(sp,data);
    return data;
  }

  function access(snap,obstacles,cells,front,owns){
    const sp=snap.space,{w,n,links,paths,moves}=grid(sp);
    const blocked=new Uint8Array(n),queue=new Int32Array(n),seen=new Uint8Array(n);
    const index=(x,y)=>x+w*y;
    for(const pos of obstacles)blocked[index(...pos.split(",").map(Number))]=1;
    for(const p of cells)blocked[index(p.x,p.y)]=1;
    const first=index(...snap.tycoon.land.centre),door=index(front.x,front.y);
    function visit(roads){
      seen.fill(0);seen[first]=1;
      queue[0]=first;
      for(let i=0,len=1;i<len;i++){
        const at=queue[i], mask=links[at];
        for(let j=0;j<4;j++)if(mask&(1<<j)){
          const next=at+moves[j];
          if(!seen[next]&&!blocked[next]&&(!roads||paths[next])){seen[next]=1;queue[len++]=next;}
        }
      }
    }
    visit(false);
    if(!seen[door])return {reason:"门口无法步行到广场，试试转向"};
    for(const b of sp.buildings){
      const [x,y]=directions[Math.max(0,sides.indexOf(b.entrance_side))];
      if(!seen[index(b.door_x+x,b.door_y+y)])return {reason:"会封住"+b.name+"的出入口"};
    }
    const nodes=Object.entries(snap.tycoon.development?.nodes||{}),out=snap.tycoon.outdoors;
    for(const [job,[x,y]] of nodes){
      if(out?.yards[job]&&directions.some(([a,b])=>seen[index(x+a,y+b)]))continue;
      if(!seen[index(x,y)])return {reason:"会挡住生产或交货通路"};
    }
    for(const bed of Object.values(out?.beds||{}))
      for(let u=0;u<bed.w;u++)for(let v=0;v<bed.h;v++)
        if(!seen[index(bed.x+u,bed.y+v)])return {reason:"请保留通往田畦的道路"};
    if(snap.actors.some(a=>a.space_id===sp.space_id&&!seen[index(a.x,a.y)]))
      return {reason:"请让居民离开施工区域，或为他们留一条路"};
    if(!draft.fixed)return {};
    visit(true);
    if(seen[door])return {connected:true};
    if(!owns(front.x,front.y))return {};
    const prev=new Int32Array(n).fill(-1);
    for(const [,[x,y]] of nodes)blocked[index(x,y)]=1;
    for(const [x,y] of out?.no_build||[])blocked[index(x,y)]=1;
    queue[0]=door;prev[door]=door;
    for(let i=0,len=1;i<len;i++){
      const at=queue[i];
      for(let j=0;j<4;j++)if(links[at]&(1<<j)){
        const m=at+moves[j],x=m%w,y=Math.floor(m/w);
        if(blocked[m]||prev[m]!==-1)continue;
        if(seen[m]){
          const spur=[];
          for(let t=at;;t=prev[t]){
            spur.push({x:t%w,y:Math.floor(t/w)});
            if(t===door)break;
          }
          const paid=spur.filter(p=>!surface(sp.tiles[k(p.x,p.y)]));
          return spur.length<=64&&paid.length?{spur:spur.reverse(),paid}:{};
        }
        if(owns(x,y)&&(paths[m]||soil(sp.tiles[k(x,y)]))){prev[m]=at;queue[len++]=m;}
      }
    }
    return {};
  }

  // Preview is invalidated on a new server snapshot or any change to the draft.
  function preview(snap) {
    const d=draft;
    const hit=d.fixed||d.hover||d.from;
    const land=snap.tycoon.land, sp=snap.space, size=land.size;
    const plot=(x,y)=>Math.floor(x/size)+Math.floor(y/size)*land.cols;
    const owns=(x,y)=>x>=0 && y>=0 && x<sp.width && y<sp.height && land.owned.includes(plot(x,y));
    const tile=(x,y)=>sp.tiles[k(x,y)];
    const elev=(x,y)=>sp.elevations[k(x,y)]||0;
    const cells=[], point=hit || {x:-1,y:-1};
    const {x,y}=point;
    const id=[x,y,d.angle,d.vertical,d.connect,d.fixed?.x,d.from?.x,d.from?.y].join("/");
    if (d.last===snap && d.key===id) return d.result;
    const dev=snap.tycoon.development;
    const plan=dev?.plans[d.mode] || snap.tycoon.plans[d.mode];
    let reason="", cost=0, action="", args={}, front=null, building=null;
    let hint=d.mode==="pave"?"点起点和终点，接入广场道路":plan?"点击地图选址，R 转向":"选择相邻地块";
    const occupied=new Set(), obstacles=new Set(),trees=new Map();
    let spur=null,spurCost=0,clearing=0;
    if(dev) for(const [u,v] of Object.values(dev.nodes)) occupied.add(k(u,v));
    const outdoors=snap.tycoon.outdoors;
    const protectedCells=new Set((outdoors?.no_build||[]).map(p=>k(...p)));
    if(plan)for(const key of outdoors?.field_trees||[]){
      const {x,y}=outdoors.nodes[key];
      if(owns(x,y)){
        protectedCells.delete(k(x,y));
        trees.set(key,[[x,y]]);
      }
    }
    for(const cell of protectedCells)occupied.add(cell);
    for(const [u,v] of outdoors?.obstacles||[])obstacles.add(k(u,v));
    const lot=dev?.project.lot;
    if(lot) for(let u=0;u<lot.ext_w;u++)for(let v=0;v<lot.ext_h;v++) occupied.add(k(lot.ext_x+u,lot.ext_y+v));
    for(const ent of snap.entities) {
      if(ent.z<0) continue;
      const [w,h]=ent.footprint||[1,1];
      const area=[];
      for(let i=0;i<w;i++) for(let j=0;j<h;j++) area.push([ent.x+i,ent.y+j]);
      const tree=plan && ent.ephemeral_realm_id===d.rid && ent.parent_id==="space:"+d.rid &&
        ent.tags?.includes("tree")&&ent.tags.includes("outdoor")&&!Object.keys(ent.traits||{}).length &&
        !ent.business_asset&&area.every(p=>owns(...p)&&!protectedCells.has(k(...p)));
      if(tree)trees.set(ent.entity_id,area);
      for(const p of area){
        if(!tree)occupied.add(k(...p));
        if(ent.traits?.portal || (ent.solid && !ent.traits?.restable))obstacles.add(k(...p));
      }
    }
    if(hit && d.mode==="buy_land"){
      const n=plot(x,y), px=Math.floor(x/size)*size, py=Math.floor(y/size)*size;
      action="buy_land"; args={plot:n}; cost=land.land_price;
      if(owns(x,y)) reason="已拥有这块地";
      else if(!directions.some(([a,b])=>owns(px+a*size,py+b*size))) reason="请选择与镇界相邻的地块";
      hint="地块 "+(n+1)+" · "+size+" × "+size;
      for(let i=0;i<size;i++)for(let j=0;j<size;j++) cells.push({x:px+i,y:py+j});
      if (!cells.some(p=>soil(tile(p.x,p.y)))) reason="这里没有可用土地";
    } else if(hit && d.mode==="pave") {
      action="pave";
      cells.push(...route(d.from||point,point,d.vertical));
      args={cells};
      const paid=cells.filter(p=>!surface(tile(p.x,p.y)));
      cost=paid.length*land.paving;
      if(cells.some(p=>!owns(p.x,p.y))) reason="道路超出已购地块";
      else if(cells.some(p=>occupied.has(k(p.x,p.y))) || paid.some(p=>!soil(tile(p.x,p.y)))) reason="请避开建筑、物件和自然障碍";
      else if(cells.length>64) reason="每次最多铺设 64 格";
      else if(d.fixed && !cost) reason="这里已有道路";
      else if(d.from && !linked(sp,land.centre,occupied,paid,paid)) reason="请将新路接入广场路网";
      if(d.from) hint=(d.fixed?"":"点终点 · ")+paid.length+" 格新路";
    } else if(hit && plan) {
      const [a,b]=directions[d.angle], [width,height]=land.footprints?.[d.mode] || [5,4];
      const w=a?height:width, h=a?width:height;
      const bx=x-Math.floor(w/2),by=y-Math.floor(h/2);
      const door_x=a===1?bx+w-1:a===-1?bx:x,door_y=b===1?by+h-1:b===-1?by:y;
      front={x:door_x+a,y:door_y+b};
      building={role:d.mode,x:bx,y:by,w,h,door_x,door_y,entrance_side:sides[d.angle]};
      cost=plan.build;
      action="construct"; args={facility:d.mode,lot:{x:bx,y:by,side:sides[d.angle]}};
      if(d.moving){action="move_lot";cost=0;args.building=d.moving;}
      if(d.offer){cost=d.offer.grant;args.owner=d.offer.owner;args.grant=cost;}
      hint=plan.name+" "+w+"×"+h+" · 正门朝"+labels[d.angle]+" · 点击换址";
      for(let i=0;i<w;i++)for(let j=0;j<h;j++) cells.push({x:bx+i,y:by+j});
      if(lot) reason="请先完成当前工程";
      else if(!d.moving && sp.buildings.length>=24) reason="本镇已达到 24 栋建筑的上限";
      else if(cells.some(p=>!owns(p.x,p.y))) reason="建筑超出已购地块";
      else if(cells.some(p=>surface(tile(p.x,p.y)))) reason="地基压到道路，请挪开一点";
      else if(cells.some(p=>!soil(tile(p.x,p.y)) || occupied.has(k(p.x,p.y)))) reason="地基碰到了建筑、设施或自然障碍";
      else if((!surface(tile(front.x,front.y))&&!soil(tile(front.x,front.y))) || occupied.has(k(front.x,front.y))) reason="门外需留一格空地"+(d.moving?"":"，按 R 转向");
      else if(cells.some(p=>elev(p.x,p.y)!==elev(front.x,front.y))) reason="需要与门口同高的平地";
      else if(snap.actors.some(actor=>actor.space_id===sp.space_id && cells.some(p=>same(p,actor)))) reason="施工范围内有人";
      if(!reason){
        const outline=new Set([...cells,front].map(p=>k(p.x,p.y)));
        const clear=[];
        for(const [eid,area] of trees)if(area.some(p=>outline.has(k(...p)))){
          clear.push(eid);area.forEach(p=>obstacles.delete(k(...p)));
        }
        const result=access(snap,obstacles,cells,front,owns);
        if(result.reason)reason=result.reason;
        else{
          hint=plan.name+" · 朝"+labels[d.angle]+" · "+(result.connected?"临街":"步行可达");
          if(clear.length){clearing=clear.length;args.clear=clear;hint+=" · 清理 "+clearing+" 棵树";}
          if(result.spur){
            spurCost=result.paid.length*land.paving;
            if(d.connect){spur=args.spur=result.spur;cost+=spurCost;}
          }
        }
      }
    }
    if(d.moving)hint=hit?"搬迁 · "+hint+" · 保留室内布置":"点选新址，保留原门向和室内布置";
    else if(plan && dev) hint+=" · 木 "+plan.wood+" 石 "+plan.stone;
    if(d.offer)hint+=" · "+snap.tycoon.residents[d.offer.owner].name+" 出资 "+d.offer.capital+" G";
    if (!reason && cost>snap.tycoon.accounts.treasury) reason="镇库余额不足";
    d.key=id; d.last=snap;
    return d.result={cells,action,args,cost,hint,reason,front,building,spur,spurCost,clearing};
  }

  function sync(snap) {
    const sid=snap.space.space_id;
    if(!allowed(snap) || sid!==lastSpace) draft=null;
    window.CafeUI?.readingChanged?.();
    if(draft && !draft.moving && snap.tycoon.plans[draft.mode]?.level) draft=null;
    lastSpace=sid;
    const room=window.TownRooms?.selection(snap);
    window.TownGuide?.visibility(snap,room,!!draft);
    tools.hidden=!allowed(snap) && !(room?.current && state.uiMode==="play" && state.view==="world");
    if(tools.hidden) return;
    const plans=snap.tycoon.plans;
    const focus=room?.focus;
    const kind=snap.street_view?.rooms[focus?.interior_space_id]?.kind;
    const movable=snap.tycoon.village && !room?.current && snap.tycoon.development.plans[kind] && !snap.tycoon.development.project.key;
    const key=[sid,draft?.mode,plans.cafe.level,plans.arcade.level,!!draft?.from,room?.all,focus?.interior_space_id,focus?.name,!!movable].join("-");
    if(signature!==key) {
      signature=key;
      const actions=snap.tycoon.village?"":Object.entries(plans).filter(([,p])=>!p.level).map(([id,p])=>control(id,"＋ "+p.name)).join("");
      const cameras=control("life","生活")+control("business","经营")+control("plan","全图");
      const roofs=room?control("roofs",room.all?"盖回屋顶":"揭开屋顶"):"";
      const inspect=focus?'<span class="vp-name">'+esc(focus.name)+' · '+focus.w+'×'+focus.h+'</span>'+
        (snap.tycoon.village?control("manage","管理","primary"):"")+
        control("rename","改名")+
        (movable?control("move","搬迁"):"")+
        control("decorate","装修","primary")+(room.current?control("return","回到街上"):control("visit","进屋查看")+control("unpin","收起")):"";
      const building=plans[draft?.mode]||snap.tycoon.development?.plans[draft?.mode];
      const rotate=draft?.mode==="pave"?control("rotate","换拐角"):building&&!draft?.moving?control("rotate","转向 R"):"";
      const find=building&&snap.tycoon.village?control("find","找空地"):"";
      tools.innerHTML=draft ? `<div id="vp-msg" aria-live="polite"></div><div class="vp-row">
        ${find}${rotate}${control("spur","接路")}${control("reset","重选")}${control("ok","确认","primary")}${control("cancel","退出")}</div>` :
        `<div class="vp-row">${focus?inspect:actions+control("pave","铺路")+control("buy_land","购地")+"<i></i>"+cameras}${roofs}</div>`;
    }
    if(draft) {
      const p=preview(snap), label=draft.moving?"搬迁":p.action==="construct"?"建设":draft.mode==="pave"?"铺设":"购地";
      const text=p.reason||p.hint;
      const msg=el("vp-msg");
      if(msg.textContent!==text) msg.textContent=text;
      msg.classList.toggle("vp-error",!!p.reason);
      const ok=tools.querySelector('[data-vp="ok"]');
      const road=tools.querySelector('[data-vp="spur"]');
      road.hidden=!p.spurCost;
      if(p.spurCost){
        road.setAttribute("aria-pressed",!!p.spur);
        road.textContent=p.spur?"取消接路":"顺便接路 +"+p.spurCost+" G";
      }
      const line=(p.clearing?"清树并":"")+label+(p.cost?" · "+p.cost+" G":"");
      if(ok.textContent!==line) ok.textContent=line;
      ok.disabled=committed || !draft.fixed || !!p.reason;
    }
  }

  function draw(ctx,snap) {
    const dev=snap.tycoon?.development, target=window.TownRooms?.goal(snap,dev?.target);
    if(!snap.tycoon?.village && dev?.manual && (dev.mayor || dev.tasks[dev.player]) && target){
      const x=target.x*TILE, y=tileTopY(snap.space,target.x,target.y);
      ctx.save();
      ctx.lineWidth=3;
      ctx.strokeStyle="#ffec83";
      ctx.strokeRect(x,y,TILE,TILE);
      ctx.font="bold 25px sans-serif";
      ctx.fillStyle="#ffec83";
      ctx.fillText("▼",x+10,y-6);
      ctx.restore();
    }
    if(!draft || !allowed(snap)) return;
    const {size,owned,cols,rows}=snap.tycoon.land, sp=snap.space;
    const p=preview(snap), fill=p.reason?"#f1655d83":p.clearing?"#ffe28b7a":"#a4f68668";
    ctx.save();
    ctx.lineWidth=3;
    for(let i=0;i<rows*cols;i++) {
      const x=i%cols*size,y=Math.floor(i/cols)*size;
      if(!owned.includes(i)){
        ctx.fillStyle="#15233189";
        for(let a=x;a<x+size;a++) for(let b=y;b<y+size;b++) {
          const top=tileTopY(sp,a,b);
          ctx.fillRect(a*TILE,top,TILE,tileTopY(sp,a,b+1)-top);
        }
        ctx.strokeStyle="#fae8b474";
        drawProjectedOutline(ctx,sp,x,y,size,size,0);
      } else if(draft.mode==="buy_land"){
        ctx.strokeStyle="#b9f3a7cf";drawProjectedOutline(ctx,sp,x,y,size,size,0);
      }
    }
    if(p.building) {
      ctx.globalAlpha=.72;
      if (snap.tycoon.village)TownArt.exterior(ctx,draft.mode,p.building,sp,snap.lighting,TILE);
      else ValleyArt.building(ctx,p.building,sp,snap.lighting,TILE);
      ctx.globalAlpha=1;
    }
    for(const {x,y} of p.cells) {
      const ty=tileTopY(sp,x,y);
      ctx.fillStyle=fill;
      ctx.fillRect(x*TILE,ty,TILE,draft.mode==="buy_land"?tileTopY(sp,x,y+1)-ty:TILE);
      if(draft.mode!=="buy_land") {
        ctx.strokeStyle=p.reason?"#ff9587":"#dbffbf";
        ctx.strokeRect(x*TILE+1,ty+1,TILE-2,TILE-2);
      }
    }
    if(p.spur){
      ctx.fillStyle="#ffc966cc";
      for(const {x,y} of p.spur)ctx.fillRect(x*TILE+2,tileTopY(sp,x,y)+2,TILE-4,TILE-4);
    }
    if(p.front) {
      const x=p.front.x*TILE,y=tileTopY(sp,p.front.x,p.front.y);
      ctx.fillStyle="#42291d";ctx.fillRect(x,y,TILE,TILE);
      ctx.fillStyle="#ffde7e";ctx.font="bold 32px sans-serif";ctx.textAlign="center";
      ctx.fillText(["↓","←","↑","→"][draft.angle],x+24,y+35);
    }
    ctx.restore();
  }

  function rotate() {
    if(draft.moving)return;
    draft.angle=(draft.angle+1)%4;
    draft.vertical=!draft.vertical;
    refresh();
  }
  tools.onclick=async event=>{
    const op=event.target.closest("button")?.dataset.vp;
    if(!op||committed) return;
    if(op==="rename"){
      const target=TownRooms.selection()?.focus;
      if(target && typeof openRenameBuildingModal==="function"){
        openRenameBuildingModal(target, { tycoon: true });
      }
      return;
    }
    if(op==="move"){
      const sid=TownRooms.selection()?.focus?.interior_space_id;
      if(sid)return begin(state.snap.street_view.rooms[sid].kind,false,null,sid);
      return;
    }
    if(op==="manage"){
      const target=TownRooms.selection()?.focus;
      if(target)TownLife.place(target.interior_space_id.slice(state.snap.tycoon.realm_id.length+1));
      return;
    }
    if(["roofs","decorate","return","visit","unpin"].includes(op))return TownRooms.control(op);
    if(["life","business","plan"].includes(op)) return view(op);
    if(["arcade","cafe"].includes(op)) return CafeUI.manage(op);
    if(["pave","buy_land"].includes(op)) return begin(op);
    if(!draft) return;
    if(op==="cancel") {draft=null;refresh();}
    else if(op==="find"){
      if(findLot(state.snap))view("business",draft.fixed);
      else toast("附近没找到另一块空地，可以手动选址或购地。");
      refresh();
    }
    else if(op==="spur") {draft.connect=!draft.connect;refresh();}
    else if(op==="reset") {draft.fixed=draft.from=draft.hover=null; refresh();}
    else if(op==="rotate") rotate();
    else if(op==="ok") {
      const snap=state.snap,p=preview(snap);
      if(!draft.fixed || p.reason) return;
      committed=true;
      const current=draft;
      refresh();
      const success=await CafeUI.command(p.action,p.args);
      committed=false;
      if(success && snap.space.space_id===state.snap.space.space_id) {
        draft=null;
        if(p.action==="move_lot"){
          TownRooms.control("unpin");
          TownLife.hint("已搬到新址，原来的地块腾出来了。");
        }
        else if(p.action==="construct" && snap.tycoon.village) TownLife.built(current.mode);
        else if(p.action==="construct" && current.guided) toast("已选好工地。点指引里的「镇长施工」开始运料。");
        else if(p.action==="construct") CafeUI.manage(snap.tycoon.development?"sites":current.mode);
        else toast(p.action==="pave"?"道路已铺好":"土地已购入");
      }
      refresh();
    }
  };
  canvas.addEventListener("mousemove",event=>{
    if(!draft || committed || draft.fixed || event.buttons || !allowed(state.snap))return;
    const cell=canvasCellFromEvent(event);
    if(!same(draft.hover,cell)) {draft.hover=cell;renderViewport();}
  },true);
  let pan=null, dragged=false;
  canvas.addEventListener("mousedown",event=>{
    if(event.button!==0)return;
    dragged=false;
    if(!draft)return;
    const wrap=el("stage-wrap");
    pan={x:event.clientX,y:event.clientY,left:wrap.scrollLeft,top:wrap.scrollTop};
    event.stopImmediatePropagation();
  },true);
  window.addEventListener("mousemove",event=>{
    if(!draft||!pan||!(event.buttons&1))return;
    const dx=event.clientX-pan.x,dy=event.clientY-pan.y;
    if(!dragged&&Math.hypot(dx,dy)<5)return;
    dragged=true;
    const wrap=el("stage-wrap");
    wrap.scrollLeft=pan.left-dx;wrap.scrollTop=pan.top-dy;
    event.stopImmediatePropagation();
  },true);
  window.addEventListener("mouseup",()=>{pan=null;},true);
  window.addEventListener("blur",()=>{pan=null;});
  canvas.addEventListener("click",event=>{
    if(!draft || committed || !allowed(state.snap))return;
    event.stopImmediatePropagation();
    if(dragged)return;
    const cell=canvasCellFromEvent(event);
    draft.hover=cell;
    if(draft.mode==="pave" && !draft.from) draft.from=cell;
    else draft.fixed=cell;
    refresh();
  },true);
  canvas.addEventListener("dblclick",event=>{if(draft) event.stopImmediatePropagation();},true);
  document.addEventListener("keydown",event=>{
    if(!draft || committed || !allowed(state.snap) || !el("modal-mask").classList.contains("hidden") ||
       event.ctrlKey || event.metaKey || event.altKey || event.target.closest?.("input,textarea,select,[contenteditable=true]")) return;
    if(event.key==="Escape") {draft=null;refresh();}
    else if(event.key.toLowerCase()==="r") rotate();
    else return;
    event.preventDefault(); event.stopImmediatePropagation();
  },true);
  // Keep the cell under the mouse fixed while zooming in the valley.
  canvas.parentElement.addEventListener("wheel",event=>{
    if((state.snap?.space.valley_seed==null && !state.snap?.street_view) || state.uiMode!=="play" || state.eyeMode || !event.deltaY)return;
    event.preventDefault(); event.stopImmediatePropagation();
    const before=canvas.getBoundingClientRect(), wrap=canvas.parentElement;
    const fx=(event.clientX-before.left)/before.width, fy=(event.clientY-before.top)/before.height;
    state.autoFit=false;
    const min=state.snap.street_view?Math.min(.18,(wrap.clientHeight-26)/canvas.height,(wrap.clientWidth-26)/canvas.width):.18;
    setZoom(Math.max(min, Math.min(1.7,state.zoom*Math.exp(-Math.sign(event.deltaY)*.12))),{manual:false});
    const after=canvas.getBoundingClientRect();
    wrap.scrollLeft+=after.left+fx*after.width-event.clientX;
    wrap.scrollTop+=after.top+fy*after.height-event.clientY;
  },{passive:false,capture:true});
  return {begin,view,sync,draw,active};
})();
