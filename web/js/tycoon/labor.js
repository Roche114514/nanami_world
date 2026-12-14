/* A contextual action describes one physical target. The server checks it
   again after the final walking step and owns every inventory change. */
window.TownLabor=(()=>{
  "use strict";
  const info=()=>window.CafeUI?.current();
  const hint=(s,ms)=>TownLife.hint(s,ms);
  const labels={till:"翻土",sow:"播种",water:"浇水",harvest:"收麦"};
  const names={tree:"阔叶树",pine:"松树",timber:"大树",rock:"岩石",boulder:"巨岩",branch:"树枝",pebble:"碎石"};
  const tools={till:"锄头",sow:"麦种",water:"水壶",harvest:"镰刀"};
  const dir=[[1,0,"d"],[0,1,"s"],[-1,0,"a"],[0,-1,"w"]];
  const asPoint=(x,y,use,id)=>({x,y,footprint:[1,1],kind:"landmark",target_id:id,use,label:use==="river"?"装水":"伐木"});
  let held=null, walking=null, pulse=null, waypoint=null, sending=false, timer=0, bagKey="";
  const blocked=()=>!info()?.outdoors||state.uiMode!=="roam"||state.view!=="world"||state.dockOpen||
    state.eyeMode||TownLife.reading()||ValleyPlan.active()||!el("modal-mask").classList.contains("hidden");
  const currentRoom=()=>state.snap?.street_view?.rooms?.[state.windowSpaceId];
  function terrain(sp,x,y){
    if(x<0||y<0||x>=sp.width||y>=sp.height)return;
    const tile=sp.tiles[x+","+y];
    if(tile==="water")return asPoint(x,y,"river","river/"+x+"/"+y);
    if(tile==="wildwood")return asPoint(x,y,"resource","edge/"+x+"/"+y);
  }
  function nearby(sp,x,y,fx,fy,consider){
    const t=info();
    if(!t?.outdoors||sp.space_id!==t.realm_id)return;
    for(const [dx,dy] of [...dir,[1,1],[1,-1],[-1,1],[-1,-1]]){
      const u=x+dx,v=y+dy,spot=terrain(sp,u,v);
      if(spot&&!state.snap.street_view.roam.spots.some(p=>p.target_id===spot.target_id))
        consider(u===fx&&v===fy,dx&&dy?1.5:1,3,0,spot);
    }
  }
  function jobFor(p){
    if(!p)return "";
    if(p.bed)return p.bed==="garden"?"garden":"farm";
    if(p.use==="pile")return "haul";
    if(p.use==="resource"){
      const o=info().outdoors,n=o.nodes[p.target_id];
      return n?o.resources[n.kind][0]:"wood";
    }
    if(["wood","stone"].includes(p.use))return p.use;
    if(p.use==="scaffold")return "build";
    const room=currentRoom();
    if(room&&[room.slots.station,room.slots.stove].includes(p.target_id)&&info().development.workplaces[room.kind])
      return room.kind;
    return "";
  }
  function fieldVerb(cell,now){
    if(cell.stage==="wet")return cell.ripe<=now?"harvest":"";
    return ({grass:"till",cut:"sow",tilled:"sow",sown:"water"})[cell.stage];
  }
  function focusOf(p){
    if(p?.bed)return p.bed;
    if(p?.use==="pile"||p?.use==="resource"&&!info().outdoors.nodes[p.target_id]?.due)return p.target_id;
    return "";
  }
  function workerAt(t,field,key){
    const d=t.development;
    return Object.keys(t.residents).find(a=>t.outdoors.focus[a]===key||
      d.tasks[a]?.phase==="start"&&d.tasks[a]?.[field]===key);
  }
  function stepFor(job,p){
    const t=info(),d=t.development,o=t.outdoors;
    if(!o||!p||jobFor(p)!==job)return d.workplaces[job];
    if(p.bed)return o.bed_work[p.bed];
    const id=p.target_id;
    if(p.use!=="resource"&&p.use!=="pile")return d.workplaces[job];
    const worker=workerAt(t,p.use==="pile"?"pile":"resource",id);
    if(worker)return {kind:"wait",text:t.residents[worker].name+"已接手"};
    const node=o.nodes[id]||(id.startsWith("edge/")?{kind:"pine"}:null),pile=o.piles[id];
    if(!pile&&!node||node?.due)return {kind:"wait",text:node?.due?"正在恢复，选一处新的采集点":"请直接按 E 采集"};
    const [item,yieldCount]=pile?[pile.item,pile.quantity]:o.resources[node.kind];
    const quantity=Math.min(yieldCount,pile?(o.cart?12:6):4,o.available[item]);
    return quantity>0?{kind:"work",item,quantity}:{kind:"wait",text:d.goods[item]+"已满仓"};
  }
  function describe(p){
    const t=info(),o=t?.outdoors;
    if(!o||!p||state.uiMode!=="roam")return null;
    const d=t.development,c=t.village.camp,id=p.target_id,job=jobFor(p),now=t.clock.minute;
    const data=(label,detail,op="",params={})=>({label,detail,op,params,p,job});
    const act=(label,detail,op,verb,target=id,more={})=>data(label,detail,op,{target,verb,...more});
    const carry=!!o.heavy.item||Object.keys(o.pack).length;
    const house=currentRoom();
    const depot=p.use==="depot"&&(!house||house.kind==="warehouse")||p.use==="station"&&house?.kind==="warehouse";
    if(!job&&!depot&&!["river","well"].includes(p.use))return null;
    if(c.task?.actor===d.player||d.mayor||d.tasks[d.player])return null;
    if(depot){
      if(carry)return act("交给仓库",bagText(t),"cargo","deposit");
      return data("查看物资","木材 "+d.stock.wood+"　石料 "+d.stock.stone+"　小麦 "+d.stock.grain,"depot");
    }
    if(o.heavy.item&&p.use!==o.heavy.item){
      if(house)return data("去交货","双手正在搬运重物，回到户外可按 G 放下","guide",{key:"depot"});
      return data("放下重物","G · 双手搬运中　"+d.goods[o.heavy.item]+" ×"+o.heavy.quantity,"cargo",{verb:"drop"});
    }
    if(p.use==="well"||p.use==="river"){
      if(c.task?.key==="draw")return null;
      if(o.water>=o.water_limit)return data("水壶已满","水量 "+o.water+" / "+o.water_limit);
      return act("装满水壶",(p.use==="well"?"水井":"河边")+"　"+o.water+" / "+o.water_limit,"field_action","fill");
    }
    if(p.bed){
      const b=o.beds[p.bed],cell=b?.cells[p.index];
      if(!cell)return null;
      if(p.bed==="garden"&&c.task?.key)return null;
      const worker=workerAt(t,"bed",p.bed);
      if(worker)return data("查看分工",(t.residents[worker]?.name||"镇民")+"正在照料","manage");
      const verb=fieldVerb(cell,now),bed=p.bed==="garden"?"营地小田":p.bed==="south"?"农舍南畦":"农舍北畦";
      const more={index:p.index};
      if(!verb){
        const left=cell.ripe-now;
        return data("查看麦苗",bed+" · "+(left>80?"发芽":left>36?"抽叶":"抽穗")+"　还需 "+left+" 分钟","inspect");
      }
      if(verb==="water"&&!o.water){
        if(p.bed!=="garden")return act("从水渠装水",bed+" · 土壤干燥","field_action","fill",p.bed);
        return data("去井边装水",bed+" · 水壶空了，河边也能装水","guide",{key:"well"});
      }
      if(verb==="sow"&&p.bed==="garden"&&!o.seeds)
        return act("补麦种 · 4 G","一袋 9 粒　再次按 E 播种","field_action","buy",p.bed,more);
      const count=verb==="water"?" "+o.water+"/"+o.water_limit:verb==="sow"?(p.bed==="garden"?" ×"+o.seeds:" · 农舍供种"):"";
      return act(labels[verb],bed+"　"+tools[verb]+count+"　按住 E 移动连作","field_action",verb,p.bed,more);
    }
    if(p.use==="pile"){
      const r=o.piles[id];if(!r)return null;
      const worker=workerAt(t,"pile",id);
      if(worker)return data("查看搬运",(t.residents[worker]?.name||"镇民")+"正在取货","manage");
      return act("拾取"+d.goods[r.item]+" ×"+r.quantity,r.collect?"等待运回仓库":"地面物资　F 可委派搬运","cargo","pickup");
    }
    if(p.use==="resource"){
      const n=o.nodes[id]||(id.startsWith("edge/")?{kind:"pine",cut:0,x:p.x,y:p.y}:null);
      if(!n)return null;
      if(n.due){
        if(n.due<=now)return data("等待恢复","请腾空树桩，明早 06:00 再长回");
        const days=Math.max(1,Math.ceil((n.due-now)/1440));
        return days>1?act("补种树苗","树桩 · 补种后明早长成","gather_node","replant"):
          data("树苗生长中","明早 06:00 长成");
      }
      const [item,qty,hits]=o.resources[n.kind],wood=item==="wood";
      const worker=workerAt(t,"resource",id);
      if(worker)return data("查看分工",(t.residents[worker]?.name||"镇民")+"正在作业","manage");
      const title=names[n.kind],tool=hits===1?"徒手":wood?"斧头":"镐子";
      return act(hits===1?"拾取"+title:(wood?"伐木":"采石")+" · "+n.cut+"/"+hits,
        title+"　"+tool+"　"+d.goods[item]+" ×"+qty+(hits>1?"　长按 E":""),"gather_node","strike",id,
        {cut:n.cut,sound:item});
    }
    if(p.use==="wood"||p.use==="stone"){
      const name=job==="wood"?"林场":"采石场";
      if(o.heavy.item===job||o.pack[job])return act("卸到中转场",name+"　镇民可运回仓库","cargo","unload",job);
      const step=d.workplaces[job];
      return step.kind==="wait"?data("查看"+name,step.text,"manage"):
        data(job==="wood"?"去伐木":"去采石",name+"　找到最近的作业点","guide",{key:job});
    }
    if(job==="farm"){
      return data("前往麦田","农舍育苗台 · 屋外分畦耕种","guide",{key:"farm"});
    }
    if(job==="build")return data("参加施工",d.plans[d.project.key].name+"　运料与施工","start_work",{target:job});
    if(job){
      const r=job==="kitchen"?["grain",2,"meal",4,15]:d.recipes[job];
      if(!r)return null;
      const [src,n,out,qty,min]=r;
      const step=d.handwork[job],enough=o.pack[src]>=n;
      const detail=d.goods[src]+" ×"+n+" → "+d.goods[out]+" ×"+qty+"　"+min+" 分钟";
      if(job==="kitchen"&&p.target_id!==house.slots.stove)return data("去灶台",detail,"guide",{key:"stove"});
      if(step?.kind==="wait"&&(!step.short||!enough)){
        const source={grain:"farm",wood:"wood",board:"sawmill",flour:"mill"}[src];
        if(step.short){
          const dest=source==="farm"&&!d.built.farm?"garden":source;
          if(d.built[dest]||d.nodes[dest])return data("去"+({garden:"小田",farm:"麦田",wood:"林场",sawmill:"锯木坊",mill:"磨坊"})[dest],step.text+"　"+detail,"guide",{key:dest});
          return data("查看来源",step.text+" · 先建"+d.plans[source].name,"inspect");
        }
        return data("查看分工",step.text,"manage");
      }
      const source=enough?"随身":d.built.warehouse?"仓库":"堆场";
      return data(enough?"开始"+t.village.work[job]:"取料"+t.village.work[job],source+" · "+detail,"start_work",{target:job});
    }
    return null;
  }
  function bagText(t){
    const o=t.outdoors;
    return [o.heavy.item&&"双手 · "+t.development.goods[o.heavy.item]+" ×"+o.heavy.quantity,
      ...Object.entries(o.pack).map(([k,n])=>t.development.goods[k]+" ×"+n)].filter(Boolean).join("　");
  }
  function inventory(){
    const t=info(),o=t?.outdoors;
    if(!o)return "";
    return '<section class="labor-inventory"><b>'+ (o.cart?"手推车":"随身物资")+"　"+o.weight+" / "+o.limit+
      '</b><span>'+esc(bagText(t)||"尚未采集")+'</span><span>麦种 ×'+o.seeds+'　水壶 '+o.water+'/'+o.water_limit+
      '　'+(o.tools>1?"改良工具":"基础工具")+'</span><small>H 指路去交货，走近堆场或仓库按 E 入库。户外按 G 放下，F 安排搬运。</small></section>';
  }
  function bagHud(root,t){
    const o=t.outdoors,b=root.querySelector(".load-meter");
    if(!o||!b)return;
    const key=[o.weight,o.limit,o.water,o.seeds,o.heavy.item,o.heavy.quantity,bagText(t)].join("|");
    if(key===bagKey)return;
    bagKey=key;
    b.hidden=!o.heavy.item&&!Object.keys(o.pack).length;
    b.querySelector('[data-life="bag"]').title=bagText(t)+" · B 查看行囊";
    b.querySelector("span").textContent=o.heavy.item?"双手 · "+t.development.goods[o.heavy.item]+" ×"+o.heavy.quantity:
      (o.cart?"推车 ":"负重 ")+o.weight+"/"+o.limit+(o.pack.grain?"　麦 ×"+o.pack.grain:"");
    b.classList.toggle("full",!!o.heavy.item||o.weight>=o.limit);
  }
  function reset(){
    stop();walking=waypoint=pulse=null;bagKey="";
  }
  function stop(){held=null;clearTimeout(timer);}
  // Maintain the initial offset while walking beside the bed. Looking left
  // and right must not redirect a watering pass onto another crop or a tree.
  function rowTarget(prompts,x,y){
    if(held?.bed)return prompts.find(p=>p.bed===held.bed&&p.x===x+held.dx&&p.y===y+held.dy);
  }
  // A committed movement queues exactly one matching cell even on a slow
  // frame. Back-pressure keeps an unsent action within one square of reach.
  function rowStep(){
    const lock=held;
    if(!lock?.bed||blocked())return;
    const p=rowTarget(state.playerPrompts,ROAM_POS.gx,ROAM_POS.gy);
    if(!p||p.target_id===lock.last)return;
    const a=describe(p);
    if(a?.params.verb!==lock.verb)return;
    lock.last=p.target_id;
    lock.pending=a;
    if(!lock.running)void tendRow(lock);
  }
  async function tendRow(lock){
    lock.running=true;
    try{
      while(held===lock&&lock.pending){
        const action=lock.pending;
        lock.pending=null;
        if(!await perform(action)){
          if(held===lock)stop();
          return;
        }
      }
    }finally{lock.running=false;}
  }
  function guide(key){
    const t=info(),d=t.development,o=t.outdoors;
    let target=o.targets[key];
    if(["garden","farm","south"].includes(key)){
      const b=o.beds[key];
      if(b)target={x:b.x+1,y:b.y+1,space_id:t.realm_id};
    }else if(key==="forest"||key==="quarry"){
      const [x,y]=d.nodes[key==="forest"?"wood":"stone"];
      target={x,y,space_id:t.realm_id};
    }else if(key==="haul"){
      target=d.workplaces.haul?.spot;
    }else if(key==="stove"){
      const stove=state.snap.entities.find(e=>e.entity_id===currentRoom()?.slots.stove);
      if(stove)target=stove;
    }else if(key==="wood"||key==="stone"){
      target=d.workplaces[key]?.spot;
    }
    if(!target&&d.nodes[key])target={x:d.nodes[key][0],y:d.nodes[key][1],space_id:t.realm_id};
    if(!target)return hint("暂时没有可用的地点。");
    waypoint={...target,key};
    const title=({wood:"树旁",stone:"岩石旁",forest:"林场",quarry:"采石场",haul:"物资旁",
      depot:d.built.warehouse?"仓库":"堆场",well:"水井",farm:"农舍北畦",south:"农舍南畦",garden:"营地小田",stove:"灶台"})[key]||d.plans[key]?.name;
    hint("跟随金色箭头前往"+title+"，到达后按 E。",3000);
  }
  function goal(){
    if(waypoint&&state.windowSpaceId===waypoint.space_id&&ROAM_POS.active&&entityFootprintDistance(waypoint,ROAM_POS.gx,ROAM_POS.gy)<=1)waypoint=null;
    return waypoint;
  }
  function manage(p,at){
    const job=jobFor(p);
    if(job)return TownLife.dispatch(job,p,at);
    if(["depot","station"].includes(p?.use))return TownLife.dispatch("depot",p,at);
    if(p?.kind==="actor"&&info().residents[p.target_id])return TownLife.dispatch("resident",p,at);
    if(info().development.mayor)return TownLife.dispatch(info().development.mayor,null,at);
    return false;
  }
  async function perform(a){
    if(!a||sending||blocked())return false;
    if(!a.op||a.op==="inspect"){hint(a.detail);return false;}
    if(a.op==="manage"||a.op==="depot"){manage(a.p);return false;}
    if(a.op==="guide"){guide(a.params.key);return false;}
    const room=state.windowSpaceId,base=info();
    const {op,params}=a;
    sending=true;
    try{
      while(roamSyncInFlight)await roamSyncInFlight;
      if(blocked()||state.windowSpaceId!==room||base.realm_id!==info()?.realm_id)return false;
      if(a.p&&a.p.x!=null&&entityFootprintDistance(a.p,ROAM_POS.gx,ROAM_POS.gy)>1)return false;
      if(op==="field_action"||op==="gather_node"){
        pulse={id:a.p.target_id,x:a.p.x,y:a.p.y,job:params.sound||params.verb,start:performance.now()};
      }
      const ok=await CafeUI.command(op,{...params,room});
      const t=info();
      if(!ok||!t||t.realm_id!==base.realm_id)return false;
      if(op==="start_work"){
        waypoint=null;
        if(!t.clock.speed)await CafeUI.command("speed",{speed:1});
        hint((t.development.manual_step?.text||a.label)+" · 跟随箭头，到点自动交接",2900);
      }else{
        const last=t.development.history.at(-1);
        if(last&&last.text!==base.development.history.at(-1)?.text&&
           (op!=="field_action"||["buy","harvest","fill"].includes(params.verb)))hint(last.text,2300);
        if(op==="gather_node"&&pulse?.id===a.p.target_id&&params.verb==="strike"&&t.outdoors.nodes[params.target]?.due)
          pulse={...pulse,start:performance.now(),finish:true};
      }
      return true;
    }finally{sending=false;}
  }
  async function repeat(lock){
    if(held!==lock||blocked())return stop();
    const p=state.playerPrompt;
    const a=describe(p);
    if(lock.verb==="strike"&&(p?.target_id!==lock.id||a?.params.verb!=="strike"))return stop();
    if(lock.verb==="boost"){
      const d=info().development,step=d.manual_step;
      if(step?.kind!=="work"||step.label!==lock.label||lock.job!==d.mayor)return stop();
      if(info().village.assisted!==info().clock.minute)await TownLife.boost();
    }else if(!sending){
      const ok=await perform(a);
      if(!ok&&held===lock)return stop();
    }
    if(held===lock)timer=setTimeout(()=>repeat(lock),lock.verb==="strike"?320:80);
  }
  function press(a,hold=true){
    if(!a||blocked())return;
    stop();walking=null;
    if(a.op==="boost"){
      const d=info().development;
      held={verb:"boost",label:d.manual_step?.label,job:d.mayor};void repeat(held);return;
    }
    const verb=a.params.verb;
    if(hold&&(verb==="strike"||a.p.bed&&labels[verb])){
      held={id:a.p.target_id,bed:a.p.bed,verb,last:"",dx:a.p.x-ROAM_POS.gx,dy:a.p.y-ROAM_POS.gy};
      if(held.bed)rowStep();else void repeat(held);
    }else void perform(a);
  }
  function drop(){
    if(!blocked())return perform({op:"cargo",params:{verb:"drop"}});
  }
  function atCell({x,y}){
    const snap=state.snap,roam=snap?.street_view?.roam,t=info();
    if(!t?.outdoors||!roam)return;
    const inside=p=>entityFootprintDistance(p,x,y)===0;
    if(state.windowSpaceId===t.realm_id){
      const rows=roam.spots.filter(p=>inside(p)&&["resource","pile","garden","well","wood","stone","depot","scaffold"].includes(p.use));
      if(rows.length)return rows.find(r=>r.use==="pile")||rows[0];
      for(const [key,row] of Object.entries(t.outdoors.yards)){
        if(x>=row.x&&x<row.x+row.w&&y>=row.y&&y<row.y+row.h)return roam.spots.find(p=>p.use===key);
      }
      const wild=terrain(snap.space,x,y);
      if(wild)return wild;
    }
    const ent=snap.entities.find(e=>inside(e)&&roam.items[e.entity_id]&&
      ["resource","station","meal","depot","well"].includes(roam.items[e.entity_id].use));
    if(ent){
      const p={...roam.items[ent.entity_id],x:ent.x,y:ent.y,footprint:ent.footprint};
      if(jobFor(p)||p.use==="depot"||p.use==="well")return p;
    }
    // The crown is taller than its collision footprint. Tapping its centre
    // should still lead to the actual trunk. Ground targets take priority.
    if(state.windowSpaceId===t.realm_id){
      for(const [id,n] of Object.entries(t.outdoors.nodes)){
        if(n.due||n.y<=y||n.y-y>2||x<n.x||x>=n.x+(n.w||1))continue;
        if(!["tree","pine","timber"].includes(n.kind)&&!(n.kind==="boulder"&&n.y-y===1))continue;
        const spot=roam.items[id]||roam.spots.find(r=>r.target_id===id);
        if(spot)return {...spot,x:n.x,y:n.y,footprint:[n.w||1,n.h||1]};
      }
    }
  }
  function pathTo(p){
    const sp=state.snap.space,w=sp.width,h=sp.height,from=ROAM_POS.gy*w+ROAM_POS.gx;
    const seen=new Int32Array(w*h).fill(-1),queue=[from],key=new Map();
    seen[from]=from;
    for(let i=0;i<queue.length;i++){
      const cell=queue[i],x=cell%w,y=Math.floor(cell/w);
      if(entityFootprintDistance(p,x,y)<=1){
        const path=[];
        for(let j=cell;j!==from;j=seen[j])path.push({x:j%w,y:Math.floor(j/w),key:key.get(j)});
        return path.reverse();
      }
      for(const [dx,dy,k] of dir){
        const u=x+dx,v=y+dy,j=v*w+u;
        if(u<0||u>=w||v<0||v>=h||seen[j]!==-1||!canStepElevLocal(sp,x,y,u,v)||!isCellWalkableLocal(u,v))continue;
        seen[j]=cell;key.set(j,k);queue.push(j);
      }
    }
  }
  function walkTo(p){
    if(!p||blocked()||!ROAM_POS.active||sending)return;
    stop();
    const path=pathTo(p);
    if(!path)return hint("这条路不通，换个方向试试。");
    walking={p,path,room:state.windowSpaceId,start:performance.now()};
  }
  function interrupt(){
    if(walking||waypoint||held){reset();return true;}
    return false;
  }
  function motion(){
    if(!walking)return "";
    if(blocked()||keysHeld.length||walking.room!==state.windowSpaceId){walking=null;return "";}
    const {p,path}=walking;
    if(path.length){
      const dest=path[0];
      if(Math.abs(ROAM_POS.x-dest.x)>.12||Math.abs(ROAM_POS.y-dest.y)>.12){
        if(performance.now()-walking.start>2100){walking=null;hint("去路被挡住了。");return "";}
        const dx=dest.x-ROAM_POS.x,dy=dest.y-ROAM_POS.y;
        return Math.abs(dx)>Math.abs(dy)?(dx>0?"d":"a"):(dy>0?"s":"w");
      }
      path.shift();walking.start=performance.now();
      if(path.length)return path[0].key;
    }
    walking=null;
    const dx=p.x-ROAM_POS.gx,dy=p.y-ROAM_POS.gy;
    ROAM_POS.dir=Math.abs(dx)>Math.abs(dy)?(dx>0?"right":"left"):(dy>0?"down":"up");
    refreshLocalRoamPrompt();
    const match=state.playerPrompts.find(r=>r.target_id===p.target_id);
    if(match){
      selectRoamPrompt(match);
      const a=describe(match);
      if(a?.params.verb==="buy")hint("补一袋麦种要 4 G。按 E 确认。");
      else if(a)press(a,a.params.verb==="strike");
      else TownLife.workInteract(match);
    }
    return "";
  }
  return {nearby,describe,jobFor,focusOf,stepFor,manage,inventory,bagHud,reset,goal,guide,
          press,stop,drop,walkTo,atCell,motion,interrupt,perform,rowTarget,
          rowStep,pace:()=>held?.pending?0:held?.bed?4.5:null,active:()=>sending,pulse:()=>pulse};
})();
