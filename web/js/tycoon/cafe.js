/* Café controls. The server owns time, orders, prices and stock. */
window.CafeUI = (() => {
  const byId = id => document.getElementById(id);
  const fmt = n => Number(n).toLocaleString("zh-CN");
  const time = n => [Math.floor(n / 60) % 24, n % 60].map(v => String(v).padStart(2, "0")).join(":");
  const speedBtns = [0,1,3,8].map(v => `<button class="px-btn" data-speed="${v}">${v ? v+"×" : "暂停"}</button>`).join("");
  const actions = {mayor:"town",duties:"town",wage:"town",production:"town",buy_land:"town",pave:"town",relocate:"town", recruit:"town", settle:"town", construct:"town", expand:"town", assign:"town", transfer:"town", defer:"town", resume:"town",
    renovate:"town", next_day:"town", speed:"clock", skip_night:"clock", brew:"job", cancel_brew:"job", haul:"job", upgrade:"build", buy_machine:"build", undo_machine:"build", redo_machine:"build", hire:"employment", temp:"employment", helper:"employment"};
  Object.assign(actions,{priority:"town",advance:"town",shipment:"town",profile:"town",outing:"town",programme:"town",rename_building:"town"});
  const villageOps = ["village","camp","fireside","tend","handover","assist","policy","release","rest","talk","answer","move_lot","park","rest_here","use_spot","site_duty","work_duty"];
  villageOps.push("field_action","gather_node","cargo","start_work","workshop");
  villageOps.forEach(op=>actions[op]="town");
  let realm = "", info, timer, busy = false, serial = 0, pending, polling = false;
  let previousPanels = null;
  let lastReading = false, refreshQueued = false;
  const bar = byId("cafe-bar");
  const button = (op, label, cls="") => `<button type="button" class="px-btn ${cls}" data-op="${op}">${label}</button>`;
  const set = (id, value) => { if (byId(id)) byId(id).textContent = value; };
  bar.innerHTML = `<button class="px-btn primary" data-op="panel">经营咖啡馆</button><button class="px-btn" id="cf-work" data-op="works" hidden>建设与生产</button><button type="button" class="px-btn" id="cf-guide" data-op="guide" hidden>经营指引</button><b id="cf-date"></b>
    ${speedBtns}<span id="cf-funds"></span><span id="cf-counter"></span><button data-op="report" class="px-btn">日报</button>`;

  function update(next) {
    if (!realm || next?.realm_id !== realm || (info && (next.revision < info.revision ||
        next.clock.minute < info.clock.minute))) return;
    const changed = next.mode !== "town" && info && (info.queue[0]?.id !== next.queue[0]?.id || info.queue.length !== next.queue.length);
    info = next;
    TownAudio.sync(info);
    if (changed && byId("modal-mask").classList.contains("hidden")) requestAnimationFrame(renderViewport);
    const {clock, shop, rules, stock, today, jobs, employees, accounts, slots, queue} = info;
    bar.classList.toggle("town-reading", !!clock.reading);
    if (byId("cf-date")) byId("cf-date").title=clock.reading?"阅读或选址中，暂时停表。退出后恢复原倍速。":"";
    const town = info.mode === "town";
    if(!info.outings)bar.querySelector('[data-op="panel"]').textContent = town ? "管理小镇" : "经营咖啡馆";
    const day = info.outings ? today.day : Math.floor(clock.minute / 1440)+1;
    const date = `第 ${day} 天  ${time(clock.minute)}`;
    const cash = `${fmt(accounts.treasury)} G · 今日 ${today.change > 0 ? "+" : ""}${fmt(today.change)} G`;
    set("cf-date", date);
    if(!info.outings)set("cf-funds", cash);
    byId("cf-work").hidden = !info.development;
    TownGuide.update(info,busy);
    window.TownLife?.update(info,busy);
    if (town) {
      TownWorks.update(info,busy);
      TownUI.update(info, date, cash, busy);
      if(info.arts)TownFestival.update(info);
      if(info.outings)TownJournal.update(info);
      return;
    }
    const order = queue[0], worker = employees[shop.candidate];
    set("cf-counter", info.warning || `${shop.open ? "营业中" : "休店"} · 排队 ${queue.length} 人`);
    document.querySelectorAll("[data-speed]").forEach(b => {
      b.setAttribute("aria-pressed", Number(b.dataset.speed) === clock.speed);
    });
    if (!byId("cf-panel") || byId("modal-mask").classList.contains("hidden")) return;
    set("cf-head", date + "　" + cash);
    set("cf-notice", info.warning || (!slots ? "先购置咖啡机，再采购原料。" :
      !shop.open ? "开门后 08:30 起有游客到店。22:00 自动打烊并结账。" :
      !clock.speed ? "已暂停，恢复时间后继续加工和接客。" : "每杯消耗豆、奶各 1 份。请在咖啡机旁操作。"));
    const held = Object.keys(info.reservations).length;
    const task = shop.haul;
    set("cf-storage", task ? task.status+" · "+(task.item === "milk" ? "牛奶" : "咖啡豆")+" × "+task.quantity :
      "储物柜 · 豆 "+info.storage.coffee_beans+"　奶 "+info.storage.milk);
    set("cf-held", held ? "已为 "+held+" 杯预留原料，未计入可用库存。" : "");
    set("cf-inventory", `咖啡豆 ${stock.coffee_beans}　牛奶 ${stock.milk}　拿铁 ${stock.latte} 杯 / ${rules.display_capacity}`);
    set("cf-jobs", Object.entries(jobs).map(([aid, j]) => {
      const who = aid === "player" ? "你" : (employees[aid]?.name || "店员");
      const phase = j.stage === "reserved" ? "已预留" : "加工中";
      return j.slot+" 号槽 · "+who+" · "+(j.blocked || phase+" "+j.remaining+" 分钟");
    }).join("　") ||
      (slots ? `${slots} 个空闲工位 · 每杯 ${rules.duration} 分钟` : "尚无咖啡机"));
    set("cf-line", order ? `排队 ${queue.length} 人 · 队首 ${order.price} G · 等到 ${time(order.expires)}` :
        `${shop.open ? "等待客人" : "已休店"} · 当前售价 ${shop.price} G`);
    set("cf-worker", worker ? `${worker.name} · ${worker.temporary ? "短工" : "正式店员"} · ${worker.status} · 已出勤 ${worker.attendance} 分钟 · 钱包 ${accounts["actor/"+shop.candidate]} G` :
      `小满 · 08:30–18:00 自动制作和收银，日薪 ${rules.wage} G，正式工宿舍租金 ${rules.rent} G。`);
    const helper = employees[shop.helper];
    set("cf-helper", helper ? helper.name+" · 短工 · "+helper.status+" · 出勤 "+helper.attendance+" 分钟" : "");
    set("cf-today", `今日售出 ${today.sold} 杯 · 销售 ${today.sales} G · 利润 ${today.profit} G`);
    const change = shop.equipment_change;
    const status = {
      open: shop.open, close: !shop.open, hire: !!worker, temp: !!worker,
      haul: !!task || !(info.storage.milk || info.storage.coffee_beans),
      helper: !worker || slots !== 2 || !!helper, cancel_brew: !info.reservations.player,
      upgrade: slots !== 1 || change?.undone, buy_machine: slots !== 0 || change?.undone,
      undo_machine: !change || change.undone || !!helper, redo_machine: !change?.undone,
    };
    for (const b of byId("cf-panel").querySelectorAll("[data-op]")) {
      b.hidden = !!status[b.dataset.op];
      b.disabled = busy || (b.dataset.op === "sell" && !order);
    }
  }

  function reading() {
    return !!(state.view==="world" && state.snap?.street_view &&
      (state.dockOpen || window.ValleyPlan?.active() || window.TownLife?.reading() ||
        (!byId("modal-mask").classList.contains("hidden") &&
          (info?.village || byId("modal-body").querySelector("#tj-page,#tc-meeting,#tr-sheet,#tr-list,#town-notebook,#town-letter")))));
  }

  function readingChanged() {
    // Coalesce a close/open pair (e.g. conversation -> select a lot).
    queueMicrotask(()=>{
      if (!realm || lastReading===reading()) return;
      if (polling) refreshQueued=true;
      else void poll();
    });
  }

  async function poll() {
    if (!realm || polling) return;
    polling = true;
    try {
      const requested=realm;
      lastReading=reading();
      const result = await runAction("tycoon_status", {realm_id:requested, client:state.liveClient,reading:lastReading}, false);
      if(requested!==realm)return;
      update(result.tycoon);
      // Refresh buildings and moving staff in other windows as well.
      const prev = state.snap?.tycoon;
      if (info?.mode === "town" && prev?.realm_id === realm && !busy && !roamInteractBusy &&
          (info.land && info.revision !== prev.revision ||
           info.development && info.clock.minute!==prev.clock.minute &&
             (info.village?.camp?.task?.actor || prev.village?.camp?.task?.actor ||
              info.development.mayor || prev.development?.mayor || info.development.project.key ||
              info.development.tasks[info.development.player] || prev.development?.tasks[info.development.player]) ||
           Object.keys(info.residents).some(id => !prev.residents[id] || info.residents[id].move_seq !== prev.residents[id].move_seq) ||
           Object.keys(info.outings?.visitors||{}).length !== Object.keys(prev.outings?.visitors||{}).length ||
           Object.entries(info.outings?.visitors||{}).some(([id,g])=>g.move_seq!==prev.outings?.visitors?.[id]?.move_seq) ||
           Object.entries(info.plans).some(([key, p]) => p.level !== prev.plans[key].level ||
            p.worker !== prev.plans[key].worker || p.status !== prev.plans[key].status ||
            (p.status === "通勤中" && prev.clock.minute !== info.clock.minute)))) {
        const sid = state.windowSpaceId, generation=state._interactGen|0;
        const snap = await runAction("get_world_snapshot", {space_id:sid,street_only:true}, false);
        if (realm === prev.realm_id && sid === state.windowSpaceId && !roamInteractBusy &&
            generation===(state._interactGen|0) && !busy && snap.snapshot) applySnapshot(snap.snapshot);
      }
    } catch (err) { set("cf-counter", err.message); }
    finally {
      polling = false;
      if(refreshQueued){refreshQueued=false;void poll();}
    }
  }

  function leave(preserveAudio=false) {
    clearInterval(timer);
    if(preserveAudio!==true)TownAudio.leave();
    TownGuide.leave();
    window.TownLife?.leave();
    if (realm) runAction("tycoon_status", {realm_id:realm, client:state.liveClient, leave:true}, false).catch(() => {});
    realm = "";
    lastReading=false;
    pending = info = null;
    if (previousPanels) {
      Object.assign(state, previousPanels);
      previousPanels = null;
    }
  }

  function sync(snap) {
    window.TownDecor?.sync(snap);
    const current = state.view === "world" ? snap?.tycoon : null;
    bar.classList.toggle("hidden", !current);
    byId("world-window").classList.toggle("cafe-mode", !!current);
    if (realm !== (current?.realm_id || "")) {
      if(realm)leave();
      if (current) {
        realm = current.realm_id;
        if (state.autoLife) setLiveEnabled(false);
        if (state.uiMode === "build") state.uiMode = "play";
        if (current.mode === "town") {
          previousPanels = {drawerOpen:state.drawerOpen, dockOpen:state.dockOpen};
          state.drawerOpen = state.dockOpen = false;
        }
        void poll();
        timer = setInterval(poll, 1000);
      }
    }
    TownHUD.mount(bar,speedBtns,current);
    if (current) update(current);
    if(current?.outings)readingChanged();
  }

  async function command(op, params) {
    if (!info || busy) return;
    const signature = JSON.stringify([realm, op, params]);
    if (pending?.signature !== signature) {
      pending = {signature, values:{realm_id:realm, operation:op, expected_revision:info.revision,
        command_id:state.liveClient+"-"+(++serial), ...params}};
    }
    const request = pending;
    busy = true;
    try {
      // Publish the lock before the network round trip, including the second
      // (resume clock) command when starting an activity while paused.
      if (info.mode === "town") update(info);
      const send=()=>runAction("tycoon_"+(actions[op] || "business"), request.values, false);
      const start=info,work=start.development?.manual_step;
      let res;
      try{
        res=await send();
      }catch(err){
        // The clock may finish a delivery between showing a prompt and E.
        // Recheck the target on the server. Never retry a purchase.
        const next=err.tycoon?.development,step=next?.manual_step;
        if(err.code!=="stale_revision"||err.tycoon?.realm_id!==realm||request.values.realm_id!==realm)throw err;
        const local=params?.room===state.windowSpaceId&&err.tycoon.outdoors;
        const hand=local&&["field_action","gather_node"].includes(op)&&params.verb!=="buy";
        const sameLoad=local&&["pack","heavy"].every(k=>
          JSON.stringify(start.outdoors[k])===JSON.stringify(err.tycoon.outdoors[k]));
        const startHere=sameLoad&&op==="start_work"&&!next.mayor&&
          (params.target!=="build"||next.project.key===start.development.project.key);
        const carry=sameLoad&&op==="cargo"&&(params.verb!=="pickup"||
          JSON.stringify(start.outdoors.piles[params.target])===JSON.stringify(err.tycoon.outdoors.piles[params.target]));
        const boost=op==="assist"&&params?.facility&&work?.kind==="work";
        // Applying an absolute speed is safe after a delivery advances
        // the revision. Respect a different speed selected in another tab.
        const speed=op==="speed"&&start.clock.speed===err.tycoon.clock.speed;
        if(!hand&&!startHere&&!carry&&!boost&&!speed)throw err;
        update(err.tycoon);
        if(boost&&(next.mayor!==params.facility||step?.kind!=="work"||step.target!==work.target||
            step.label!==work.label||step.bed!==work.bed||step.resource!==work.resource||
            next.project.key!==start.development.project.key)){
          pending=null;
          return false;
        }
        request.values.expected_revision=err.tycoon.revision;
        res=await send();
      }
      pending = null;
      update(res.tycoon);
      if(realm===request.values.realm_id)TownAudio.command(op,params,true);
      // A furrow or an unfinished hit only changes the live town data.
      // Request new street geometry when a tree falls or when piles move.
      if(op==="field_action"||op==="gather_node"&&res.tycoon.outdoors.nodes[params.target]?.cut>0)
        return realm===request.values.realm_id;
      if (["recruit","relocate"].includes(op) && realm === request.values.realm_id) await TownUI.roster(info, click, panel);
      if ([...villageOps,"renovate","rename_building","mayor","production","duties","wage","buy_land","pave","settle","recruit","relocate","construct","expand","assign","transfer","next_day","buy_machine","upgrade","undo_machine","redo_machine","helper","skip_night","priority","advance","shipment","profile","outing","programme"].includes(op) && realm === request.values.realm_id)
        await runAction("get_world_snapshot", {space_id:state.windowSpaceId,street_only:!!info?.village&&!state.dockOpen});
      return realm === request.values.realm_id;
    } catch (err) {
      if (err.serverRejected) pending = null;
      if(realm===request.values.realm_id)TownAudio.command(op,params,false);
      if (err.tycoon) update(err.tycoon);
      toast(err.message, true);
      void poll();
    } finally {
      busy = false;
      if (info) update(info);
    }
  }

  function manage(key, sourceId) {
    if (info?.mode !== "town") return;
    if (!key && info.village) {closeModal();return TownLife.open();}
    if(info.village && ["sites","staff","trade","food","warehouse","market","kitchen","farm"].includes(key)){
      closeModal();
      if(key==="staff")return TownLife.open("people");
      if(key==="sites")return TownLife.open("build");
      if(key==="food")return TownLife.open("work","farm");
      return TownLife.place(key);
    }
    if (info.village && Object.hasOwn(info.development.recipes,key)) {closeModal();return TownLife.open("work",key);}
    if(info.arts && ["hall","studio","arts"].includes(key)) return TownFestival.open(info);
    if (info.development && (["sites","food","staff","trade"].includes(key) || TownWorks.tabs[key])) return TownWorks.open(info,key);
    if (key === "hire") {
      if(info.village)return TownUI.roster(info,click,panel,"auto");
      const route=info.development?.council?.priority;
      const job=[route,"cafe","arcade"].find(k=>info.plans[k]?.level&&!info.plans[k].worker);
      return TownUI.roster(info,click,panel,job || (route==="kitchen" && info.development?.built.kitchen?"kitchen":"wood"));
    }
    if (key === "home" || key?.startsWith("hut")) return TownUI.roster(info, click, panel, "", sourceId);
    const plan = info.plans[key];
    return TownUI.panel(speedBtns, click, () => update(info), plan ? key : "", plan?.name);
  }

  function panel() {
    if (info.mode === "town") return manage();
    const {rules,shop} = info;
    showModal("晨光咖啡馆", `<div id="cf-panel">
      <div class="cf-row"><b id="cf-head"></b>${speedBtns}${button("skip_night","跳夜")}</div>
      <div id="cf-notice"></div>
      <div class="cf-grid">
        <section><h3>柜台可用库存</h3><strong id="cf-inventory"></strong><small id="cf-held"></small>
          <div class="cf-row"><label><input type="checkbox" id="cf-warehouse"> 送到储物柜</label><small id="cf-storage"></small>${button("haul","派小满搬一批")}</div>
          <div class="cf-row"><label>份数 <input class="px-inp" type="number" id="cf-qty" min="1" max="100" value="10"></label>
          ${button("coffee_beans","进豆 "+rules.prices.coffee_beans+" G/份")}${button("milk","进奶 "+rules.prices.milk+" G/份")}</div></section>
        <section><h3>咖啡机</h3><span id="cf-jobs"></span>
          <div class="cf-row">${button("brew","制作拿铁","primary")}${button("buy_machine","购置 "+rules.machine+" G")}${button("upgrade","升双槽 "+rules.upgrade+" G")}
            ${button("cancel_brew","取消预留")}${button("undo_machine","撤销设备购置")}${button("redo_machine","重新购置")}</div></section>
        <section><h3>柜台</h3><span id="cf-line"></span>
          <div class="cf-row">${button("open","开门","primary")}${button("close","休店")}${button("sell","收银交杯","primary")}
          <label>售价 <input type="number" class="px-inp" id="cf-price" min="1" max="999" value="${shop.price}"></label>${button("price","改价")}</div></section>
        <section><h3>店员与宿舍</h3><span id="cf-worker"></span><span id="cf-helper"></span>
          <div class="cf-row">${button("hire","正式雇佣")}${button("temp","当日短工")}${button("helper","加雇小禾 · "+rules.wage+" G/天")}</div></section>
      </div>
      <div class="cf-row"><b id="cf-today"></b>${button("report","查看日报")}</div>
      <small>23:30 后全员休息可跳夜。每槽日维护 ${rules[info.difficulty].maintenance} G。经营模式仅使用本地规则。</small>
    </div>`, [{label:"回到店铺",onClick:closeModal}]);
    byId("modal-card").classList.add("cf-modal");
    byId("cf-panel").onclick = click;
    update(info);
  }

  function report(day = info.last?.day || info.today.day, offset = 0) {
    const rid = realm;
    if (info.mode === "town") return TownUI.report(info, day, panel);
    runAction("tycoon_report", {realm_id:rid, day, offset}, false).then(res => {
      if (realm !== rid) return;
      const r = res.report || info.today;
      const lost = Object.entries(r.lost).map(([k,v])=>esc(k)+" "+v).join(" · ") || "无";
      const kinds = {haul:"搬运",refund:"冲销",production:"加工",machine:"设备",sale:"销售",purchase:"进货",wage:"工资",rent:"租金",maintenance:"维护"};
      function source(row) {
        const who = row.operator === "player" ? "本人" : row.operator === info.shop.helper ? "小禾" : "小满";
        if (row.kind === "production") return who+" · "+row.inputs.join(" + ")+" → "+row.source;
        if (row.kind === "haul") return who+" · "+row.source+" × "+row.quantity+" → 柜台";
        if (row.kind === "purchase") return (row.destination === "storage" ? "储物柜 · " : "")+ (row.item === "milk" ? "牛奶" : "咖啡豆")+" × "+row.quantity+" · "+row.source;
        if (row.kind === "sale") return who+" · "+row.source+" · "+row.batch;
        if (row.kind === "wage" || row.kind === "rent") return row.source.endsWith("_helper") ? "小禾" : "小满";
        if (row.kind === "maintenance") return "咖啡机";
        if (row.kind === "machine" || row.kind === "refund") return row.source === "upgrade" ? "双槽升级" : "单槽咖啡机";
        return row.source;
      }
      const entries = res.entries.map(row => `<tr><td>${time(row.minute)}</td><td>${kinds[row.kind]}</td>
        <td>${esc(source(row))}</td><td>${row.amount} G</td></tr>`).join("");
      showModal(`第 ${day} 营业日 · ${res.report ? "已结账" : "未结账"}`,
        `<div id="cf-report"><h3>利润 ${r.profit} G　现金变化 ${r.change} G</h3>
        <p>期初 ${fmt(r.opening)} G　结余 ${fmt(r.cash)} G　镇外净流入 ${r.external} G</p>
        <p>售出 ${r.sold} 杯　收入 ${r.sales} G　已售成本 ${r.costs} G　进货 ${r.purchases} G　设备 ${r.machines} G</p>
        <p>工资 ${r.wages} G　实发 ${r.paid} G　租金 ${r.rent} G　维护 ${r.maintenance} G　欠款 ${Object.values(r.debts).reduce((a,b)=>a+b,0)} G</p>
        <p>丢单　${lost}</p><table><thead><tr><th>时间</th><th>项目</th><th>来源</th><th>金额</th></tr></thead>
        <tbody>${entries}</tbody></table></div>`,
        [{label:"上一日",disabled:day<=1,onClick:()=>report(day-1)}, {label:"下一日",disabled:day>=info.today.day,onClick:()=>report(day+1)},
         {label:"上页",disabled:!offset,onClick:()=>report(day,offset-50)}, {label:"下页",disabled:offset+50>=res.total,onClick:()=>report(day,offset+50)},
         {label:"经营",onClick:panel,cls:"primary"}]);
    }).catch(err=>toast(err.message,true));
  }

  function click(event) {
    const b = event.target.closest("button");
    if (!b || !info) return;
    const op = b.dataset.op;
    if ("speed" in b.dataset) return command("speed", {speed:Number(b.dataset.speed)});
    if (b.dataset.open) return manage(b.dataset.open);
    if (op === "construct" && info.land) return ValleyPlan.begin(b.dataset.facility);
    if (op === "village") {
      return command("village",{}).then(ok=>{if(ok) {closeModal();TownLife.open();}});
    }
    if (b.dataset.facility) {
      const params = {facility:b.dataset.facility};
      if (op === "assign" || op === "transfer") params.resident = b.dataset.resident;
      if (op === "transfer") params.source = b.dataset.source;
      if (b.dataset.reason) params.reason = b.dataset.reason;
      return command(op, params);
    }
    if (op === "roster") return TownUI.roster(info, click, panel, b.dataset.job);
    if (op === "recruit") return command(op, {candidate:byId("tm-candidate").value, facility:byId("tm-job").value, bed:byId("tm-vacancy").value});
    if (op === "relocate") return command(op, {resident:byId("tm-tenant").value, bed:byId("tm-destination").value});
    if (op === "works") return TownWorks.open(info);
    if (op === "guide") return TownGuide.open();
    if (op === "people") return TownProfiles.list(info);
    if (op === "journal") return TownJournal.open(info);
    if (op === "arts") return TownFestival.open(info);
    if (op === "tags") return TownHUD.cycle();
    if (op === "profile") return TownProfiles.show(info,b.dataset.resident);
    if (op === "meeting") return TownCouncil.open(info);
    if (op === "panel") return panel();
    if (op === "report") return report();
    if (["coffee_beans","milk"].includes(op)) return command("purchase",{item_id:op, quantity:Number(byId("cf-qty").value),destination:byId("cf-warehouse").checked ? "storage" : "counter"});
    if (op === "cancel_brew") return command(op, {job_id:info.jobs.player?.id});
    if (op === "price") return command(op,{price:Number(byId("cf-price").value)});
    if (op === "sell") return command(op,{order_id:info.queue[0]?.id});
    if (op) return command(op,{});
  }
  bar.onclick = click;
  byId("nw-cafe").onclick = () => create();
  function create(opening="wilderness") {
    showModal("新建小镇", `<div class="form-grid" id="willow-start">
      <div class="field full" id="tg-intro"></div>
      <div class="form-grid" id="willow-options">
      <label class="field">小镇名称<input class="px-inp" id="cf-name" maxlength="16" value="浅湾镇"></label>
      <label class="field">玩法<select class="px-sel" id="cf-mode"><option value="town">镇长 · 管理小镇</option><option value="cafe">旧版 · 亲营咖啡馆</option></select></label>
      <label class="field full" id="cf-start-box">开局方式<select class="px-sel" id="cf-start">
        <option value="wilderness">河畔营地 · 从一袋麦种开始</option><option value="settlement">移民聚落 · 四位居民</option><option value="grown">成熟小镇 · 体验完整街区</option></select></label>
      <label class="field full" id="cf-companion-box">同行者<select class="px-sel" id="cf-companion">
        ${getCmManagedActors(state.snap).npcs.filter(a=>a.actor_status==="active").map(a=>`<option value="actor-${esc(a.actor_id)}">${esc(a.name)} · 角色管理</option>`).join("")}
        <option value="local">阿禾 · 河畔的农夫</option><option value="">镇长独自出发</option></select></label>
      <label class="field full">开局资金<select class="px-sel" id="cf-level"><option value="standard">标准 · 4,400 G</option><option value="hardcore">精打细算 · 3,000 G</option></select></label>
      <div class="field full" id="cf-rules"><label><input type="checkbox" id="cf-story" checked> 从傍晚的营火开始</label>
        <label><input type="checkbox" id="cf-legacy"> 沿用旧版经营规则</label></div>
      <div class="field full" id="cf-intro"></div></div></div>`,
      [{label:"取消",onClick:closeModal},{label:"创建并进入",cls:"primary",onClick:async b => {
        b.disabled = true;
        try {
          const mode = byId("cf-mode").value;
          const seed = mode === "town" ? Math.floor(Math.random() * 2e9) : 42;
          const start = byId("cf-start").value;
          const companion = mode==="town" && start==="wilderness" ? byId("cf-companion").value : "";
          const living=mode==="town"&&!byId("cf-legacy").checked;
          const result = await runAction("tycoon_create", {mode, start, companion, seed, living, story:living&&byId("cf-story").checked, name:byId("cf-name").value, difficulty:byId("cf-level").value});
          closeModal();
          window.MenuBoxes?.openPanel("");
          state.view = "world";
          state.uiMode = "play";
          state.windowSpaceId = result.tycoon.shop?.space_id || result.tycoon.realm_id;
          state.playerId = state.snap.player_actor_id;
          renderViewShell();
          if (mode === "town") requestAnimationFrame(() => ValleyPlan.view("opening"));
          else panel();
        } catch (err) { b.disabled = false; toast(err.message,true); }
      }}], true);
    let preferredCompanion=byId("cf-companion").value;
    const configure = () => {
      const town = byId("cf-mode").value === "town", start=byId("cf-start").value;
      byId("cf-start-box").style.display=town?"":"none";
      byId("cf-companion-box").style.display=town&&start==="wilderness"?"":"none";
      const levels = byId("cf-level").options;
      levels[0].text = town ? "标准 · 4,400 G" : "标准 · 20,000 G，赠单槽机";
      levels[1].text = town ? "精打细算 · 3,000 G" : "硬核 · 1,000 G，自购设备";
      const legacy=byId("cf-legacy").checked,select=byId("cf-companion");
      byId("cf-rules").hidden=!town;
      byId("cf-story").parentNode.hidden=legacy||start!=="wilderness";
      select.querySelector('[value="local"]').hidden=legacy;
      select.value=legacy&&preferredCompanion==="local"?"":preferredCompanion;
      byId("willow-start").classList.toggle("story",town&&!legacy);
      if(town&&!legacy)TownLife.intro(start,byId("cf-story").checked);
      else TownGuide.intro(town?start:"");
      set("cf-intro", town ? legacy?"跟着地图上的镇长指引开始。":"居民会自己分工、交友和提议。镇长可以亲自帮忙，也可以在手帐中安排镇务。离线暂停。" : "自行进货、制作与收银，也可雇佣店员。");
    };
    byId("cf-companion").onchange=()=>{preferredCompanion=byId("cf-companion").value;configure();};
    byId("cf-mode").onchange = byId("cf-start").onchange = byId("cf-story").onchange = byId("cf-legacy").onchange = configure;
    byId("cf-start").value=opening;
    configure();
  }
  // The page's visibility handler suspends transport. Keep the loop position on
  // a back/forward-cache restore, while always releasing our simulation lease.
  window.addEventListener("pagehide", () => leave(true));
  window.addEventListener("pageshow", () => {
    sync(state.snap);
    if(!realm)TownAudio.leave();
  });
  // Visitors are display-only. Each position corresponds to a confirmed order.
  function enqueue(list, sid) {
    if (info?.development && sid===info.realm_id) {
      const d=info.development,lot=d.project.lot;
      for(const [key,[x,y]] of Object.entries(d.nodes)) {
        if(info.village?.camp?.points?.[key]) continue;
        if(info.outdoors?.yards[key])continue;
        if(key==="trade" && d.built.market || key==="depot" && d.built.warehouse) continue;
        list.push({kind:"worksite",key,x,y,yBottom:y+1});
      }
      if(lot) list.push({kind:"worksite",key:"scaffold",x:lot.ext_x,y:lot.ext_y,w:lot.ext_w,h:lot.ext_h,
        yBottom:lot.ext_y+lot.ext_h,progress:d.project.progress/d.plans[d.project.key].work});
    }
    if (sid !== info?.shop?.space_id) return;
    const cells = [[7,4],[7,5],[7,6],[8,6],[9,6]];
    info.queue.forEach((order,i) => {
      const [x,y] = cells[i];
      list.push({kind:"visitor", x,y, yBottom:y+1, order, index:i});
    });
  }

  function drawVisitor(ctx, item, tile) {
    const palette = [["#8e5037","#eda953"],["#4b3736","#9ac5a5"],["#986a58","#ca7693"],
                     ["#4c4654","#839acd"],["#bc8654","#d58460"]];
    const [hair,shirt] = palette[(item.order.start + Math.floor(item.order.start/8)) % palette.length];
    const sprite = pdSprite({hair_style:"short", hair_color:hair, hair_shade:"#483536", skin:"#f8d1b4",
      eye_color:"#372338", outfit_style:"hoodie", outfit_color:shirt, outfit_inner:"#fff6dc",
      outfit_accent:"#f6e0b7", legs_color:"#526074", shoes_color:"#493536", accessory:"none",
      accessory_color:"#edc16d"}, item.index < 3 ? "up" : "left", 0, "", "");
    const cx = (item.x + 0.5)*tile, bottom = (item.y+1)*tile;
    ctx.save();
    ctx.fillStyle = "rgba(44,23,18,.3)";
    ctx.fillRect(cx-14,bottom-6,28,5);
    ctx.drawImage(sprite,cx-sprite.width,bottom-sprite.height*2,sprite.width*2,sprite.height*2);
    if (!item.index) {
      ctx.fillStyle = "#502e22";
      ctx.fillRect(cx-18,bottom-sprite.height*2-18,36,16);
      ctx.fillStyle = "#ffda89";
      ctx.font = "bold 12px monospace";
      ctx.textAlign = "center";
      ctx.fillText(item.order.price+" G",cx,bottom-sprite.height*2-6);
    }
    ctx.restore();
  }
  return {sync, enqueue, drawVisitor, create, manage, command, report, readingChanged, current:()=>info};
})();
