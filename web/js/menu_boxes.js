/* menu_boxes.js — 主菜单四入口（新建世界/世界列表/角色管理/设置）、右侧暖木 Box 联动、一站式三标签设置与局内 HUD 折叠 */
(function (global) {
  "use strict";

  const MENU = {
    activePanel: "", // "" | "new_world" | "world_list" | "characters" | "settings"
    settingsTab: "display", // "display" | "audio" | "ai"
    pluginSettings: null,
    pluginSettingsRequest: null,
    navCollapsed: false,
    minimapCollapsed: false,
    prevActorIds: new Set(),
    initialized: false,
  };

  function $(id) {
    return document.getElementById(id);
  }

  function isMainMenuView() {
    return global.state && (global.state.view === "hub" || global.state.view === "characters");
  }

  /* ── 1. 主菜单与右侧 Box 统一演出控制器 ── */
  function openMenuPanel(panelId) {
    MENU.activePanel = panelId || "";
    const shell = $("title-stage-shell");
    const box = $("menu-right-box");
    const hero = $("title-hero-overlay");
    if (!shell || !box) return;

    const hasPanel = Boolean(MENU.activePanel);
    shell.dataset.menuPanel = MENU.activePanel;
    shell.classList.toggle("panel-open", hasPanel);
    if (hero) hero.classList.toggle("buttons-hidden", hasPanel);
    box.classList.toggle("open", hasPanel);
    box.classList.toggle("wide", MENU.activePanel === "characters");

    // 切换 4 个子面板可见性
    for (const pid of ["new_world", "world_list", "characters", "settings"]) {
      const pane = $("mpane-" + pid);
      if (pane) pane.classList.toggle("hidden", MENU.activePanel !== pid);
    }

    const titles = {
      new_world: "新建世界",
      world_list: "世界列表",
      characters: "角色管理",
      settings: "游戏设置",
    };
    const icons = {
      new_world: "new_world",
      world_list: "world_list",
      characters: "characters",
      settings: "settings",
    };
    if ($("menu-box-title")) $("menu-box-title").textContent = titles[MENU.activePanel] || "";
    const ico = $("menu-box-ico");
    if (ico && icons[MENU.activePanel]) {
      ico.dataset.atlasIcon = icons[MENU.activePanel];
      if (global.PixelAtlas) global.PixelAtlas.renderIconCanvas(ico);
    }

    // 调整左侧动态舞台重心与演出模式
    if (global.TitleStage) {
      if (MENU.activePanel === "characters") {
        global.TitleStage.setShowcaseMode(true, 0.24);
      } else if (hasPanel) {
        global.TitleStage.setShowcaseMode(false, 0.28);
        global.TitleStage.setPreviewMood(null);
      } else {
        global.TitleStage.setShowcaseMode(false, 0.50);
        global.TitleStage.setPreviewMood(null);
      }
    }

    // 面板专属数据同步
    if (MENU.activePanel === "world_list") {
      if (typeof global.renderWorldHub === "function") global.renderWorldHub();
    } else if (MENU.activePanel === "new_world") {
      renderNewWorldPane();
    } else if (MENU.activePanel === "characters") {
      if (global.state) global.state.view = "characters";
      if (typeof global.renderViewShell === "function") global.renderViewShell();
      if (typeof global.renderCharManager === "function") {
        global.renderCharManager({ preserveDraft: false });
      }
      syncSelectedActorToStage();
    } else if (MENU.activePanel === "settings") {
      renderSettingsPane();
    } else {
      // 返回主菜单 4 按钮状态
      if (global.state && global.state.view === "characters") {
        global.state.view = "hub";
        if (typeof global.renderViewShell === "function") global.renderViewShell();
      }
    }

    if (global.PixelAtlas) global.PixelAtlas.renderAllUiIcons(box);
  }

  function closeMenuPanel() {
    if (MENU.activePanel === "characters" && typeof global.confirmDiscardCmDraft === "function") {
      global.confirmDiscardCmDraft(() => openMenuPanel(""));
      return;
    }
    openMenuPanel("");
  }

  /* ── 2. 角色管理联动左侧舞台（选中/切换/新增角色退场与左进） ── */
  function syncSelectedActorToStage(forceArrival) {
    if (!global.TitleStage || !global.state || !global.state.snap) return;
    if (MENU.activePanel !== "characters") return;
    const actors = global.getCmManagedActors(global.state.snap).list;
    const curId = global.state.cmActorId || "";
    const act = actors.find((a) => a.actor_id === curId) || actors.find((a) => !a.is_player) || actors[0];
    if (!act) return;
    if (forceArrival) {
      global.TitleStage.triggerActorArrival(act);
    } else {
      const draft = global.state.cmAppearanceDirty && global.state.cmDraft ? global.state.cmDraft : null;
      global.TitleStage.focusActor(act, draft);
    }
  }

  function syncTitleEnvBadge() {
    const ts = global.TitleStage;
    if (!ts) return;
    const prefs = ts.getStagePrefs();
    const effP = ts.effectivePeriod();
    const effW = ts.effectiveWeather();
    const sceneItem = ts.SCENES.find((s) => s.id === prefs.scene) || ts.SCENES[0];
    const pMap = { dawn: "清晨", day: "白天", dusk: "黄昏", night: "夜晚" };
    const wMap = { clear: "晴朗", sakura: "樱吹雪", rain: "细雨", snow: "飘雪", cloudy: "多云" };
    if ($("title-scene-text")) $("title-scene-text").textContent = sceneItem.label;
    if ($("title-clock-text")) $("title-clock-text").textContent = pMap[effP] || "白天";
    if ($("title-weather-text")) $("title-weather-text").textContent = wMap[effW] || "晴朗";
    const clockIco = $("title-clock-ico");
    if (clockIco) {
      clockIco.dataset.atlasIcon = effP === "night" ? "moon" : (effW === "rain" ? "rain" : "sun");
      if (global.PixelAtlas) global.PixelAtlas.renderIconCanvas(clockIco);
    }
  }

  function renderTitleBgPopover() {
    const pop = $("title-bg-popover");
    const ts = global.TitleStage;
    if (!pop || !ts) return;
    const prefs = ts.getStagePrefs();
    pop.innerHTML =
      '<div class="tbg-row"><span class="tbg-lbl">场景</span><div class="tbg-opts">'
      + ts.SCENES.map((s) => '<button type="button" class="tbg-opt' + (prefs.scene === s.id ? " active" : "") + '" data-tbg-scene="' + s.id + '">' + s.label + '</button>').join("")
      + '</div></div>'
      + '<div class="tbg-row"><span class="tbg-lbl">天色</span><div class="tbg-opts">'
      + ts.PERIODS.map((p) => '<button type="button" class="tbg-opt' + (prefs.period === p.id ? " active" : "") + '" data-tbg-period="' + p.id + '">' + p.label + '</button>').join("")
      + '</div></div>'
      + '<div class="tbg-row"><span class="tbg-lbl">天气</span><div class="tbg-opts">'
      + ts.WEATHERS.map((w) => '<button type="button" class="tbg-opt' + (prefs.weather === w.id ? " active" : "") + '" data-tbg-weather="' + w.id + '">' + w.label + '</button>').join("")
      + '</div></div>';

    pop.querySelectorAll("[data-tbg-scene]").forEach((b) => {
      b.onclick = () => {
        ts.saveStagePrefs({ scene: b.dataset.tbgScene });
        syncTitleEnvBadge();
        renderTitleBgPopover();
        if (MENU.activePanel === "settings") renderSettingsPane();
      };
    });
    pop.querySelectorAll("[data-tbg-period]").forEach((b) => {
      b.onclick = () => {
        ts.saveStagePrefs({ period: b.dataset.tbgPeriod });
        syncTitleEnvBadge();
        renderTitleBgPopover();
        if (MENU.activePanel === "settings") renderSettingsPane();
      };
    });
    pop.querySelectorAll("[data-tbg-weather]").forEach((b) => {
      b.onclick = () => {
        ts.saveStagePrefs({ weather: b.dataset.tbgWeather });
        global.retryPhaseWeather?.();
        syncTitleEnvBadge();
        renderTitleBgPopover();
        if (MENU.activePanel === "settings") renderSettingsPane();
      };
    });
  }

  function notifySnapshotUpdated(snap) {
    if (!snap) return;
    const currentActors = global.getCmManagedActors(snap).list.filter(a => a.actor_status !== "missing");
    const nextIds = new Set(currentActors.map((a) => a.actor_id));

    let newlyAdded = null;
    if (MENU.prevActorIds.size > 0) {
      for (const a of currentActors) {
        if (!MENU.prevActorIds.has(a.actor_id)) {
          newlyAdded = a;
          break;
        }
      }
    }
    MENU.prevActorIds = nextIds;

    if (global.TitleStage) {
      global.TitleStage.syncFromSnapshot(snap, currentActors);
      if (newlyAdded && isMainMenuView()) {
        if (MENU.activePanel === "characters") {
          global.TitleStage.triggerActorArrival(newlyAdded);
        }
      } else if (MENU.activePanel === "characters") {
        syncSelectedActorToStage(false);
      }
    }

    syncTitleEnvBadge();
    if (MENU.activePanel === "new_world") renderNewWorldPane();
  }

  /* ── 3. 新建世界面板（整合原 4 种建世界方式为游戏向导卡片） ── */
  function renderNewWorldPane() {}

  /* ── 4. 一站式三标签设置面板（主菜单 + 局内通用） ── */
  function loadPluginSettings() {
    if (!MENU.pluginSettingsRequest) {
      MENU.pluginSettingsRequest = global.runAction("get_plugin_settings", {}, false)
        .then(({ settings }) => {
          if (settings) {
            MENU.pluginSettings = settings;
            renderSettingsAiTab();
          }
          return MENU.pluginSettings;
        })
        .catch(() => MENU.pluginSettings)
        .finally(() => { MENU.pluginSettingsRequest = null; });
    }
    return MENU.pluginSettingsRequest;
  }

  function windowPrefsMarkup(inSettings, options) {
    const fromSidebar = Boolean(options && options.fromSidebar);
    const sizes = [[1280, 720], [1440, 900], [1600, 960], [1920, 1080]];
    const modes = { window: "自定义窗口", maximized: "最大化", fullscreen: "全屏启动" };
    return '<fieldset class="native-window-prefs" disabled>'
      + (inSettings ? '<legend>独立桌面窗口</legend>' : '')
      + '<div class="native-window-controls" role="group" aria-label="预设尺寸">'
      + sizes.map(([w, h]) => `<button type="button" class="px-btn" data-size="${w},${h}" aria-pressed="false">${w}×${h}</button>`).join("")
      + '</div><div class="native-window-controls">'
      + '<label>宽 <input type="number" class="px-inp" name="window_width" min="800" max="7680" value="1440"></label>'
      + '<span aria-hidden="true">×</span>'
      + '<label>高 <input type="number" class="px-inp" name="window_height" min="600" max="4320" value="900"></label>'
      + '</div><div class="rpg-seg" role="group" aria-label="启动模式">'
      + Object.entries(modes).map(([mode, label]) => `<button type="button" class="rpg-seg-btn" data-window-mode="${mode}" aria-pressed="false">${label}</button>`).join("")
      + '</div><div class="native-window-controls">'
      + '<label class="rpg-check"><input type="checkbox" name="sidebar_open_launcher" checked><span>点击侧边栏「文字世界」时直接弹出此启动选项</span></label>'
      + '</div><div class="native-window-controls native-window-actions">'
      + (inSettings ? '<button type="button" class="px-btn" data-window-save>保存窗口设置</button>' : '')
      + '<button type="button" class="px-btn primary" data-window-launch>'
      + (inSettings ? '立即在独立窗口打开' : '立即启动独立窗口') + '</button>'
      + (fromSidebar ? '<button type="button" class="px-btn" data-window-stay>留在内置页面</button>' : '')
      + '<button type="button" class="px-btn' + (inSettings ? ' hidden' : '') + '" data-window-copy>复制链接（备用）</button>'
      + '</div><div class="hidden" data-window-share>'
      + '<p class="native-window-status" role="status"></p>'
      + '<input class="px-inp hidden" data-window-link aria-label="独立窗口备用链接" readonly spellcheck="false">'
      + '</div></fieldset>';
  }

  function bindWindowPrefs(panel, getUrl) {
    const width = panel.elements.window_width;
    const height = panel.elements.window_height;
    const sidebarChk = panel.elements.sidebar_open_launcher;
    const sizeBtns = panel.querySelectorAll("[data-size]");
    const modeBtns = panel.querySelectorAll("[data-window-mode]");
    const launchBtn = panel.querySelector("[data-window-launch]");
    const stayBtn = panel.querySelector("[data-window-stay]");
    const saveBtn = panel.querySelector("[data-window-save]");
    const copyBtn = panel.querySelector("[data-window-copy]");
    const share = panel.querySelector("[data-window-share]");
    const status = share.querySelector("[role=status]");
    const link = share.querySelector("[data-window-link]");
    let mode = "window";
    let linkCreatedAt = 0;
    const markSelected = (btn, active, cls) => {
      btn.classList.toggle(cls, active);
      btn.setAttribute("aria-pressed", String(active));
    };
    const syncSizes = () => sizeBtns.forEach((btn) => markSelected(btn, btn.dataset.size === `${width.value},${height.value}`, "eye-on"));
    const selectMode = (value) => {
      mode = value;
      modeBtns.forEach((btn) => markSelected(btn, btn.dataset.windowMode === mode, "active"));
    };
    const applyPrefs = (settings) => {
      width.value = settings?.window_width ?? 1440;
      height.value = settings?.window_height ?? 900;
      selectMode(settings?.window_mode ?? "window");
      if (sidebarChk) sidebarChk.checked = settings?.sidebar_open_launcher !== false;
      syncSizes();
    };
    applyPrefs(MENU.pluginSettings);
    loadPluginSettings().then((settings) => {
      applyPrefs(settings);
      panel.disabled = false;
    });
    for (const btn of sizeBtns) {
      btn.onclick = () => {
        [width.value, height.value] = btn.dataset.size.split(",");
        syncSizes();
      };
    }
    width.oninput = height.oninput = syncSizes;
    for (const btn of modeBtns) btn.onclick = () => selectMode(btn.dataset.windowMode);
    if (stayBtn) stayBtn.onclick = () => { if (typeof global.closeModal === "function") global.closeModal(); };
    if (sidebarChk) sidebarChk.onchange = async () => {
      const checked = Boolean(sidebarChk.checked);
      try {
        const { settings } = await global.runAction("save_plugin_settings", {
          settings: { sidebar_open_launcher: checked },
        }, false);
        MENU.pluginSettings = settings;
        global.toast(checked ? "已开启：点击侧边栏将直接弹出窗口启动选项" : "已关闭：点击侧边栏将直接进入内置页面");
      } catch (err) {
        sidebarChk.checked = !checked;
        global.toast(err.message || "设置保存失败", true);
      }
    };
    const currentPrefs = () => ({ width: width.valueAsNumber, height: height.valueAsNumber, mode });
    if (saveBtn) saveBtn.onclick = async () => {
      panel.disabled = true;
      const prefs = currentPrefs();
      try {
        const { settings } = await global.runAction("save_plugin_settings", { settings: {
          window_width: prefs.width,
          window_height: prefs.height,
          window_mode: prefs.mode,
          ...(sidebarChk ? { sidebar_open_launcher: Boolean(sidebarChk.checked) } : {}),
        } }, false);
        MENU.pluginSettings = settings;
        applyPrefs(settings);
        global.toast("窗口设置已保存");
      } catch (err) {
        global.toast(err.message || "窗口设置保存失败", true);
      } finally {
        panel.disabled = false;
      }
    };
    const showLink = async () => {
      const { url } = await global.runAction("get_standalone_link", { url: getUrl() }, false);
      linkCreatedAt = Date.now();
      link.value = url;
      share.classList.remove("hidden");
      link.classList.remove("hidden");
      status.textContent = "请在 90 秒内把链接粘贴到系统浏览器。链接只能使用一次。";
    };
    copyBtn.onclick = async () => {
      copyBtn.disabled = true;
      try {
        if (Date.now() - linkCreatedAt > 60000) await showLink();
        try {
          await navigator.clipboard.writeText(link.value);
          global.toast("已复制独立窗口链接");
        } catch {
          link.select();
          global.toast("请按 Ctrl+C 复制备用链接");
        }
        linkCreatedAt = 0;
      } catch {
        share.classList.remove("hidden");
        status.textContent = "暂时无法生成备用链接，请重试。";
      } finally {
        copyBtn.disabled = false;
      }
    };
    launchBtn.onclick = async () => {
      panel.disabled = true;
      try {
        const res = await global.runAction("open_native_window", { url: getUrl(), ...currentPrefs(), save_prefs: true }, false);
        if (global.MenuBGM) global.MenuBGM.yieldToStandalone();
        MENU.pluginSettings = { ...MENU.pluginSettings, ...res.settings };
        applyPrefs(MENU.pluginSettings);
        share.classList.add("hidden");
        link.classList.add("hidden");
        link.value = "";
        linkCreatedAt = 0;
        global.toast(res.message);
      } catch (err) {
        global.toast(err.message || "独立窗口启动失败", true);
        copyBtn.classList.remove("hidden");
        try {
          await showLink();
        } catch {
          share.classList.remove("hidden");
          status.textContent = "独立窗口启动失败，可点击「复制链接（备用）」重试。";
        }
      } finally {
        panel.disabled = false;
      }
    };
  }

  function openNativeWindowDialog(url, options) {
    if (options && options.fromSidebar && global.MenuBGM) {
      global.MenuBGM.setLauncherPending(true);
    }
    global.showModal("独立游戏窗口", windowPrefsMarkup(false, options), []);
    bindWindowPrefs($("modal-body").querySelector(".native-window-prefs"), () => url);
  }

  function switchSettingsTab(tabId, scopePrefix) {
    MENU.settingsTab = tabId || "display";
    const prefix = scopePrefix || "ms";
    document.querySelectorAll("." + prefix + "-tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.stab === MENU.settingsTab);
    });
    for (const t of ["display", "audio", "ai"]) {
      const p = $(prefix + "-pane-" + t);
      if (p) p.classList.toggle("hidden", MENU.settingsTab !== t);
    }
    if (MENU.settingsTab === "ai" && !MENU.pluginSettings) {
      void loadPluginSettings();
    }
  }

  function applyVisualPrefsToRuntime(prefs) {
    global.retryPhaseWeather?.();
    // 1. 同步全局 CSS 像素倍率变量（严格整数倍）
    document.documentElement.style.setProperty("--px-scale", String(prefs.pixelScale || 3));
    // 2. 同步局内画布缩放与离屏地形缓存刷新
    if (global.state) {
      global.state.terrainCache = null;
      if (global.state.view === "world") {
        if (typeof global.renderViewport === "function") global.renderViewport();
      }
    }
    // 3. 同步主菜单动态舞台像素倍率
    if (global.TitleStage) {
      global.TitleStage.refreshWeather();
    }
    updatePhaseWeatherHints();
  }

  function updatePhaseWeatherHints() {
    const mode = global.TerrainRenderer?.getVisualPrefs().phaseWeatherMode;
    const inWorld = global.state?.view === "world";
    const status = global.PhaseWeather?.getStatus(inWorld ? "town" : "title");
    const labels = {
      baking: "正在生成天气效果…",
      full: "地形和物件天气已启用",
      webgl: "WebGL 实时天气已启用",
      cpu: "兼容模式 · CPU 画面与普通粒子",
      sprites: "轻量模式 · 物件天气与普通叠层",
      standard: "兼容模式 · 普通天气效果",
      idle: "等待雨、雪或樱吹雪",
    };
    const text = mode === "off" ? "已关闭 · 普通天气效果"
      : mode === "title_only" && inWorld ? "仅主菜单 · 此处使用普通天气"
      : inWorld && global.state?.snap?.space?.space_kind !== "town" ? "室内 · 普通天气效果"
      : labels[status] || labels.standard;
    document.querySelectorAll("[data-phase-weather-status]").forEach((hint) => {
      if (hint.textContent !== text) hint.textContent = text;
    });
  }

  global.addEventListener("phase-weather-status", updatePhaseWeatherHints);

  function renderSettingsPane(targetContainerId, scopePrefix) {
    const host = $(targetContainerId || "mpane-settings-body");
    if (!host) return;
    const prefix = scopePrefix || "ms";
    const prefs = global.TerrainRenderer ? global.TerrainRenderer.getVisualPrefs() : {
      pixelScale: 3, enableShadows: true, enableAtmosphere: true, enableRichTiles: true, phaseWeatherMode: "full",
    };
    const soundOn = global.state ? Boolean(global.state.soundEnabled) : true;
    const rainOn = global.state ? Boolean(global.state.rainSoundEnabled) : true;
    const menuBgmOn = global.state ? Boolean(global.state.menuBgmEnabled) : true;
    const townAudio = global.TownAudio?.settings();
    const audioRange = (name,label,value) => {
      const pct=Math.round(value*100);
      return '<div class="rpg-set-row"><label class="rpg-set-lbl" for="'+prefix+'-rng-'+name+'">'+label+'</label>'+
        '<div style="display:flex;align-items:center;gap:8px;"><input type="range" min="0" max="100" step="1" id="'+prefix+
        '-rng-'+name+'" value="'+pct+'" style="width:120px"><span class="px-num" style="min-width:36px" id="'+prefix+
        '-val-'+name+'">'+pct+'%</span></div></div>';
    };
    const menuBgmPct = Math.round((global.state && Number.isFinite(Number(global.state.menuBgmVolume)) ? Number(global.state.menuBgmVolume) : 0.45) * 100);
    const stagePrefs = global.TitleStage ? global.TitleStage.getStagePrefs() : { scene: "academy", period: "auto", weather: "auto" };
    const snap = global.state && global.state.snap;
    const palettes = (snap && snap.palettes) || [];
    const curPalId = (snap && snap.space && snap.space.palette_id) || "warm_stardew";

    host.innerHTML =
      '<div class="rpg-subtabs">'
      + '<button type="button" class="rpg-subtab ' + prefix + '-tab-btn' + (MENU.settingsTab === "display" ? " active" : "") + '" data-stab="display">画面与显示</button>'
      + '<button type="button" class="rpg-subtab ' + prefix + '-tab-btn' + (MENU.settingsTab === "audio" ? " active" : "") + '" data-stab="audio">封面与声音</button>'
      + '<button type="button" class="rpg-subtab ' + prefix + '-tab-btn' + (MENU.settingsTab === "ai" ? " active" : "") + '" data-stab="ai">AI 与世界规则</button>'
      + '</div>'

      // Tab 1: 画面与显示
      + '<div id="' + prefix + '-pane-display" class="rpg-set-pane' + (MENU.settingsTab !== "display" ? " hidden" : "") + '">'
      + '  <div class="rpg-set-group">'
      + '    <div class="rpg-set-row" data-pixel-pack-download></div>'
      + '    <div class="rpg-set-row">'
      + '      <div><div class="rpg-set-lbl">动态相场天气</div><div class="rpg-set-hint" data-phase-weather-status aria-live="polite"></div></div>'
      + '      <div class="rpg-seg" id="' + prefix + '-phase-seg" role="group" aria-label="动态相场天气">'
      +          [["off", "关闭"], ["title_only", "仅主菜单"], ["full", "完整"]].map(([mode, label]) => {
        const active = prefs.phaseWeatherMode === mode;
        return '<button type="button" class="rpg-seg-btn' + (active ? " active" : "") + '" data-phase-mode="' + mode + '" aria-pressed="' + active + '">' + label + '</button>';
      }).join("")
      + '      </div>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">像素颗粒度倍率</div>'
      + '      <div class="rpg-seg" id="' + prefix + '-scale-seg">'
      +          [2, 3, 4].map((s) => '<button type="button" class="rpg-seg-btn' + (prefs.pixelScale === s ? " active" : "") + '" data-scale="' + s + '">' + s + '×</button>').join("")
      + '      </div>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">16×16 自动拼接高精地块</div>'
      + '      <label class="rpg-check"><input type="checkbox" id="' + prefix + '-chk-rich"' + (prefs.enableRichTiles ? " checked" : "") + '><span>开启</span></label>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">建筑投影与物件接触阴影</div>'
      + '      <label class="rpg-check"><input type="checkbox" id="' + prefix + '-chk-shadows"' + (prefs.enableShadows ? " checked" : "") + '><span>开启</span></label>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">大气光影与昼夜灯晕</div>'
      + '      <label class="rpg-check"><input type="checkbox" id="' + prefix + '-chk-atmo"' + (prefs.enableAtmosphere ? " checked" : "") + '><span>开启</span></label>'
      + '    </div>'
      + (palettes.length ? (
        '    <div class="rpg-set-row">'
        + '      <div class="rpg-set-lbl">当前空间调色板</div>'
        + '      <select class="px-sel rpg-sel" id="' + prefix + '-sel-pal">'
        +          palettes.map((p) => '<option value="' + escapeHtml(p.palette_id) + '"' + (p.palette_id === curPalId ? " selected" : "") + '>' + escapeHtml(p.name) + '</option>').join("")
        + '      </select>'
        + '    </div>'
      ) : "")
      + '  </div>'
      + windowPrefsMarkup(true)
      + '</div>'

      // Tab 2: 封面与声音（持久化自定义主菜单场景/天色/天气 + 音效）
      + '<div id="' + prefix + '-pane-audio" class="rpg-set-pane' + (MENU.settingsTab !== "audio" ? " hidden" : "") + '">'
      + '  <div class="rpg-set-group">'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">主菜单背景场景</div>'
      + '      <div class="rpg-seg">'
      +          (global.TitleStage ? global.TitleStage.SCENES : []).map((s) =>
                  '<button type="button" class="rpg-seg-btn ' + prefix + '-scene-btn' + (stagePrefs.scene === s.id ? " active" : "") + '" data-scene="' + s.id + '">' + s.label + '</button>'
                ).join("")
      + '      </div>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">主菜单天色时段</div>'
      + '      <div class="rpg-seg">'
      +          (global.TitleStage ? global.TitleStage.PERIODS : []).map((p) =>
                  '<button type="button" class="rpg-seg-btn ' + prefix + '-period-btn' + (stagePrefs.period === p.id ? " active" : "") + '" data-period="' + p.id + '">' + p.label + '</button>'
                ).join("")
      + '      </div>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">主菜单天气效果</div>'
      + '      <div class="rpg-seg">'
      +          (global.TitleStage ? global.TitleStage.WEATHERS : []).map((w) =>
                  '<button type="button" class="rpg-seg-btn ' + prefix + '-weather-btn' + (stagePrefs.weather === w.id ? " active" : "") + '" data-weather="' + w.id + '">' + w.label + '</button>'
                ).join("")
      + '      </div>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">主菜单背景音乐</div>'
      + '      <label class="rpg-check"><input type="checkbox" id="' + prefix + '-chk-menu-bgm"' + (menuBgmOn ? " checked" : "") + '><span>开启</span></label>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">主菜单音乐音量</div>'
      + '      <div style="display:flex;align-items:center;gap:8px;">'
      + '        <input type="range" id="' + prefix + '-rng-menu-bgm" min="0" max="100" step="5" value="' + menuBgmPct + '" style="width:120px;">'
      + '        <span class="px-num" id="' + prefix + '-val-menu-bgm" style="min-width:34px;text-align:right;font-size:11px;">' + menuBgmPct + '%</span>'
      + '      </div>'
      + '    </div>'
      + (townAudio?'<div class="rpg-set-row"><div class="rpg-set-lbl">经营模式配乐'+
          (townAudio.playing?" · "+escapeHtml(townAudio.title):"")+'</div>'+
          '<label class="rpg-check"><input type="checkbox" id="'+prefix+'-chk-town-bgm"'+(townAudio.enabled?" checked":"")+
          '><span>开启</span></label></div>'+audioRange("town-bgm","经营配乐音量",townAudio.volume)+
          audioRange("effects","游戏音效音量",townAudio.effects):"")
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">游戏音效与环境声</div>'
      + '      <label class="rpg-check"><input type="checkbox" id="' + prefix + '-chk-sound"' + (soundOn ? " checked" : "") + '><span>开启</span></label>'
      + '    </div>'
      + '    <div class="rpg-set-row">'
      + '      <div class="rpg-set-lbl">雨天环境雨声</div>'
      + '      <label class="rpg-check"><input type="checkbox" id="' + prefix + '-chk-rain"' + (rainOn ? " checked" : "") + '><span>开启</span></label>'
      + '    </div>'
      + '  </div>'
      + '</div>'

      // Tab 3: AI 与世界规则（直连 settings_store）
      + '<div id="' + prefix + '-pane-ai" class="rpg-set-pane' + (MENU.settingsTab !== "ai" ? " hidden" : "") + '">'
      + '  <div id="' + prefix + '-ai-body" class="rpg-set-group"><div class="rpg-set-hint">读取配置中…</div></div>'
      + '</div>';

    // 绑定标签页切换
    host.querySelectorAll("." + prefix + "-tab-btn").forEach((btn) => {
      btn.onclick = () => switchSettingsTab(btn.dataset.stab, prefix);
    });
    global.mountPixelPackDownload(host.querySelector("[data-pixel-pack-download]"));
    bindWindowPrefs(host.querySelector(".native-window-prefs"), () => global.standaloneWorldUrl());
    updatePhaseWeatherHints();
    const phaseButtons = host.querySelectorAll("#" + prefix + "-phase-seg [data-phase-mode]");
    phaseButtons.forEach((btn) => {
      btn.onclick = () => {
        const next = global.TerrainRenderer.saveVisualPrefs({ phaseWeatherMode: btn.dataset.phaseMode });
        phaseButtons.forEach((button) => {
          const active = next.phaseWeatherMode === button.dataset.phaseMode;
          button.classList.toggle("active", active);
          button.setAttribute("aria-pressed", String(active));
        });
        applyVisualPrefsToRuntime(next);
      };
    });
    // 绑定画面显示偏好
    host.querySelectorAll("#" + prefix + "-scale-seg .rpg-seg-btn").forEach((btn) => {
      btn.onclick = () => {
        const sc = Number(btn.dataset.scale || 3);
        const next = global.TerrainRenderer.saveVisualPrefs({ pixelScale: sc });
        host.querySelectorAll("#" + prefix + "-scale-seg .rpg-seg-btn").forEach((b) => b.classList.toggle("active", Number(b.dataset.scale) === sc));
        applyVisualPrefsToRuntime(next);
        if (typeof global.toast === "function") global.toast("像素颗粒度已切换为 " + sc + "× 整数倍");
      };
    });
    const bindChk = (id, key) => {
      const inp = $(id);
      if (!inp) return;
      inp.onchange = () => {
        const next = global.TerrainRenderer.saveVisualPrefs({ [key]: inp.checked });
        applyVisualPrefsToRuntime(next);
      };
    };
    bindChk(prefix + "-chk-rich", "enableRichTiles");
    bindChk(prefix + "-chk-shadows", "enableShadows");
    bindChk(prefix + "-chk-atmo", "enableAtmosphere");

    const palSel = $(prefix + "-sel-pal");
    if (palSel) {
      palSel.onchange = () => {
        if (typeof global.runAction === "function") {
          global.runAction("set_space_palette", { palette_id: palSel.value })
            .then(() => { if (typeof global.toast === "function") global.toast("已切换空间调色板"); })
            .catch((e) => { if (typeof global.toast === "function") global.toast(e.message, true); });
        }
      };
    }

    const menuBgmChk = $(prefix + "-chk-menu-bgm");
    const menuBgmRng = $(prefix + "-rng-menu-bgm");
    const menuBgmVal = $(prefix + "-val-menu-bgm");
    if (menuBgmChk) {
      menuBgmChk.onchange = () => {
        if (global.MenuBGM) {
          global.MenuBGM.setEnabled(Boolean(menuBgmChk.checked));
          if (menuBgmRng && global.state) {
            const pct = Math.round(Number(global.state.menuBgmVolume || 0) * 100);
            menuBgmRng.value = String(pct);
            if (menuBgmVal) menuBgmVal.textContent = pct + "%";
          }
        }
      };
    }
    if (menuBgmRng) {
      menuBgmRng.oninput = () => {
        const pct = Math.max(0, Math.min(100, Number(menuBgmRng.value) || 0));
        if (menuBgmVal) menuBgmVal.textContent = pct + "%";
        if (global.MenuBGM) {
          global.MenuBGM.setVolume(pct / 100);
          if (menuBgmChk && global.state) menuBgmChk.checked = Boolean(global.state.menuBgmEnabled);
        }
      };
    }
    if(townAudio){
      const townChk=$(prefix+"-chk-town-bgm");
      const townRng=$(prefix+"-rng-town-bgm");
      const fxRng=$(prefix+"-rng-effects");
      townChk.onchange=()=>{
        global.TownAudio.set({enabled:townChk.checked});
        const pct=Math.round(global.TownAudio.settings().volume*100);
        townRng.value=String(pct);
        $(prefix+"-val-town-bgm").textContent=pct+"%";
      };
      townRng.oninput=()=>{
        global.TownAudio.set({volume:Number(townRng.value)/100});
        townChk.checked=global.TownAudio.settings().enabled;
        $(prefix+"-val-town-bgm").textContent=townRng.value+"%";
      };
      fxRng.oninput=()=>{
        global.TownAudio.set({effects:Number(fxRng.value)/100});
        $(prefix+"-val-effects").textContent=fxRng.value+"%";
      };
    }
    const soundChk = $(prefix + "-chk-sound");
    if (soundChk) {
      soundChk.onchange = () => {
        if (global.state) {
          global.state.soundEnabled = Boolean(soundChk.checked);
          localStorage.setItem("nanami_world_sound", global.state.soundEnabled ? "1" : "0");
          if (typeof global.syncSoundBtn === "function") global.syncSoundBtn();
          if (global.SoundFX) {
            if (global.state.soundEnabled) { global.SoundFX.unlock(); global.SoundFX.switchToggle(true); }
            else global.SoundFX.silence();
          }
          if (typeof global.syncWorldAudio === "function") global.syncWorldAudio();
        }
      };
    }
    const rainChk = $(prefix + "-chk-rain");
    if (rainChk) {
      rainChk.onchange = () => {
        if (global.state) {
          global.state.rainSoundEnabled = Boolean(rainChk.checked);
          localStorage.setItem("nanami_world_rain_sound", global.state.rainSoundEnabled ? "1" : "0");
          if (typeof global.syncWorldAudio === "function") global.syncWorldAudio();
        }
      };
    }
    host.querySelectorAll("." + prefix + "-scene-btn").forEach((btn) => {
      btn.onclick = () => {
        if (!global.TitleStage) return;
        global.TitleStage.saveStagePrefs({ scene: btn.dataset.scene });
        host.querySelectorAll("." + prefix + "-scene-btn").forEach((b) => b.classList.toggle("active", b.dataset.scene === btn.dataset.scene));
        syncTitleEnvBadge();
        renderTitleBgPopover();
      };
    });
    host.querySelectorAll("." + prefix + "-period-btn").forEach((btn) => {
      btn.onclick = () => {
        if (!global.TitleStage) return;
        global.TitleStage.saveStagePrefs({ period: btn.dataset.period });
        host.querySelectorAll("." + prefix + "-period-btn").forEach((b) => b.classList.toggle("active", b.dataset.period === btn.dataset.period));
        syncTitleEnvBadge();
        renderTitleBgPopover();
      };
    });
    host.querySelectorAll("." + prefix + "-weather-btn").forEach((btn) => {
      btn.onclick = () => {
        if (!global.TitleStage) return;
        global.TitleStage.saveStagePrefs({ weather: btn.dataset.weather });
        global.retryPhaseWeather?.();
        host.querySelectorAll("." + prefix + "-weather-btn").forEach((b) => b.classList.toggle("active", b.dataset.weather === btn.dataset.weather));
        syncTitleEnvBadge();
        renderTitleBgPopover();
      };
    });

    renderSettingsAiTab(prefix);
  }

  function renderSettingsAiTab(scopePrefix) {
    const prefixes = scopePrefix ? [scopePrefix] : ["ms", "ig"];
    for (const prefix of prefixes) {
      const box = $(prefix + "-ai-body");
      if (!box) continue;
      const cfg = MENU.pluginSettings;
      if (!cfg) {
        box.innerHTML = '<div class="rpg-set-hint">正在读取插件运行配置…</div>';
        continue;
      }
      box.innerHTML =
        '<div class="rpg-set-row"><div class="rpg-set-lbl">启用文字世界插件</div>'
        + '<label class="rpg-check"><input type="checkbox" data-cfg="enabled"' + (cfg.enabled !== false ? " checked" : "") + '><span>启用</span></label></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">对话注入【世界现实】视野</div>'
        + '<label class="rpg-check"><input type="checkbox" data-cfg="inject_world_prompt"' + (cfg.inject_world_prompt ? " checked" : "") + '><span>启用</span></label></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">开放世界交互工具（world_*）</div>'
        + '<label class="rpg-check"><input type="checkbox" data-cfg="inject_world_tools"' + (cfg.inject_world_tools ? " checked" : "") + '><span>启用</span></label></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">文字造物使用文本大模型</div>'
        + '<label class="rpg-check"><input type="checkbox" data-cfg="auto_compile_llm"' + (cfg.auto_compile_llm ? " checked" : "") + '><span>启用</span></label></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">后台心跳推进与自主反思</div>'
        + '<div><label class="rpg-check"><input type="checkbox" data-cfg="heartbeat_enabled"' + (cfg.heartbeat_enabled ? " checked" : "") + '><span>心跳</span></label>'
        + '<label class="rpg-check" style="margin-left:10px;"><input type="checkbox" data-cfg="heartbeat_use_llm"' + (cfg.heartbeat_use_llm ? " checked" : "") + '><span>LLM 反思</span></label></div></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">世界经历记忆 &amp; 自主写随手记</div>'
        + '<div><label class="rpg-check"><input type="checkbox" data-cfg="episodic_memory_enabled"' + (cfg.episodic_memory_enabled ? " checked" : "") + '><span>经历</span></label>'
        + '<label class="rpg-check" style="margin-left:10px;"><input type="checkbox" data-cfg="allow_ai_diary"' + (cfg.allow_ai_diary ? " checked" : "") + '><span>随手记</span></label></div></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">心跳间隔（秒） / 随手记冷却（小时）</div>'
        + '<div style="display:flex;align-items:center;gap:6px;">'
        + '<input type="number" class="px-inp rpg-num-inp" data-cfg="heartbeat_interval_sec" min="30" max="3600" step="30" value="' + Number(cfg.heartbeat_interval_sec || 300) + '">'
        + '<span>/</span>'
        + '<input type="number" class="px-inp rpg-num-inp" data-cfg="diary_cooldown_hours" min="1" max="72" step="0.5" value="' + Number(cfg.diary_cooldown_hours || 6) + '">'
        + '</div></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">默认新建空间尺寸（宽 × 高）</div>'
        + '<div style="display:flex;align-items:center;gap:6px;">'
        + '<input type="number" class="px-inp rpg-num-inp" data-cfg="default_space_width" min="8" max="64" value="' + Number(cfg.default_space_width || 12) + '">'
        + '<span>×</span>'
        + '<input type="number" class="px-inp rpg-num-inp" data-cfg="default_space_height" min="6" max="64" value="' + Number(cfg.default_space_height || 9) + '">'
        + '</div></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">人格数据目录（留空自动探测）</div>'
        + '<input type="text" class="px-inp rpg-txt-inp" data-cfg="persona_data_dir" placeholder="data/nanami" value="' + escapeHtml(cfg.persona_data_dir || "") + '"></div>'

        + '<div class="rpg-set-row"><div class="rpg-set-lbl">PixelLab API Key（可选）</div>'
        + '<input type="password" class="px-inp rpg-txt-inp" data-cfg="pixellab_api_key" placeholder="pixl_..." value="' + escapeHtml(cfg.pixellab_api_key || "") + '"></div>'

        + '<div class="rpg-set-actions">'
        + '<button type="button" class="px-btn primary" id="' + prefix + '-btn-save-ai">保存 AI 与世界规则</button>'
        + '</div>';

      const saveBtn = $(prefix + "-btn-save-ai");
      if (saveBtn) {
        saveBtn.onclick = async () => {
          const patch = {};
          box.querySelectorAll("[data-cfg]").forEach((inp) => {
            const k = inp.dataset.cfg;
            if (inp.type === "checkbox") patch[k] = Boolean(inp.checked);
            else if (inp.type === "number") patch[k] = Number(inp.value);
            else patch[k] = String(inp.value || "").trim();
          });
          saveBtn.disabled = true;
          try {
            const res = await global.runAction("save_plugin_settings", { settings: patch });
            if (res && res.settings) MENU.pluginSettings = res.settings;
            if (typeof global.toast === "function") global.toast("插件设置已保存并生效");
          } catch (e) {
            if (typeof global.toast === "function") global.toast(e.message || "保存失败", true);
          } finally {
            saveBtn.disabled = false;
          }
        };
      }
    }
  }

  /* ── 5. 局内一键唤出通用设置抽屉 ── */
  function openInGameSettings() {
    global.showModal("游戏设置", '<div id="ig-settings-host"></div>', []);
    renderSettingsPane("ig-settings-host", "ig");
  }

  /* ── 6. 局内 HUD 折叠控制（建筑快捷传送条 & 像素小地图） ── */
  function setupInGameHudToggles() {
    const minimapBox = $("town-minimap-box");
    const minimapHead = minimapBox && minimapBox.querySelector(".town-minimap-head");
    if (minimapBox && minimapHead && !$("btn-toggle-minimap")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "btn-toggle-minimap";
      btn.className = "hud-mini-fold";
      btn.title = "折叠/展开小地图";
      btn.textContent = "－";
      btn.onclick = () => {
        MENU.minimapCollapsed = !MENU.minimapCollapsed;
        minimapBox.classList.toggle("collapsed", MENU.minimapCollapsed);
        btn.textContent = MENU.minimapCollapsed ? "＋" : "－";
      };
      minimapHead.appendChild(btn);
    }

    const navBar = $("town-nav-bar");
    if (navBar && !$("btn-toggle-town-nav")) {
      const wrap = $("stage-hud-top");
      if (wrap) {
        const foldBtn = document.createElement("button");
        foldBtn.type = "button";
        foldBtn.id = "btn-toggle-town-nav";
        foldBtn.className = "px-btn compact-btn hud-nav-toggle hidden";
        foldBtn.title = "展开/收起建筑快捷路标";
        foldBtn.innerHTML = '<canvas class="atlas-ico" data-atlas-icon="signpost" data-icon-scale="1" width="24" height="24"></canvas><span class="px-num">路标</span>';
        foldBtn.onclick = () => {
          MENU.navCollapsed = !MENU.navCollapsed;
          navBar.classList.toggle("hud-folded", MENU.navCollapsed);
          foldBtn.classList.toggle("active", !MENU.navCollapsed);
        };
        wrap.insertBefore(foldBtn, navBar);
      }
    }
  }

  function syncTownNavToggleVisibility() {
    const navBar = $("town-nav-bar");
    const foldBtn = $("btn-toggle-town-nav");
    if (!navBar || !foldBtn) return;
    const hasNav = !navBar.classList.contains("hidden") && navBar.children.length > 0;
    foldBtn.classList.toggle("hidden", !hasNav);
    foldBtn.classList.toggle("active", !MENU.navCollapsed);
    navBar.classList.toggle("hud-folded", MENU.navCollapsed);
    if (global.PixelAtlas) global.PixelAtlas.renderAllUiIcons(foldBtn);
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ── 7. 初始化绑定 ── */
  function initMenuSystem() {
    if (MENU.initialized) return;
    MENU.initialized = true;

    const prefs = global.TerrainRenderer ? global.TerrainRenderer.getVisualPrefs() : { pixelScale: 3 };
    document.documentElement.style.setProperty("--px-scale", String(prefs.pixelScale || 3));

    // 主菜单四大按钮
    const bindBtn = (id, fn) => { const b = $(id); if (b) b.onclick = fn; };
    bindBtn("btn-mm-new-world", () => openMenuPanel("new_world"));
    bindBtn("btn-mm-world-list", () => openMenuPanel("world_list"));
    bindBtn("btn-hub-char-mgr", () => openMenuPanel("characters"));
    bindBtn("btn-mm-settings", () => openMenuPanel("settings"));
    bindBtn("btn-menu-box-close", () => closeMenuPanel());

    // 左上角动态封面场景/天色/天气快捷自定义浮层
    const envBtn = $("btn-title-env-badge");
    const bgPop = $("title-bg-popover");
    if (envBtn && bgPop) {
      syncTitleEnvBadge();
      renderTitleBgPopover();
      envBtn.onclick = (ev) => {
        ev.stopPropagation();
        const willOpen = bgPop.classList.contains("hidden");
        if (willOpen) renderTitleBgPopover();
        bgPop.classList.toggle("hidden", !willOpen);
      };
      document.addEventListener("pointerdown", (ev) => {
        if (!bgPop.classList.contains("hidden") && !bgPop.contains(ev.target) && !envBtn.contains(ev.target)) {
          bgPop.classList.add("hidden");
        }
      });
    }

    // 角落轻量工具按钮
    bindBtn("btn-mm-corner-popout", () => { if (typeof global.openStandaloneWorld === "function") global.openStandaloneWorld(""); });
    bindBtn("btn-mm-corner-refresh", () => {
      if (typeof global.runAction === "function") {
        global.retryPhaseWeather?.();
        global.runAction("get_world_snapshot", {})
          .then(() => { if (typeof global.toast === "function") global.toast("已刷新世界数据"); })
          .catch((e) => { if (typeof global.toast === "function") global.toast(e.message, true); });
      }
    });

    // 新建世界向导卡片按钮（全部复用原成熟创建弹窗与后端逻辑）
    bindBtn("nw-btn-gen-town", () => { if (typeof global.openGenerateTownModal === "function") global.openGenerateTownModal(); });
    bindBtn("nw-btn-gen-world", () => { if (typeof global.openGenerateMapModal === "function") global.openGenerateMapModal("new_space"); });
    bindBtn("nw-btn-blank-world", () => { if (typeof global.openCreateSpaceModal === "function") global.openCreateSpaceModal(true); });

    // 局内一键游戏设置按钮
    bindBtn("btn-ingame-settings", () => openInGameSettings());

    // ESC 关闭当前主菜单右侧 Box
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && MENU.activePanel && isMainMenuView()) {
        const modal = $("modal-mask");
        if (modal && !modal.classList.contains("hidden")) return;
        closeMenuPanel();
      }
    });

    setupInGameHudToggles();

    // 图集就绪后立刻绘制全部 UI 图标并刷新主菜单与画布
    if (global.PixelAtlas) {
      global.PixelAtlas.onReady(() => {
        global.PixelAtlas.renderAllUiIcons(document);
        if (global.state) {
          global.state.terrainCache = null;
          if (global.state.view === "world" && typeof global.renderViewport === "function") {
            global.renderViewport();
          }
        }
      });
    }
  }

  global.MenuBoxes = {
    init: initMenuSystem,
    updatePhaseWeatherHints,
    openPanel: openMenuPanel,
    closePanel: closeMenuPanel,
    getActivePanel: () => MENU.activePanel,
    notifySnapshotUpdated,
    syncSelectedActorToStage,
    openInGameSettings,
    openNativeWindowDialog,
    syncTownNavToggleVisibility,
  };
})(window);
