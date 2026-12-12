/* Decisions are saved in the town. This modal keeps only unsubmitted edits. */
window.TownCouncil=(()=>{
  const entries={
    cafe:["街角咖啡","咖啡馆","09:00–15:00","每杯 25 G，备料 16 G。安排一人值早班，其余居民是最初的客人。"],
    arcade:["街机之夜","游戏厅","15:00–21:00","每局 20 G，耗材 13 G。白天可以做外贸，下午留人维护机台。"],
    kitchen:["热饭上桌","小镇食堂","按需供餐","2 份小麦做 4 份饭，每份 4 G。镇长或居民都能掌勺。"],
    hut:["安家计划","林间木屋","新增 2 床","为本地人或角色管理中的同伴安家。招募时要准备一份工作和首班工资。"],
    trade:["第一笔外贸","路边货车","06:00–21:00","无需建造。每种货每天一单，4 木材收 100 G，4 石料收 120 G。"]
  };
  const fmt=n=>Number(n).toLocaleString("zh-CN");
  const routes=Object.keys(entries);
  function open(info){
    const d=info?.development;
    if(!d)return;
    const c=d.council||{}, rid=info.realm_id;
    let picked=c.priority||"";
    const heading=Object.keys(c.first||{}).length?"镇民会议 · 下一项镇务":"首次镇民会议";
    showModal(heading,`<section id="tc-meeting">
      <div class="tc-intro"><b>大家想先做什么？</b><span>镇库 ${fmt(info.accounts.treasury)} G　木 ${d.stock.wood}　石 ${d.stock.stone}　麦 ${d.stock.grain}</span></div>
      <div class="tc-choices" role="group" aria-label="发展方向">${routes.map(k=>{
        const p=d.plans[k],done=k!=="hut"&&(d.built[k]||info.plans[k]?.level);
        return `<button data-agenda="${k}" type="button" aria-pressed="false"><canvas width="80" height="64" aria-hidden="true"></canvas>
         <b>${entries[k][1]}</b><span>${done?"已落成":p?fmt(p.build)+" G":"无需建设"}</span></button>`;
      }).join("")}</div>
      <div id="tc-decision" aria-live="polite"></div>
      <label id="tc-option" hidden><input type="checkbox" id="tc-ship">竣工后镇长顺路送 4 木材　<span>到货 +100 G</span></label>
      <div class="tc-foot"><small>表决不会扣钱。选址确认后才付建设费，随时可以再议。</small>
      <button class="px-btn primary" id="tc-vote" type="button" disabled>选一项议案</button></div>
      </section>`,[{label:"返回地图",onClick:closeModal}]);
    const box=el("tc-meeting"), ship=el("tc-ship"), vote=el("tc-vote");
    function voice(key){
      const p=info.plans[key],r=info.residents;
      if(p && p.supporters.length){
        const a=p.supporters[0];
        return `<div class="tc-voice"><b>${esc(r[a].name)}</b> ${esc(p.petition.voices[a])}
          ${p.supporters.length>1?" · 还有 "+(p.supporters.length-1)+" 人支持":""}</div>`;
      }
      const other=Object.values(r).find(a=>a.profile?.job===key);
      if(other)return `<div class="tc-voice"><b>${esc(other.name)}</b> ${esc(other.profile.dream)}</div>`;
      return `<div class="tc-voice"><b>镇务建议</b> ${esc(({kitchen:"忙了一上午，能在广场边吃碗热饭就好了。",hut:"空出两张床，下一位新邻居就有了住处。",trade:"路口来了收货的车，卖点木料就能添一笔公款。"})[key]||"建好店铺，邀请新居民来镇上工作。")}</div>`;
    }
    function render(){
      for(const b of box.querySelectorAll("[data-agenda]"))b.setAttribute("aria-pressed",String(picked===b.dataset.agenda));
      if(!picked){
        el("tc-decision").innerHTML=routes.slice(0,2).map(voice).join("");
        return;
      }
      const [name,,time,text]=entries[picked], plan=d.plans[picked];
      const built=picked!=="hut" && !!(d.built[picked]||info.plans[picked]?.level);
      const placing=!!(plan&&!built&&!d.project.key);
      const canShip=!!(plan&&!built&&(!d.project.key||d.project.key===picked)&&
        d.stock.wood>=(d.project.key?0:plan.wood)+4&&!d.sold.includes("wood")&&state.uiMode!=="roam");
      el("tc-option").hidden=!canShip;
      ship.checked=canShip&&picked===c.shipment;
      const cost=placing?`木 ${plan.wood}　石 ${plan.stone}　施工 ${plan.work} 分钟`:"";
      el("tc-decision").innerHTML=`<div class="tc-detail"><strong>${name}</strong><span>${time}</span><span>${cost}</span></div>
        <p>${text}</p>${voice(picked)}`;
      vote.textContent=placing && info.accounts.treasury>=plan.build && info.plans[picked]?.petition.status!=="deferred" ? "通过并选址" : "设为当前目标";
      vote.disabled=false;
    }
    for(const b of box.querySelectorAll("[data-agenda]")){
      const key=b.dataset.agenda;
      ValleyArt.thumbnail(b.querySelector("canvas"),key==="trade"?"market":key);
      b.onclick=()=>{picked=key;render()};
    }
    render();
    vote.onclick=async()=>{
      if(!picked||CafeUI.current()?.realm_id!==rid)return;
      const priority=picked;
      vote.disabled=true;
      try{
        if(!await CafeUI.command("priority",{priority,shipment:ship.checked})||!box.isConnected)return;
        closeModal();
        TownGuide.show();
        const next=TownGuide.task(CafeUI.current(),state.uiMode==="roam");
        if(next.cmd==="site/"+priority){
          TownRooms.control("unpin");
          return ValleyPlan.begin(priority,true);
        }
        toast("接下来 · "+next.title);
      }finally{vote.disabled=false}
    };
  }
  function cook(info){
    const rows=Object.entries(info.residents).filter(([id])=>!info.development.roles[id]&&!Object.values(info.plans).some(p=>p.worker===id));
    showModal("食堂 · 选厨师",`<div id="tc-cooks"><p>07:00–13:00 按实际工作时长发薪。每批用 2 份小麦，做 4 份热饭。</p>
      ${rows.map(([id,r])=>`<div class="cf-row"><b>${esc(r.name)}</b><span>${esc(r.talent||"居民")}　${r.wage} G/时</span>
        <button type="button" class="px-btn" data-cook="${esc(id)}">任命</button></div>`).join("")||"暂无空闲居民，可以调岗或招募。"}</div>`,
      [{label:"岗位与住房",onClick:()=>TownWorks.open(info,"staff")},{label:"返回地图",onClick:closeModal}]);
    el("tc-cooks").onclick=async e=>{
      const b=e.target.closest("[data-cook]");
      if(!b)return;
      if(await CafeUI.command("duties",{facility:"kitchen",resident:b.dataset.cook}))closeModal();
    };
  }
  return {open,cook};
})();
