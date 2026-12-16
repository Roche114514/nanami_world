/* A self-contained picker above the import and appearance dialogs. All results
   remain drafts until the user explicitly applies or saves one. */
const pendingSkinJobs = new Map();

function canReferenceSkin(actor) {
  const name = actor.host_character || actor.name;
  return !actor.is_player && Boolean(actor.sprite?.pack_sprites?.length ||
    state.snap?.host_characters?.some(h => h.name === name && h.pack_sprites?.length));
}

function openReferenceSkin(actor, onApply) {
  if (document.getElementById("skin-ref")) return;
  const dialog = document.createElement("dialog");
  dialog.id = "skin-ref";
  dialog.setAttribute("aria-labelledby", "sr-title");
  dialog.innerHTML = `
    <header><strong id="sr-title"></strong><button class="px-btn" id="sr-close" aria-label="关闭">×</button></header>
    <main>
      <section class="sr-source">
        <div class="sr-row"><b>参考立绘</b><span id="sr-count"></span></div>
        <div class="sr-photo"><img id="sr-main" alt="选中的原立绘" hidden></div>
        <div id="sr-thumbs"></div>
        <div class="sr-row" id="sr-pages" hidden>
          <button class="px-btn" id="sr-prev">上一页</button><span id="sr-page"></span><button class="px-btn" id="sr-next">下一页</button>
        </div>
        <div id="sr-tools" hidden>
          <div class="sr-row"><b id="sr-skill-title">内置技能</b><small id="sr-enabled"></small></div>
          <div id="sr-skills" role="group" aria-labelledby="sr-skill-title"></div>
          <div id="sr-hint">可单独开关，不增加模型调用。</div>
        </div>
        <div id="sr-colors" hidden></div>
        <details id="sr-extra">
          <summary>更多部件<span id="sr-worn"></span></summary>
          <div id="sr-gear"></div>
        </details>
      </section>
      <section class="sr-result">
        <div class="sr-modes">
          <button type="button" data-mode="fast" aria-pressed="true"><b>快速生成</b><small id="sr-size">本地分层拼装</small></button>
          <button type="button" data-mode="chibi" aria-pressed="false"><b>本地 Q 版</b><small>全身 · 四向</small></button>
          <button type="button" data-mode="pixel" aria-pressed="false"><b>原图直转</b><small>本地 · 保留姿势</small></button>
          <button type="button" data-mode="detail" aria-pressed="false"><b>高还原生成</b><small>模型 · 原图重绘</small></button>
        </div>
        <label class="sr-check"><input type="checkbox" id="sr-vision"><span id="sr-vision-label"></span></label>
        <label id="sr-design" hidden>造型分析
          <select class="px-sel" id="sr-assist">
            <option value="local">纯本地 · 离线识别</option>
            <option value="text">文字 LLM · 参考设定</option>
            <option value="vision">看图 LLM · 参考立绘</option>
          </select>
        </label>
        <input id="sr-brief" hidden type="text" maxlength="160" autocomplete="off" aria-label="造型补充"
          placeholder="造型补充（可选），如黑色长裤、左胸金色月牙">
        <div id="sr-parts"></div>
        <div id="sr-note"></div>
        <div class="sr-row"><b id="sr-heading">正面候选</b><button id="sr-run" class="px-btn primary" disabled>生成三款</button></div>
        <div id="sr-options"></div>
        <div id="sr-directions"></div>
        <div class="sr-row" id="sr-flip-row" hidden>
          <span id="sr-flip-hint">如左右朝向与预期不符，可一键校正，不消耗生图额度。</span>
          <button type="button" class="px-btn" id="sr-flip"></button>
        </div>
        <div class="sr-row" id="sr-more" hidden><span>补全会发送原立绘和选中图，调用一次生图服务，可能计费。</span>
          <button class="px-btn" id="sr-turn">补全四向</button></div>
        <div id="sr-status" role="status">正在读取角色包…</div>
      </section>
    </main>
    <footer><span id="sr-dest"></span><button class="px-btn" id="sr-cancel">取消</button>
      <button class="px-btn primary" id="sr-apply" disabled></button></footer>`;
  document.body.appendChild(dialog);
  const get = id => dialog.querySelector("#sr-" + id);
  const buttons = [...dialog.querySelectorAll("[data-mode]")];
  const actor_id = actor.actor_id;
  let mode = "fast", page = 0, source, batch, selected = 0, busy = false;
  const completed = new Map();
  // Recolour the original local frames, so tweaking a swatch never re-runs a model
  // or accumulates rounding errors. Each slot's weight preserves its shading.
  const tints = new Map();
  const groups = {
    hair_color: {h:1, H:.65, D:.35, L:.84, P:.64},
    eye_color: {e:1, o:.58, E:.65},
    outfit_color: {j:1, k:.52, q:.67, v:.80, Q:.62},
    outfit_inner: {i:1, I:.76},
    outfit_accent: {J:1, y:.45, X:.60},
    accessory_color: {a:1, A:.62},
    n: {n:1, N:.53, B:.68},
  };
  function tinted(app) {
    if (!app || !tints.size || (mode !== "fast" && mode !== "chibi")) return app;
    const palette = {...app.custom_frames.palette};
    const result = {...app, custom_frames:{...app.custom_frames, palette}};
    const channel = (color, i) => parseInt(color.slice(i,i+2), 16);
    for (const [key,color] of tints) {
      const original = app[key] || palette[key];
      if (key in app) result[key] = color;
      for (const [slot,weight] of Object.entries(groups[key])) {
        if (!palette[slot]) continue;
        palette[slot] = "#" + [1,3,5].map(i => {
          const diff = channel(color,i) - channel(original,i);
          const val = Math.round(channel(palette[slot],i) + weight*diff);
          return Math.max(0,Math.min(255,val)).toString(16).padStart(2,"0");
        }).join("");
      }
    }
    if (tints.has("hair_color")) result.hair_shade = palette.H;
    return result;
  }
  const choice = () => tinted(completed.get(selected) || batch?.candidates[selected]);
  const activeSkills = () => [...get("skills").querySelectorAll("input:checked")].map(el => el.value);
  const message = (text, failed = false) => {
    get("status").textContent = text;
    get("status").classList.toggle("sr-error", failed);
  };
  get("title").textContent = actor.name + " · 按立绘生成";
  get("apply").textContent = onApply ? "应用到草稿" : "保存外观";
  get("dest").textContent = onApply ? "应用后可继续修改，保存才会生效" : "保存为像素小人，同步到同名角色";
  const overrides = {};
  const parts = [
    ["hair_style", "发型", [...PD_HAIR_STYLES, ["fluffy","蓬松短发"], ["buns","双丸子头"]]],
    ["outfit_style", "服装", [...PD_OUTFITS, ["highcollar","立领上衣"], ["layered","宽袖外套"], ["wide","宽袖裙"], ["gown","长裙"], ["cape","短披肩"]]],
    ["ornament", "配饰", [...PD_ACCESSORIES, ["shades","墨镜"], ["clip","发夹"], ["star","星形发夹"], ["ribbon","侧缎带"]]],
  ];
  const stature = ["stature", "身形", [["regular","标准身形"], ["tall","修长身形"]]];
  const layers = [
    ["hat", "帽子", [["rabbit","兔耳帽"]]],
    ["goggles", "护目镜", [["round","圆护目镜"], ["cross","交叉护目镜"]]],
    ["pants", "裤型", [["puff","灯笼裤"]]],
    ["bag", "背包", [["satchel","邮差包"]]],
    ["prop", "道具", [["wheel","纺车"]]],
  ];
  for (const item of [...parts, stature, ...layers]) {
    const [key, title, options] = item;
    const extra = !parts.includes(item);
    const select = document.createElement("select");
    select.name = key;
    select.className = "px-sel";
    select.setAttribute("aria-label", title);
    select.add(new Option(title + " · 自动", ""));
    if (layers.includes(item)) select.add(new Option(title + " · 无", "none"));
    for (const [value, label] of options) select.add(new Option(label, value));
    select.onchange = () => {
      overrides[key] = select.value;
      if (batch) message("部件已更新，重新生成三款后生效。");
    };
    get(extra ? "gear" : "parts").append(select);
  }
  function initSkills(items, resume) {
    if (!items?.length || get("skills").children.length) return;
    get("tools").hidden = false;
    const hint = get("hint"), initial = hint.textContent;
    for (const {id, label, hint:help} of items) {
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = id;
      box.checked = resume?.skills ? resume.skills.includes(id) : true;
      const wrap = document.createElement("label");
      wrap.title = help;
      wrap.append(box, label);
      wrap.onmouseenter = box.onfocus = () => { hint.textContent = help; };
      wrap.onmouseleave = box.onblur = () => { hint.textContent = initial; };
      box.onchange = () => {
        paint();
        if (batch) message("技能已更新，重新生成三款后生效。");
      };
      get("skills").append(wrap);
    }
  }
  function showColors(app) {
    const colors = get("colors");
    colors.replaceChildren();
    colors.hidden = !app || (mode !== "chibi" && (mode !== "fast" || !batch.skills?.includes("sprite-palette")));
    if (colors.hidden) return;
    const pixels = app.custom_frames.down.join("");
    const accessory = batch.gear?.bag ? ["n","挎包"] : ["accessory_color","配饰"];
    const layered = (mode === "chibi" && /[iI]/.test(pixels)) || batch.parts?.outfit_style === "layered" ||
      (batch.parts?.outfit_style === "jacket" && app.outfit_inner !== app.outfit_color);
    for (const [key,name] of [["hair_color","头发"],["eye_color","眼睛"],["outfit_color",layered ? "外套" : "衣料"],
                              ["outfit_inner","衣身"],["outfit_accent","滚边"],accessory]) {
      if (key === "outfit_inner" && !layered) continue;
      if (key === "accessory_color" && !/[aA]/.test(pixels)) continue;
      if (key === "outfit_accent" && !/[Jy]/.test(pixels)) continue;
      const chip = document.createElement("label");
      const swatch = document.createElement("input");
      const color = app[key] || app.custom_frames.palette[key];
      swatch.type = "color";
      swatch.value = color;
      swatch.setAttribute("aria-label", name + "颜色");
      swatch.onchange = () => {
        tints.set(key, swatch.value);
        paint();
        message("三款预览已同步调色。重新生成会恢复自动取色。");
      };
      chip.title = "调整" + name + "颜色 " + color;
      chip.append(swatch, name);
      colors.append(chip);
    }
    if (tints.size) {
      const reset = document.createElement("button");
      reset.className = "px-btn";
      reset.textContent = "还原配色";
      reset.onclick = () => { tints.clear(); paint(); message("已恢复本次生成的配色。"); };
      colors.append(reset);
    }
  }
  function preview(app, dir, height) {
    const cv = document.createElement("canvas");
    const image = pdSprite(app, dir, 0, "", "");
    cv.width = image.width;
    cv.height = image.height;
    const scale = mode === "fast" ? Math.max(1, Math.round(height / image.height)) : height / image.height;
    cv.style.width = Math.round(scale * image.width) + "px";
    cv.getContext("2d").drawImage(image, 0, 0);
    return cv;
  }
  function paint() {
    const app = choice();
    const four = !!app?.custom_frames.up;
    for (const [key, title, options] of [...parts, stature]) {
      const select = dialog.querySelector('select[name="' + key + '"]');
      const match = options.find(([value]) => value === batch?.parts?.[key]);
      select.options[0].textContent = match && !overrides[key] ? "自动 · " + match[1] : title + " · 自动";
    }
    get("extra").hidden = mode !== "fast";
    get("tools").hidden = mode === "pixel" || mode === "chibi" || !get("skills").childElementCount;
    get("vision").parentElement.hidden = mode === "pixel" || mode === "chibi";
    get("design").hidden = mode !== "chibi";
    get("brief").hidden = mode !== "chibi" || get("assist").value === "local";
    get("vision-label").textContent = mode === "detail" ? "额外调用视觉识别，提取原图细节" : "视觉识别发型、服装和配色";
    get("heading").textContent = mode === "pixel" ? "原图候选 · 32 × 48" :
        mode === "chibi" ? "四向候选 · 40 × 48" :
        mode === "detail" ? "正面候选 · 48 × 64" : "正面候选";
    const worn = layers.map(([key,,options]) => options.find(([value]) => value === batch?.gear?.[key])?.[1]);
    if (batch?.parts?.stature === "tall") worn.unshift("修长身形");
    get("worn").textContent = worn.filter(Boolean).join(" · ");
    get("size").textContent = app && mode === "fast"
      ? app.custom_frames.w + " × " + app.custom_frames.h + " · 分层拼装" : "本地分层拼装";
    get("enabled").textContent = "已启用 " + activeSkills().length + " / " + get("skills").childElementCount;
    showColors(app);
    get("options").replaceChildren();
    for (let n=0; n<3; n++) {
      const btn = document.createElement("button");
      const entry = tinted(batch?.candidates[n]);
      const label = document.createElement("small");
      if (mode === "chibi") label.textContent = ["均衡比例","饱满轮廓","清爽比例"][n];
      else if (mode === "pixel") label.textContent = ["原图比例","细节增强","紧凑色块"][n];
      else label.textContent = batch?.skills?.includes("sprite-costume") && mode === "fast"
          ? ["贴近原图","突出轮廓","简洁色块"][n] : "方案 " + (n+1);
      btn.setAttribute("aria-pressed", String(Boolean(entry) && n === selected));
      btn.disabled = !entry || busy;
      btn.onclick = () => { selected = n; paint(); message(choice().custom_frames.up ? "已选「" + label.textContent + "」，可预览四向。" : "已选正面，可直接使用或补全方向。"); };
      if (entry) btn.append(preview(entry, "down", mode === "fast" ? 128 : 144));
      btn.append(label);
      get("options").appendChild(btn);
    }
    get("directions").replaceChildren();
    if (four) {
      for (const [key, label] of [["down","正面"],["right","右侧"],["up","背面"],["left","左侧"]]) {
        const cell = document.createElement("div");
        cell.append(preview(app, key, (mode === "chibi" || mode === "detail") ? 96 : 64), label);
        get("directions").appendChild(cell);
      }
    }
    const canFlip = Boolean(app) && (mode === "detail" || mode === "pixel");
    get("flip-row").hidden = !canFlip;
    if (canFlip) {
      get("flip").textContent = four ? "互换左右侧" : "左右镜像";
      get("flip").disabled = busy;
    }
    get("more").hidden = !app || four;
    get("apply").disabled = busy || !app;
    get("run").disabled = busy || !source;
    get("run").textContent = batch ? "重新生成三款" : "生成三款";
    if (mode === "chibi") {
      get("note").textContent = {
        local:"本地推测画外衣物和鞋子，绘制三款完整四向。无需联网，不调用模型。",
        text:"向宿主 LLM 发送造型补充、外观摘录和测量数据，不发送图片。可能计费，四向由本地绘制。",
        vision:"向宿主多模态 LLM 发送立绘、造型补充和测量数据。可能计费，四向由本地绘制，不调用生图服务。"
      }[get("assist").value];
    } else get("note").textContent = mode === "pixel"
      ? "直接把立绘转为像素图，全程本地。保留原图姿势和裁切，推荐透明背景全身图。半身图补全请选高还原生成。"
      : (mode === "fast" ? "按立绘取色，手选部件优先。" : "仅将所选立绘交给宿主生图服务，重绘三款 48 × 64 高精全身小人，可能计费。") +
      (get("vision").checked ? " 还会将所选立绘发送给宿主视觉模型，可能计费。" : mode === "fast" ? " 全程本地处理。" : "");
    get("parts").hidden = mode !== "fast";
    buttons.forEach(btn => btn.setAttribute("aria-pressed", String(btn.dataset.mode === mode)));
  }
  function clear() {
    tints.clear();
    batch = null;
    selected = 0;
    completed.clear();
    paint();
    message(source ? "优先选择正面、发型和服装清晰的立绘。" : "本页没有可用立绘，请换页或检查角色包。", !source);
  }
  function block(flag) {
    busy = flag;
    dialog.setAttribute("aria-busy", String(flag));
    dialog.querySelectorAll("main button, main select, main input").forEach(el => { el.inert = flag; });
    get("apply").disabled = flag || !choice();
    get("run").disabled = flag || !source;
  }
  async function load(offset, resume) {
    block(true);
    try {
      const r = await runAction("skin_references", {actor_id, offset}, false);
      if (!dialog.open) return;
      initSkills(r.skills, resume);
      page = r.offset;
      get("pages").hidden = r.total <= 12;
      get("page").textContent = (1 + page / 12) + " / " + Math.ceil(r.total / 12);
      get("prev").disabled = page === 0;
      get("next").disabled = page + 12 >= r.total;
      get("thumbs").replaceChildren();
      function select(item) {
        source = item;
        get("main").hidden = !item;
        get("count").textContent = item ? "#" + item.index + "  " + item.tag : "";
        if (item) get("main").src = item.image;
        [...get("thumbs").children].forEach((node,i) => node.setAttribute("aria-pressed", String(r.items[i] === item)));
        clear();
      }
      for (const item of r.items) {
        const btn = document.createElement("button");
        const img = new Image();
        img.alt = "立绘 " + item.index + " " + item.tag;
        img.src = item.image;
        btn.append(img);
        btn.onclick = () => { if (source !== item) select(item); };
        get("thumbs").appendChild(btn);
      }
      const previous = resume && r.items.find(i => i.index === resume.index && i.revision === resume.revision);
      select(previous || r.items.find(i => i.index === actor.expression?.index) || r.items[0]);
      if (previous) {
        mode = resume.mode;
        batch = resume.batch;
        selected = resume.selected;
        get("vision").checked = resume.vision;
        get("assist").value = resume.assist || "local";
        get("brief").value = resume.brief || "";
        for (const select of dialog.querySelectorAll("select[name]")) {
          select.value = overrides[select.name] = resume.overrides?.[select.name] || "";
        }
        paint();
      } else if (resume) pendingSkinJobs.delete(actor_id);
    } catch (err) { message(err.message, true); }
    finally { block(false); }
    if (resume && pendingSkinJobs.get(actor_id) === resume && source && dialog.open) {
      await generate(resume.turn, resume);
    }
  }
  async function generate(turn, resume) {
    if (busy || !source) return;
    block(true);
    const start = resume?.start || Date.now();
    message(resume ? "正在恢复后台任务…" : "准备生成…");
    get("cancel").textContent = "转到后台";
    try {
      const vision = (mode === "fast" || mode === "detail") && !turn && get("vision").checked;
      const assist = mode === "chibi" ? get("assist").value : "local";
      const brief = assist === "local" ? "" : get("brief").value.trim();
      let job = resume?.job;
      if (!job) {
        const skills = turn ? batch.skills : mode === "pixel" ? ["sprite-turnaround"] : mode === "chibi" ? [] : activeSkills();
        job = await runAction("generate_reference_skin", {
          actor_id, mode:turn ? "views" : mode, index:source.index, revision:source.revision,
          vision, assist, design_note:brief, skills, selection:selected, parent_job:batch?.job_id, overrides:mode === "fast" ? overrides : {}
        }, false);
        pendingSkinJobs.set(actor_id, {job, start, page, mode, turn, vision, assist, brief, selected, skills, overrides:{...overrides},
          index:source.index, revision:source.revision, batch:turn ? batch : null});
        if (pendingSkinJobs.size > 24) pendingSkinJobs.delete(pendingSkinJobs.keys().next().value);
      }
      while (job.pending && dialog.open) {
        message(job.label + "… " + Math.round((Date.now()-start)/1000) + " 秒");
        await new Promise(resolve => setTimeout(resolve, mode === "fast" ? 350 : 1200));
        if (!dialog.open) return;
        job = await runAction("get_regen_job", {job_id:job.job_id}, false);
      }
      if (!dialog.open || job.actor_id !== actor_id) return;
      pendingSkinJobs.delete(actor_id);
      if (turn) {
        completed.set(selected, job.candidates[0]);
        message("已保留选中的正面，补全左右侧面和背面。");
      } else {
        batch = job;
        tints.clear();
        selected = 0;
        completed.clear();
        if (mode === "chibi") message({
          local:"已在本地绘制全身和四向。点击候选切换预览。",
          text:"已参考文字 LLM 的造型建议，四向绘制完成。",
          vision:"已参考看图 LLM 的造型建议，四向绘制完成。",
          fallback:"LLM 未返回可用造型，已改用纯本地识别绘制四向。"
        }[job.design_source]);
        else message((job.used_vision ? "已识别原立绘。" : "") + (mode === "fast" ? "点击候选预览四向。" :
          "可直接保存单面图。需要独立侧面和背面时，请点「补全四向」。"));
      }
    } catch (err) {
      if (err.serverRejected && dialog.open) pendingSkinJobs.delete(actor_id);
      message(err.message, true);
    } finally {
      get("cancel").textContent = "取消";
      block(false);
      paint();
      if (dialog.open && window.matchMedia("(max-width:620px)").matches) {
        get("status").scrollIntoView({block:"nearest"});
      }
    }
  }
  buttons.forEach(btn => btn.onclick = () => {
    if (mode !== btn.dataset.mode) { mode = btn.dataset.mode; clear(); }
  });
  get("assist").onchange = () => {
    paint();
    if (batch) message("造型分析方式已更新，重新生成三款后生效。");
  };
  get("brief").oninput = () => {
    if (batch) message("造型补充将在下次生成时发送给 LLM。");
  };
  get("vision").onchange = () => {
    paint();
    if (batch) message("识别设置将在下次生成候选时生效。");
  };
  get("prev").onclick = () => load(page-12);
  get("next").onclick = () => load(page+12);
  get("run").onclick = () => generate(false);
  get("turn").onclick = () => generate(true);
  get("flip").onclick = () => {
    const app = choice();
    if (!app || busy) return;
    const cf = app.custom_frames;
    if (cf.up && cf.left && cf.right) {
      completed.set(selected, {...app, custom_frames:{...cf, left:cf.right, right:cf.left}});
      paint();
      message("已互换左右侧面帧。");
    } else if (cf.down) {
      const mirrored = cf.down.map(row => [...row].reverse().join(""));
      const next = {...app, custom_frames:{...cf, down:mirrored}};
      if (completed.has(selected)) completed.set(selected, next);
      else if (batch?.candidates?.[selected]) batch.candidates[selected] = next;
      paint();
      message("已将当前正面候选左右镜像。");
    }
  };
  get("close").onclick = get("cancel").onclick = () => dialog.close();
  dialog.addEventListener("keydown", event => event.stopPropagation());
  dialog.onclose = () => {
    dialog.remove();
    if (pendingSkinJobs.has(actor_id)) toast("任务仍在后台，重新打开「按立绘生成」可查看结果");
  };
  get("apply").onclick = async () => {
    if (!choice() || busy) return;
    block(true);
    try {
      if (onApply) onApply(choice());
      else {
        await runAction("set_actor_appearance", {actor_id, appearance:choice(), map_style:"doll"});
        if (state.view === "characters") renderCharManager({preserveDraft:false});
      }
      dialog.close();
      toast(onApply ? "已应用到草稿，点击「保存外观」生效" : "已保存像素小人");
    } catch (err) { block(false); message(err.message, true); }
  };
  paint();
  dialog.showModal();
  const resume = pendingSkinJobs.get(actor_id);
  load(resume?.page || 0, resume);
}
