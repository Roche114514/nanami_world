/* A journal of completed, persisted events. The calendar never credits forecast sales. */
window.TownJournal = (() => {
  const dayName=n=>"周"+"一二三四五六日"[n-1];
  const toTime=n=>[Math.floor(n/60)%24,n%60].map(x=>String(x).padStart(2,"0")).join(":");
  function chapter(info){
    const d=info.development, f=d.council.first, out=info.outings;
    const paths=["cafe","arcade"].filter(k=>info.plans[k].level);
    if(d.built.kitchen)paths.push("kitchen");
    if(d.orders)paths.push("trade");
    const newcomers=f.welcome, home=d.beds>Object.keys(info.residents).length;
    const wants=Object.values(info.residents).some(p=>p.profile?.fulfilled);
    const staffed=Object.values(out.choices).some(c=>c.ready);
    if(info.village){
      const c=info.village.camp, members=Object.keys(info.residents).length;
      const sales=f["retail:bakery"]||f["retail:furniture"]||d.meals||info.arts?.shows||
        info.arts?.streams||Object.keys(f).some(k=>k.startsWith("sale:"));
      return [
        ["落脚的地方","在营地安顿下来，或接手已有的聚落。",!c.points||!!c.choice,"today"],
        ["一起过日子","向同行者问好，或回应一位邻居的便笺。",Object.values(info.residents).some(p=>p.greeted)||
          Object.keys(info.village.replies).length||c.sunset?.answer,"people"],
        ["第一座屋顶","找一块喜欢的地，和邻居们建成一座新建筑。",Object.keys(f).some(k=>k.startsWith("built:")),"sites"],
        ["货车出发","把富余的材料或成品送到邻镇。",d.orders,"trade"],
        ["新邻居",home?"请一位新邻居入住。":"先盖木屋，再给新邻居留一张床。",members>(c.points?(info.village.friend?1:0):4),home?"hire":"sites"],
        ["街上的生意","卖出热饭、面包、家具，或办一场演出、直播。",sales,"work"],
        ["心愿落地","帮一位邻居完成心愿，或开一间合伙小店。",wants||Object.keys(info.village.firms).length,"people"]
      ];
    }
    return [
      ["镇长上任","选好第一份议案，完成建设，或亲自送出一单货。",paths.length||d.huts.length,"meeting"],
      ["听见心愿","翻开镇民手册，帮一位居民做成想做的事。",wants,"people"],
      ["搬家日",home?"安排一张空床，邀请新邻居。":"盖一间木屋，为新邻居腾出床位。",newcomers,home?"home":"sites"],
      ["第二条街","开店、供餐、外贸，至少做成其中两项。",paths.length>=2,"sites"],
      ["餐桌上的麦穗","用农舍补给食堂，卖出一份热饭。",d.built.farm&&d.meals,"food"],
      ["周末来客","周末或活动日接待第一位远方的客人。",f.visitors,staffed?"calendar":"sites"],
      ["热闹的节日","为小镇办一场活动，留下节日回忆。",f.festival,staffed?"calendar":"sites"]
    ];
  }
  function rows(items, log=false){
    return items.slice().reverse().map(r=>`<li><time>${log?"第 "+r.day+" 天　":""}${toTime(r.minute)}</time>
      <span>${r.first?'<b>首次</b> ':""}${esc(r.text)}</span></li>`).join("");
  }
  function arrivals(info){
    const out=info.outings, visits=info.today.tourism;
    const places=Object.entries({bakery:"面包房",furniture:"家具铺",cafe:"咖啡馆",arcade:"游戏厅",kitchen:"食堂"}).filter(([k])=>
      k in out.forecast && (!info.village||info.plans[k]?.level||info.development.built[k])).map(([k,n])=>n+" "+out.forecast[k]);
    const forecast=places.length?"今日预计到店　"+places.join("　"):"面包房和家具铺周末有客人来。也能请人吃饭、听演出。";
    return `${forecast}
      <br>已抵达 ${visits.arrived} 位　消费 ${visits.served} 位　游客收入 ${visits.income} G
      ${Object.values(out.visitors).map(g=>`<div>${esc(g.name)} · ${esc(g.activity)} · 还可花 ${g.remaining} G</div>`).join("")}`;
  }
  function stamp(info,tab){
    const out=info.outings;
    return JSON.stringify(tab==="calendar"?
      [info.today.day,out.earliest,out.plan,Object.values(out.choices).map(v=>v.ready)]:
      [info.today.day,info.development.council.serial]);
  }
  function update(info){
    const page=el("tj-page");
    if(!page||page.dataset.realm!==info.realm_id||el("modal-mask").classList.contains("hidden"))return;
    const tab=page.dataset.tab;
    if(page.dataset.stamp!==stamp(info,tab)){
      const old=el("tj-day")?.value, scroll=el("modal-body").scrollTop;
      open(info,tab);
      const select=el("tj-day");
      if(old&&select&&[...select.options].some(o=>o.value===old))select.value=old;
      el("modal-body").scrollTop=scroll;
    }else if(tab==="calendar"){
      const box=page.querySelector(".tj-current"), text=arrivals(info);
      if(box.innerHTML!==text)box.innerHTML=text;
    }
  }
  function open(info= CafeUI.current(),tab="calendar"){
    const out=info?.outings;
    if(!out)return;
    const c=info.development.council, steps=chapter(info), selected=out.plan;
    const titles={calendar:"活动日历",chapter:"第一周",log:"大事记"};
    const sheet=`<div id="tj-page"><div class="tj-top"><strong>第 ${out.year} 年 · ${out.season}　${dayName(out.weekday)}</strong>
      <span>${out.theme}</span></div>
      <div class="tj-tabs">${Object.entries(titles).map(([id,label])=>`<button class="px-btn" data-journal="${id}" aria-pressed="${tab===id}">${label}</button>`).join("")}</div>`;
    let body="";
    if(tab==="calendar"){
      const day=info.today.day;
      const days=out.days.filter(d=>d.day>=out.earliest);
      const locked=!!out.current && out.earliest>day;
      body=`<section class="tj-strip">${out.days.map(d=>{
        const show=selected.day===d.day;
        return `<div class="${d.day===day?"today":""} ${show?"booked":""}">
          <small>${d.season} · ${dayName(d.weekday)}</small><b>${d.day}</b>
          <span>${show?"活动":d.weekday>5?"游客":d.day===day?"今天":"·"}</span></div>`;
      }).join("")}</section>
      <div class="tj-current">${arrivals(info)}</div>
      ${selected.event?`<div class="tj-plan"><b>第 ${selected.day} 天 · ${out.choices[selected.event].name}</b>
        ${locked?"正在举办":'<button type="button" class="px-btn" data-outing="">撤销邀请</button>'}</div>
        <p>${selected.event==="supper"?"提前做好热饭。12:20 起，游客陆续来食堂品尝。":
          info.village&&selected.event==="fair"?"备好现货。面包房 10:13 起、家具铺 14:00 起陆续到客，咖啡馆和游戏厅也会迎来访客。":
          "留够备料费，安排空闲居民备货。咖啡馆 10:55、游戏厅 16:55 起陆续到客。"}</p>`:
      `<div class="tj-plan"><label>邀请邻镇居民
       <select id="tj-day" class="px-sel">${days.map(d=>`<option value="${d.day}">第 ${d.day} 天 · ${d.season} ${dayName(d.weekday)}${d.weekday>5?"（周末）":""}</option>`).join("")}</select></label>
       <small>每隔 7 天一次，活动日 06:00 前可撤销</small></div>
       <div class="tj-events">${Object.entries(out.choices).map(([k,e])=>`<button type="button" data-outing="${k}" ${e.ready?"":"disabled"}>
        <b>${e.name}</b><span>${e.text}</span><em>${e.ready?"发出邀请 ›":e.requires==="kitchen"?"需要食堂":e.requires?"需游戏厅在岗人员":"先开一家店"}</em></button>`).join("")}</div>`}
      <small>一季 7 天。${info.village?"春季开放日每间工坊多来一位客人。面包 6 G、木椅 28 G，游客亲自到店购买。演后观众也会去吃热饭或买面包。":
        "春季开放日、夏季挑战赛、秋季尝鲜会、冬季周末咖啡馆各多吸引一位游客，每店每天最多 6 位。雨雪周末，游客更喜欢咖啡馆。"}收入按实际交付计算。</small>`;
    }else if(tab==="chapter"){
      body=`<p>完成了 ${steps.filter(a=>a[2]).length} / ${steps.length} 个愿望。可以自由调整顺序，过了第一周也能继续。</p>
        <div class="tj-steps">${steps.map(([name,text,done,to],i)=>`<button type="button" data-go="${to}" class="${done?"done":""}">
        <b>${done?"✓ ":i+1+"　"}${name}</b><span>${text}</span><strong>›</strong></button>`).join("")}</div>`;
    }else{
      body=`<p>${Object.keys(c.first).length} 个第一次　·　${Object.keys(info.residents).length} 位居民</p>
        <ul class="tj-news">${rows(c.milestones,true)||"这里将记下开业、新邻居、友谊和节日。"}</ul>`;
    }
    showModal("小镇手帐",sheet+body+"</div>",[
      {label:"财政日报",onClick:()=>CafeUI.report()},
      info.village?{label:"镇长手帐",onClick:()=>{closeModal();TownLife.open();}}:
        {label:"镇民会议",onClick:()=>TownCouncil.open(CafeUI.current())},
      {label:"返回地图",cls:"primary",onClick:closeModal}]);
    const page=document.getElementById("tj-page");
    Object.assign(page.dataset,{tab,realm:info.realm_id,stamp:stamp(info,tab)});
    page.onclick=async e=>{
      const btn=e.target.closest("button");
      if(!btn||btn.disabled)return;
      const {journal,outing,go}=btn.dataset, current=CafeUI.current();
      if(current?.realm_id!==info.realm_id)return;
      if(journal)return open(current,journal);
      if(go==="calendar")return open(current);
      if(go && current.village && ["today","work","people"].includes(go)){closeModal();return TownLife.open(go);}
      if(go==="people")return TownProfiles.list(current);
      if(go==="meeting")return TownCouncil.open(current);
      if(go)return CafeUI.manage(go);
      if(outing!==undefined){
        const day=Number(document.getElementById("tj-day")?.value);
        btn.disabled=true;
        const ok=await CafeUI.command("outing",{event:outing,...(outing?{day}:{})});
        if(ok)toast(outing?"已送出邀请，记得提前准备。":"已撤销邀请");
        if(page.isConnected)open(CafeUI.current());
      }
    };
  }
  function digest(r){
    const travel=r.tourism;
    return `<div class="tj-digest">
      <section><h4>街坊消息</h4><ul class="tj-news">${rows((r.news||[]).slice(-5))||"暂时没有新消息"}</ul></section>
      <section><h4>${travel?.event||"来访与建议"}</h4>${travel?.arrived?`<p>${travel.arrived} 位来访，${travel.served} 位消费 · ${travel.income} G（已计入各项收入）</p>`:""}
      ${(r.advice||[]).map(t=>`<p>${esc(t)}</p>`).join("")||"生产平稳。看看居民的新愿望吧。"}</section></div>`;
  }
  return {open,update,digest,chapter};
})();
