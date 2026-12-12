/* Evening shifts share the same simulation clock as the stores. */
window.TownFestival=(()=>{
  const el=id=>document.getElementById("tf-"+id);
  const action=(key,text,disabled=false)=>`<button class="px-btn" type="button" data-arts="${key}" ${disabled?"disabled":""}>${text}</button>`;
  const members=(info,ids)=>ids.map(id=>esc(info.residents[id]?.name||"已离镇")).join("、");
  const title=(a,p)=>a.kinds[p.kind]+"《"+esc(p.title)+"》";
  const door=(info,k)=>`<button type="button" class="px-btn primary" data-build="${k}">给${info.development.plans[k].name}选址</button>`;
  function open(info=CafeUI.current()){
    if(!info?.arts)return;
    const a=info.arts,p=a.programme, b=a.band, d=info.development;
    const team=a.available, owner=a.cargo.owner, assigned=owner||b.members?.[0];
    const options=team.map(id=>{
      const r=info.residents[id];
      return `<option value="${esc(id)}">${esc(r.name)} · ${esc(r.profile.hobby)} · 精力 ${r.energy}</option>`;
    }).join("");
    const stage=(key,text)=>`<div class="tf-building"><canvas width="80" height="64" data-room="${key}" aria-hidden="true"></canvas>
      <div><b>${d.plans[key].name}</b> · ${d.built[key]?"已建成":d.plans[key].build+" G"}<br><small>${text}</small>
      ${d.built[key]?"":door(info,key)}</div></div>`;
    const form=`<div class="tf-programme"><b>第 ${a.earliest} 天　17:00 集合 · 每晚一项</b>
      <div class="tf-input"><label>负责人<select class="px-inp" id="tf-first">${options}</select></label>
        <label>搭档<select class="px-inp" id="tf-other"><option value="">独自参加</option>${options}</select></label></div>
      <label>作品名　<input id="tf-title" class="px-inp" maxlength="18" placeholder="可留空，由居民取名"></label>
      <div class="cf-row">${action("stream","预约直播",!team.length)}${action("practice","组队排练",team.length<2)}
        ${action("concert","预售演出",!d.built.hall||!b.members)}
        ${action("merch",owner?"继续交货":"制作徽章",!team.length||!a.demand)}</div>
      <small>17:30 直播 60 分钟或双人排练 45 分钟。19:00 由已排练的乐队演出，最多 ${a.seats} 张票，每张 ${a.ticket} G。晚班店员无法参加，按实际出勤付薪。</small>
      <small>${owner?"在途货物由 "+members(info,[owner])+" 继续配送。": "负责人可独自用 1 木做 1 枚徽章，每趟最多 4 枚，送到买家手上可得 "+a.price+" G / 枚。"}</small></div>`;
    const html=`<div id="tf-main" data-realm="${esc(info.realm_id)}" data-id="${p.id||""}">
      <div class="tf-score"><b>粉丝 ${a.fans}</b>直播 ${a.streams} 次　演出 ${a.shows} 场　待交徽章 ${a.demand} 枚　累计收入 ${a.earnings} G</div>
      <div class="tf-grid">${stage("studio","直播、排练、制作周边") }${stage("hall","乐队演出、现场验票")}</div>
      ${b.members?`<div class="tf-band">乐队　${members(info,b.members)} · 默契 ${b.practice} / 8　《${esc(b.title)}》</div>`:""}
      ${p.kind?`<div class="tf-programme"><b>第 ${p.day} 天　${title(a,p)}</b>
        <span>${members(info,p.members)}</span><div id="tf-status"></div>
        <div class="cf-row">${action("run","按 8× 观看") }${action("step","推进至下一件事")}
          ${action("cancel",p.tickets.length?"取消演出并退款":p.started?"结束本场":"撤销排期")}</div>
        <small>${p.kind==="concert"?"预售款由票务方暂存，完成演出才结算入场者票款。":p.kind==="stream"?"直播满 15 分钟后中断，按实际时长结算。":p.kind==="merch"?"如中断，货物保留在负责人手里。":"完成合练会获得默契。默契和粉丝影响预售数量。"}</small>
        </div>`:d.built.studio?form:"<small>先建创作工坊，让镇民在下班后一起创作。首场演出还需要双人排练和剧场。</small>"}
      ${a.history.length?`<div id="tf-history"><b>作品与场次</b>${a.history.slice().reverse().map(row=>
        `<details><summary>第 ${row.day} 天 · ${title(a,row)}　${esc(row.result)}　${row.amount} G</summary>
        ${members(info,row.members)}　${row.minutes} 分钟　${row.viewers?"观看 "+row.viewers+" 人　":""}粉丝 +${row.fans}　订单 +${row.orders}
        ${row.receipt?"　流水 #"+row.receipt:""}
        ${row.tickets.map(t=>`<div>票号 ${esc(t.id)}　${t.status} ${t.amount} G · 流水 #${t.receipt_final}</div>`).join("")}</details>`).join("")}</div>`:""}</div>`;
    showModal("文娱中心",html,[{label:"建设与生产",onClick:()=>CafeUI.manage("sites")},
      {label:"活动日历",onClick:()=>TownJournal.open(CafeUI.current())},
      {label:"返回地图",cls:"primary",onClick:closeModal}]);
    const panel=el("main");
    for(const canvas of panel.querySelectorAll("canvas"))ValleyArt.thumbnail(canvas,canvas.dataset.room);
    if(el("first")&&assigned&&team.includes(assigned))el("first").value=assigned;
    if(el("other")&&team.includes(b.members?.[1]))el("other").value=b.members[1];
    panel.onclick=async e=>{
      const btn=e.target.closest("button");
      if(!btn||btn.disabled||panel.dataset.working)return;
      if(btn.dataset.build){closeModal();TownRooms.control("unpin");return ValleyPlan.begin(btn.dataset.build,true);}
      const event=btn.dataset.arts;
      if(event==="run"){closeModal();return CafeUI.command("speed",{speed:8});}
      const left=el("first")?.value, right=el("other")?.value;
      const m=event==="merch"?[owner||left]:[left,right].filter(Boolean);
      if(event==="practice"&&m.length<2)return toast("选一位搭档一起排练。",true);
      if(["practice","stream"].includes(event)&&left===right)return toast("请选两位不同的居民。",true);
      panel.dataset.working="1";
      try{
        const ok=await (event==="step"?CafeUI.command("advance",{}):
          CafeUI.command("programme",{event,...(event==="cancel"?{}:{members:m,title:el("title").value.trim()})}));
        if(ok&&panel.isConnected)open(CafeUI.current());
      }finally{delete panel.dataset.working;}
    };
    update(info);
  }
  function update(info){
    const panel=el("main");
    if(!panel||panel.dataset.realm!==info.realm_id||panel.dataset.working||document.getElementById("modal-mask").classList.contains("hidden"))return;
    const p=info.arts.programme;
    if(panel.dataset.id!==(p.id||""))return open(info);
    if(!p.kind)return;
    const tickets=p.tickets.length;
    el("status").innerHTML=`<div>${esc(p.status)}　${p.minutes} 分钟　${p.viewers?"观看 "+p.viewers+" 人":""}</div>
      ${tickets?`预售 ${tickets} / ${info.arts.seats} · 入场 ${p.tickets.filter(t=>t.status==="入场").length} · 暂存 ${tickets*info.arts.ticket} G`:""}
      ${p.kind==="stream"&&p.viewers?`<p>观众留言　${["今晚的主题真有趣！","能出个纪念徽章吗？","想看下一场合作！"][Math.floor(p.minutes/10)%3]}</p>`:""}`;
  }
  return {open,update};
})();
