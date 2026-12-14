/* Riverbank HUD. The street simulation owns positions, time, inventory and money. */
window.TownLife=(()=>{
  "use strict";
  const root=document.createElement("div");
  root.id="willow-bend";
  root.hidden=true;
  document.querySelector(".stage-viewport-frame").appendChild(root);
  const ui=s=>root.querySelector(s);
  const icon=(id,w=24,cls="")=>`<canvas class="${cls}" data-art="${id}" width="${w}" height="${w}" aria-hidden="true"></canvas>`;
  const fmt=n=>Number(n).toLocaleString("zh-CN");
  const time=m=>[Math.floor(m/60)%24,m%60].map(n=>String(n).padStart(2,"0")).join(":");
  const day=d=>info.outings.season+" "+((d-1)%7+1)+" 日";
  const modal=()=>!el("modal-mask").classList.contains("hidden");
  const reading=()=>!!(panel||chat||menu);
  const exit=`<button type="button" class="exit" data-life="close" aria-label="关闭">×</button>`;
  const minor=(key,label,active)=>`<button class="minor" data-life="${esc(key)}" ${active===undefined?"":'aria-pressed="'+active+'"'}>${esc(label)}</button>`;
  const answer=(key,art,title,sub="",red=false)=>`<button class="answer action ${red?"stew":""}" data-life="${esc(key)}">
    ${art?icon(art):""}<span>${esc(title)}${sub?"<small>"+esc(sub)+"</small>":""}</span></button>`;
  let info=null, panel="", chat="", menu="", who="", name="", busy=false, self=false;
  let drawnRevision=-1;
  let noteTimer=0, serial=0, action="", lastStyle="", lastPose="", animation=0;
  let photo=null, streetZoom=null;
  let dispatchAt=null, pick=null, handoff=null,dispatchPoint=null;
  root.innerHTML=`<div class="heads">
    <button class="clock brass" data-life="speed" title="调整时间与倍速" aria-label="调整时间与倍速">
      ${icon("sun")}<span class="day"><small></small><b></b></span><span class="time"></span><span class="pace" hidden></span></button>
    <div class="money"><button class="fund brass" data-life="open:money" title="查账">${icon("coin",16)}<b></b></button>
      <button class="burger brass" data-life="options" aria-label="游戏菜单" title="游戏菜单">☰</button></div></div>
    <div class="at" hidden></div>
    <div class="work-tip" role="tooltip" hidden></div>
    <aside hidden class="load-meter">
      <button class="brass" data-life="bag">${icon("boxes",20)}<span></span><kbd>B</kbd></button>
      <button class="brass" data-life="route:depot" title="指路去堆场或仓库"><kbd>H</kbd>交货指引</button>
      <button class="brass" data-life="drop" title="在户外放下重物或背包物资"><kbd>G</kbd>放下</button>
    </aside>
    <div class="job-pins"></div>
    <div class="waypoint" hidden aria-hidden="true"><span>➤</span><b></b></div>
    <nav class="dock"><button class="mode brass" data-life="mode">${icon("map")}<span></span></button>
      <div class="nearby"><div hidden class="labor-detail"></div><button class="prompt pine" data-life="interact"><kbd>E</kbd><span></span></button>
      <button hidden class="manage brass" data-life="manageHere" title="安排工作"><kbd>F</kbd><span>安排</span></button>
      <button hidden class="cycle brass" data-life="cycle" title="切换身边的互动目标" aria-label="切换互动目标"><kbd>Q</kbd><small></small></button></div>
      <button class="notes brass" data-life="open:today" title="镇长手帐 · J">${icon("book")}手帐</button></nav>
    <div class="resting" role="status" hidden></div>
    <div class="menu parch" hidden></div><div class="hint note" role="status" hidden></div>
    <section class="dialogue parch" role="dialog" aria-label="交谈" hidden></section>
    <div class="veil" hidden><section class="spread" aria-label="镇长手帐" role="dialog"></section></div>`;

  WillowArt.paper(root);

  function intro(start,story){
    const box=el("tg-intro");
    const value=el("cf-companion").value;
    const actor=start==="wilderness"&&value.startsWith("actor-")?
      getCmManagedActors(state.snap).npcs.find(a=>a.actor_id===value.slice(6)):null;
    const solo=start==="wilderness"&&!value;
    const [art,title,desc]=({
      wilderness:["portrait",story?"桥头的最后一袋麦子":"春天，从营地出发",story?
        "太阳还没落山。锅里煮点什么，或是在河边种下第一畦麦子？":"帐篷旁有一小块田。走近按 E 翻土，按住 E 移动连作。初始有 6 木、2 石。"],
      settlement:["house","四位邻居，四种心愿","亲手开垦田地，或听听邻居们想做什么。屋子已备好。"],
      grown:["note","街灯亮起的地方","接手一座开张的小镇。有人想上台，有人想开店，也有人更喜欢在家种田。"]
    })[start];
    box.hidden=false;
    const companion=start==="wilderness"?(solo?"独自出发":"同行 · "+(actor?.name||"阿禾")):
      start==="grown"?"接任镇长":"和四位邻居一起";
    const seal=solo?"wheat":art;
    box.innerHTML=`<canvas class="print" aria-hidden="true" width="180" height="112"></canvas>
      <div class="signature">${icon(seal,seal==="portrait"?48:24)}<span>${esc(companion)}</span></div>
      <b>${title}</b><div>${desc}</div>`;
    WillowArt.postcard(box.querySelector(".print"),start,story);
    drawFace(box.querySelector("[data-art]"),actor?.active_sprite?.data_url,actor?.name,true);
  }

  function drawFace(cv,image,name,happy){
    if(image?.startsWith("data:image/")){
      const img=document.createElement("img");
      img.className=cv.className;img.alt=name||"";
      img.onerror=()=>{img.replaceWith(cv);WillowArt.icon(cv,cv.dataset.art,happy,name);};
      img.src=image;cv.replaceWith(img);
    }else WillowArt.icon(cv,cv.dataset.art,happy,name);
  }

  function paint(container){
    for(const cv of container.querySelectorAll("canvas[data-facade]"))TownArt.miniature(cv,cv.dataset.facade);
    for(const cv of container.querySelectorAll("canvas[data-art]")){
      const id=cv.dataset.resident;
      const a=id&&state.snap?.actors.find(x=>x.actor_id===id);
      const image=a?.active_sprite?.data_url;
      const person=info?.residents[id];
      drawFace(cv,person?.source!=="local"&&image||"",person?.name,cv.dataset.happy==="1");
    }
  }

  function hint(line,ms=3500){
    const box=ui(".hint");
    clearTimeout(noteTimer);
    box.textContent=line;
    box.hidden=!line;
    if(line)noteTimer=setTimeout(()=>{box.hidden=true;},ms);
  }

  function frame(){
    if(!info||state.view!=="world"||state.snap?.tycoon?.realm_id!==info.realm_id)return;
    const p=info.village.camp.points;
    if(!p && state.uiMode!=="roam")return ValleyPlan.view("business");
    if(state.uiMode!=="roam")setUiMode("roam");
    fit(true);
  }
  function fit(center=false){
    if(!info||state.uiMode!=="roam")return;
    const wrap=el("stage-wrap");
    if(!wrap.clientWidth)return;
    state.autoFit=false;
    const k=interiorZoom(state.snap)||Math.min(.93,Math.max(.45,Math.min(wrap.clientWidth/(37*TILE),wrap.clientHeight/(21*TILE))));
    setZoom(chat?k*.85:k,{manual:false});
    if(!center)return;
    const a=state.snap.actors.find(x=>x.is_player);
    const p=info.village.camp.points;
    if(a&&a.space_id===info.realm_id){
      const offset=cameraOffset();
      scrollToCell(a.x+offset.x/(state.zoom*TILE),a.y+offset.y/(state.zoom*TILE),false);
    }else if(!a && p)scrollToCell(...p.friend,false);
  }
  function interiorZoom(snap){
    if(!snap?.tycoon?.village||!snap.space.town_floor)return 0;
    const wrap=el("stage-wrap"),sp=snap.space;
    return Math.min(1.36,Math.max(.45,Math.min(wrap.clientWidth/((sp.width+3)*TILE),
      (wrap.clientHeight-118)/((sp.height+3)*TILE))));
  }
  function thresholdZoom(snap){
    if(state.uiMode!=="roam"||!snap.tycoon?.village)return;
    const k=interiorZoom(snap);
    if(k){
      streetZoom??=state.zoom;
      setZoom(k,{manual:false,redraw:false});
    }else if(streetZoom!=null){
      setZoom(streetZoom,{manual:false,redraw:false});
      streetZoom=null;
    }
  }
  function cameraOffset(){
    const p=info?.village.camp.points;
    const sp=state.snap?.space;
    if(info&&sp?.town_floor && sp.width<=7 && ROAM_POS.active && ROAM_POS.sid===sp.space_id){
      const s=TILE*state.zoom;
      return {x:((sp.width-1)*.5-ROAM_POS.x)*s,y:((sp.height-1)*.5-ROAM_POS.y)*s+(chat?54:0)};
    }
    if(!p || state.windowSpaceId!==info.realm_id)return {x:0,y:chat?50:0};
    const s=state.zoom*TILE;
    const a=ROAM_POS.active && ROAM_POS.sid===info.realm_id?ROAM_POS:state.snap?.actors.find(x=>x.is_player);
    const dist=a?Math.hypot((a.cx??a.x)-p.mayor[0],(a.cy??a.y)-p.mayor[1]):0;
    const near=Math.max(0,Math.min(1,1-dist/7));
    return {x:(p.friend[0]-p.mayor[0])*s*near,y:chat?1.2*s:-s*near};
  }

  function sync(){
    hideWorkTip();
    if(menu!=="dispatch")dispatchAt=dispatchPoint=null;
    if(menu!=="pick"&&pick){
      const back=pick;
      pick=null;
      ui(".job-pins").replaceChildren();
      if(back.realm===info?.realm_id){
        const wrap=el("stage-wrap");
        if(back.zoom!==state.zoom)setZoom(back.zoom,{manual:false});
        wrap.scrollLeft=back.left;wrap.scrollTop=back.top;
      }
    }
    ui(".waypoint").hidden=true;
    ui(".heads").hidden=!!panel;
    ui(".heads").inert=!!(panel||chat);
    ui(".dock").hidden=reading() && (!menu||menu==="dispatch"||menu==="pick");
    ui(".dialogue").hidden=!chat;
    ui(".veil").hidden=!panel;
    ui(".menu").hidden=!menu;
    if(!menu)ui(".menu").innerHTML="";
    if(!chat)ui(".dialogue").innerHTML="";
    if(!panel)ui(".spread").innerHTML="";
    if(reading()){
      TownLabor.stop();
      // Preserve moves already sent by the street. Dropping the queue here
      // can leave the mayor on the wrong side of a workbench after reading.
      keysHeld.length=0;
      ROAM_POS.moving=false;
      hint("");
      ui(".at").hidden=true;
    }else if(!modal())focusGameStage();
    CafeUI.readingChanged();
  }
  function close(){
    serial++;
    const was=chat;
    panel=menu=chat=who="";
    sync();
    if(was)fit();
  }

  function leave(){
    TownLabor.reset();
    hideWorkTip();
    dispatchPoint=null;
    clearTimeout(noteTimer);
    cancelAnimationFrame(animation);
    serial++;
    info=photo=streetZoom=resting=point=pick=dispatchAt=handoff=null;
    ui(".job-pins").replaceChildren();
    ui(".resting").hidden=true;
    panel=menu=chat=who=lastStyle=lastPose=action="";
    root.hidden=true;
    ui(".hint").hidden=ui(".at").hidden=true;
    document.getElementById("world-window").classList.remove("willow-mode");
    window.TownLedger?.reset();
  }

  function update(next,locked){
    if(!next.village || !next.development){if(info)leave();return;}
    const enter=next.realm_id!==info?.realm_id;
    if(enter)leave();
    const before=info;
    info=next;busy=locked;
    if(next.outdoors)TownLabor.bagHud(root,next);
    const {clock,village:v,today,accounts}=info;
    const c=v.camp,m=clock.minute%1440,night=m<360||m>=1080;
    if((menu==="dispatch"||menu==="pick")&&before?.development.project.key!==info.development.project.key)close();
    if(enter){
      root.hidden=false;
      el("world-window").classList.add("willow-mode");
      name=state.snap?.spaces?.find(x=>x.space_id===info.realm_id)?.name||state.snap?.space?.name||"浅湾镇";
      ui(".day small").textContent=name;
      self=!v.friend;
      photo=null;
      paint(root);
      sync();
      animation=requestAnimationFrame(frame);
    }
    root.classList.toggle("night",night);
    const weather=info.outings.weather;
    const sun=ui(".clock canvas"),light=["rain","snow","cloudy"].includes(weather)?weather:night?"moon":"sun";
    ui(".clock").title=({rain:"下雨",snow:"下雪",cloudy:"多云",sakura:"樱吹雪"})[weather]||"晴朗";
    if(sun.dataset.art!==light){sun.dataset.art=light;WillowArt.icon(sun,light);}
    ui(".day b").textContent=day(today.day);
    ui(".time").textContent=time(m);
    ui(".fund b").textContent=fmt(accounts.treasury)+" G";
    const pace=ui(".pace");
    pace.hidden=clock.speed===1||reading();
    pace.textContent=clock.speed?clock.speed+"×":"已暂停";
    const prev=before?.village.camp.task;
    const last=before?.development.manual_step;
    if(last&&!info.development.mayor&&last.kind==="return"&&info.development.activity==="交接完毕"){
      handoff={job:before.development.mayor,room:state.windowSpaceId,until:performance.now()+1200};
    }
    if(prev?.key && !c.task?.key){
      const entry=c.log.at(-1);
      if(!info.development.manual_step&&!reading()&&!modal()&&!ValleyPlan.active()&&["soup","sow","harvest","water"].includes(prev.key) &&
          state.windowSpaceId===info.realm_id && state.uiMode==="roam"){
        result(entry.text,prev.actor,prev.key);
      }else if(!reading())hint(entry.text,5200);
    }else if(before?.development.manual_step && !info.development.mayor && !reading() &&
             before.development.mayor!=="build"){
      const step=before.development.manual_step,d=info.development;
      hint(step.done&&d.activity==="交接完毕"?step.done:d.activity,3600);
    }else if(before && !reading() && !busy){
      const prevDay=before.today.day;
      if(today.day>prevDay && m>=360 && m<660)hint("早安，"+name+"。今天的便笺已经夹进手帐。",4500);
      else if(before.development.project.key&&!info.development.project.key)
        hint(info.development.plans[before.development.project.key].name+"完工了。",4200);
      else if(before.development.ready>0&&info.development.ready===0&&info.development.crop)
        hint("麦子熟了。到麦田按 E 收割，按 F 请镇民接手。",4400);
      else if(c.sunset&&!before.village.camp.sunset&&clock.minute<1320)
        hint("营火暖起来了。手帐里多了一页晚间小记。",4500);
      else if(clock.minute%1440>=1080&&before.clock.minute%1440<1080)
        hint("天色渐晚。翻开手帐，看看今天的小镇吧。");
      else if(Object.keys(v.requests).some(id=>!before.village.requests[id]))
        hint("手帐里多了一张邻居的便笺。");
    }
    // The response is already current while the street snapshot is in flight.
    // Redraw the open book once the action finishes, even for the same snapshot.
    if(panel && !busy && drawnRevision!==info.revision)drawBook(true);
    ui(".spread").setAttribute("aria-busy",String(busy));
    if(chat==="ask")syncModelSwitch();
  }

  function hudButton(kind,title,e=true){
    const cycle=ui(".cycle"), prompts=state.playerPrompts||[];
    const more=state.uiMode==="roam" && !!kind && prompts.length>1;
    if(cycle.hidden===more)cycle.hidden=!more;
    if(more){
      const count=(prompts.indexOf(state.playerPrompt)+1)+"/"+prompts.length;
      if(cycle.lastChild.textContent!==count)cycle.lastChild.textContent=count;
    }
    if(action===kind && ui(".prompt span").textContent===title && ui(".prompt kbd").hidden===!e)return;
    action=kind;
    const prompt=ui(".prompt");
    prompt.hidden=!kind;
    prompt.querySelector("span").textContent=title;
    prompt.querySelector("kbd").hidden=!e;
  }
  function contextButton(detail="",canManage=false){
    const note=ui(".labor-detail"),button=ui(".manage");
    if(note.textContent!==detail)note.textContent=detail;
    note.hidden=!detail;
    button.hidden=!canManage;
  }
  function workSpot(spot,room,job=info.development.mayor){
    return spot==="depot"||spot==="scaffold"&&job==="build"||spot===job||
      spot==="station"&&(room==="warehouse"||room===job)||
      spot==="meal"&&job==="kitchen"&&room==="kitchen";
  }
  function workPrompt(prompt){
    const d=info.development,step=d.manual_step;
    if(state.uiMode!=="roam")return null;
    const room=state.snap.street_view?.rooms[state.windowSpaceId]?.kind;
    // E may land a frame after the simulation has already accepted the load.
    if(!step){
      if(!d.mayor&&handoff?.room===state.windowSpaceId&&performance.now()<handoff.until&&
          workSpot(prompt?.use,room,handoff.job))return ["done","交接完毕",false];
      return null;
    }
    const own=workSpot(prompt?.use,room)||TownLabor.jobFor(prompt)===d.mayor;
    if(prompt&&!own&&state.roamChoice===prompt.target_id&&TownLabor.jobFor(prompt)!==d.mayor)return null;
    const me=ROAM_POS.active&&ROAM_POS.sid===state.windowSpaceId?ROAM_POS:state.snap.actors.find(a=>a.is_player);
    const near=me&&d.target?.space_id===state.windowSpaceId&&
      entityFootprintDistance(d.target,me.gx??me.x,me.gy??me.y)<=1;
    if(!own&&!near&&prompt&&!TownLabor.jobFor(prompt))return null;
    if(near&&step.kind==="work"&&["start","cook","make"].includes(d.tasks[d.player]?.phase)){
      if(d.mayor==="build"){
        const p=d.project;
        return ["boost","加快施工 · "+p.progress+"/"+d.plans[p.key].work];
      }
      return ["boost","加快"+step.label+" · "+step.spent+"/"+step.duration];
    }
    const line=near&&["load","carry","return"].includes(step.kind)?
      (step.kind==="carry"?"正在卸料":step.kind==="return"?"正在交接":"正在取料"):step.text;
    return ["worksite:"+d.mayor,line,false];
  }
  function compass(snap,player,enabled){
    const tag=ui(".waypoint"),point=enabled&&player&&WillowArt.target(snap,info);
    if(!point){tag.hidden=true;return;}
    const map=el("world-canvas"),wrap=el("stage-wrap"),scale=map.clientWidth/map.width;
    const x=map.offsetLeft-wrap.scrollLeft+(point.x+.5)*TILE*scale;
    const y=map.offsetTop-wrap.scrollTop+(tileTopY(snap.space,point.x,point.y)+spaceTopPad(snap.space))*scale;
    const w=root.clientWidth,h=root.clientHeight;
    tag.hidden=x>18&&x<w-18&&y>70&&y<h-65;
    if(tag.hidden)return;
    const dx=x-w/2,dy=y-h/2;
    const k=Math.min((w/2-32)/Math.max(1,Math.abs(dx)),(h/2-82)/Math.max(1,Math.abs(dy)));
    tag.style.left=Math.round(w/2+dx*k)+"px";
    tag.style.top=Math.round(h/2+dy*k)+"px";
    tag.firstChild.style.transform=`rotate(${Math.atan2(dy,dx)}rad)`;
    const tiles=Math.ceil(Math.hypot(point.x-player.cx,point.y-player.cy));
    if(tag.lastChild.textContent!==String(tiles))tag.lastChild.textContent=tiles;
  }
  function markers(snap,list){
    if(!info||info.realm_id!==snap.tycoon?.realm_id||root.hidden)return;
    const roam=state.uiMode==="roam",planning=ValleyPlan.active(),a=ui(".at");
    const inspect=!roam&&!el("vp-tools").hidden&&!!el("vp-tools").querySelector(".vp-name");
    const style=[roam,planning,inspect,state.windowSpaceId].join();
    if(lastStyle!==style){
      lastStyle=style;
      root.classList.toggle("planning",planning);
      root.classList.toggle("inspecting",inspect);
      root.classList.toggle("can-drop",roam&&state.windowSpaceId===info.realm_id);
      ui(".mode span").textContent=roam?"俯瞰":"漫游";
      WillowArt.icon(ui(".mode canvas"),roam?"map":"boots");
    }
    if(planning||reading()||modal()||state.eyeMode){a.hidden=true;ui(".waypoint").hidden=true;return;}
    const v=info.village, c=v.camp, d=info.development;
    const player=list.find(x=>x.act?.is_player), task=c.task?.key;
    const coord=player?.st;
    compass(snap,coord,roam&&(c.task?.manual||d.manual||TownLabor.goal()));
    const outside=state.windowSpaceId===info.realm_id;
    const closeTo=(point,max=1.65)=>point&&coord&&outside&&
      Math.max(Math.abs(coord.cx-point[0]),Math.abs(coord.cy-point[1]))<max;
    const first=c.points&&!c.choice;
    const evening=c.sunset&&!c.sunset.answer&&info.clock.minute<1320;
    const person=first?v.friend:evening?"":Object.keys(v.requests).find(id=>list.some(row=>row.act?.actor_id===id));
    const buddy=person&&list.find(x=>x.act?.actor_id===person);
    const dot=(evening||first&&!person)&&c.points.fire;
    if((buddy||dot)&&state.zoom>=.29&&outside&&(!roam||state.playerPrompt?.kind!=="portal")){
      const id=first?"story":evening?"fireside":"speak:"+person;
      const lines=info.residents[evening?v.friend:person]?.lines;
      const label=evening?(lines?.fire||"坐一会儿吧"):person?(lines?.call||"镇长，等一下！"):"看看行囊";
      if(a.dataset.msg!==id+label){
        a.dataset.msg=id+label;
        a.innerHTML=first||evening?`<button class="tag" data-life="${id}"><span class="dot">${evening?"☾":"!"}</span><strong>${esc(label)}</strong></button>`:
          `<button class="journal-dot" data-life="${esc(id)}" title="${esc(info.residents[person].name)}有话想说">!</button>`;
      }
      const canvas=el("world-canvas"),scale=canvas.clientWidth/canvas.width,wrap=el("stage-wrap");
      const x=buddy?buddy.st.cx:dot[0],y=buddy?buddy.st.cy:dot[1];
      const left=canvas.offsetLeft-wrap.scrollLeft+(x+.5)*TILE*scale;
      const top=canvas.offsetTop-wrap.scrollTop+((y+1)*TILE+spaceTopPad(snap.space)-
        sampleSmoothElev(snap.space,x,y)*ELEV_LIFT_PX-(buddy?114:60))*scale-6;
      a.hidden=left<0||left>root.clientWidth||top<52||top>root.clientHeight-45;
      const at=Math.round(Math.max(78,Math.min(root.clientWidth-78,left)))+","+Math.round(top);
      if(!a.hidden&&lastPose!==at){
        lastPose=at;[a.style.left,a.style.top]=at.split(",").map(n=>n+"px");
      }
    }else a.hidden=true;
    if(!roam){
      contextButton();
      if(d.project.key)hudButton("worksite",d.plans[d.project.key].name+" · 施工 "+d.project.progress+"/"+d.plans[d.project.key].work,false);
      else hudButton("open:build","规划小镇",false);
      return;
    }
    const prompt=state.playerPrompt;
    const ordinary=prompt?.kind && prompt?.label;
    const local=TownLabor.describe(prompt);
    const regrowing=prompt?.use==="resource"&&!!info.outdoors?.nodes[prompt.target_id]?.due;
    contextButton(local?.detail||"",!!local&&!regrowing&&(!!local.job||local.op==="depot"||prompt.use==="depot")||
        !!d.manual_step||prompt?.kind==="actor"&&!!info.residents[prompt.target_id]);
    const door=prompt?.kind==="portal" || prompt?.kind==="entity"&&state.snap?.entities.some(e=>e.entity_id===prompt.target_id&&e.traits?.portal);
    if(door)return hudButton("native",prompt.label);
    const work=workPrompt(prompt);
    if(work)return hudButton(...work);
    if(local)return hudButton("direct",local.label,!!local.op);
    if(ordinary&&state.roamChoice===prompt.target_id)return hudButton("native",prompt.label);
    // A nearby chore may replace its own prompt, never an unrelated object
    // or person. The reminder from farther away is only a fallback.
    const workTarget=d.manual&&["station","scaffold","depot","wood","stone","trade"].includes(prompt?.use);
    if(ordinary&&!workTarget&&!["fire","well","garden"].includes(prompt.use))
      return hudButton("native",prompt.label);
    if(!ordinary||prompt.use==="fire"){
      if(evening&&closeTo(c.points.fire,4.5))return hudButton("fireside","看看营火手记");
      if(first&&closeTo(c.points.friend,3.6))return hudButton("story",v.friend?"和"+info.residents[v.friend].name+"说话":"打开行囊");
    }
    if(task){
      const [key,minutes,label]=v.chores[task];
      if((!ordinary||prompt.use===key)&&closeTo(c.points[key]))return hudButton("assist",label+" · 搭把手");
      if(!ordinary)return hudButton("open:today",(c.task.manual?"WASD · ":"")+label+" "+c.task.spent+"/"+minutes,false);
    }
    if(d.manual && d.target?.space_id===state.windowSpaceId && d.mayor &&
        ["start","make","cook"].includes(d.tasks[d.player]?.phase)){
      const me=state.snap.actors.find(actor=>actor.is_player);
      if(me&&Math.max(Math.abs(me.x-d.target.x),Math.abs(me.y-d.target.y))<=1)
        return hudButton("assist",d.activity||"搭把手");
    }
    if(ordinary&&prompt.use!=="well"&&prompt.use!=="garden")return hudButton("native",prompt.label);
    if(v.next_chore&&(!ordinary||prompt.use===v.chores[v.next_chore][0])&&closeTo(c.points[v.chores[v.next_chore][0]],2.2))
      return hudButton("tend",v.chores[v.next_chore][2]);
    if(ordinary)return hudButton("native",prompt.label);
    if(d.mayor||d.tasks[d.player])return hudButton("open:work",d.activity||"查看工作",false);
    if(d.project.key)return hudButton("worksite",d.plans[d.project.key].name+" · 施工 "+d.project.progress+"/"+d.plans[d.project.key].work,false);
    hudButton("","");
  }

  // The engine resolves the target again after synchronising the last step.
  // Buttons keep the room and the actual fixture id until confirmation.
  let point=null, resting=null;
  function stillHere(p){
    return info && p?.realm===info.realm_id && p?.room===state.windowSpaceId;
  }
  function touch(item){
    if(!info||state.uiMode!=="roam")return;
    const {village:v,development:d}=info,c=v.camp;
    const key=item.use,sid=state.windowSpaceId;
    const room=state.snap.street_view.rooms[sid];
    // A native interaction may have been sent just before an automatic hand-off.
    if(d.manual_step&&workSpot(key,room?.kind))return hint(d.manual_step.text);
    point={...item,room:sid,realm:info.realm_id};
    const say=(text,actions="",art="book",extra="")=>{
      dialog("",text,actions||answer("close","","知道了"),extra,false,false,item.name,art);
      chat="object";
    };
    if(key==="private"){
      const owner=room?.fixtures.find(x=>x.entity_id===item.target_id)?.tenant;
      return hint(owner?"这是"+owner+"的床，留给对方休息。":"这张床已经有人用了。");
    }
    if(key==="occupied")return hint("有人正坐在这里，换个位置吧。");
    if(["sleep","sit","bench"].includes(key)){
      const bed=key==="sleep",now=info.clock.minute;
      if(d.mayor||d.tasks[d.player]||c.task?.actor===d.player)
        return say("手头还有活。先做完，或者把活交接出去再歇吧。",
          answer(c.task?.actor===d.player?"open:today":"open:work","book","看手头的活")+answer("close","","等会儿再来","",true));
      const span=(360-now%1440+1440)%1440||1440;
      const till=[Math.floor(span/60)?Math.floor(span/60)+" 小时":"",span%60?span%60+" 分钟":""].join(" ").trim();
      const clock=(n)=>time((now+n)%1440);
      const night=now%1440>=1080||now%1440<360;
      const line=bed?(night?"灯芯轻轻响着，枕头已经铺好了。":"被子还带着日晒的暖意。")+
        "睡到早上会过去 "+till+"，镇里的事照常进行。":"坐下来喘口气吧。这段时间，大家还会继续忙自己的事。";
      say(line,bed?answer("repose:dawn","moon","睡到早上 06:00","E 确认 · Q 换选项")+
        answer("repose:hour","sun","小睡一小时",clock(60)+" 起床",true):
        answer("repose:quarter","bench","坐一刻钟","按 E 确认 · "+clock(15))+
        answer("repose:hour","sun","歇一小时",clock(60)+" 起身",true),
        bed?"moon":"bench",minor("close",bed?"还不困，继续走走":"继续走走"));
      chat="rest";
      ui(".answers .answer").focus({preventScroll:true});
      return;
    }
    if(key==="book"||key==="post")return open("today");
    if(key==="money")return open("money");
    if(key==="depot"||key==="station"&&room.kind==="warehouse")
      return say("木材 "+d.stock.wood+"　石料 "+d.stock.stone+"　小麦 "+d.stock.grain+"　热饭 "+d.stock.meal,
        answer("close","","收起")+answer("open:work","book","生产手帐","",true),"boxes");
    if(key==="cart"||key==="trade")return open("work","trade");
    if(key==="scaffold")return dispatchMenu();
    if(key==="station"){
      if(["studio","hall"].includes(room.kind))return CafeUI.manage("arts");
      return place(room.kind);
    }
    if(key==="meal"&&room?.kind==="kitchen"&&item.target_id===room.slots.station)return place("kitchen");
    if(key==="meal")return say("今天还有 "+d.stock.meal+" 份热饭、"+d.stock.bread+" 份面包。"+
        (d.built.kitchen?"灶上两份小麦能做四份热饭。":"有了食堂就能做热饭了。"),
        answer(d.built.kitchen?"worksite:kitchen":"open:build:kitchen","soup","查看厨房")+answer("close","","放下菜单","",true),"soup");
    if(key==="boxes"){
      if(c.notebook)return queueMicrotask(()=>void openInventoryPanel());
      return say("行李底下压着一本薄薄的小记。封皮上有一片干透的柳叶，后面还留了好多空白。可以随身带着，也能收在帐篷的抽屉里。",
        answer("local:book","book","带上《河畔小记》","放进随身行囊")+answer("bag","","清点行囊","先放回原处",true));
    }
    if(key==="wood"||key==="stone")return place(key);
    if(key==="lumber"){
      if(!c.points)return place("wood");
      const available=c.firewood_day!==info.today.day;
      return say("屋檐下的柴垛挡得住雨。库里还有 "+d.stock.wood+" 份木材。"+
        (available?"捆一捆晒干的木头，可以收进仓库。":"今天的干柴已经收好了。"),
        (available?answer("local:bundle","lumber","收一捆干柴","木材 +1"):"")+answer("worksite:wood","lumber","查看林场","",true),"lumber");
    }
    if(key==="well"){
      if(v.next_chore==="draw")return tend();
      return say(c.bucket?"水桶已经装满了。留着浇麦苗，或给路边的花浇点水吧。":"摇一摇辘轳，井底传来回声。先提一桶水，明早就能直接去浇田。",
        (!c.bucket?answer("local:bucket","well","装满水桶"):"")+answer("close","","离开井边","",true),"well");
    }
    if(key==="garden"){
      if(!c.choice)return story();
      if(v.next_chore)return tend();
      return hint(c.task?.key?"手上的活还没做完。":c.plot==="watered"?"再等 "+Math.max(0,c.ripe-info.clock.minute)+" 分钟，麦子就能收了。":
        c.plot==="harvested"?"麦穗已经送进粮仓。手帐里可以建麦田农舍。":"麦种刚刚入土。等明早再来浇水吧。");
    }
    if(key==="fire"){
      if(!c.choice)return story();
      if(c.sunset&&!c.sunset.answer&&info.today.day<=2)return fireside();
      const ready=d.stock.grain>0;
      return say(ready?"锅里还冒着热气。拿一份小麦煮粥，能给大家添一份热饭。":"火堆里偶尔传来木柴劈啪的声音。收了小麦，就能在这里熬粥。",
        (ready?answer("local:porridge","soup","煮一碗粥","小麦 −1　热饭 +1"):"")+answer("open:today","book","翻翻手帐","",true),
        "soup",c.sunset?minor("fireside","重读营火手记"):"");
    }
    if(key==="planter"&&!c.points)return say(v.park?
      "风把几片花瓣吹到了长椅上。街角公园已有 "+v.park.rests+" 人次在花荫下歇过脚。":
      "这里很适合晒太阳。要是给广场添两张长椅，大家散步累了就能坐一会儿。",
      answer("open:build:park","bench",v.park?"看看街角公园":"看看公园图纸")+answer("close","","再逛逛","",true),"flower");
    if(key==="planter")return say(c.bucket?"花土有点干。要把这一桶水浇在这里吗？":
      "风吹过花叶。可以去井边提一桶水来浇花。",(c.bucket?answer("local:flowers","flower","浇花","用掉一桶水"):"")+
      answer("close","","闻闻花香","",true),"flower");
    if(key==="lantern")return void useSpot("lantern");
    if(key==="rail")return say("木桩上刻着一道道小记号。想扩建时，铺路或盖房就可以收起这里的围栏。",
      answer("open:build","hammer","看看能建什么")+answer("close","","沿着栅栏走走","",true),"rail");
  }
  async function useSpot(verb){
    const at=point;
    if(!stillHere(at)||busy)return;
    if(await CafeUI.command("use_spot",{target:at.target_id,room:at.room,verb})&&stillHere(at)){
      if(chat)close();
      if(verb==="book")return openInventoryPanel();
      hint(({bucket:"装满了一桶井水。",bundle:"收好干柴，木材 +1。",porridge:"粥煮好了，热饭 +1。",
        flowers:"浇过水，花瓣上挂着水珠。",lantern:"轻轻拨了一下灯芯。"})[verb]);
    }
  }
  async function repose(duration){
    const at=point;
    if(!stillHere(at)||chat!=="rest"||resting||busy)return;
    resting=at;
    chat="sleeping";
    const from=info.clock.minute;
    const bed=at.use==="sleep";
    const shade=ui(".resting");
    shade.hidden=false;
    ui(".heads").hidden=true;
    shade.textContent=bed?(duration==="dawn"?"晚安，愿有好梦。":"把毯子拉好，眯一会儿。"):"就这样，安静地坐一会儿。";
    ui(".dialogue").hidden=true;
    renderViewport();
    try{
      const [done]=await Promise.all([
        CafeUI.command("rest_here",{target:at.target_id,room:at.room,duration}),
        new Promise(resolve=>setTimeout(resolve,matchMedia("(prefers-reduced-motion: reduce)").matches?0:bed?1150:850))]);
      if(stillHere(at)&&resting===at){
        close();
        if(done)hint((duration==="dawn"?"早安。":bed?"睡醒了。":"起身活动一下。")+
          time(from)+" → "+time(info.clock.minute)+(duration==="dawn"?"　按 J 翻看手帐。":""),4800);
      }
    }finally{
      if(resting===at){
        resting=null;shade.hidden=true;
        ui(".heads").hidden=!!panel;
        if(chat==="sleeping")close();
        renderViewport();
      }
    }
  }

  function dialog(id,line,answers,extras="",happy=false,form=false,title="",art="book"){
    const was=chat;
    serial++;
    panel=menu="";
    who=id;chat=form?"ask":"line";
    const r=info.residents[id];
    const box=ui(".dialogue");
    const face=r?`<canvas class="face" width="48" height="48" data-art="portrait" data-resident="${esc(id)}" data-happy="${happy?1:0}"></canvas>`:icon(art,24,"face");
    box.innerHTML=exit+face+`<span class="ribbon">${esc(title||r?.name||"镇长手记")}</span>
      <div class="talkbody"><div class="line" aria-live="polite">${esc(line)}</div>
      <div class="${form?"letter":"answers"}">${answers}</div>${extras?'<div class="extras">'+extras+"</div>":""}</div>`;
    paint(box);
    sync();
    if(!was)fit();
  }

  function story(){
    const v=info.village,id=v.friend;
    if(v.camp.choice || !v.camp.points)return open("today");
    const r=info.residents[id];
    const name=r?.name;
    const job=r?.profile?.job;
    const prompt=({
      bakery:"这袋麦子留着种吧。来年让整条街都闻到烤面包的香气，好吗？",
      kitchen:"锅架好了。要不先煮点热粥？想把麦子留作种子也行。",
      build:"趁天还亮，咱们能把屋子搭起来。麦子是先下锅，还是留种？",
      stage:"等这里有了剧场，我想唱一首关于今天的歌。第一句唱麦田，还是热粥？",
      trade:"货车快走了。咱们可以先做笔生意，这袋麦子留着种，怎么样？"
    })[job];
    const quiet=["内向","慢热","安静"].includes(r?.profile?.trait);
    const line=r?.lines?.story||prompt||(quiet?"镇长……只剩一袋麦子了。是种在河边，还是今晚煮粥？":"镇长，就剩这一袋麦子了。今晚熬锅粥，还是留着当种子？");
    dialog(id,r?line:"天快黑了。背包里只剩一袋麦子，今晚煮掉，还是在河边种下？",
      answer("camp:sow","wheat","开块麦田","花 8 G 买晚饭")+
      answer("camp:soup","soup","生火煮粥","明早另找麦种",true),
      (r?minor("self:me","我来动手",self)+minor("self:other","交给"+name,!self):"")+
      (r?.lines?minor("ask","先聊聊"):"")+minor("camp:home","先安家")+minor("camp:trade","先挣一笔")+minor("camp:skip","自由探索"));
    chat="story";
  }
  function fireside(){
    const v=info.village,n=v.camp.sunset;
    if(!n)return;
    const archived=n.answer||info.today.day>2;
    const goal=v.focus_labels[n.focus],who=info.residents[v.friend]?.name;
    dialog(v.friend,n.text+(n.answer?"　"+n.answer:""),archived?answer("open:today","book","回到手帐"):
      answer("promise:yes","book",goal,"设为镇务方针")+answer("promise:no","",who?"一起听听河水声":"听一会儿河水声","保持原来的安排",true),
      archived?"":minor("close","先把这一页夹好"),true,false,who?who+" · 营火手记":"营火手记");
  }
  function tend(){
    const v=info.village,k=v.next_chore;
    if(!k)return open("today");
    const aid=v.friend||Object.keys(info.residents)[0],r=info.residents[aid];
    const sub=k==="sow"&&!v.camp.seed?"补麦种 4 G":v.chores[k][2];
    const line=k==="sow"?(v.camp.seed?"这袋种子还在呢，去溪边种下吧。":"桥头的货车还没走。花 4 G 补一袋麦种，种到河边吧。"):
      k==="draw"?"清早井水凉，提一桶去浇麦苗吧。":k==="water"?"水已经备好了，去田边浇麦苗吧。":"麦穗都弯下腰了，该把这四份小麦送进仓库啦。";
    dialog(aid,r?.lines?.tend||line,answer("do","","我来动手",sub)+(r?answer("do:"+aid,"","交给"+r.name,sub,true):""),"",true);
  }
  function result(text,actor,key){
    const friend=info.village.friend;
    const own=actor===info.development.player;
    const line=!own&&key==="sow"?"种下啦！明早咱们一起去浇水吧。":
        !own&&key==="soup"?"锅底还剩最后一勺，留给你。明天去桥头补一袋麦种吧。":text;
    const response=own?"":info.residents[actor||friend]?.lines?.[key];
    dialog(own?"":actor||friend,response||line,answer("open:today","book","翻开镇长手帐")+answer("close","","再走一会儿","",true),"",true);
  }
  function speak(id){
    const v=info?.village,r=info?.residents[id];
    if(!r)return;
    if(id===v.friend && v.camp.points&&!v.camp.choice)return story();
    const req=v.requests[id], past=v.memories[id]?.at(-1);
    const line=req?.text||r.lines?.meet||past?.text||r.quote||("今天想"+r.profile.dream+"。");
    const yes=({rest:"歇一歇吧",job:"同意换班",quiet:"约好安静时间",venture:"看看出资和选址"})[req?.kind]||"记入计划";
    const options=req?answer("yes","book",yes)+answer("no","","过些日子再说","",true):
      answer("ask","","聊一会儿")+answer("open:people:"+id,"book","看看近况","",true);
    dialog(id,line,options,(req?minor("ask","聊点别的"):"")+minor("greet","打个招呼")+minor("open:people:"+id,"回忆与分工"),!req);
  }
  function syncModelSwitch(){
    const form=ui(".ask");
    if(!form||!info||form.dataset.sending)return;
    const control=form.elements.model, saving=!!form.dataset.saving;
    if(!saving)control.checked=info.village.dialogue_model===true;
    control.disabled=busy||saving;
    form.querySelector("button").disabled=saving;
    form.querySelector(".model-state").textContent=saving?"保存中":control.checked?"已开启":"已关闭";
  }
  async function changeModel(form){
    const enabled=form.elements.model.checked;
    form.dataset.saving="1";
    syncModelSwitch();
    try{
      const ok=await CafeUI.command("policy",{rule:"dialogue_model",enabled});
      if(!ok&&form.isConnected)hint("设置未保存，请确认开关状态。");
    }finally{
      delete form.dataset.saving;
      if(form.isConnected)syncModelSwitch();
    }
  }
  function ask(id,line){
    dialog(id,line||info.residents[id]?.lines?.ask||"镇长，今天想聊点什么？",`<form class="ask">
      <input type="text" autocomplete="off" aria-label="和居民说话" maxlength="320" placeholder="问问近况，或聊聊一起做过的事…" required>
      <button class="action" type="submit">说给你听</button>
      <div class="model-pref"><label><input type="checkbox" name="model" role="switch" aria-label="使用大模型" aria-describedby="town-model-tip">
        使用大模型<span class="model-state" aria-live="polite"></span></label>
        <small id="town-model-tip">本镇记住选择。开启后，宿主模型会收到你的消息、${info.residents[id]?.source==="pack"?"角色设定节选、":""}镇内近况和最近两条回忆。</small>
      </div></form>`,
      minor("quick:最近过得怎么样？","最近怎么样")+minor("quick:你还记得那天吗？","以前的事")+minor("speak:"+id,"返回"),true,true);
    const form=ui(".ask");
    form.elements.model.onchange=()=>void changeModel(form);
    syncModelSwitch();
    form.querySelector("[type=text]").focus();
  }
  async function send(text){
    const form=ui(".ask"),id=who,realm_id=info.realm_id;
    if(!form||!text.trim()||form.querySelector("button").disabled)return;
    const current=++serial,model=form.elements.model.checked;
    form.dataset.sending="1";
    const live=ui(".dialogue .line");
    for(const el of form.elements)el.disabled=true;
    live.textContent=model?"让我想一想……":"…";
    try{
      let result=await runAction("tycoon_dialogue",{realm_id,resident:id,text,model},false);
      const deadline=performance.now()+6200;
      while(result.ticket && current===serial && performance.now()<deadline){
        const ticket=result.ticket;
        await new Promise(resolve=>setTimeout(resolve,250));
        if(current!==serial)return;
        result=await runAction("tycoon_dialogue",{realm_id,resident:id,ticket},false);
      }
      if(current!==serial)return;
      if(!result.reply)throw new Error("这次没能连上，稍后再聊吧。");
      ask(id,result.reply);
      if(model&&!result.used_llm)ui("#town-model-tip").prepend("上一句由本地回复。");
      if(!busy)void CafeUI.command("talk",{resident:id});
    }catch(err){
      if(current===serial){
        live.textContent=err.message;
        for(const el of form.elements)el.disabled=false;
        delete form.dataset.sending;
        syncModelSwitch();
      }
    }
  }
  function photograph(){
    const map=el("world-canvas"),wrap=el("stage-wrap");
    if(!map.width||!map.clientWidth)return null;
    const scale=map.width/map.clientWidth,frame=document.createElement("canvas");
    frame.width=536;frame.height=244;
    const width=Math.min(wrap.clientWidth*.86*scale,map.width,840),height=width*frame.height/frame.width;
    let x=(wrap.scrollLeft+wrap.clientWidth/2-map.offsetLeft)*scale;
    let y=(wrap.scrollTop+wrap.clientHeight/2-map.offsetTop)*scale;
    const c=info.village.camp;
    if(c.points&&state.windowSpaceId===info.realm_id&&Math.abs(x/TILE-c.points.mayor[0])<6){
      x=(c.points.mayor[0]+.5)*TILE;
      y=tileTopY(state.snap.space,...c.points.friend)+spaceTopPad(state.snap.space);
    }
    const ctx=frame.getContext("2d");ctx.imageSmoothingEnabled=false;
    ctx.drawImage(map,Math.max(0,Math.min(map.width-width,x-width/2)),Math.max(0,Math.min(map.height-height,y-height/2-25)),width,height,0,0,frame.width,frame.height);
    return frame;
  }
  function drawBook(keep=false){
    const box=ui(".spread");
    const scroll=keep?[...box.querySelectorAll(".leaf,.book")].map(e=>e.scrollTop):[];
    box.innerHTML=TownLedger.draw(info,panel,{name,fmt,time,day,icon,minor,exit});
    drawnRevision=info.revision;
    paint(box);
    const snap=box.querySelector(".snap");
    if(snap&&photo)snap.getContext("2d").drawImage(photo,0,0,snap.width,snap.height);
    if(keep)box.querySelectorAll(".leaf,.book").forEach((e,k)=>e.scrollTop=scroll[k]||0);
  }
  function open(page="today",focus=""){
    if(!info)return;
    if(!panel)photo=photograph();
    const was=chat;
    serial++;
    chat=menu="";
    const keep=panel===page;
    panel=page;
    TownLedger.select(page,focus);
    drawBook(keep);
    sync();
    if(was)fit();
    if(focus && keep){
      const right=ui(".leaf+.leaf");right.scrollTop=0;
      if(root.clientWidth<=540)right.scrollIntoView({block:"nearest"});
    }
  }
  function pop(kind){
    if(menu===kind)return close();
    menu=kind;chat=panel="";
    const speed=kind==="speed",box=ui(".menu");
    box.removeAttribute("style");
    box.className="menu parch "+kind;
    const bgm=el("btn-town-bgm").getAttribute("aria-pressed")!=="false";
    box.innerHTML=speed?[0,1,3,8].map(n=>minor("rate:"+n,n?n+"×":"暂停",n===info.clock.speed)).join("")+
      "<div>"+minor("morning","歇到次日 06:00")+"</div><p>读手帐、谈话、选址时会暂时停表。</p>":
      minor("button:btn-town-bgm","配乐　"+(bgm?"开":"关"))+
      minor("button:btn-sound","音效　"+(state.soundEnabled?"开":"关"))+
      minor("button:btn-ingame-settings","游戏设置")+minor("button:btn-world-menu","世界管理")+
      minor("button:btn-dock-reopen","对话记录")+minor("button:btn-go-hub","返回主菜单");
    sync();
  }
  async function changeMode(){
    close();
    const was=state.uiMode;
    if(was==="roam"){
      setUiMode("play");
      const p=info.village.camp.points;
      ValleyPlan.view("business",p?{x:(p.mayor[0]+64)/2,y:48}:null);
    }else{
      setUiMode("roam");fit(true);
    }
  }
  function built(key){
    if(!info)return;
    hint(info.development.plans[key].name+"已选址。点工地安排人手，或亲自施工。",5200);
  }
  const headshot=id=>`<canvas data-art="portrait" data-resident="${esc(id)}" width="48" height="48"></canvas>`;
  function positionMenu(){
    const box=ui(".menu"),rect=root.getBoundingClientRect(),at=dispatchAt;
    const x=at?at.x-rect.left:rect.width/2,y=at?at.y-rect.top:rect.height-66;
    const left=Math.max(8,Math.min(rect.width-box.offsetWidth-8,x-box.offsetWidth/2));
    const above=y-box.offsetHeight-44;
    const top=above>=8?above:Math.max(8,Math.min(rect.height-box.offsetHeight-13,y+24));
    box.style.left=Math.round(left)+"px";
    box.style.top=Math.round(top)+"px";
  }
  const workArt={build:"hammer",wood:"lumber",stone:"rock",farm:"wheat",kitchen:"soup",garden:"wheat",
    mill:"wheat",bakery:"bread",sawmill:"lumber",furniture:"bench",haul:"boxes",depot:"boxes"};
  const workName=job=>({wood:"林场",stone:"采石场",garden:"营地小田",haul:"物资搬运",depot:"物资堆场"})[job]||
    info.development.plans[job==="build"?info.development.project.key:job]?.name;
  const workLabel=job=>job==="farm"?(info.development.workplaces.farm?.label||"照料麦田"):info.village.work[job];
  function dispatch(job,p,at){
    dispatchPoint=p||null;
    if(job==="resident")dispatchMenu(p.target_id,false,at);
    else dispatchMenu("",false,at,job);
    return true;
  }
  const dutyKey=(id,job,cancel=false)=>(cancel?"uninvite:":"invite:")+id+(job==="build"?"":":"+job);
  function dispatchMenu(id="",roster=false,at=null,job="build"){
    const d=info.development,p=d.project,plan=d.plans[p.key],r=info.residents[id];
    const build=job==="build",work=TownLabor.stepFor(job,dispatchPoint);
    const label=job==="farm"&&dispatchPoint?.bed?"照料麦田":workLabel(job);
    const placeName=job==="farm"&&dispatchPoint?.bed?(dispatchPoint.bed==="south"?"农舍南畦":"农舍北畦"):workName(job);
    const o=info.outdoors,depot=job==="depot";
    if(!r&&!depot&&!(build?plan:work))return hint("这里暂时没有可安排的工作。");
    const box=ui(".menu"),workers=d.site_workers;
    const focus=TownLabor.focusOf(dispatchPoint);
    const belongs=aid=>!focus||o.focus[aid]===focus;
    const crew=Object.keys(workers).filter(aid=>workers[aid].job===job&&belongs(aid));
    const blocked=work?.kind==="wait"?work.text:"";
    const unavailable=w=>w.block||(w.job&&w.job!==job?"已委派"+workLabel(w.job):blocked);
    if(at||menu!=="dispatch")dispatchAt=at;
    const line=(key,art,title,note="",disabled=false)=>`<button class="order" data-life="${esc(key)}" ${disabled?"disabled":""}>
      ${art}<span>${esc(title)}${note?"<small>"+esc(note)+"</small>":""}</span></button>`;
    const person=aid=>{
      const w=workers[aid],n=info.residents[aid].name;
      const reason=unavailable(w);
      if(w.job===job&&!belongs(aid))return line("",headshot(aid),n+"正在别处工作",w.status,true);
      return w.job===job?line(dutyKey(aid,job,true),headshot(aid),"取消"+n+"的委派",w.status):
        line(dutyKey(aid,job),headshot(aid),"请"+n+"来"+label,reason||w.status,!!reason);
    };
    const title=r?r.name:roster?"安排"+label+" · "+placeName:placeName;
    let details="",rows="",extras="";
    if(r){
      const w=workers[id];
      details=w.job?workName(w.job)+" · "+w.status:r.activity;
      if(w.job)rows+=line(dutyKey(id,w.job,true),icon(workArt[w.job]),"取消"+workLabel(w.job)+"委派","恢复原安排");
      else{
        if(plan)rows+=line("choose:"+id,icon("hammer"),"安排施工",w.block||plan.name+" · "+w.status,!!w.block);
        rows+=line("jobs:"+id,icon("map"),"安排工作",w.block||Object.keys(d.workplaces).map(workLabel).join(" · "),!!w.block);
      }
      rows+=line("speak:"+id,icon("flower"),"说说话");
      extras=minor("open:people:"+id,"镇民手帐")+minor("profile:"+id,"个人档案");
    }else if(depot){
      details="按 B 查看背包 · 每类可存 "+d.capacity+" 份";
      rows='<div class="stock">'+Object.keys(d.stock).map(k=>esc(d.goods[k])+" "+d.stock[k]).join("　")+'</div>';
      if(Object.keys(o.pack).length||o.heavy.item)rows+=line("unload:depot",icon("boxes"),"交给仓库");
      if(Object.keys(o.piles).length)rows+=line("worksite:haul",icon("truck"),"安排搬运","待搬 "+Object.keys(o.piles).length+" 堆");
      extras=minor("open:work","生产手帐");
    }else if(roster){
      details=build?"仅限本工程，完工后恢复原安排":"只做一次，完成后恢复原安排";
      rows=Object.keys(info.residents).map(person).join("");
      extras=minor("worksite:"+job,"返回"+placeName);
    }else{
      const residents=Object.keys(info.residents),available=residents.filter(aid=>!unavailable(workers[aid])&&(!workers[aid].job||belongs(aid)));
      const people=available.length===1&&!crew.length?available:residents;
      const active=d.mayor===job;
      const station=!build&&(d.recipes[job]||job==="kitchen")&&TownLabor.jobFor(dispatchPoint)===job
        ?TownLabor.describe(dispatchPoint):null;
      const local=station?.op==="start_work";
      let route;
      if(build){
        details="施工 "+p.progress+" / "+plan.work;
        const ready=p.delivered.wood===plan.wood&&p.delivered.stone===plan.stone;
        rows=`<div class="stock">${ready?"材料已齐":"已送达"}　木材 ${p.delivered.wood}/${plan.wood}　石料 ${p.delivered.stone}/${plan.stone}</div>`;
        route=ready?"去门前施工":"到点自动取料、卸料";
      }else{
        const recipe=d.recipes[job],bed=o?.beds[dispatchPoint?.bed||job];
        const item=recipe?.[2]||({farm:"grain",garden:"grain",kitchen:"meal",haul:work.item})[job]||job;
        details=job==="haul"?"待搬 "+Object.keys(o.piles).length+" 堆":d.goods[item]+"库存 "+d.stock[item]+" / "+d.capacity;
        if(bed)details="已播 "+bed.cells.filter(c=>["sown","wet"].includes(c.stage)).length+" / "+bed.cells.length+
          "　成熟 "+bed.cells.filter(c=>c.ripe&&c.ripe<=info.clock.minute).length+" 格";
        route=recipe?"取料 → 加工 → 交货":job==="kitchen"?"取麦 → 灶台 → 出餐台":bed?"接着照料这一畦":
          label+"后送到"+(d.built.warehouse?"仓库":"堆场");
        const batch=recipe?d.goods[recipe[0]]+" ×"+recipe[1]+" → "+d.goods[recipe[2]]+" ×"+recipe[3]:
          job==="kitchen"?"小麦 ×2 → 热饭 ×4":bed?"按整畦接手":d.goods[item]+" ×"+work.quantity;
        const notice=blocked&&station&&work.short?"镇民取料 · 仓库"+blocked:blocked;
        rows='<div class="stock">'+esc(active?(d.manual_step?.text||d.activity):notice||"只做一次 · "+batch)+'</div>';
      }
      if(people.length===1&&crew.length){
        const aid=crew[0];
        rows+='<div class="helper">'+headshot(aid)+'<span>'+esc(info.residents[aid].name)+
          '<small>'+esc(workers[aid].status)+'</small></span>'+minor(dutyKey(aid,job,true),"取消委派")+'</div>';
      }else if(people.length===1&&!blocked)rows+=person(people[0]);
      else if(people.length&&(!blocked||crew.length)){
        rows+=line("crew:"+job,icon("portrait",48),"安排"+label+"人手",crew.length?"已委派 "+crew.length+" 人":"选择一位镇民");
        for(const aid of crew)rows+='<div class="stock">'+esc(info.residents[aid].name+" · "+workers[aid].status)+'</div>';
      }
      if(active)rows+=line("stop",icon("boots"),"结束我的"+label);
      else if(local)rows+=line("operate",icon(workArt[job]),station.label,station.detail);
      else if(station?.op==="guide")rows+=line("route:"+station.params.key,icon("map"),station.label,station.detail);
      else if(!blocked)rows+=line("labor:"+job,icon(workArt[job]),(crew.length?"我也来":"我来")+label,route);
      else if(job==="kitchen"&&d.stock.grain<2)rows+=d.built.farm?
        line("worksite:farm",icon("wheat"),"去看麦田"):line("open:build:farm",icon("wheat"),"查看麦田农舍图纸");
      if(job==="haul"&&dispatchPoint?.use==="pile"&&o.piles[dispatchPoint.target_id]&&!o.piles[dispatchPoint.target_id].collect)
        rows+=line("collect",icon("truck"),"标记为待搬","有空的镇民会自动来取");
      if(o?.yards[job]&&dispatchPoint?.use===job&&(o.pack[job]||o.heavy.item===job))
        rows+=line("unload:"+job,icon("boxes"),"卸到中转场","留给镇民接运");
      extras=(!active&&!blocked?minor("auto:"+job,job==="farm"&&!d.crop?"自动种到收麦":"自动前往"):"")+minor("open:work:"+job,"生产手帐");
      if(state.uiMode==="play"&&state.windowSpaceId===info.realm_id&&d.built[job])
        extras+=minor("inspect:"+job,"查看室内");
    }
    if(o&&!r&&!roster&&(depot||o.yards[job]&&dispatchPoint?.use===job)){
      const cost=k=>Object.entries(o.costs[k]).map(([item,n])=>d.goods[item]+" ×"+n).join("　");
      if(o.yards[job]?.level===1)rows+=line("craft:"+job,icon("hammer"),"扩建"+placeName,cost("yard")+" · 集中转运");
      if(!o.cart)rows+=line("craft:cart",icon("truck"),"制作手推车",cost("cart")+" · 负重 32");
      if(o.tools===1)rows+=line("craft:tools",icon("hammer"),"改良工具",cost("tools")+" · 一次三格");
    }
    serial++;chat=panel="";menu="dispatch";
    box.className="menu parch dispatch";
    box.removeAttribute("style");
    box.innerHTML=exit+`<div class="order-head">${r?headshot(id):icon(workArt[job])}<span><b>${esc(title)}</b>
      <small>${esc(details)}</small></span></div>${rows}<div class="extras">${extras}</div>`;
    const main=box.querySelector('.order:not(:disabled):not([data-life^="uninvite:"]):not([data-life="stop"])');
    main?.classList.add("pine");
    paint(box);sync();positionMenu();
    (main||box.querySelector(".exit")).focus({preventScroll:true});
  }
  function positionWorkPins(){
    if(!pick?.field||state.windowSpaceId!==info.realm_id)return;
    const area=root.getBoundingClientRect(),stage=wrap.getBoundingClientRect();
    const menuBox=ui(".menu").getBoundingClientRect();
    for(const pin of ui(".job-pins").children){
      const p=canvasScrollPoint(el("world-canvas"),state.snap.space,+pin.dataset.x,+pin.dataset.y);
      const x=p.x+stage.left-area.left-wrap.scrollLeft,y=p.y+stage.top-area.top-wrap.scrollTop;
      const behind=y>menuBox.top-area.top&&x+48>menuBox.left-area.left&&x-48<menuBox.right-area.left;
      pin.hidden=x<39||x>area.width-39||y<49||y>area.height||behind;
      pin.style.left=Math.round(x)+"px";
      pin.style.top=Math.round(y)+"px";
    }
  }
  function chooseSite(id,field=false){
    const d=info.development,p=d.project,lot=p.lot;
    if((!field&&!lot)||!info.residents[id])return close();
    const name=info.residents[id].name,box=ui(".menu");
    const street=state.windowSpaceId===info.realm_id;
    pick={id,field,realm:info.realm_id,left:wrap.scrollLeft,top:wrap.scrollTop,zoom:state.zoom};
    menu="pick";panel=chat="";
    box.className="menu parch pick"+(field?" field-pick":"");
    box.removeAttribute("style");
    if(field){
      const jobs=Object.entries(d.workplaces);
      box.innerHTML=`<b>${esc(name)} · 选择地点，只做一次</b>`+minor("close","取消")+
        jobs.map(([job,s])=>answer(dutyKey(id,job),workArt[job],workName(job),
          s.kind==="wait"?s.text:workLabel(job))).join("");
      box.querySelectorAll(".answer").forEach((button,i)=>button.disabled=jobs[i][1].kind==="wait");
      const missing=["farm","kitchen"].filter(job=>!d.workplaces[job]);
      if(missing.length)box.insertAdjacentHTML("beforeend","<p>建好"+esc(missing.map(workName).join("、"))+"后可再安排"+
        missing.map(job=>job==="farm"?"种麦":"做饭").join("、")+"。</p>");
    }else{
      box.innerHTML=`<b>${esc(name)} · ${street?"点工地安排施工":"选择施工地点"}</b>`+
        answer("invite:"+id,"hammer",d.plans[p.key].name,"完工后恢复原安排")+minor("close","取消");
    }
    paint(box);sync();
    if(street&&field){
      const lots=TownRooms.map(state.snap).lots;
      const pins=ui(".job-pins");
      const points=Object.keys(d.workplaces).flatMap(job=>{
        const b=lots.get(d.built[job]?.space_id);
        const spot=d.workplaces[job].spot;
        const point=b?[b.x+(b.w-1)/2,b.y+(b.h-1)/2]:d.nodes[job]||(spot&&[spot.x,spot.y]);
        if(!point)return [];
        const [x,y]=point;
        const pin=document.createElement("button");
        pin.className="tag";
        Object.assign(pin.dataset,{x,y,life:dutyKey(id,job)});
        pin.textContent=workName(job);
        pin.disabled=d.workplaces[job].kind==="wait";
        pin.tabIndex=-1;
        pins.appendChild(pin);
        return b?[[b.x,b.y],[b.x+b.w-1,b.y+b.h-1]]:[point];
      });
      const xs=points.map(a=>a[0]),ys=points.map(a=>a[1]);
      const x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;
      const side=root.clientWidth>=950?box.offsetWidth+44:0,pad=side?32:box.offsetHeight+28;
      setZoom(Math.min(state.zoom,(wrap.clientWidth-32-side)/((w+4)*TILE),
        Math.max(100,wrap.clientHeight-pad-68)/((h+5)*TILE)),{manual:false});
      scrollToCell(x+w/2+side/(2*state.zoom*TILE),y+h/2+(pad-68)/(2*state.zoom*TILE),false);
      positionWorkPins();
    }else if(street)scrollToCell(lot.ext_x+(lot.ext_w-1)/2,lot.ext_y+(lot.ext_h-1)/2+1,false);
    (box.querySelector(".answer:not(:disabled)")||box.querySelector(".minor")).focus({preventScroll:true});
  }
  async function invite(id,enabled,job="build"){
    const d=info.development,key=job==="build"?d.project.key:job,worker=info.residents[id];
    if(!key||!worker)return close();
    const title=workName(job);
    const focus=enabled&&TownLabor.jobFor(dispatchPoint)===job?TownLabor.focusOf(dispatchPoint):"";
    if(!await CafeUI.command(job==="build"?"site_duty":"work_duty",{resident:id,facility:key,enabled,focus}))return;
    const status=info.development.site_workers?.[id]?.status;
    close();
    hint(enabled?worker.name+" → "+title+" · "+status+(info.clock.speed?"":" · 时间已暂停"):
      "已取消"+worker.name+"的"+workLabel(job)+"委派。",4400);
  }
  function workInteract(prompt){
    if(!info||prompt?.kind==="portal"||
        prompt?.kind==="entity"&&state.snap.entities.some(e=>e.entity_id===prompt.target_id&&e.traits?.portal))return false;
    const cue=workPrompt(prompt);
    if(!cue){
      const local=TownLabor.describe(prompt);
      if(!local)return false;
      TownLabor.press(local,false);
      return true;
    }
    if(cue[0]==="boost")void doAction("boost");
    else hudButton(...cue);
    return true;
  }
  function place(key){
    if(!info)return;
    if(key==="home"||key.startsWith("hut"))return open("people");
    if(info.development.workplaces?.[key])return dispatchMenu("",false,null,key);
    if(info.development.recipes[key])return open("work",key);
    if(key==="warehouse"||key==="market")return open("work","trade");
    if(key==="studio"||key==="hall")return open("build",key);
    CafeUI.manage(key);
  }
  async function doAction(value){
    if(!value||!info)return;
    if(resting)return;
    const [cmd,id,key]=value.split(":");
    if(cmd==="cycle"){cycleRoamPrompt();return;}
    if(cmd==="local")return useSpot(id);
    if(cmd==="bag"){close();return openInventoryPanel();}
    if(cmd==="drop")return TownLabor.drop();
    if(cmd==="operate"){
      const point=dispatchPoint;
      close();
      return TownLabor.walkTo(point);
    }
    if(cmd==="route"){
      close();
      if(state.uiMode!=="roam")setUiMode("roam");
      return TownLabor.guide(id);
    }
    if(cmd==="repose")return repose(id);
    if(cmd==="close")return close();
    if(cmd==="interact")return doAction(action);
    if(cmd==="direct")return TownLabor.press(TownLabor.describe(state.playerPrompt),false);
    if(cmd==="manageHere")return TownLabor.manage(state.playerPrompt);
    if(cmd==="done")return;
    if(cmd==="native")return el("btn-roam-interact").click();
    if(cmd==="worksite"||cmd==="crew")return dispatchMenu("",cmd==="crew",null,id);
    if(cmd==="choose"||cmd==="jobs")return chooseSite(id,cmd==="jobs");
    if(cmd==="inspect"){close();return TownRooms.control("inspect",info.development.built[id].space_id);}
    if(cmd==="open")return open(id,key);
    if(cmd==="options"||cmd==="speed")return pop(cmd);
    if(cmd==="button"){close();el(id)?.click();return;}
    if(cmd==="mode")return changeMode();
    if(cmd==="story")return story();
    if(cmd==="fireside")return fireside();
    if(cmd==="self"){self=id==="me";return story();}
    if(cmd==="speak")return speak(id);
    if(cmd==="tend")return tend();
    if(cmd==="ask")return ask(who);
    if(cmd==="quick")return send(id);
    if(busy)return;
    const call=CafeUI.command;
    if(cmd==="invite"||cmd==="uninvite")return invite(id,cmd==="invite",key);
    if(["craft","collect","unload"].includes(cmd)){
      const verb=cmd==="collect"?"collect":id==="depot"?"deposit":"unload";
      const target=cmd==="collect"?dispatchPoint?.target_id:id;
      if(await call(cmd==="craft"?"workshop":"cargo",{room:state.windowSpaceId,target,verb})){
        close();hint(info.development.history.at(-1)?.text,4400);
      }
      return;
    }
    if(cmd==="boost"){
      const job=info.development.mayor,room=state.windowSpaceId;
      while(roamSyncInFlight)await roamSyncInFlight;
      if(busy||!info||info.development.mayor!==job||state.windowSpaceId!==room||
          info.village.assisted===info.clock.minute||workPrompt(state.playerPrompt)?.[0]!=="boost")return;
      return call("assist",{facility:job});
    }
    if(cmd==="promise"){
      if(await call("fireside",{yes:id==="yes"})){
        close();
        hint(info.village.camp.sunset.answer,5200);
      }
      return;
    }
    if(cmd==="rate"||cmd==="morning"){
      if(await call(cmd==="rate"?"speed":"next_day",cmd==="rate"?{speed:Number(id)}:{})){
        close();if(cmd==="morning")open("today");
      }
      return;
    }
    if(cmd==="greet"){
      const id=who,greeting=info.residents[id]?.lines?.greet;
      if(await call("talk",{resident:id})){
        if(greeting)return ask(id,greeting);
        close();hint("把这次相遇记在了手帐里。");
      }
      return;
    }
    if(cmd==="yes"||cmd==="no"){
      const req=info.village.requests[who];
      if(req && await call("answer",{resident:who,key:req.key,yes:cmd==="yes"})){
        close();
        if(cmd==="yes" && !["rest","job","quiet"].includes(req.kind))open("build",req.key);
        else hint(cmd==="yes"?"已经安排好了。":"约好过些日子再谈。");
      }
      return;
    }
    if(cmd==="assist")return call("assist",{chore:info.village.camp.task?.key});
    if(cmd==="do"||cmd==="camp"||cmd==="handover"){
      const v=info.village;
      const manual=state.uiMode==="roam"&&cmd!=="handover";
      const success=cmd==="camp"?await call("camp",{choice:id,self_work:self,manual}):
        cmd==="handover"?await call("handover",{chore:v.camp.task.key,resident:id||""}):
        await call("tend",{chore:v.next_chore,resident:id||"",buy_seed:!v.camp.seed,manual});
      if(!success)return;
      close();
      if(id==="home")return open("build","hut");
      if(id==="trade")return open("work","trade");
      if(id==="skip")return hint("麦种留在了行囊里。手帐里随时可以安排农活。");
      if(!info.clock.speed)await call("speed",{speed:1});
      if(info.village.camp.task.actor===info.development.player&&!info.village.camp.task.manual&&state.uiMode==="roam")
        setUiMode("play");
      hint(info.village.camp.task.manual?"用 WASD 走到金色箭头旁，按 E 加快进度。":"走到工作点旁，按 E 搭把手。");
      return;
    }
    const focus=menu==="dispatch"&&TownLabor.jobFor(dispatchPoint)===id?TownLabor.focusOf(dispatchPoint):"";
    return TownLedger.act(info,value,{open,close,hint,speak,call,ui,changeMode,focus});
  }
  root.addEventListener("click",e=>{
    const b=e.target.closest("button[data-life]");
    if(b){e.preventDefault();void doAction(b.dataset.life);}
    else if(e.target===ui(".veil"))close();
  });
  root.addEventListener("submit",e=>{
    if(!e.target.matches(".ask"))return;
    e.preventDefault();
    void send(e.target.querySelector("[type=text]").value);
  });
  document.addEventListener("pointerdown",e=>{
    if(menu==="pick"&&(e.target===el("world-canvas")||e.target.closest("#willow-bend .job-pins")))return;
    if(menu && !e.target.closest("#willow-bend .menu,#willow-bend .heads"))close();
  },true);
  window.addEventListener("keydown",e=>{
    hideWorkTip();
    if(!info||state.view!=="world"||modal()||ValleyPlan.active()||e.ctrlKey||e.metaKey||e.altKey||e.isComposing)return;
    const key=e.key.toLowerCase();
    const field=e.target.closest?.("input,select,textarea,[contenteditable=true]");
    if(reading()){
      if(resting){e.preventDefault();e.stopImmediatePropagation();return;}
      if(["dispatch","pick"].includes(menu)&&["e","q","arrowup","arrowdown"].includes(key)){
        e.preventDefault();e.stopImmediatePropagation();
        const items=[...ui(".menu").querySelectorAll("button:not(:disabled):not(.exit)")];
        if(e.repeat||!items.length)return;
        const i=items.indexOf(document.activeElement);
        if(key==="e")items[i]?.click();
        else items[(i+items.length+(key==="arrowup"?-1:1))%items.length].focus();
        return;
      }
      if(chat&&!field&&chat!=="ask"){
        const box=ui(".dialogue"),choices=[...box.querySelectorAll(".answer:not(:disabled)")];
        const here=box.contains(document.activeElement)?document.activeElement.closest("button"):null;
        if(choices.length&&["arrowleft","arrowright","arrowup","arrowdown","q"].includes(key)){
          e.preventDefault();e.stopImmediatePropagation();
          const i=choices.indexOf(here),step=key==="arrowleft"||key==="arrowup"?-1:1;
          if(!e.repeat)choices[(i<0?0:(i+step+choices.length)%choices.length)].focus();
          return;
        }
        if((key==="e"||key==="enter")&&(here||chat==="rest"||chat==="object")){
          e.preventDefault();e.stopImmediatePropagation();
          if(!e.repeat)(here||choices[0])?.click();
          return;
        }
      }
      if(key==="escape" || (!field && key==="j"&&panel)){e.preventDefault();close();}
      else if(!field && ["w","a","s","d","e","q","arrowup","arrowdown","arrowleft","arrowright"].includes(key))e.preventDefault();
      e.stopImmediatePropagation();
      return;
    }
    if(field || state.dockOpen)return;
    if(info.outdoors&&state.uiMode==="roam"){
      if(key==="escape"&&TownLabor.interrupt()){e.preventDefault();e.stopImmediatePropagation();return;}
      const hot=key==="e"||e.code==="KeyE"||e.code==="Space";
      if(hot)refreshLocalRoamPrompt();
      const a=hot&&TownLabor.describe(state.playerPrompt);
      const boost=hot&&workPrompt(state.playerPrompt)?.[0]==="boost";
      if(a||boost||key==="f"||key==="g"||key==="h"){
        e.preventDefault();e.stopImmediatePropagation();
        if(!e.repeat&&!busy){
          if(key==="f")TownLabor.manage(state.playerPrompt);
          else if(key==="g")void TownLabor.drop();
          else if(key==="h")TownLabor.guide("depot");
          else TownLabor.press(boost?{op:"boost"}:a);
        }
        return;
      }
    }
    let run="";
    if(key==="j")run="open:today";
    else if(key==="escape" && !ui(".at").contains(e.target)){
      if(root.classList.contains("inspecting")){
        e.preventDefault();e.stopImmediatePropagation();
        if(!e.repeat)TownRooms.control(TownRooms.selection()?.current?"return":"unpin");
        return;
      }
      run="options";
    }
    else if(key==="e" && action && !["native","boost"].includes(action) && state.uiMode==="roam" && !ui(".prompt kbd").hidden)run=action;
    if(!run)return;
    e.preventDefault();e.stopImmediatePropagation();
    if(!e.repeat)void doAction(run);
  },true);
  window.addEventListener("keyup",e=>{
    if(e.code==="KeyE"||e.code==="Space"||e.key.toLowerCase()==="e")TownLabor.stop();
  },true);
  window.addEventListener("blur",()=>TownLabor.interrupt());
  window.addEventListener("resize",()=>{if(info)requestAnimationFrame(()=>{fit();if(menu==="dispatch")positionMenu();positionWorkPins();});});
  const wrap=document.getElementById("stage-wrap");
  wrap.addEventListener("scroll",positionWorkPins,{passive:true});
  // Keep the keyboard prompt tied to the mayor. A mouse user can also
  // discover what a distant plot, trunk or machine does before walking.
  let tipTimer=0;
  function hideWorkTip(){
    clearTimeout(tipTimer);
    ui(".work-tip").hidden=true;
  }
  wrap.addEventListener("scroll",hideWorkTip,{passive:true});
  wrap.addEventListener("mouseleave",hideWorkTip);
  wrap.addEventListener("pointermove",event=>{
    if(!info?.outdoors)return;
    hideWorkTip();
    if(event.target!==el("world-canvas")||event.buttons||event.pointerType!=="mouse"||state.uiMode!=="roam")return;
    tipTimer=setTimeout(()=>{
      if(!info?.outdoors||state.view!=="world"||state.uiMode!=="roam"||state.eyeMode||reading()||
         modal()||state.dockOpen||ValleyPlan.active()||ROAM_POS.moving||busy)return;
      const pos=canvasCellFromEvent(event);
      if(residentAt(pos))return;
      const p=TownLabor.atCell(pos),a=TownLabor.describe(p);
      if(!a||!a.op)return;
      const tip=ui(".work-tip"),box=root.getBoundingClientRect();
      const label=a.params.verb==="buy"?"走近后按 E 补种":a.label;
      tip.textContent="左键 "+label+((a.job||p.use==="depot")&&a.op!=="manage"&&a.params.verb!=="replant"?"　右键 安排":"");
      tip.hidden=false;
      const x=event.clientX-box.left,y=event.clientY-box.top;
      tip.style.left=Math.round(Math.max(6,Math.min(box.width-tip.offsetWidth-6,x+12)))+"px";
      tip.style.top=Math.round(y>tip.offsetHeight+68?y-tip.offsetHeight-12:y+18)+"px";
    },150);
  },{passive:true});
  function residentAt(pos){
    return state.snap.actors.filter(a=>info.residents[a.actor_id]&&a.space_id===state.windowSpaceId&&
      a.x===pos.x&&a.y>=pos.y&&a.y<=pos.y+1).sort((a,b)=>a.y-b.y)[0];
  }
  function workAt(pos){
    const d=info.development,lot=d.project.lot,sid=state.windowSpaceId;
    const direct=TownLabor.jobFor(TownLabor.atCell(pos));
    if(direct)return direct;
    if(sid!==info.realm_id){
      const room=state.snap.street_view?.rooms[sid];
      if(!d.workplaces[room?.kind])return;
      const fixture=room.fixtures.find(f=>[room.slots.station,room.slots.stove].includes(f.entity_id)&&
        pos.x>=f.x&&pos.x<f.x+f.footprint[0]&&pos.y>=f.y&&pos.y<f.y+f.footprint[1]);
      return fixture?room.kind:undefined;
    }
    if(lot&&pos.x>=lot.ext_x&&pos.x<lot.ext_x+lot.ext_w&&
      pos.y>=lot.ext_y&&pos.y<lot.ext_y+lot.ext_h)return "build";
    for(const job of ["wood","stone"]){
      const [x,y]=d.nodes[job];
      if(pos.x===x&&pos.y===y)return job;
    }
    const view=TownRooms.map(state.snap),choice=TownRooms.selection();
    for(const job of ["farm","kitchen",...Object.keys(d.recipes)]){
      const b=view?.lots.get(d.built[job]?.space_id);
      if(!b||pos.x<b.x||pos.x>=b.x+b.w||pos.y<b.y||pos.y>=b.y+b.h)continue;
      if(!pick&&(pos.x===b.door_x&&pos.y===b.door_y||choice?.focus===b||choice?.all))return;
      return job;
    }
  }
  let pressed=null;
  wrap.addEventListener("mousedown",event=>{
    hideWorkTip();
    pressed=null;
    if(!info||event.button!==0||state.eyeMode||ValleyPlan.active()||event.target!==el("world-canvas"))return;
    if(reading()&&!pick)return event.stopImmediatePropagation();
    const pos=canvasCellFromEvent(event);
    const actor=residentAt(pos);
    const job=workAt(pos);
    const spot=TownLabor.atCell(pos);
    if(pick||actor||job||spot)pressed={x:event.clientX,y:event.clientY,id:actor?.actor_id||"",job,spot};
    else return;
    event.stopImmediatePropagation();
  },true);
  wrap.addEventListener("click",event=>{
    if(!info||ValleyPlan.active()||event.target!==el("world-canvas"))return;
    if(reading()&&!pick)return event.stopImmediatePropagation();
    const p=pressed;pressed=null;
    if(!p||Math.hypot(event.clientX-p.x,event.clientY-p.y)>6)return;
    event.stopImmediatePropagation();
    if(pick){
      const job=workAt(canvasCellFromEvent(event));
      dispatchPoint=p.spot||null;
      if(job&&(job!=="build")===pick.field&&!busy){
        const step=TownLabor.stepFor(job,p.spot);
        if(step?.kind==="wait")hint(step.text);
        else void invite(pick.id,true,job);
      }else hint(pick.field?"点工作地点或下方的名称。":"点脚手架或下方的工地名称。");
      return;
    }
    if(p.id&&info.village.friend===p.id&&info.village.camp.points&&!info.village.camp.choice)return story();
    if(p.spot&&!p.id&&state.uiMode==="roam")return TownLabor.walkTo(p.spot);
    if(p.spot&&!p.id)return TownLabor.manage(p.spot,p);
    dispatchPoint=null;
    dispatchMenu(p.id,false,p,p.id?"build":p.job);
  },true);
  wrap.addEventListener("contextmenu",event=>{
    if(!info?.outdoors||reading()||state.eyeMode||ValleyPlan.active()||event.target!==el("world-canvas"))return;
    const pos=canvasCellFromEvent(event),spot=TownLabor.atCell(pos);
    const job=workAt(pos);
    if(!spot&&!job)return;
    event.preventDefault();event.stopImmediatePropagation();
    const at={x:event.clientX,y:event.clientY};
    if(spot)TownLabor.manage(spot,at);else dispatch(job,null,at);
  },true);
  return {update,leave,frame,reading,cameraOffset,thresholdZoom,markers,touch,restPose:()=>resting,speak,open,built,intro,place,hint,
    choosingSite:()=>!!pick,workInteract,dispatch,boost:()=>doAction("boost")};
})();
