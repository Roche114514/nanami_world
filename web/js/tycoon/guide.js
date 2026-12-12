/* A first shift built from live town facts. No parallel quest ledger, timer or payments. */
window.TownGuide = (() => {
  const byId=id=>document.getElementById(id);
  const card=byId("tg-task");
  const starts={
    wilderness:{name:"荒地拓荒",image:"camp",text:"带着 6 木材和 2 石料，从一顶帐篷开始。先学会采集和建设。",steps:["备料","木屋","外贸","开店"]},
    settlement:{name:"移民聚落",image:"home",text:"四位居民已入住。开店、供餐、建房或外贸，由你决定第一件镇务。",steps:["议事","建设","分工","收获"]},
    grown:{name:"成熟小镇",image:"cafe",text:"两家店已有负责人。先送一笔出口订单，再看居民到店消费。",steps:["外贸","接客","查账"]},
  };
  const storageKey=rid=>"nanami.town.guide."+rid;
  let info=null, busy=false, collapsed=false, signature="";
  const choice=(label,cmd,secondary=false)=>
    '<button type="button" class="px-btn '+(secondary?"":"primary")+'" data-tg="'+esc(cmd)+'">'+esc(label)+'</button>';
  const time=n=>String(n).padStart(2,"0")+":00";

  function intro(key) {
    const root=byId("tg-intro"), launch=starts[key];
    root.hidden=!launch;
    if(!launch)return;
    root.innerHTML='<canvas width="80" height="64" aria-hidden="true"></canvas><div><b>'+
      launch.steps.join("　›　")+'</b><div>'+launch.text+'</div></div>';
    ValleyArt.thumbnail(root.querySelector("canvas"),launch.image);
  }

  function lobby() {
    const towns=(state.snap?.spaces||[]).filter(p=>p.tycoon_mode==="town"&&!p.parent_space_id);
    const create=()=>CafeUI.create();
    if(!towns.length)return create();
    showModal("经营小镇",'<div id="tg-saves"><b>继续经营</b>'+
      towns.map((t,i)=>'<button type="button" class="px-btn" data-town-index="'+i+'"><span>'+esc(t.name)+
        '</span><small>'+t.child_count+' 栋建筑　进入 ›</small></button>').join("")+'</div>',
      [{label:"返回",onClick:closeModal},{label:"新建小镇",cls:"primary",onClick:create}]);
    byId("tg-saves").onclick=async event=>{
      const row=event.target.closest("[data-town-index]");
      if(!row)return;
      const t=towns[Number(row.dataset.townIndex)];
      closeModal();
      window.MenuBoxes?.openPanel("");
      state.uiMode="play";
      await enterWorld(t.space_id);
      if(state.snap?.space.space_id===t.space_id)requestAnimationFrame(()=>ValleyPlan.view("opening"));
    };
  }

  function task(t,roam) {
    const d=t.development, p=d.project, active=d.tasks[d.player], job=d.mayor||active?.job;
    const c=d.council||{}, route=c.priority || (t.plans.arcade?.level&&!t.plans.cafe.level?"arcade":"cafe");
    const solo=d.start==="wilderness"&&!c.priority, grown=d.start==="grown"&&route==="cafe";
    const stock=d.stock, minute=t.clock.minute%1440, speed=t.clock.speed;
    const hut=d.huts.length>0, paths={
      kitchen:["选址","建成","做饭","供餐"],trade:["备货","送货","到账"],hut:["选址","建成","入住"],
      arcade:["选址","建成","任命","开局"],cafe:["选址","建成","任命","营业"]};
    const steps=!grown&&c.priority?paths[route]:starts[d.start].steps;
    const next=(index,title,text,label,cmd,done=false)=>({index,title,text,label,cmd,done,steps});
    const work=(i,title,text,key,label)=>next(i,title,text,label+(speed?"":" · 继续 3×"),"work/"+key);
    const waiting=(i,title,text,menu="sites")=>{
      if(!speed)return next(i,title,"时间已暂停。"+text,"继续 3×","speed/3");
      if(speed<8)return next(i,title,text,"加速至 8×","speed/8");
      return next(i,title,text,menu==="cafe"?"看店铺":"看进度","menu/"+menu);
    };
    const collect=(i,key,count,why)=>{
      const item=d.goods[key];
      return work(i,"再收集 "+count+" 份"+item,why+"现有 "+stock[key]+" 份。"+
        (roam?"走到黄框旁，再跟着提示送回物资。":"镇长自动采集，每趟最多带回 4 份。"),key,key==="wood"?"镇长伐木":"镇长采石");
    };
    const delivery=(i,reason="")=>{
      const available=k=>!d.sold.includes(k) && stock[k]>=d.contracts[k][0] &&
        (k==="wood"||k==="stone"||d.built.market);
      const key=[d.export,"wood","stone","grain","meal"].find(available);
      if(minute<360 || minute>=1260 || !key && d.sold.includes("wood") && d.sold.includes("stone"))
        return waiting(i,"等下一批订单","交货时间为 06:00–21:00。同一种物资每天可交一单。","trade");
      if(!key){
        const k=d.sold.includes("wood")?"stone":"wood";
        return collect(i,k,d.contracts[k][0]-stock[k],reason+"先备齐外贸货物。");
      }
      const [qty,price]=d.contracts[key], item=d.goods[key];
      const order=qty+" 份"+item+"换 "+price+" G";
      if(d.export!==key)return next(i,"换一笔可交付的订单",reason+order+"，选择后再派镇长送货。","选"+item+"订单","order/"+key);
      return work(i,"交付第一笔外贸订单",reason+order+"。"+
        (d.built.market?"取货后送到贸易站。":"营地旁的货车也能收货。"),"trade","镇长送货");
    };
    const site=(i,key)=>{
      const spec=d.plans[key];
      if(t.accounts.treasury<spec.build)return delivery(i,"建设费还差 "+(spec.build-t.accounts.treasury)+" G。");
      for(const k of ["wood","stone"])if(stock[k]<spec[k])return collect(i,k,spec[k]-stock[k],spec.name+"需要 "+spec[k]+" 份"+d.goods[k]+"。");
      return next(i,"给"+spec.name+"选址","木 "+spec.wood+" · 石 "+spec.stone+" · "+spec.build+" G。可用推荐地块，点确认后才付费。","去选址","site/"+key);
    };
    const projectStep=solo?(p.key==="hut"?1:3):grown?0:1;
    const progress=()=>{
      const spec=d.plans[p.key];
      return "木 "+p.delivered.wood+"/"+spec.wood+"　石 "+p.delivered.stone+"/"+spec.stone+
        "　施工 "+p.progress+"/"+spec.work;
    };
    // Count materials already on the road before suggesting a new job.
    if(p.key && (!job || job==="build" && !active?.item)){
      const spec=d.plans[p.key];
      for(const k of ["wood","stone"]){
        const inTransit=Object.values(d.tasks).reduce((sum,t)=>sum+(t.phase==="carry"&&t.item===k?t.quantity:0),0);
        const need=spec[k]-p.delivered[k]-stock[k]-inTransit;
        if(need>0)return collect(projectStep,k,need,spec.name+"缺少建材。");
      }
    }
    if(job){
      const i=p.key?projectStep:solo&&hut?(d.orders?3:2):0;
      const title=d.activity||d.jobs[job];
      const stateLine=p.key?progress():job==="trade"?"货物送到后自动入账。":"木材 "+stock.wood+"　石料 "+stock.stone;
      if(job==="trade" && !active?.item && !active?.order && (stock[d.export]<d.contracts[d.export][0] || d.sold.includes(d.export)
          || minute<360 || minute>=1260))return delivery(i);
      if(!speed)return waiting(i,title,stateLine);
      if(roam&&d.manual)return next(i,title,"靠近黄框停留，工作点变化后跟随新提示。按 E 进出门。","改为自动走路","auto");
      return waiting(i,title,stateLine,job==="trade"?"trade":"sites");
    }
    if(p.key){
      const spec=d.plans[p.key];
      return work(projectStep,"建造"+spec.name,progress()+"。先运料，再施工。","build","镇长施工");
    }
    if(solo&&!hut&&!t.plans.cafe.level){
      const need=d.plans.hut.wood+(d.orders?0:d.contracts.wood[0]);
      if(stock.wood<need)return collect(0,"wood",need-stock.wood,"建木屋用 6 份"+(d.orders?"。":"，还要留 4 份出口。"));
      return site(1,"hut");
    }
    if((solo||grown)&&!d.orders)return delivery(solo?2:0);
    if(d.start==="settlement" && d.council && !c.priority)
      return {...next(0,"镇长，今天先办哪件事？","镇民们带来了五份提案。选好方向后还可以改主意。","召开镇民会议","meeting"),meeting:true};
    const i=solo?3:grown?1:2;
    const people=Object.keys(t.residents);
    const recruit=(title,text)=>{
      if(t.accounts.treasury<18)return delivery(i,"先备好首班工资。");
      if(people.length>=d.beds)return site(i,"hut");
      return next(i,title,text,"住房与招募","menu/hire");
    };
    if(route==="trade"){
      if(!d.orders)return delivery(0);
      if(!d.built.market)return {...site(1,"market"),more:"外贸已到账，建贸易站可出口食品。"};
      return next(2,"贸易站开张了","累计出口 "+d.orders+" 单。6 份小麦换 250 G，6 份热饭换 400 G。","安排外贸","menu/trade",true);
    }
    if(route==="hut"){
      if(!hut)return site(0,"hut");
      if(!c.first?.welcome)return recruit("邀请新邻居","新木屋多了两张床。可以招募本地人或角色管理中的伙伴。");
      return next(2,"欢迎新邻居","现有 "+people.length+" 人入住。去看看新邻居的愿望和住处。","查看住户","menu/home",true);
    }
    if(route==="kitchen"){
      if(!d.built.kitchen)return site(0,"kitchen");
      if(!people.length)return recruit("邀请邻居来吃饭","安排第一位居民入住，工作领薪后就能在食堂吃饭。");
      if(d.meals)return next(3,"第一顿热饭","已供应 "+d.meals+" 份热饭。每两份小麦可做四份饭，接下来让农舍补给食堂。","查看日报","report",true);
      if(!stock.meal && !Object.values(d.tasks).some(t=>t.phase==="cook"||t.item==="meal")){
        if(stock.grain<2)return d.built.farm?work(2,"补充小麦","收获后再安排食堂烹饪。","farm","镇长务农"):site(2,"farm");
        if(!d.goal.meal)return next(2,"恢复备餐","把热饭库存目标改为 4 份以上。","调整生产","menu/food");
        if(!Object.values(d.roles).includes("kitchen"))
          return {...work(2,"谁来掌勺？","领取 2 份小麦，做 4 份热饭。也可让一位居民担任厨师。","kitchen","镇长做饭"),extra:["选厨师","cook"]};
      }
      return waiting(3,"等邻居来吃饭","现有 "+stock.meal+" 份热饭。居民饿了会来就餐，每餐 4 G。","food");
    }
    const shop=t.plans[route], label=shop.name || "咖啡馆", jobName=shop.job || "咖啡师";
    if(!people.length)return recruit("迎接新居民","选好人选、床位和岗位，再点「招募并入住」。开店需要店员和顾客。");
    if(!shop.level){
      if(shop.petition.status==="deferred")return next(0,"恢复"+label+"提案","先在提案中点「恢复提案」，再选址开工。","看提案","menu/"+route);
      return site(solo?3:0,route);
    }
    if(!shop.worker){
      const available=people.some(id=>!d.roles[id] && !Object.values(t.plans).some(p=>p.worker===id));
      if(available)return next(i,"任命一位"+jobName,"在"+label+"的名单里点「任命」。店员会按班次到岗。","选"+jobName,"menu/"+route);
      if(people.length<d.beds && (t.accounts.treasury>=24 || people.length<2))
        return recruit("招募"+jobName,"现有居民都有工作。分配空床后点「招募并入住」。");
      if(Object.keys(d.roles).length)
        return next(i,"给"+label+"调一名店员","把一位居民改为「自由接活」并点「调岗」，再到店里任命。","调整岗位","menu/staff");
      return recruit("招募"+jobName,"先给店员分配床位，再点「招募并入住」。");
    }
    if(people.length<2)return recruit("再邀请一位顾客","店员需要其他居民到店消费。给新人安排一个空床位。");
    if(!shop.served && !shop.last_served){
      const step=grown?1:3, opening=shop.opens*60;
      if(!shop.stock && t.accounts.treasury<shop.cost)return delivery(step,"备料需 "+shop.cost+" G。");
      const title=minute<opening?"等"+label+"开门":minute>=opening+360?"等明早开店":label+" · "+shop.status;
      let text=time(shop.opens)+"–"+time(shop.opens+6)+" 营业。居民会在开门前备料，店员到岗后自动接单和收款。";
      if(!shop.stock && minute>=opening && !shop.queue.length)
        text="今天的备料时段已过。明天 "+time(shop.opens-3)+" 起，空闲居民会帮忙备料。留够 "+shop.cost+" G 做一份。";
      else if(!people.some(id=>id!==shop.worker && t.residents[id].wallet>=shop.price))
        text="每单 "+shop.price+" G。居民要先靠工作赚钱，等工资到账后才有钱来店里消费。";
      return waiting(step,title,text,route);
    }
    return next(steps.length-1,label+"开张了", (shop.served?"今天已接待 "+shop.served+" 单。":"昨天已顺利接单。")+
      "看日报里的收入和工资，再安排种麦和供餐。","查看日报","report",true);
  }

  function visibility(snap,room,planning) {
    if(!info || collapsed || state.view!=="world" || info.realm_id!==snap?.tycoon?.realm_id || planning || state.eyeMode) {
      card.hidden=true;
      return;
    }
    const d=info.development;
    const working=d.mayor || d.tasks[d.player];
    card.hidden=state.uiMode==="roam" ? !working : !!(room?.focus || room?.all);
  }

  function showCard(expanded) {
    collapsed=!expanded;
    if(info) {
      try { localStorage.setItem(storageKey(info.realm_id),collapsed?"hide":"show"); } catch {}
      update(info,busy);
    }
  }

  function leave() {
    info=null;
    signature="";
    card.hidden=true;
    byId("cf-guide").hidden=true;
  }

  function stepsHtml(t) {
    return '<div class="tg-steps">'+t.steps.map((label,i)=>'<span class="'+
      (t.done||i<t.index?"done":i===t.index?"here":"")+'">'+esc(label)+'</span>').join("")+'</div>';
  }

  function controls(t,step){
    const d=t.development, minute=t.clock.minute%1440;
    const midWork=!!(d.mayor||d.tasks[d.player]);
    const showSkip=!step.meeting && !(midWork&&d.manual) &&
      (midWork || step.cmd.startsWith("speed/") || step.cmd.startsWith("menu/")&&step.index===3&&!step.done);
    const side=!step.meeting&&!midWork&&!d.project.key && d.stock.wood>=4 && !d.sold?.includes("wood")
      && minute>=360&&minute<1250 && state.uiMode==="play" && (showSkip||step.done);
    const quick=step.meeting ? '<div class="tg-quick">'+["cafe","arcade","kitchen"]
        .map(k=>choice(d.plans[k].name,"site/"+k,true)).join("")+'</div>' : "";
    const follow=step.done&&t.outings?choice(t.outings.plan.event?"查看活动":"下一步","journal/"+(t.outings.plan.event?"calendar":"chapter"),true):"";
    return quick+'<footer>'+choice(step.label,step.cmd)+
      (step.extra?choice(...step.extra,true):choice(step.done?"新议案":"看路线",step.done?"meeting":"open",true))+'</footer>'+
      (showSkip||side||follow?'<div class="tg-quick">'+follow+(showSkip?choice("推进至下一件事","advance",true):"")+
        (side?choice("送木材 +100 G","shipment",true):"")+'</div>':"");
  }

  function update(t,locked) {
    if(t?.village || !starts[t?.development?.start])return leave();
    if(t.realm_id!==info?.realm_id){
      collapsed=false;
      try { collapsed=localStorage.getItem(storageKey(t.realm_id))==="hide"; } catch {}
      signature="";
    }
    info=t;
    busy=locked;
    const guide=byId("cf-guide");
    guide.hidden=false;
    const step=task(t,state.uiMode==="roam");
    const html='<header><span>镇长指引</span><small>'+esc(starts[t.development.start].name)+'</small>'+
      '<button type="button" data-tg="hide" title="收起，可从顶部经营指引打开" aria-label="收起镇长指引">−</button></header>'+
      (step.meeting?"":stepsHtml(step))+'<strong>'+esc(step.title)+'</strong><p>'+esc((step.more||"")+step.text)+'</p>'+
      controls(t,step);
    if(signature!==html){
      signature=html;
      card.innerHTML=html;
      const here=byId("tg-current");
      if(here&&here.isConnected&&here.dataset.town===t.realm_id)
        here.innerHTML=stepsHtml(step)+'<b>'+esc(step.title)+'</b><p>'+esc(step.text)+'</p>'+choice(step.label,step.cmd);
    }
    for(const b of document.querySelectorAll("#tg-task .px-btn, #tg-current .primary"))b.disabled=locked;
    visibility(state.snap,window.TownRooms?.selection(),window.ValleyPlan?.active());
  }

  function open() {
    if(!info)return;
    if(collapsed)showCard(true);
    const step=task(info,state.uiMode==="roam");
    const links=[
      ["sites","建设","按 R 转向，门前留一格能走的空地即可。铺路能加快通勤和运料。"],
      ["staff","岗位与住房","安排床位和生产岗位。店员在各自店里任命。"],
      ["food","生产","先建农舍种麦，再建食堂。按库存目标循环生产。"],
      ["trade","外贸","06:00–21:00 交货。每种货物每天一单，送达才收钱。"],
      ["cafe","咖啡馆","09:00 开门。查看店员、库存、排队和损失原因。"],
      ["arcade","游戏厅","15:00 开门。居民有需求、有余额时才会消费。"],
    ];
    showModal("经营指引 · "+starts[info.development.start].name,
      '<div id="tg-help"><div id="tg-current" data-town="'+esc(info.realm_id)+'">'+stepsHtml(step)+
      '<b>'+esc(step.title)+'</b><p>'+esc(step.text)+'</p>'+choice(step.label,step.cmd)+'</div>'+
      '<div class="cf-row">'+choice("镇民会议 · 改选方向","meeting",true)+choice("推进至下一件事","advance",true)+
      (info.outings?choice("本周心愿","journal/chapter",true)+choice("活动日历","journal/calendar",true):"")+'</div>'+
      '<div class="tg-links">'+links.map(([k,name,tip])=>'<button type="button" data-tg="menu/'+k+
      '"><b>'+name+'　›</b><span>'+tip+'</span></button>').join("")+'</div>'+
      '<p>顶栏控制暂停和倍速。观察时，镇长会自动走到任务点。漫游用 WASD 移动，按 E 互动，按 Q 切换目标。观察时点屋顶可以查看或装修。</p></div>',
      [{label:"收起地图指引",onClick:()=>{showCard(false);closeModal();}},
       {label:"返回地图",cls:"primary",onClick:closeModal}]);
    byId("tg-help").onclick=onClick;
    byId("tg-current").querySelector(".primary").disabled=busy;
  }

  async function onClick(event) {
    const b=event.target.closest("[data-tg]");
    if(!info||!b)return;
    const [op,key]=b.dataset.tg.split("/");
    if(op==="hide")return showCard(false);
    if(op==="open")return open();
    if(busy)return;
    if(op==="meeting")return TownCouncil.open(info);
    if(op==="journal")return TownJournal.open(info,key);
    if(op==="cook")return TownCouncil.cook(info);
    closeModal();
    if(op==="advance"){
      const prev=info.development.council?.serial;
      if(await CafeUI.command("advance",{})){
        const last=info.development.council?.stories.at(-1);
        toast(last?.id>prev?last.text:"已暂停，看看下一步安排");
      }
      return;
    }
    if(op==="shipment"){
      if(await CafeUI.command("shipment",{facility:"wood"}) && !info.clock.speed)
        await CafeUI.command("speed",{speed:3});
      return;
    }
    if(op==="work")return TownWorks.start(key);
    if(op==="auto")return setUiMode("play");
    if(op==="speed")return CafeUI.command("speed",{speed:Number(key)});
    if(op==="order")return CafeUI.command("production",{facility:"",item:key});
    if(op==="site"){
      TownRooms.control("unpin");
      return ValleyPlan.begin(key,true);
    }
    if(op==="report"){
      const k=info.development.council?.priority || "cafe";
      return CafeUI.report(info.plans[k]?.served||info.today.meals||!info.last?info.today.day:info.last.day);
    }
    if(op==="menu"){
      if(["sites","staff","food","trade"].includes(key))return TownWorks.open(info,key);
      return CafeUI.manage(key);
    }
  }

  byId("btn-mm-town").onclick=lobby;
  card.onclick=onClick;
  return {intro,update,open,visibility,leave,show:()=>showCard(true),task};
})();
