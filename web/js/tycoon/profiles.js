/* Town-only preferences. Job assignments and contracts still go through the staffing UI. */
window.TownProfiles=(()=>{
  const jobs={
    mill:["磨坊主","磨出一批面粉","将新麦送进磨坊"],
    bakery:["面包师","烤出一炉面包","请大家尝一尝热面包"],
    sawmill:["木匠","锯出一批木板","给新家备好木板"],
    furniture:["家具师","完成一批家具","给邻居做把舒适的椅子"],
    cafe:["咖啡师","交付一杯咖啡","亲手为一位客人冲杯咖啡"],
    arcade:["机台管理员","接待一位街机顾客","给第一位客人调好街机"],
    kitchen:["厨师","完成一批热饭入库","给邻居做一桌热饭"],
    farm:["农夫","完成一次收麦入库","把第一批小麦送进仓库"],
    build:["建造师","参与施工至竣工","亲手参与一项小镇工程"],
    trade:["送货员","实际交付一笔外贸订单","替小镇送出一笔订单"],
    stage:["演出者","完成一场演出","在邻居面前完成一次演出"]
  };
  const read=(id)=>el("tr-"+id);
  function portrait(slot,aid,name=""){
    const actor=state.snap?.actors?.find(a=>a.actor_id===aid);
    const town=CafeUI.current(),local=town?.residents?.[aid];
    if(town?.village&&(!aid||local?.source==="local")){
      const canvas=document.createElement("canvas");
      canvas.width=canvas.height=48;
      WillowArt.icon(canvas,"portrait",true,local?.name||name);
      slot.replaceChildren(canvas);
      return;
    }
    const sprite=actor?.active_sprite;
    const doll=()=>{
      const canvas=document.createElement("canvas");
      canvas.width=50;canvas.height=60;
      paintDollPreviewCanvas(canvas,actor?.appearance,"down",false);
      slot.replaceChildren(canvas);
    };
    if(!sprite?.data_url?.startsWith("data:image/"))return doll();
    const img=new Image(),crop=sprite.portrait_crop||actor.sprite?.portrait_crop||{};
    img.alt="";
    img.style.objectPosition=(100*(crop.x??.5))+"% "+(100*(crop.y??.2))+"%";
    img.onerror=doll;
    img.src=sprite.data_url;
    slot.replaceChildren(img);
  }
  const inline=(label,value,n,key)=>`<label>${label}<input type="text" required class="px-inp" id="tr-${key}" value="${esc(value)}" maxlength="${n}"></label>`;
  function voiceFields(person){
    const current=person.speech,custom=person.voice_override||{};
    if(!current)return "";
    const list=(key,label,options)=>`<label>${label}<select class="px-sel" id="tr-${key}">
      <option value="">跟随角色卡</option>${options.map(k=>`<option ${k===custom[key]?"selected":""}>${esc(k)}</option>`).join("")}
      </select></label>`;
    const term=(key,label)=>`<label>${label}<input type="text" maxlength="10" class="px-inp" id="tr-${key}"
      value="${esc(custom[key]||"")}" placeholder="留空自动识别"></label>`;
    return `<details class="tr-voice"><summary>说话方式 · ${esc(current.tone)}　${esc(current.first)} → ${esc(current.address)}${current.tail?" · "+esc(current.tail):""}</summary>
      <div class="tr-fields">
        ${list("tone","语气",["含蓄","明快","冷静","俏皮","礼貌","温柔","嘴硬","文雅","直率","随和"])}
        ${list("tail","句尾习惯",["无","喵","喵呜","汪","哟","哒","呀","哩","诶","啦","哦","呢","噢","嘛","啾","咯","♪","～"])}
        ${term("first","怎么称呼自己")}${term("address","怎么称呼你")}
      </div><small>保存后只影响本镇的新对话。选择跟随角色卡并清空称呼，可恢复自动识别。</small>
    </details>`;
  }
  function show(info,aid){
    const person=info.residents[aid];
    if(!person?.profile)return;
    const name=person.name,p=person.profile,d=info.development;
    const friends=Object.entries(person.friends).filter(([,v])=>v>=4).map(([k])=>info.residents[k].name);
    const job=Object.values(info.plans).find(q=>q.worker===aid)?.job || d.jobs[d.roles[aid]] || "自由接活";
    const back=()=>info.village?(closeModal(),TownLife.open("people",aid)):CafeUI.manage("home");
    const jump=()=>{
      const t=CafeUI.current();
      if(!t||t.realm_id!==info.realm_id)return closeModal();
      if(t.village){
        closeModal();
        if(p.job==="stage")return TownLife.open("build",t.development.built.studio?"hall":"studio");
        if(t.development.plans[p.job]&&!t.development.built[p.job]&&!t.plans[p.job]?.level)
          return TownLife.open("build",p.job);
        if(p.job==="build")return t.development.project.key?TownLife.open("work","build"):TownLife.open("build","hut");
        if(t.plans[p.job])return CafeUI.manage(p.job);
        return TownLife.open("work",p.job);
      }
      if(t.plans[p.job])return CafeUI.manage(p.job);
      if(p.job==="stage" && window.TownFestival)return TownFestival.open(t);
      TownWorks.open(t,t.development.jobs[p.job]?"staff":"sites");
    };
    showModal("居民档案 · "+name,`<div id="tr-sheet">
      <div class="tr-summary"><span class="tr-face" aria-hidden="true"></span><div><b>${esc(person.address)}</b>　${esc(job)}　${person.wallet} G</div>
        <div>好友　${friends.length?esc(friends.join("、")):"正和大家熟悉起来"}</div>
        <small>${esc(p.origin)} · 仅影响本镇，不会改动原角色、钱包和现有岗位。</small></div>
      <div class="tr-fields">
      <label>理想职业<select class="px-sel" id="tr-job">${Object.entries(jobs).map(([k,[name]])=>`<option value="${k}" ${k===p.job?"selected":""}>${name}</option>`).join("")}</select></label>
      <label>作息<select class="px-sel" id="tr-routine">${["规律","早起","夜猫子"].map(k=>`<option ${k===p.routine?"selected":""}>${k}</option>`).join("")}</select></label>
      ${inline("性格",p.trait,12,"trait")}${inline("爱好",p.hobby,20,"hobby")}</div>
      ${voiceFields(person)}
      ${inline("个人心愿",p.dream,60,"dream")}
      <div class="tr-aspiration"><div id="tr-goal"></div><button class="px-btn" id="tr-jump">去安排</button></div>
      <div id="tr-talk"><b>和${esc(name)}聊聊</b>
        <div class="cf-row">${["你有什么心愿？","今天建了什么？","你在忙什么？","谁是你的朋友？"].map(q=>`<button class="px-btn" type="button" data-say="${q}">${q}</button>`).join("")}</div>
        <div class="tr-ask"><input class="px-inp" id="tr-question" aria-label="询问居民" maxlength="120" placeholder="问问作息、周末活动或演出…">
        <button class="px-btn" id="tr-ask" type="button">询问</button></div>
        <div id="tr-reply" role="status"></div></div>
    </div>`,[{label:"返回住户",onClick:back},{label:"保存档案",cls:"primary",onClick:async b=>{
      const profile=Object.fromEntries(["job","trait","routine","hobby","dream"].map(k=>[k,read(k).value.trim()]));
      if(Object.values(profile).some(v=>!v))return toast("请填完整居民档案。",true);
      b.disabled=true;
      try{
        const change={resident:aid,profile};
        if(person.speech)change.speech=Object.fromEntries(["tone","first","address","tail"]
          .map(k=>[k,read(k).value.trim()]).filter(([,v])=>v));
        if(await CafeUI.command("profile",change) && read("sheet")){
          toast("已保存本镇档案");
          show(CafeUI.current(),aid);
        }
      }finally{b.disabled=false}
    }}]);
    const sheet=read("sheet");
    portrait(sheet.querySelector(".tr-face"),aid);
    const goal=()=>{
      const j=read("job").value;
      const done=p.fulfilled&&j===p.job&&read("dream").value===p.dream;
      read("goal").textContent=done?"第 "+p.fulfilled+" 天实现了心愿！":"心愿达成条件 · "+jobs[j][1];
      read("jump").disabled=j!==p.job;
    };
    read("job").onchange=()=>{
      const k=read("job").value;
      read("dream").value=k===p.job?p.dream:jobs[k][2];
      goal();
    };
    read("dream").oninput=goal;read("jump").onclick=jump;goal();
    const ask=async text=>{
      if(!text||sheet.dataset.speaking)return;
      sheet.dataset.speaking="1";
      read("reply").textContent="…";
      try{
        const res=await runAction("chat_in_world",{space_id:info.realm_id,actor_id:aid,text},false);
        if(sheet.isConnected)read("reply").textContent=res.chat_result.reply;
      }catch(err){if(sheet.isConnected)read("reply").textContent=err.message}
      finally{
        delete sheet.dataset.speaking;
        if(sheet.isConnected)read("reply").scrollIntoView({block:"nearest"});
      }
    };
    read("talk").onclick=e=>{
      const b=e.target.closest("[data-say],#tr-ask");
      if(b)ask(b.dataset.say||read("question").value.trim());
    };
    read("question").onkeydown=e=>{
      if(e.key==="Enter"&&!e.isComposing){e.preventDefault();ask(e.target.value.trim())}
    };
  }
  function list(info){
    if(!info?.development)return;
    const rows=Object.entries(info.residents);
    showModal("镇民手册",`<div id="tr-list">${rows.map(([aid,r])=>{
      const p=r.profile, current=Object.values(info.plans).find(q=>q.worker===aid)?.job || info.development.jobs[info.development.roles[aid]] || "自由接活";
      return `<button type="button" class="tr-row" data-profile="${esc(aid)}">
        <span class="tr-face" aria-hidden="true"></span>
        <span><b>${esc(r.name)}</b>　${esc(current)}　<small>${esc(r.activity)}</small></span>
        <small>${esc(p.trait)} · ${esc(p.hobby)} · 想做${esc(p.title)}</small>
        <span class="tr-wish">${p.fulfilled?"✓ 已实现":"心愿"}　${esc(p.dream)}</span></button>`;
    }).join("")||"<p>营地暂时只有镇长。选个伙伴一起生活吧。</p>"}</div>`,
      [{label:"住房与招募",onClick:()=>CafeUI.manage("home")},{label:"岗位与时薪",onClick:()=>TownWorks.open(CafeUI.current(),"staff")},
       {label:"返回地图",cls:"primary",onClick:closeModal}]);
    for(const b of read("list").querySelectorAll("[data-profile]"))portrait(b.querySelector(".tr-face"),b.dataset.profile);
    read("list").onclick=e=>{const b=e.target.closest("[data-profile]");if(b)show(CafeUI.current(),b.dataset.profile)};
  }
  return {show,list,jobs,portrait};
})();
