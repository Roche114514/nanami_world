/* Mayor's desk. Actions share the café session lease and revision checks. */
window.TownUI = (() => {
  const fmt = n => Number(n).toLocaleString("zh-CN");
  const icon = key => `<svg width="42" height="42" viewBox="0 0 16 16" shape-rendering="crispEdges" aria-hidden="true">` +
    (key === "cafe" ? `<path fill="#eab478" d="M5 1h1v2H5v2H4V3h1zM9 0h1v2H9v2H8V2h1z"/>
      <path fill="#fff0cc" d="M2 6h12v1h1v4h-4v1h-1v1H4v-1H3v-1H2zM1 14h13v1H1z"/>
      <path fill="#5a3022" d="M3 6h8v2H3zM12 7h2v3h-2z"/><path fill="#eb9866" d="M3 9h2v2H3zM5 11h5v1H5z"/> ` :
    `<path fill="#b5acff" d="M3 1h10v7h1v2h-1v5H3v-5H2V8h1z"/>
      <path fill="#42385b" d="M4 3h8v5H4zM4 11h8v4H4z"/><path fill="#93f3d2" d="M6 5h1V4h2v1h1v2H9V6H7v1H6zM5 9h2v1H5z"/>
      <path fill="#fa9e6f" d="M9 9h2v1H9zM7 12h2v1H7z"/>`) + "</svg>";

  function decision(key, request, reason = "") {
    const resume = request.status === "deferred";
    return `<button class="px-btn" data-facility="${key}" data-reason="${esc(reason)}"
      data-op="${resume ? "resume" : "defer"}">${resume ? "恢复提案" : "暂缓"}</button>`;
  }

  function voices(key, p, info) {
    const q = p.petition;
    const requests = Object.entries(q.issues).map(([reason, issue]) => {
      const lines = Object.entries(issue.voices).map(([aid, v]) =>
        `<div>${esc(info.residents[aid].name)} · 第 ${v.day} 天　${esc(v.quote)}</div>`).join("");
      return `<div class="tm-issue"><div class="cf-row"><small>第 ${issue.day} 天 · ${esc(reason)}
        ${issue.status === "deferred" ? " · 已暂缓" : ""}</small>${decision(key, issue, reason)}</div>
        <details data-topic="${esc(reason)}"><summary>查看 ${Object.keys(issue.voices).length} 位居民的反馈</summary>${lines}</details></div>`;
    }).join("");
    const quotes = p.supporters.map(a =>
      `<div><b>${esc(info.residents[a].name)}</b>　${esc(q.voices[a])}</div>`).join("");
    const title = `第 ${q.day} 天 · ${p.supporters.length} 人提议${p.level ? " · 已建成" : ""}`;
    return `<div class="tm-wish">${p.level ?
      `<div>${esc(p.message)}</div><details data-topic="build"><summary>${title}</summary>${quotes}</details>` :
      `<small>${title}</small>${quotes}`}${requests}</div>`;
  }

  function transfer(info) {
    const entries = Object.entries(info.plans).filter(([, p]) => p.level);
    const box = el("tm-transfer");
    const source = entries.find(([, p]) => p.worker);
    if (entries.length !== 2 || !source) {
      box.hidden = true;
      return;
    }
    const [from, a] = source;
    const [to, b] = entries.find(([k]) => k !== from);
    const label = b.worker ? "对调两店负责人" : "调任" + info.residents[a.worker].name;
    const outcome = (p, aid) => esc(p.name) + " → " + (aid ?
      esc(info.residents[aid].name) + " " + p.options[aid] + " 分/单" : "空岗");
    const html = `<small>调岗预览　${outcome(a, b.worker)}　${outcome(b, a.worker)}</small>
      <button class="px-btn" data-op="transfer" data-facility="${to}" data-source="${from}"
        data-resident="${esc(a.worker)}">${esc(label)}</button>`;
    box.hidden = false;
    if (box.dataset.render !== html) {
      box.innerHTML = html;
      box.dataset.render = html;
    }
  }

  function card(key, p, info) {
    const cash = info.accounts.treasury;
    const deferred = p.petition.status === "deferred";
    const level = p.level || 0;
    const price = level ? p.upgrade : p.build;
    const benefits = ["","增加一台设备，可并行备料和加工。周末多吸引一位游客。",
      "推出限定款，游客每单多付 5 G。周末再多吸引一位游客。",
      "成为小镇地标，工作日也有一位游客来访。游客每单再多付 5 G。"];
    const spend = deferred ? `<small>建设费 ${fmt(price)} G · 暂缓期间不扣款</small>` :
      level === (p.tiers?.length||2) ? '<small>设备已升满</small>' :
      `<button class="px-btn primary" data-facility="${key}" data-op="${level ? "expand" : "construct"}"
        ${cash < price ? "disabled" : ""}>${level ? p.tiers?"升级 · "+esc(p.tiers[level]):"添置设备 · 加快加工" : info.land ? "在地图选址" : "出资建设"}　${fmt(price)} G</button>
        ${level&&p.tiers?"<small>"+benefits[level]+"</small>":""}
        ${cash < price ? "<small>还差 "+fmt(price-cash)+" G</small>" : ""}`;
    const list = Object.entries(p.options).sort((a,b)=>a[1]-b[1]).map(([aid, count]) => {
      const person = info.residents[aid];
      const current = p.worker === aid;
      const other = Object.values(info.plans).find(q => q !== p && q.worker === aid) ||
        (info.development?.roles[aid] && {name:info.development.jobs[info.development.roles[aid]]});
      const action = !level ? `<small>${other ? esc(other.name)+"在职" : "可任命"}</small>` : `<button class="px-btn" data-op="assign" data-facility="${key}"
         data-resident="${current ? "" : esc(aid)}" ${other ? "disabled" : ""}>${current ? "卸任" : other ? esc(other.name)+"在职" : "任命"}</button>`;
      return `<div class="tm-person ${current ? "tm-current" : ""}">
        <b>${esc(person.name)}</b><span aria-label="技能 ${person.skills[key]} 星">${"★".repeat(person.skills[key])}${"☆".repeat(5-person.skills[key])}</span>
        <small>${count} 分/单 · ${person.wage} G/时</small>${action}</div>`;
    }).join("");
    const state = level ? "等级 "+level+" · "+esc(p.status) : deferred ? "已暂缓" : "待建设";
    const stats = level ? (p.served || p.missed ? `今日接待 ${p.served} 人次 · 未接待 ${p.missed}` :
      `上日接待 ${p.last_served} 人次 · 未接待 ${p.last_missed}`) : `每人次收入 ${p.price} G · 耗材 ${p.cost} G`;
    return `<section class="tm-${key}${deferred ? " tm-deferred" : ""}" data-plan="${key}">
      <div class="cf-row">${icon(key)}<h3>${esc(p.name)}</h3><b>${state}</b></div>
      ${level&&p.tiers?`<small>${esc(p.tiers[level-1])}　居民 ${p.price} G · 游客 ${p.guest_price} G · 单份成本 ${p.cost} G</small>`:""}
      ${voices(key, p, info)}
      <div class="cf-row">${spend}${level ? "" : decision(key, p.petition)}</div>
      <div class="tm-job"><b>${esc(p.job)}</b><small>${stats}</small></div>
      <small>${p.opens}:00–${p.opens+6}:00　${level ? "备料 "+p.stock+" 份 · 等待 "+p.queue.length+" 人" : "工时按到岗计算"}</small>
      ${level ? `<div>${list}</div>${!p.worker ? `<button class="px-btn" data-op="roster" data-job="${key}">从角色管理招募 · 分配住房</button>` : ""}` : ""}</section>`;
  }

  function tenants(info) {
    return Object.entries(info.residents).map(([id,r]) => {
      const job = Object.values(info.plans).find(p => p.worker === id)?.job || info.development?.jobs[info.development.roles[id]] || "自由接活";
      const mate = info.residents[r.mate]?.name;
      return `<div class="tm-tenant"><div><b>${esc(r.name)}</b>　${esc(job)} · ${r.wallet} G　${esc(r.talent)}
        <small>${esc(r.activity)} · 精力 ${r.energy}</small></div>
        <div>${esc(r.address)}　${mate ? esc(mate)+" · " : ""}${esc(r.relation)}
        <small>住房 ${r.quality} 分</small>
        ${info.development?`<button type="button" class="px-btn" data-op="profile" data-resident="${esc(id)}">个人档案</button>`:""}</div></div>`;
    }).join("");
  }

  function invite(actor, towns) {
    const options = towns.map(sp => `<option value="${esc(sp.space_id)}">${esc(sp.name)}</option>`).join("");
    showModal("招募到小镇", `<label class="field">为 ${esc(actor.name)} 选择小镇
      <select id="tm-town" class="px-sel">${options}</select></label>`,
      [{label:"取消",onClick:closeModal}, {label:"选择岗位和床位",cls:"primary",onClick:async btn => {
        const rid = el("tm-town").value;
        btn.disabled = true;
        try {
          const {candidates} = await runAction("tycoon_roster", {realm_id:rid}, false);
          if (!Object.values(candidates).some(c => c.source_actor_id === actor.actor_id)) {
            toast("该角色已在镇内或暂不可招募。", true);
            return;
          }
          closeModal();
          window.MenuBoxes?.openPanel("");
          await enterWorld(rid);
          if (state.snap?.tycoon?.realm_id === rid) CafeUI.manage("home", actor.actor_id);
        } catch (err) { toast(err.message, true); }
        finally { btn.disabled = false; }
      }}], true);
  }

  async function roster(info, click, back, job, sourceId) {
    const rid = info.realm_id;
    if (el("modal-mask").classList.contains("hidden")) showModal("晨光公寓", "正在读取住户…", []);
    try {
      const data = await runAction("tycoon_roster", {realm_id:rid}, false);
      if (state.snap?.tycoon?.realm_id !== rid || el("modal-mask").classList.contains("hidden")) return;
      const options = (entries, label) => Object.entries(entries).map(([k,r]) =>
        `<option value="${esc(k)}">${esc(label(r))}</option>`).join("");
      const beds = rows => options(rows, b => b.name + " · " + (info.residents[b.mate]?.name || "") +
        " " + b.relation + " · " + b.quality + " 分");
      const vacancies=Object.fromEntries(Object.entries(info.plans).filter(([,p])=>p.level&&!p.worker));
      const slots = info.village?{auto:{job:info.village.autonomy?"自由接活":"暂不安排岗位"}}:vacancies;
      for (const [id,job] of Object.entries(info.development?.jobs||{})) slots[id]={job};
      if(info.village)Object.assign(slots,vacancies);
      const canHire = Object.keys(slots).length && Object.keys(data.beds).length && Object.keys(data.candidates).length;
      showModal(info.development?"住房与招募":"晨光公寓", `<div id="cf-panel"><fieldset>
        <div class="cf-row"><button class="px-btn" data-tab="living">住户与搬家</button><button class="px-btn" data-tab="hire">人才招募</button></div>
        <div id="tm-housing">
        <div id="tm-living">${tenants(info)}</div>
        <div class="tm-tools"><h3>调整住处</h3>
          <div class="cf-row"><select aria-label="居民" id="tm-tenant" class="px-sel">${options(info.residents,r=>r.name)}</select>
          <select aria-label="目标床位" class="px-sel" id="tm-destination"></select>
          <button class="px-btn" data-op="relocate" ${Object.keys(data.beds).length&&Object.keys(info.residents).length?"":"disabled"}>搬家</button></div>
          <small>独住或相识 80 分，陌生合住 60 分，好友合住 95 分。广场相聚增进关系，住房质量影响休息恢复。</small></div>
        </div><div class="tm-tools" id="tm-hire"><h3>${info.village?"邀请一位新邻居":"招募新居民"}</h3>
          ${info.village?'<div id="tn-letter"><span class="tr-face"></span><div><strong></strong><p></p></div></div>':""}
          <div class="cf-row"><select aria-label="人才" id="tm-candidate" class="px-sel">${options(data.candidates,
            r=>(r.source==="pack"?"角色管理 · ":"本地 · ")+r.name)}</select>
          <span id="tm-skill"></span></div>
          <div class="cf-row"><select aria-label="岗位" class="px-sel" id="tm-job">${options(slots,p=>p.job)||"<option>暂无空岗</option>"}</select>
          <select aria-label="分配床位" class="px-sel" id="tm-vacancy">${beds(data.beds)||"<option>暂无空床</option>"}</select>
          <button class="px-btn primary" data-op="recruit" ${canHire?"":"disabled"}>招募并入住</button></div>
          <div id="tr-hint"></div><small>${info.village?"每位邻居带 100 G 积蓄。镇库须留足 6 小时工资。指定岗位后，可在手帐恢复自由接活。":
          "已导入角色保留原世界进度。需有空岗、空床及首班工资预算。入住后可在个人档案里更改理想职业。"}</small>
          ${info.village&&!Object.keys(data.beds).length?'<div class="cf-row"><b>还没有空床。</b><button type="button" id="tn-hut" class="px-btn primary">去盖木屋</button></div>':""}</div>
        </fieldset></div>`, [{label:info.village?"回到镇民页":"镇长办公室", onClick:info.village?()=>{closeModal();TownLife.open("people");}:back}]);
      el("modal-card").classList.add("cf-modal");
      el("cf-panel").onclick = click;
      if(el("tn-hut"))el("tn-hut").onclick=()=>{closeModal();TownLife.open("build","hut");};
      function selectTab(key) {
        el("tm-housing").hidden = key !== "living";
        el("tm-hire").hidden = key !== "hire";
        el("cf-panel").querySelectorAll("[data-tab]").forEach(b => b.setAttribute("aria-pressed", b.dataset.tab === key));
      }
      el("cf-panel").querySelectorAll("[data-tab]").forEach(b => b.onclick = () => selectTab(b.dataset.tab));
      if (job && slots[job]) el("tm-job").value = job;
      selectTab(job || sourceId ? "hire" : "living");
      const tenant = el("tm-tenant"), candidate = el("tm-candidate");
      if (sourceId) {
        candidate.value = Object.keys(data.candidates).find(id => data.candidates[id].source_actor_id === sourceId) || "";
        if (!candidate.value) {
          el("cf-panel").querySelector('[data-op="recruit"]').disabled = true;
          toast("候选人已变更，请重新打开招募。", true);
        }
      }
      tenant.onchange = () => { el("tm-destination").innerHTML = beds(data.moves[tenant.value] || {}) || "<option>暂无空床</option>"; };
      candidate.onchange = () => {
        const r = data.candidates[candidate.value];
        const p=r?.profile;
        if(info.village&&p){
          const letter=el("tn-letter");
          TownProfiles.portrait(letter.querySelector(".tr-face"),r.source_actor_id,r.name);
          letter.querySelector("strong").textContent=r.name+"　·　"+(TownProfiles.jobs[p.job]?.[0]||p.hobby);
          letter.querySelector("p").textContent="「我想"+p.dream+"。」";
          el("tm-skill").textContent=r.wage+" G / 时　"+(r.talent||"");
          el("tr-hint").textContent=`${p.origin} · ${p.trait} · ${p.routine} · 喜欢${p.hobby}`;
          return;
        }
        el("tm-skill").textContent = r ? `咖啡 ★${r.skills.cafe}　机台 ★${r.skills.arcade}　${r.wage} G/时　${r.talent}` : "暂无候选人";
        el("tr-hint").textContent=p ? `${p.origin} · ${p.trait} · 喜欢${p.hobby}　心愿「${p.dream}」` : "";
        if(!job && slots[p?.job])el("tm-job").value=p.job;
      };
      tenant.onchange();
      candidate.onchange();
    } catch (err) { toast(err.message, true); }
  }

  function update(info, date, cash, busy) {
    const entries = Object.entries(info.plans).sort(([,a],[,b]) =>
      Number(a.petition.status === "deferred") - Number(b.petition.status === "deferred"));
    const staffed = entries.filter(([,p]) => p.worker).length;
    const pending = entries.reduce((n,[,p]) => n + Number(p.petition.status === "pending" && p.supporters.length>0) +
      Object.values(p.petition.issues).filter(q => q.status === "pending").length, 0);
    let progress=`已任命 ${staffed} 人 · 待办 ${pending} 份`;
    const d=info.development;
    if(d) {
      const room=d.target?.space_id?.slice(info.realm_id.length+1);
      const target=d.manual && d.target?" · "+(d.plans[room]?.name||"户外")+" ("+d.target.x+","+d.target.y+")":"";
      progress = d.mayor || d.tasks[d.player] ? d.activity+target :
        d.project.key ? d.plans[d.project.key].name+" · "+(d.project.progress?"施工 "+d.project.progress+"/"+d.plans[d.project.key].work:"等待领料或施工") :
        `木 ${d.stock.wood}　石 ${d.stock.stone}　麦 ${d.stock.grain}　饭 ${d.stock.meal}`;
    }
    if(info.outings)TownHUD.update(info,progress);
    else el("cf-counter").textContent=progress;
    document.querySelectorAll("[data-speed]").forEach(b => b.setAttribute("aria-pressed", +b.dataset.speed === info.clock.speed));
    if (el("tm-living")) {
      el("tm-living").innerHTML = tenants(info);
      el("cf-panel").querySelector("fieldset").disabled = busy;
      return;
    }
    if (!el("tm-cards") || el("modal-mask").classList.contains("hidden")) return;
    el("cf-head").textContent = date+"　镇库 "+cash;
    el("tm-settle").hidden = !info.awaiting_homes;
    el("tm-main").hidden = info.awaiting_homes;
    if (info.awaiting_homes) return;
    for(const id of ["tm-works","tm-people","tm-meeting"])if(el(id))el(id).hidden=!d;
    if(el("tm-journal"))el("tm-journal").hidden=!info.outings;
    if(el("tm-arts"))el("tm-arts").hidden=!info.arts;
    const cards = el("tm-cards");
    const focus = cards.dataset.focus;
    const content = focus ? card(focus, info.plans[focus], info) : entries.map(([key,p]) => {
      const details = p.level ? (info.residents[p.worker]?.name || "空岗")+" · "+p.status+" · 今日 "+p.served+" 单"
        : p.supporters.length+" 人提议 · "+fmt(p.build)+" G"+(p.petition.status === "deferred" ? " · 已暂缓" : "");
      return `<section class="tm-${key}" data-plan="${key}">${icon(key)}
        <div><h3>${esc(p.name)}</h3><small>${esc(details)}</small></div>
        <button class="px-btn" data-open="${key}">${p.level ? "管理" : "查看提案"}</button></section>`;
    }).join("");
    if (cards.dataset.render !== content) {
      const topic = d => d.closest("section").dataset.plan + "/" + d.dataset.topic;
      const opened = new Set(Array.from(cards.querySelectorAll("details[open]"), topic));
      cards.innerHTML = content;
      for (const d of cards.querySelectorAll("details")) d.open = opened.has(topic(d));
      cards.dataset.render = content;
    }
    if (focus) transfer(info);
    el("cf-panel").querySelector("fieldset").disabled = busy;
    const r = info.last;
    if (!focus) el("tm-result").textContent = r ? `第 ${r.day} 天 · 营业利润 ${fmt(r.profit)} G · 镇库变化 ${fmt(r.change)} G` :
      "先建一处设施，再任命负责人。点击「到次日」查看成效。";
  }

  function panel(speed, click, refresh, key, title) {
    const desk = `<div class="cf-row">${speed}<button class="px-btn primary" data-op="next_day">到次日 06:00</button></div>
      ${window.CafeUI.current()?.outings&&!window.CafeUI.current()?.village?'<div class="cf-row"><button class="px-btn primary" data-op="village">启用新版手帐与居民自治</button><small>保留建筑、居民和资金，已有岗位保持指定。启用后随本镇存档。</small></div>':""}
      <div id="tm-cards" class="tm-index"></div>
      <div class="cf-row"><button class="px-btn" id="tm-meeting" data-op="meeting" hidden>镇民会议</button>
      <button class="px-btn" id="tm-people" data-op="people" hidden>镇民手册</button>
      <button class="px-btn" id="tm-journal" data-op="journal" hidden>小镇手帐</button>
      <button class="px-btn" id="tm-arts" data-op="arts" hidden>文娱中心</button></div>
      <div class="cf-row"><button class="px-btn" data-op="roster">住户与招募</button><button class="px-btn" id="tm-works" data-op="works" hidden>建设与生产</button>
      <button class="px-btn" data-op="report">财政日报</button></div><small id="tm-result"></small>`;
    const shop = `<div class="cf-grid" id="tm-cards" data-focus="${key}"></div><div class="cf-row" id="tm-transfer" hidden></div>`;
    showModal(title || "镇长办公室", `<div id="cf-panel"><fieldset>
        <div id="tm-settle" hidden>旧镇已暂停。安置公寓后，每位居民分配一间房。保留原资金和岗位。
        <button class="px-btn primary" data-op="settle">确认安置 · 免费</button></div>
        <div id="tm-main"><b id="cf-head"></b>${key ? shop : desk}</div>
      </fieldset></div>`, key ? [{label:"镇长办公室", onClick:()=>CafeUI.manage()},
        {label:"查看小镇",onClick:closeModal}] : [{label:"查看小镇",onClick:closeModal}]);
    el("modal-card").classList.add("cf-modal");
    el("cf-panel").onclick = click;
    refresh();
  }

  // Attach the buttons to the scrollable canvas so that panning needs no JS.
  let lastGeometry = "";
  function pins(snap, canvas) {
    const layer = el("tm-pins");
    const town = snap.tycoon, space = snap.space;
    const room=window.TownRooms?.selection(snap);
    if (window.ValleyPlan?.active() || town?.mode !== "town" || town.awaiting_homes || space.space_id !== town.realm_id || state.uiMode !== "play" || room?.all || (room && state.zoom<.26)) {
      if (!layer.hidden) layer.hidden = true;
      return;
    }
    const buildings = space.buildings || [];
    const signature = [space.space_id, canvas.style.width, canvas.style.height, innerWidth, innerHeight,
      buildings.map(b=>b.x+","+b.y).join(";"), el("stage-wrap").clientWidth,room?.focus?.interior_space_id].join("/");
    if (!layer.hidden && lastGeometry === signature) return;
    lastGeometry = signature;
    layer.hidden = false;
    layer.replaceChildren();
    const keys = town.development ? buildings.map(b=>b.interior_space_id.slice(town.realm_id.length+1)) : ["home","cafe","arcade"];
    for (const key of keys) {
      const b = buildings.find(row => row.interior_space_id === town.realm_id+"_"+key);
      if (b && room?.focus===b) continue;
      const site = town.sites?.[key];
      if (!b && (town.land || !site)) continue;
      const x = b ? b.x+(b.w-1)/2 : site.door_x;
      const y = b ? (b.entrance_side==="north" ? b.y+b.h-1.15 : b.y+(room ? .35 : -1)) : site.ext_y + site.ext_h/2 - 0.5;
      const pos = canvasScrollPoint(canvas, space, x, y);
      const btn = document.createElement("button");
      const name = b?.name || town.plans[key].name;
      btn.className = "tm-pin" + (b ? "" : " tm-lot");
      btn.textContent = b ? name + " · 管理" : "＋ " + name;
      btn.title = b ? "管理" + name : "查看" + name + "建设提案";
      btn.dataset.site = key;
      btn.dataset.name = name;
      btn.style.left = Math.max(54, Math.min(canvas.offsetLeft+canvas.clientWidth-48, pos.x))+"px";
      btn.style.top = Math.max(15, pos.y)+"px";
      btn.onclick = () => town.village?TownLife.place(key):CafeUI.manage(key);
      layer.appendChild(btn);
    }
    if(town.outings)TownHUD.badges(CafeUI.current()||town);
  }

  function receipts(info,res,offset) {
    const kinds={savings:"带入积蓄",supper:"营地晚餐",seed:"买麦种",buy_land:"购地",pave:"铺路",grant:"开店补助",
      tax:"营业税",proceeds:"店主分成",retail:"居民购买",construct:"建设",expand:"扩建",renovate:"装修",meal:"用餐",
      income:"到店消费",souvenir:"游客购物",stream:"直播",presale:"预售",ticket:"演出票",refund:"退票",merch:"周边",export:"外贸",
      wage:"工资",supplies:"备料",cleanup:"清扫广场"};
    const names={...info.development.plans,town:{name:"镇务"},home:{name:"安家"},camp:{name:"营地"},plaza:{name:"广场"},park:{name:"街角公园"}};
    const party=key=>{
      if(key==="treasury")return "镇库";
      if(key.startsWith("actor/"))return info.residents[key.slice(6)]?.name||"居民";
      return ({buyer:"邻镇货车",box:"票务处",fan:"听众",platform:"直播平台",collectors:"收藏者",construct:"施工队",
        savings:"镇外积蓄",pave:"铺路工",buy_land:"土地所",renovate:"装修工"})[key.split("/")[1]]||"镇外";
    };
    const rows=res.entries.map(e=>{
      const minute=[Math.floor(e.minute/60)%24,e.minute%60].map(n=>String(n).padStart(2,"0")).join(":");
      const item=e.kind==="export"?info.development.goods[e.source]+" × "+e.quantity:names[e.business_id]?.name||"";
      const sign=e.to==="treasury"?"+":e.from==="treasury"?"−":"";
      return `<li><time>${minute}</time><span><b>${esc(kinds[e.kind]||"往来")}　${esc(item)}</b>
        <small>${esc(party(e.from))} → ${esc(party(e.to))}</small></span>
        <strong data-sign="${sign}">${sign}${fmt(e.amount)} G</strong></li>`;
    }).join("");
    const nav=res.total>50?`<div class="cf-row"><button class="px-btn" data-page="-1" ${offset?"":"disabled"}>上页</button>
      ${offset+1}–${offset+res.entries.length} / ${res.total}
      <button class="px-btn" data-page="1" ${offset+50<res.total?"":"disabled"}>下页</button></div>`:"";
    return `<section id="tn-ledger"><h3>逐笔流水 · ${res.total} 笔</h3>
      ${rows?"<small>正负号表示镇库收支。没有符号的款项由居民或镇外账户直接支付。</small>":"<small>这一天没有可查的流水。</small>"}
      <ul>${rows}</ul>${nav}</section>`;
  }
  async function report(info, day, back, offset=0) {
    try {
      const res = await runAction("tycoon_report", {realm_id:info.realm_id, day, offset}, false);
      if (state.snap?.tycoon?.realm_id !== info.realm_id) return;
      const r = res.report || info.today;
      const signed = n => (n > 0 ? "+" : "") + fmt(n);
      const counts = data => Object.entries(data || {}).map(([k, n]) => esc(k) + " " + fmt(n)).join("、");
      const rows = Object.entries(r.facilities).map(([key, f]) => {
        const d = f.delta;
        const staff = counts(f.operators);
        const causes = counts(f.losses);
        const notes = [f.visits != null && `到柜 ${f.visits} 人次 · 买家 ${f.buyers} 人 · 备货支出 ${f.supplies} G`, staff && "接待人次　" + staff, causes && "未接待　" + causes,
          d && `较上日　接待 ${signed(d.served)}　未接待 ${signed(d.missed)}　利润 ${signed(d.profit)} G`
        ].filter(Boolean).join("<br>");
        return `<tr><td>${esc(info.plans[key].name)}${f.level ? " · "+f.level+" 级" : ""}</td>
        <td>${f.served} / ${f.missed}</td><td>${f.income}</td><td>${f.costs ?? f.supplies}</td><td>${f.accrued ?? f.wage}</td>
        <td>${f.profit}</td><td>${f.construct + f.expand}</td></tr>
        ${notes ? `<tr><td colspan="7"><small>${notes}</small></td></tr>` : ""}`;
      }).join("");
      const orders = (res.orders || []).map(o => {
        const t = [Math.floor(o.arrived/60)%24, o.arrived%60].map(n=>String(n).padStart(2,"0")).join(":");
        const paid = o.status === "成交" ? o.price+" G · 流水 #"+o.receipt : o.reason || "";
        return `<div>${t}　${esc(o.buyer_name||info.residents[o.buyer]?.name||"访客")} · ${esc(info.plans[o.key].name)}　${esc(o.status)}　${esc(paid)}
          ${o.kit ? " · 原料 #"+Number(o.kit.batch) : ""}</div>`;
      }).join("");
      showModal(`第 ${day} 天 · 财政日报${res.report ? "" : "（未结账）"}`,
        `<div id="cf-report"><h3>${info.village?"":"店铺利润 "+fmt(r.profit)+" G　"}镇库变化 ${signed(r.change)} G</h3>
        <p>期初 ${fmt(r.opening)} G　${r.flow?`入账 ${fmt(r.flow.received)} G　支出 ${fmt(r.flow.spent)} G　`:""}结余 ${fmt(r.cash)} G</p>
        ${r.flow?`<small>全镇对外收支　镇外流入 ${fmt(r.flow.inflow)} G · 流出 ${fmt(r.flow.outflow)} G · 净额 ${signed(r.flow.inflow-r.flow.outflow)} G</small>`:""}
        ${info.outings?TownJournal.digest(r):""}
        ${info.development?`<p>出口收入 ${fmt(r.exports)} G　食堂收入 ${fmt(r.meals)} G　全镇实发工资 ${fmt(r.payroll)} G　总建设费 ${fmt(r.construction)} G</p>`:""}
        ${info.village&&r.enterprises?`<p>居民零售 ${fmt(r.enterprises.retail)} G　合伙补助 ${fmt(r.enterprises.grant)} G　分成 ${fmt(r.enterprises.proceeds)} G　税收 ${fmt(r.enterprises.tax)} G</p>`:""}
        ${r.arts&&Object.values(r.arts).some(Boolean)?`<p>直播 ${r.arts.stream} G · 票房 ${r.arts.ticket} G · 周边 ${r.arts.merch} G · 演后用餐 ${r.arts.snacks} G（已计入游客消费）<br>
          票务方预售 ${r.arts.presale} G · 退款 ${r.arts.refund} G（不计入镇库）</p>`:""}
        ${info.village?receipts(info,res,offset):""}
        ${(!info.village||rows)?`<div class="tn-table"><table><thead><tr><th>设施</th><th>接待 / 未接待</th><th>收入</th><th>耗材</th><th>工资</th><th>利润</th><th>建设升级</th></tr></thead>
        <tbody>${rows || '<tr><td colspan="7">还没有建成的设施。</td></tr>'}</tbody></table></div>`:""}
        ${r.total_cash != null ? `<p>全镇现金 ${fmt(r.total_cash)} G · 购地铺路 ${fmt(r.planning || 0)} G · 装修 ${fmt(r.renovation || 0)} G · 广场清扫 ${fmt(r.cleanup)} G · 未付工资 ${fmt(r.debt)} G</p>` : ""}
        ${r.legacy || r.total_cash == null ? "<small>含旧版整点统计，旧账缺少到访明细。</small>" : ""}
        ${orders ? `<details id="tm-orders"><summary>到店记录 · ${res.orders.length} 笔</summary>${orders}</details>` : ""}
        <small>每日 22:00 结账。${info.village?"总建设费包括镇营和居民投资。私营工坊由店主付款，镇库只负担批准的补助。游客收入已计入对应项目。":"营业利润只统计商店收入减去已用耗材和应付工资。建设与升级从镇库支出，单独列账。"}</small></div>`,
        [{label:"上一日",disabled:day<=1,onClick:()=>report(info,day-1,back)},
         {label:"下一日",disabled:day>=info.today.day,onClick:()=>report(info,day+1,back)},
         {label:info.village?"回到收支页":"镇长办公室",cls:"primary",onClick:info.village?()=>{closeModal();TownLife.open("money");}:back}]);
      el("modal-card").classList.add("cf-modal");
      if(info.village){
        const list=el("tn-ledger");
        for(const button of list.querySelectorAll("[data-page]"))button.onclick=async()=>{
          await report(info,day,back,offset+50*Number(button.dataset.page));
          el("tn-ledger")?.scrollIntoView({block:"start"});
        };
      }
    } catch (err) { toast(err.message,true); }
  }
  return {panel,update,report,roster,pins,invite};
})();
