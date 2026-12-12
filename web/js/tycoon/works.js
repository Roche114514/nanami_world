/* Town work orders. The server owns inventory, schedules, and arrivals. */
window.TownWorks = (() => {
  const sections = {sites:"建设", staff:"岗位", food:"生产", trade:"外贸"};
  const tabs = {farm:"food", kitchen:"food", warehouse:"food", market:"trade"};
  const tips = {hut:"新增两张床", farm:"播种与收麦", warehouse:"各类上限升至 80", kitchen:"居民到店用餐",
    market:"解锁食品订单", cafe:"咖啡师与柜台", arcade:"娱乐与社交",
    studio:"直播、排练和周边", hall:"售票演出 · 先建工坊排练"};
  const button = (op,key,label,off=false,cls="") =>
    `<button type="button" class="px-btn ${cls}" data-work="${op}" data-key="${esc(key)}" ${off?"disabled":""}>${label}</button>`;
  const pairs = (obj,fn) => Object.entries(obj).map(([k,v])=>fn(k,v)).join("");
  const time = t => `第 ${Math.floor(t/1440)+1} 天 ${String(Math.floor(t/60)%24).padStart(2,"0")}:${String(t%60).padStart(2,"0")}`;
  let current;
  function summary(info) {
    const d=info.development,p=d.project,s=d.plans[p.key];
    const target=d.target;
    const where=target && d.manual && (d.mayor || d.tasks[d.player]) ?
      ` · ${target.space_id===info.realm_id?"户外":Object.values(d.built).find(b=>b.space_id===target.space_id)?d.plans[target.space_id.slice(info.realm_id.length+1)].name:"室内"} (${target.x}, ${target.y})` : "";
    const progress=s?`${s.name}　木 ${p.delivered.wood}/${s.wood}　石 ${p.delivered.stone}/${s.stone}　施工 ${p.progress}/${s.work}`:"";
    const next=!Object.keys(info.residents).length?"先采木，留够建材后交付订单。营地可接纳一位同伴。" :
      !d.built.farm?"建一座麦田农舍，为食堂生产小麦。":!d.built.kitchen?"建食堂，让居民下班后能吃上热饭。":
      !d.built.market?"建贸易站，出售多余的小麦与热饭。":"按库存调整产量，给居民留出食物。";
    return `<div class="tw-stock">${pairs(d.goods,(k,n)=>`<span class="${d.stock[k]<2?"tw-low":""}">${n} <b>${d.stock[k]}</b></span>`)}
      <span>入住 ${Object.keys(info.residents).length} / ${d.beds}</span><span>${info.accounts.treasury} G</span></div>
      <div>${progress||next}</div><small>${time(info.clock.minute)}　${info.clock.speed?info.clock.speed+"×":"已暂停"}　镇长 · ${esc(d.activity)}${where}</small>`;
  }

  function content(info,tab) {
    const d=info.development,p=d.project;
    if (tab==="sites") {
      if(p.key) {
        const spec=d.plans[p.key];
        const shortage=["wood","stone"].map(k=>{
          const need=spec[k]-p.delivered[k]-d.stock[k]-Object.values(d.tasks).reduce((n,t)=>n+(t.phase==="carry"&&t.item===k?t.quantity:0),0);
          return need>0?d.goods[k]+"还缺 "+need:"";
        }).filter(Boolean);
        return `<div class="tw-notice"><h3>${spec.name} · 施工中</h3>
          <progress value="${p.progress+p.delivered.wood+p.delivered.stone}" max="${spec.work+spec.wood+spec.stone}"></progress>
          <div>${shortage.join("，")||"领料、运输和现场施工都需要时间。"}</div>
          <div class="cf-row">${button("do","build","镇长参与施工",false,"primary")}${button("tab","staff","安排施工员")}</div>
          </div><small>镇长可以中途切换工作，随身建材会先送回仓库。工程完工后可以继续选址。</small>`;
      }
      return `<div class="tw-grid">${pairs(d.plans,(key,s)=>{
        if (d.built[key] || info.plans[key]?.level) return "";
        const shop=!!info.plans[key];
        return `<div><canvas data-house="${key}" width="80" height="64"></canvas><span><b>${s.name}</b> · ${s.build} G
        <small>${tips[key]}<br>木 ${s.wood}　石 ${s.stone}　${s.work} 分钟</small></span>
        ${button(shop?"shop":"site",key,shop?"提案":"选址",!shop&&info.accounts.treasury<s.build)}</div>`;
      })}</div><small>确认地块时付建设费。材料分批从仓库搬运，备齐后开工。木屋可重复建设。</small>`;
    }
    if(tab==="staff") {
      return `<small>生产班次 07:00–13:00，按工作和运输时间计薪。请在上班前调薪，商店任命在各店管理。</small>
        ${pairs(info.residents,(aid,r)=>{
          const shop=Object.values(info.plans).find(p=>p.worker===aid);
          return `<div class="tw-staff" data-aid="${esc(aid)}"><b>${esc(r.name)} <small>满意 ${d.satisfaction[aid]}</small></b>
          ${shop?`<span>${shop.job}</span>`:`<select class="px-sel" aria-label="生产岗位"><option value="">自由接活</option>
            ${pairs(d.jobs,(k,n)=>`<option value="${k}" ${d.roles[aid]===k?"selected":""}>${n}</option>`)}</select>
            ${button("duties",aid,"调岗")}`}
          <input class="px-inp" aria-label="时薪" type="number" min="${r.source==="pack"?4:3}" max="10" value="${r.wage}"> G/时
          ${button("wage",aid,"调薪")}</div>`;
        }) || "<div>还没有居民。为新居民预留床位和首班工资即可招募。</div>"}
        <div class="cf-row">${button("housing","","住房与招募",false,"primary")}</div>`;
    }
    if(tab==="food") {
      return `<div class="tw-notice">${d.built.warehouse?"物资仓库":"营地货堆"} · 每类可存 ${d.capacity} 份　${d.warnings.join("　")}
        <div>麦田 · ${!d.built.farm?"待建设":d.crop?d.ready?"还有 "+d.ready+" 分钟成熟":"可以收割":"等待播种"}　食堂 · ${d.built.kitchen?"累计供餐 "+d.meals+" 份":"待建设"}</div></div>
        ${pairs(d.goal,(k,n)=>`<div class="cf-row"><b>${d.goods[k]}库存目标</b>
          <input id="tw-${k}" type="number" min="0" max="60" class="px-inp" value="${n}">${button("goal",k,"保存")}
          ${button("do",k==="meal"?"kitchen":"farm",k==="meal"?"镇长做饭":"镇长务农",!d.built[k==="meal"?"kitchen":"farm"])}</div>`)}
        <small>目标为 0 时停止新批次。小麦两小时成熟，每次最多收 8 份。2 份小麦做 4 份热饭，居民到食堂支付 4 G。饥饿只影响满意度。</small>`;
    }
    return `<small>每日 06:00–21:00 收货，每种订单限一次。选定品类后由送货员或镇长从仓库提货并送达。超时退回。</small>
      ${pairs(d.contracts,(k,[qty,price])=>{
        const done=d.sold.includes(k),lock=["meal","grain"].includes(k)&&!d.built.market;
        return `<div class="tw-staff"><b>${d.goods[k]} × ${qty}</b><span>+${price} G</span>
        ${button("order",k,done?"已交付":lock?"需贸易站":k===d.export?"已选定":"选定订单",done||lock||k===d.export)}
        ${k===d.export&&!done?button("do","trade","镇长送货",d.stock[k]<qty,"primary"):""}</div>`;
      })}<div>今日出口 ${info.today.exports} G　累计交付 ${d.orders} 单</div>`;
  }

  function update(info,busy) {
    current=info;
    const root=el("tw-panel"),d=info.development;
    if(!d || !root || root.dataset.realm!==info.realm_id || el("modal-mask").classList.contains("hidden")) return;
    root.disabled=busy;
    const tab=root.dataset.tab;
    el("tw-info").innerHTML=summary(info);
    el("tw-log").textContent=d.history.slice(-2).map(h=>time(h.minute)+"　"+h.text).join("\n");
    const signature=JSON.stringify([tab,d.changes,d.roles,d.export,d.goal,Object.values(info.residents).map(r=>r.wage),
      info.clock.speed,!!d.mayor,!!d.tasks[d.player],d.ready,info.today.exports,d.sold,info.accounts.treasury]);
    if(signature===root.dataset.signature) return;
    if(root.contains(document.activeElement) && document.activeElement.matches("input,select")) return;
    root.dataset.signature=signature;
    el("tw-body").innerHTML=content(info,tab);
    for(const canvas of root.querySelectorAll("[data-house]")) ValleyArt.thumbnail(canvas,canvas.dataset.house);
    el("tw-quick").innerHTML=button("do","wood","镇长伐木")+button("do","stone","采石")+
      (d.mayor||d.tasks[d.player]?button("do","","停工"):"")+
      button("speed",info.clock.speed?"0":"3",info.clock.speed?"暂停":"继续 3×")+
      button("speed","8","8×")+button("mode","",state.uiMode==="roam"?"切回俯瞰":"切到漫游");
  }

  function open(info,key="sites") {
    const tab=tabs[key]||key;
    showModal("镇长手册",`<div id="cf-panel"><fieldset id="tw-panel" data-realm="${esc(info.realm_id)}" data-tab="${tab}">
      <div id="tw-info"></div><div class="cf-row" id="tw-quick"></div>
      <div class="tw-tabs">${pairs(sections,(k,title)=>button("tab",k,title,false,k===tab?"primary":""))}</div>
      <div id="tw-body"></div><small id="tw-log"></small></fieldset></div>`,
      [{label:"镇长办公室",onClick:()=>CafeUI.manage()},{label:"返回地图",cls:"primary",onClick:closeModal}]);
    el("modal-card").classList.add("cf-modal");
    el("tw-panel").onclick=async e=>{
      const b=e.target.closest("[data-work]");
      if(!b)return;
      const {work,key}=b.dataset;
      if(work==="tab")return open(current,key);
      if(work==="site")return ValleyPlan.begin(key);
      if(work==="shop")return CafeUI.manage(key);
      if(work==="housing")return CafeUI.manage("home");
      if(work==="mode"){closeModal();setUiMode(state.uiMode==="roam"?"play":"roam");return;}
      if(work==="speed")return CafeUI.command("speed",{speed:Number(key)});
      if(work==="order")return CafeUI.command("production",{facility:"",item:key});
      if(work==="goal")return CafeUI.command("production",{facility:"",item:key,goal:Number(el("tw-"+key).value)});
      if(work==="duties")return CafeUI.command("duties",{facility:b.parentNode.querySelector("select").value,resident:key});
      if(work==="wage")return CafeUI.command("wage",{facility:"",resident:key,amount:Number(b.parentNode.querySelector("input").value)});
      if(work==="do")return start(key);
    };
    update(info,false);
  }
  async function start(key) {
    const manual=state.uiMode==="roam";
    if(!await CafeUI.command("mayor",{facility:key,manual}))return;
    if(!current.clock.speed && key) await CafeUI.command("speed",{speed:3});
    closeModal();
    if(key)toast(manual?"沿黄框提示靠近目标，停留即可工作":"镇长已出发，可在建设与生产中查看进度");
  }
  function mode(manual) {
    const d=current?.development;
    if(d && (d.mayor || d.tasks[d.player]) && manual!==d.manual)
      void CafeUI.command("mayor",{facility:d.mayor,manual});
  }
  return {open,update,start,mode,tabs};
})();
