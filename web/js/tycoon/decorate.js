/* The editor works on a local draft. The live town changes only after a
 * successful, revision-checked command. The save path recalculates all costs. */
window.TownDecor = (() => {
  const tabs={items:"家具",floor:"地面",walls:"墙体",accents:"摆件",stored:"收纳"};
  const labels={items:"家具按整格摆放，选中后点击空位移动。",stored:"收纳过的家具可免费取出。",
    accents:"小摆件每半格吸附，可放在桌面，不占通道。",floor:"点击或按住拖动铺地板，铺在隔墙上可以拆墙。",
    walls:"墙色应用到整间房。隔墙占一格，铺地板可拆除。"};
  const copy=x=>JSON.parse(JSON.stringify(x));
  const key=(x,y)=>x+","+y;
  const inside=(x,y,x0,y0,w,h)=>x>=x0 && x<x0+w && y>=y0 && y<y0+h;
  const moves=[[0,1],[1,0],[0,-1],[-1,0]];
  let observe=null;
  const button=(op,name)=>'<button type="button" class="px-btn" data-edit="'+op+'">'+name+'</button>';

  function open(sid) {
    const snap=state.snap, index=TownRooms.map(snap);
    const b=index?.lots.get(sid), room=index?.spaces.get(sid);
    if(!b || !room)return;
    const {catalog,rooms}=snap.street_view;
    const plan=rooms[sid], size=48;
    let people=[], locks=new Map(), balance=0, stale=false;
    const unchanged=(f,was)=>!!f && f.x===was.x && f.y===was.y && f.turns===was.turns;
    const locked=f=>locks.has(f?.entity_id) && unchanged(f,locks.get(f.entity_id));
    function readLive(s) {
      const live=s?.street_view?.rooms[sid];
      stale=!live || live.revision!==plan.revision;
      if(stale)return;
      people=s.actors.filter(a=>a.space_id===sid && a.actor_status!=="missing");
      locks=new Map(live.fixtures.filter(f=>f.edit_lock).map(f=>[f.entity_id,f]));
      balance=s.tycoon.accounts.treasury;
    }
    readLive(snap);
    const door={x:b.door_x-b.x,y:b.door_y-b.y};
    const [dx,dy]=({north:[0,1],west:[1,0],east:[-1,0],south:[0,-1]})[b.entrance_side];
    const clear=new Set(), reserve=new Set(plan.reserve.map(([x,y])=>key(x,y)));
    for(let i=-1;i<=1;i++)for(let j=1;j<=2;j++)clear.add(key(door.x+dx*j+dy*i,door.y+dy*j+dx*i));
    const required=item=>item.design==="bed" || Object.values(plan.slots).includes(item.entity_id);
    let draft=copy({fixtures:plan.fixtures, stored:plan.stored, decor:plan.decor, tiles:room.tiles, wall:plan.wall});
    const history=[], future=[];
    let tab="items", tool=null, pointer=null, stroke=null, busy=false, message="";
    showModal("装修 · "+room.name+"　"+b.w+" × "+b.h,
      '<div id="rd"><div class="rd-left"><div class="rd-stage"><canvas id="rd-map" aria-label="室内装修平面图"></canvas></div>'+
      '<div class="rd-legend"><b>▧ 门厅</b><em>▧ 预留设备位</em><span>● 角色</span><span id="rd-point"></span></div></div>'+
      '<aside><nav>'+Object.entries(tabs).map(([k,n])=>button(k,n)).join("")+'</nav>'+
      '<div id="rd-palette"></div><div id="rd-selection"></div><div class="rd-actions">'+
      button("turn","旋转 R")+button("store","收起")+button("cancel","取消选择")+button("fill","铺满地面")+
      '</div><div id="rd-info" role="status"></div><div id="rd-bill"></div></aside></div>',
      [{label:"恢复初始布局",onClick:restore},{label:"撤销",onClick:()=>undo(false)},
       {label:"重做",onClick:()=>undo(true)},{label:"取消",onClick:closeModal},
       {label:"保存装修",cls:"primary",onClick:save}],"wide");
    const root=el("rd"), canvas=el("rd-map"), ctx=canvas.getContext("2d");
    const [restoreBtn,undoBtn,redoBtn,cancelBtn,saveBtn]=el("modal-foot").querySelectorAll("button");
    const opButton=op=>root.querySelector('[data-edit="'+op+'"]');
    const choices=el("rd-palette");
    canvas.width=b.w*size;canvas.height=b.h*size;
    canvas.style.aspectRatio=b.w+" / "+b.h;
    canvas.style.width="min(100%, "+(b.w/b.h*55)+"vh)";
    ctx.imageSmoothingEnabled=false;
    function cost(){
      return draft.fixtures.reduce((sum,f)=>sum+(f.product?catalog.products[f.product].price:0),0);
    }
    function payload(){
      const furniture=draft.fixtures.map(({entity_id,product,x,y,turns})=>
        ({...(product?{product}:{id:entity_id}),x,y,turns}));
      return {furniture,tiles:draft.tiles,wall:draft.wall,decor:draft.decor};
    }
    function record() {
      history.push(copy(draft));if(history.length>80)history.shift();
      future.length=0;message="";
    }
    function undo(redo) {
      if(busy)return;
      const from=redo?future:history;
      if(!from.length)return;
      (redo?history:future).push(draft);
      draft=from.pop();tool=null;message="";
      refresh();
    }
    function restore() {
      if(busy)return;
      record();
      const original=copy(plan.original);
      const available=new Map([...draft.fixtures,...draft.stored].filter(f=>!f.product).map(f=>[f.entity_id,f]));
      const fixtures=original.furniture.map(({id,x,y,turns})=>{
        const f=available.get(id);available.delete(id);
        if((f.turns-turns)%2)f.footprint.reverse();
        return {...f,x,y,turns};
      });
      draft={fixtures,stored:[...available.values()],tiles:original.tiles,decor:original.decor,wall:original.wall};
      tool=null;message="已预览初始布局。购入的家具会放入收纳，可撤销。";
      refresh();
    }
    async function save(){
      if(busy || saveBtn.disabled)return;
      busy=true;update();
      const success=await CafeUI.command("renovate",{room_id:sid,room_revision:plan.revision,layout:payload()});
      if(!root.isConnected)return;
      busy=false;
      if(success){
        closeModal();renderViewport();toast("已保存「"+room.name+"」的装修"+(cost()?" · 花费 "+cost()+" G":""));
      }else{
        message="未保存，草图仍在。若房间已在别处更新，请重新打开。";
        update();
      }
    }

    function check() {
      if(stale)return "房间已在别处更新，请重新打开装修。";
      for(const [id,was] of locks){
        const f=draft.fixtures.find(item=>item.entity_id===id);
        if(!unchanged(f,was))return was.name+was.edit_lock+"，请撤销移动或稍后再试。";
      }
      const blocked=new Set([key(door.x,door.y),...reserve]);
      for(const [k,t] of Object.entries(draft.tiles))if(t==="wood_wall"){
        if(blocked.has(k))return "隔墙请避开门口和设备位。";
        if(people.some(a=>key(a.x,a.y)===k))return "隔墙位置有人。";
        blocked.add(k);
      }
      const usedByItem=[];
      for(const f of draft.fixtures) {
        const [w,h]=f.footprint, cells=[];
        if(f.x<0||f.y<0||f.x+w>b.w||f.y+h>b.h)return f.name+" 超出房间。";
        for(let i=0;i<w;i++)for(let j=0;j<h;j++){
          const x=f.x+i,y=f.y+j,k=key(x,y);
          if(blocked.has(k))return f.name+" 与其他物件、隔墙或预留位重叠。";
          blocked.add(k);cells.push([x,y]);
        }
        const was=plan.fixtures.find(item=>f.entity_id===item.entity_id);
        if(!was || !unchanged(f,was)){
          if(people.some(a=>inside(a.x,a.y,f.x,f.y,w,h)))return f.name+" 的位置有人。";
          if(f.design==="bed"){
            const zone=room.zones.find(z=>z.zone_usage==="dorm" && inside(was.x,was.y,z.x,z.y,z.w,z.h));
            if(!zone || cells.some(([x,y])=>!inside(x,y,zone.x,zone.y,zone.w,zone.h)))return "床位需要留在原来的卧室。";
          }
        }
        usedByItem.push([f.name,cells]);
      }
      for(const k of clear)if(blocked.has(k))return "请给门厅留出 3 × 2 格。";
      const reach=new Set(), pending=[[door.x+dx,door.y+dy]];
      reach.add(key(...pending[0]));
      for(const [x,y] of pending)for(const [u,v] of moves){
        const i=x+u,j=y+v,k=key(i,j);
        if(!inside(i,j,0,0,b.w,b.h)||reach.has(k)||blocked.has(k))continue;
        reach.add(k);pending.push([i,j]);
      }
      if(reach.size+blocked.size!==b.w*b.h)return "有地面被隔断，请留出通往门厅的路。";
      const accessible=([x,y])=>moves.some(([u,v])=>reach.has(key(x+u,y+v)));
      for(const [name,cells] of usedByItem)if(!cells.some(accessible))return "请给"+name+" 留出使用位置。";
      if(!plan.reserve.every(accessible))return "升级位旁需要操作空间。";
      const dots=new Set();
      if(draft.decor.length>64)return "每间房最多摆放 64 件小装饰。";
      if(draft.fixtures.length+draft.stored.length>b.w*b.h*2)return "收纳空间已满，请先取用已有家具。";
      for(const f of draft.decor) {
        if(f.u<0 || f.v<0 || f.u+f.w>b.w*2 || f.v+f.h>b.h*2)return "装饰超出房间。";
        for(let i=0;i<f.w;i++)for(let j=0;j<f.h;j++){
          const k=key(f.u+i,f.v+j),x=Math.floor((f.u+i)/2),y=Math.floor((f.v+j)/2);
          if(dots.has(k)||draft.tiles[key(x,y)]==="wood_wall" || (x===door.x&&y===door.y))return "摆件请避开门、隔墙和其他摆件。";
          dots.add(k);
        }
      }
      if(cost()>balance)return "镇库余额不足。";
      return "";
    }

    function palette(){
      choices.replaceChildren();
      const choice=(id,label,img,price,active=false)=>{
        const btn=document.createElement("button");
        btn.className="rd-option";btn.dataset.option=id;
        btn.setAttribute("aria-pressed",String(active));
        if(img) {
          const swatch=document.createElement("canvas");
          swatch.width=32;swatch.height=24;
          const pen=swatch.getContext("2d");pen.imageSmoothingEnabled=false;
          const scale=Math.min(32/img.width,24/img.height);
          const w=img.width*scale,h=img.height*scale;
          pen.drawImage(img,(32-w)/2,(24-h)/2,w,h);btn.append(swatch);
        }
        const title=document.createElement("span");title.textContent=label;btn.append(title);
        if(price){const bill=document.createElement("small");bill.textContent=price+" G";title.append(bill);}
        choices.append(btn);
      };
      if(tab==="items")for(const [id,f] of Object.entries(catalog.products))
        choice(id,f.name,TownArt.object(f.design),f.price,tool?.product===id);
      if(tab==="floor")for(const [id,n] of Object.entries(catalog.floors))
        choice(id,n,TownArt.surface(id,1),0,tool?.tile===id);
      if(tab==="walls"){
        choice("wood_wall","砌隔墙",null,0,tool?.tile==="wood_wall");
        choice("remove","拆隔墙",null,0,tool?.erase);
        for(const [id,n] of Object.entries(catalog.walls))choice(id,n+"墙面",null,0,draft.wall===id);
      }
      if(tab==="accents")for(const [id,f] of Object.entries(catalog.accents))
        choice(id,f.name,id==="rug"?ValleyArt.decor("mat"):TownArt.object(id),0,tool?.design===id);
      if(tab==="stored"){
        if(!draft.stored.length)choices.textContent="暂时没有收起的家具。";
        draft.stored.forEach((f,i)=>choice(String(i),f.name,TownArt.object(f.design),0,tool?.stored===i));
      }
    }

    function draw(){
      ctx.clearRect(0,0,canvas.width,canvas.height);
      TownArt.floor(ctx,b,{tiles:draft.tiles},{...plan,wall:draft.wall,decor:draft.decor},size);
      const outline=(x,y,w,h,color,fill)=>{
        ctx.strokeStyle=color;ctx.lineWidth=2;ctx.strokeRect(x*size+1,y*size+1,w*size-2,h*size-2);
        if(fill){ctx.fillStyle=fill;ctx.fillRect(x*size,y*size,w*size,h*size);}
      };
      for(const f of draft.fixtures)TownArt.furniture(ctx,f,f.x*size,f.y*size,f.footprint[0]*size,f.footprint[1]*size);
      for(const f of draft.decor)if(f.design!=="rug")TownArt.ornament(ctx,f,size/16);
      const grid=tab==="accents"?size/2:size;
      ctx.fillStyle="#24181d3b";
      for(let i=grid;i<canvas.width;i+=grid)ctx.fillRect(i,0,1,canvas.height);
      for(let i=grid;i<canvas.height;i+=grid)ctx.fillRect(0,i,canvas.width,1);
      ctx.setLineDash([5,4]);
      for(const k of clear)outline(...k.split(",").map(Number),1,1,"#ace8ab","#78dd8722");
      for(const p of plan.reserve)outline(...p,1,1,"#ffda78","#ffcb4740");
      ctx.setLineDash([]);
      for(const a of people) {
        const x=(a.x+.5)*size, y=(a.y+.5)*size;
        ctx.fillStyle="#1d202c";ctx.fillRect(x-8,y-8,16,16);
        ctx.fillStyle="#87daf8";ctx.fillRect(x-5,y-5,10,10);
      }
      // Show occupancy at the live location, even if the draft moved this item.
      for(const item of locks.values()){
        const x=(item.x+item.footprint[0])*size-20, y=item.y*size+5;
        ctx.fillStyle="#382431";ctx.fillRect(x+2,y,10,8);ctx.fillRect(x,y+5,14,11);
        ctx.fillStyle="#ffce72";ctx.fillRect(x+4,y+2,6,6);ctx.fillRect(x+2,y+7,10,7);
        ctx.fillStyle="#382431";ctx.fillRect(x+6,y+4,2,3);ctx.fillRect(x+6,y+9,2,3);
      }
      const f=tool?.item;
      if(f){
        const accent=tool.accent;
        const [w,h]=accent?[f.w/2,f.h/2]:f.footprint;
        if(tool.index!=null){
          if(accent)outline(f.u/2,f.v/2,w,h,"#ffe696");
          else outline(f.x,f.y,w,h,"#ffe696");
        }
        if(pointer && !locked(f)){
          const x=accent?pointer.u/2:pointer.x,y=accent?pointer.v/2:pointer.y;
          ctx.globalAlpha=.7;
          if(accent)TownArt.ornament(ctx,{...f,u:pointer.u,v:pointer.v},size/16);
          else TownArt.furniture(ctx,f,x*size,y*size,w*size,h*size);
          ctx.globalAlpha=1;
          outline(x,y,w,h,x+w>b.w||y+h>b.h?"#ff7c69":"#85e8cb");
        }
      }else if(pointer)outline(pointer.x,pointer.y,1,1,"#f8efbf","#ffed992d");
    }

    function update(){
      const f=tool?.item, chosen=tool?.index!=null, error=check();
      for(const k of Object.keys(tabs))opButton(k).setAttribute("aria-pressed",String(k===tab));
      const coords=el("rd-selection");
      coords.textContent=f?(tool.accent?catalog.accents[f.design].name+" · 半格摆件":
        f.name+"　"+f.footprint.join("×")+(f.tenant?" · "+f.tenant:required(f)?" · 固定用途":"")):
        tool?.tile?(catalog.floors[tool.tile]||"隔墙"):(tool?.erase?"拆隔墙":"点选房中家具，或从上方挑选");
      opButton("turn").disabled=!f || locked(f);
      opButton("store").disabled=!chosen || locked(f) || (!tool?.accent && required(f));
      opButton("store").textContent=tool?.accent||f?.product?"移除":"收起";
      opButton("fill").hidden=tab!=="floor";
      opButton("fill").disabled=!catalog.floors[tool?.tile];
      const info=el("rd-info");
      info.classList.toggle("rd-error",!!error);
      const reason=locked(f)?locks.get(f.entity_id).edit_lock+"，暂时无法移动或收纳。":"";
      info.textContent=error||reason||message||labels[tab];
      el("rd-bill").textContent="镇库 "+balance+" G　新购 "+cost()+" G";
      restoreBtn.disabled=cancelBtn.disabled=busy;
      undoBtn.disabled=busy||!history.length;redoBtn.disabled=busy||!future.length;
      saveBtn.disabled=busy || !history.length || !!error;
      saveBtn.textContent=busy?"保存中…":cost()?"保存 · "+cost()+" G":"保存装修";
      draw();
    }
    function refresh(){palette();update();}
    function setTool(id) {
      message="";
      if(tab==="items"){
        const product=copy(catalog.products[id]);
        tool={product:id,item:{...product,product:id,turns:0}};
      }else if(tab==="stored"){
        tool={stored:Number(id),item:copy(draft.stored[Number(id)])};
      }else if(tab==="accents"){
        const {w,h}=catalog.accents[id];
        tool={accent:true,design:id,item:{design:id,w,h,turns:0}};
      }else if(tab==="walls" && catalog.walls[id]){
        if(id!==draft.wall){record();draft.wall=id;}
        tool=null;
      }else tool=id==="remove"?{erase:true}:{tile:id};
      refresh();
    }
    function rotate() {
      const f=tool?.item;
      if(!f || locked(f))return;
      if(tool.index!=null)record();
      f.turns=(f.turns+1)%4;
      if(tool.accent)[f.w,f.h]=[f.h,f.w];
      else f.footprint.reverse();
      update();
    }
    function pack() {
      const f=tool?.item;
      if(!f || locked(f) || tool.index==null || (!tool.accent && required(f)))return;
      record();
      if(tool.accent)draft.decor.splice(tool.index,1);
      else {
        draft.fixtures.splice(tool.index,1);
        if(!f.product)draft.stored.push(f);
      }
      tool=null;refresh();
    }
    function paint(p) {
      const k=key(p.x,p.y);
      const next=tool.erase?plan.floor:tool.tile;
      if((tool.erase && draft.tiles[k]!=="wood_wall") || draft.tiles[k]===next)return;
      if(!stroke.changed){record();stroke.changed=true;}
      draft.tiles[k]=next;
      update();
    }
    function choose(p) {
      let index=tab==="accents"?draft.decor.findIndex(f=>inside(p.u,p.v,f.u,f.v,f.w,f.h)):-1;
      if(index!==-1)tool={accent:true,index,item:draft.decor[index]};
      else {
        index=draft.fixtures.findIndex(f=>inside(p.x,p.y,f.x,f.y,...f.footprint));
        tool=index===-1?null:{index,item:draft.fixtures[index]};
      }
      if(tool)stroke.selected=true;
      refresh();
    }
    function place(p) {
      const f=tool.item, same=tool.index!=null;
      if(tool.accent) {
        if(same && f.u===p.u && f.v===p.v){tool=null;refresh();return;}
        if(p.u+f.w>b.w*2 || p.v+f.h>b.h*2){message="装饰超出房间。";update();return;}
        record();f.u=p.u;f.v=p.v;
        if(!same)draft.decor.push(f);
      }else{
        if(same && f.x===p.x && f.y===p.y){tool=null;refresh();return;}
        if(p.x+f.footprint[0]>b.w || p.y+f.footprint[1]>b.h){message="家具超出房间。";update();return;}
        record();f.x=p.x;f.y=p.y;
        if(!same){
          if(tool.stored!=null)draft.stored.splice(tool.stored,1);
          draft.fixtures.push(f);
        }
      }
      tool=null;refresh();
    }
    function point(ev) {
      const rect=canvas.getBoundingClientRect();
      const u=Math.floor((ev.clientX-rect.left)*b.w*2/rect.width);
      const v=Math.floor((ev.clientY-rect.top)*b.h*2/rect.height);
      if(!inside(u,v,0,0,b.w*2,b.h*2))return null;
      return {u,v,x:Math.floor(u/2),y:Math.floor(v/2)};
    }
    canvas.onpointerdown=ev=>{
      if(busy || ev.button!==0)return;
      ev.preventDefault();
      pointer=point(ev);
      if(!pointer)return;
      canvas.setPointerCapture(ev.pointerId);
      stroke={start:pointer};
      message="";
      if(tool?.tile||tool?.erase)paint(pointer);
      else if(!tool || locked(tool.item))choose(pointer);
    };
    canvas.onpointermove=ev=>{
      pointer=point(ev);
      el("rd-point").textContent=pointer?"第 "+(pointer.x+1)+" 列 · 第 "+(pointer.y+1)+" 行":"";
      if(!busy && pointer && stroke && (tool?.tile||tool?.erase))paint(pointer);
      draw();
    };
    canvas.onpointerup=ev=>{
      const p=point(ev);
      if(!busy && stroke && p && tool?.item && !locked(tool.item)){
        const from=stroke.start;
        const moved=tool.accent?p.u!==from.u||p.v!==from.v:p.x!==from.x||p.y!==from.y;
        if(!stroke.selected||moved)place(p);
      }
      stroke=null;
    };
    canvas.onpointercancel=()=>{stroke=null;};
    canvas.onpointerleave=()=>{pointer=null;el("rd-point").textContent="";draw();};
    root.onclick=ev=>{
      const btn=ev.target.closest("button");
      if(!btn||busy)return;
      const {edit,option}=btn.dataset;
      if(option!=null)return setTool(option);
      if(tabs[edit]){tab=edit;tool=null;message="";refresh();}
      else if(edit==="turn")rotate();
      else if(edit==="store")pack();
      else if(edit==="cancel"){tool=null;message="";refresh();}
      else if(edit==="fill" && catalog.floors[tool?.tile]){
        record();
        for(const k of Object.keys(draft.tiles))if(draft.tiles[k]!=="wood_wall")draft.tiles[k]=tool.tile;
        update();
      }
    };
    const shortcut=ev=>{
      if(busy || !root.isConnected || ev.altKey)return;
      const k=ev.key.toLowerCase();
      if(ev.ctrlKey||ev.metaKey){
        if(k!=="z")return;
        undo(ev.shiftKey);
      }else if(k==="r")rotate();
      else if(k==="delete")pack();
      else if(k==="escape" && tool){tool=null;message="";refresh();}
      else return;
      ev.preventDefault();ev.stopImmediatePropagation();
    };
    document.addEventListener("keydown",shortcut,true);
    observe=s=>{
      if(!root.isConnected || busy)return;
      readLive(s);
      update();
    };
    state.modalCleanup=()=>{
      observe=null;
      document.removeEventListener("keydown",shortcut,true);
    };
    refresh();
  }
  return {open,sync:s=>observe?.(s)};
})();
