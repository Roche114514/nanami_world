/* title_stage.js — 主菜单全屏动态视差像素舞台（支持自定义场景/天色/天气 + 角色巡游与角色管理舞台联动） */
(function (global) {
  "use strict";

  const STAGE_PREFS_KEY = "nanami_world_stage_prefs_v1";
  const SCENES = [
    { id: "academy", label: "花径学院镇" },
    { id: "onsen",   label: "松雪温泉乡" },
    { id: "seaside", label: "海滨晴港" },
    { id: "forest",  label: "林间小径" },
  ];
  const PERIODS = [
    { id: "auto",  label: "跟随世界" },
    { id: "dawn",  label: "清晨" },
    { id: "day",   label: "白天" },
    { id: "dusk",  label: "黄昏" },
    { id: "night", label: "夜晚" },
  ];
  const WEATHERS = [
    { id: "auto",   label: "跟随世界" },
    { id: "clear",  label: "晴朗" },
    { id: "sakura", label: "樱吹雪" },
    { id: "rain",   label: "细雨" },
    { id: "snow",   label: "飘雪" },
  ];

  function loadStagePrefs() {
    try {
      const raw = localStorage.getItem(STAGE_PREFS_KEY);
      if (raw) {
        const p = JSON.parse(raw);
        return {
          scene: SCENES.some((s) => s.id === p.scene) ? p.scene : "academy",
          period: PERIODS.some((s) => s.id === p.period) ? p.period : "auto",
          weather: WEATHERS.some((s) => s.id === p.weather) ? p.weather : "auto",
        };
      }
    } catch (error) {
      console.warn("[title_stage] Could not load scene and weather preferences", error);
    }
    return { scene: "academy", period: "auto", weather: "auto" };
  }

  let stagePrefs = loadStagePrefs();

  function saveStagePrefs(patch) {
    stagePrefs = { ...stagePrefs, ...(patch || {}) };
    if (!SCENES.some((s) => s.id === stagePrefs.scene)) stagePrefs.scene = "academy";
    if (!PERIODS.some((s) => s.id === stagePrefs.period)) stagePrefs.period = "auto";
    if (!WEATHERS.some((s) => s.id === stagePrefs.weather)) stagePrefs.weather = "auto";
    try {
      localStorage.setItem(STAGE_PREFS_KEY, JSON.stringify(stagePrefs));
    } catch (error) {
      console.warn("[title_stage] Could not save scene and weather preferences", error);
    }
    return { ...stagePrefs };
  }

  function getStagePrefs() {
    return { ...stagePrefs };
  }

  const STAGE = {
    canvas: null,
    ctx: null,
    sceneCanvas: null,
    sceneCtx: null,
    active: false,
    rafId: 0,
    lastTs: 0,
    elapsed: 0,
    viewW: 960,
    viewH: 540,
    lw: 356,
    lh: 200,
    pixelScale: 3,
    scaleX: 3,
    scaleY: 3,

    worldPeriod: "day",
    worldWeather: "sakura",
    previewOverride: null,

    mode: "parade",
    showcaseLeftRatio: 0.42,

    paradeWalkers: [],
    showcaseCurrent: null,
    showcaseExiting: [],
    actorPool: [],

    clouds: [],
    particles: [],
    stars: [],
  };

  function seedEnvironment() {
    STAGE.clouds = [
      { x: 24, y: 18, w: 34, h: 10, spd: 3.2 },
      { x: 118, y: 28, w: 46, h: 12, spd: 2.1 },
      { x: 230, y: 14, w: 38, h: 10, spd: 2.7 },
      { x: 310, y: 34, w: 30, h: 9, spd: 1.8 },
    ];
    STAGE.stars = [];
    for (let i = 0; i < 42; i++) {
      STAGE.stars.push({
        rx: ((i * 73 + 19) % 100) / 100,
        ry: ((i * 41 + 7) % 45) / 100,
        phase: (i * 1.37) % (Math.PI * 2),
        big: i % 7 === 0,
      });
    }
    STAGE.particles = [];
    for (let i = 0; i < 52; i++) {
      STAGE.particles.push({
        x: Math.random() * 420,
        y: Math.random() * 240,
        vx: -10 - Math.random() * 14,
        vy: 12 + Math.random() * 14,
        size: i % 4 === 0 ? 2 : 1,
        phase: Math.random() * Math.PI * 2,
      });
    }
  }

  function effectiveScene() {
    if (STAGE.previewOverride && STAGE.previewOverride.scene) return STAGE.previewOverride.scene;
    return stagePrefs.scene || "academy";
  }

  function effectivePeriod() {
    if (STAGE.previewOverride && STAGE.previewOverride.period) return STAGE.previewOverride.period;
    if (stagePrefs.period && stagePrefs.period !== "auto") return stagePrefs.period;
    return STAGE.worldPeriod || "day";
  }

  function effectiveWeather() {
    if (STAGE.previewOverride && STAGE.previewOverride.weather) return STAGE.previewOverride.weather;
    if (stagePrefs.weather && stagePrefs.weather !== "auto") return stagePrefs.weather;
    return STAGE.worldWeather || "sakura";
  }

  function resize() {
    if (!STAGE.canvas) return;
    const host = STAGE.canvas.parentElement;
    const w = Math.max(320, host ? host.clientWidth : window.innerWidth);
    const h = Math.max(200, host ? host.clientHeight : window.innerHeight);
    const prefs = global.TerrainRenderer ? global.TerrainRenderer.getVisualPrefs() : { pixelScale: 3 };
    const prefScale = Math.max(2, Math.min(4, Math.round(prefs.pixelScale || 3)));
    // Keep logical height locked by pixelScale preference so windowed <-> maximized
    // preserves exact scene composition and xprite-phase snow coverage.
    const targetLh = prefScale === 2 ? 240 : (prefScale === 4 ? 168 : 200);
    const aspect = Math.max(1.0, Math.min(2.6, w / h));
    const lw = Math.max(240, Math.min(520, Math.round(targetLh * aspect)));
    const lh = targetLh;
    STAGE.viewW = w;
    STAGE.viewH = h;
    STAGE.scaleX = w / lw;
    STAGE.scaleY = h / lh;
    STAGE.pixelScale = Math.max(2, Math.round(STAGE.scaleY));
    if (!STAGE.sceneCanvas) {
      STAGE.sceneCanvas = document.createElement("canvas");
      STAGE.sceneCtx = STAGE.sceneCanvas.getContext("2d");
    }
    if (STAGE.sceneCanvas.width !== lw || STAGE.sceneCanvas.height !== lh) {
      STAGE.sceneCanvas.width = lw;
      STAGE.sceneCanvas.height = lh;
      STAGE.lw = lw;
      STAGE.lh = lh;
    }
    if (STAGE.canvas.width !== w || STAGE.canvas.height !== h) {
      STAGE.canvas.width = w;
      STAGE.canvas.height = h;
    }
  }

  function syncFromSnapshot(snap, managedActors) {
    if (!snap) return;
    const lt = snap.lighting || {};
    const wt = snap.weather || {};
    if (lt.period) STAGE.worldPeriod = lt.period;
    const wCode = wt.current || wt.mode || "clear";
    STAGE.worldWeather = wCode;

    // Each realm may keep a different player ID. Use the character manager's
    // single player before limiting the number of walkers on the promenade.
    const roster = new Map();
    for (const a of (managedActors || global.getCmManagedActors(snap).list)) {
      if (!a || !a.actor_id || a.actor_status === "missing" || a.is_native_npc || a.ephemeral_realm_id) continue;
      roster.set(a.actor_id, a);
    }
    STAGE.actorPool = [...roster.values()];

    if (STAGE.showcaseCurrent) {
      const fresh = roster.get(STAGE.showcaseCurrent.actor.actor_id);
      if (fresh) STAGE.showcaseCurrent.actor = fresh;
      else STAGE.showcaseCurrent = null;
    }
    STAGE.showcaseExiting = STAGE.showcaseExiting.filter(w => roster.has(w.actor.actor_id));
    rebuildParadeWalkers();
  }

  function rebuildParadeWalkers() {
    const existingById = new Map(STAGE.paradeWalkers.map((w) => [w.actor.actor_id, w]));
    const next = [];
    const pool = STAGE.actorPool.slice(0, 6);
    pool.forEach((act, idx) => {
      const prev = existingById.get(act.actor_id);
      if (prev) {
        prev.actor = act;
        next.push(prev);
      } else {
        const dirRight = idx % 2 === 0;
        const startX = 28 + ((idx * 68) % Math.max(120, STAGE.lw - 56));
        next.push({
          actor: act,
          x: startX,
          yOffset: (idx % 3) * 3 - 2,
          dir: dirRight ? "right" : "left",
          speed: 18 + (idx % 3) * 4,
          idleTimer: idx === 0 ? 0.6 : 0,
          frame: 0,
          frameTimer: 0,
        });
      }
    });
    STAGE.paradeWalkers = next;
  }

  function setShowcaseMode(enabled, leftRatio) {
    const nextMode = enabled ? "showcase" : "parade";
    if (typeof leftRatio === "number" && leftRatio > 0.15 && leftRatio < 0.85) {
      STAGE.showcaseLeftRatio = leftRatio;
    }
    if (STAGE.mode !== nextMode) {
      STAGE.mode = nextMode;
      if (!enabled) {
        STAGE.showcaseExiting = [];
        STAGE.showcaseCurrent = null;
      }
    }
  }

  function setStageCenterRatio(ratio) {
    if (typeof ratio === "number" && ratio > 0.15 && ratio < 0.85) {
      STAGE.showcaseLeftRatio = ratio;
    }
  }

  function focusActor(actor, draftApp) {
    if (!actor) return;
    const centerX = Math.round(STAGE.lw * STAGE.showcaseLeftRatio);
    const keepX = STAGE.showcaseCurrent && STAGE.showcaseCurrent.state !== "exit"
      ? Math.max(24, Math.min(STAGE.lw * 0.62, STAGE.showcaseCurrent.x))
      : centerX;
    STAGE.showcaseCurrent = {
      actor,
      draftApp: draftApp || null,
      x: keepX,
      homeX: centerX,
      patrolMin: Math.max(22, centerX - 42),
      patrolMax: Math.min(STAGE.lw - 24, centerX + 42),
      dir: "right",
      state: "patrol",
      timer: 1.8,
      frame: 0,
      frameTimer: 0,
      speed: 22,
    };
  }

  function updateDraftAppearance(actorId, draftApp) {
    if (STAGE.showcaseCurrent && STAGE.showcaseCurrent.actor.actor_id === actorId) {
      STAGE.showcaseCurrent.draftApp = draftApp || null;
    }
  }

  function triggerActorArrival(newActor) {
    if (!newActor) return;
    STAGE.mode = "showcase";
    const centerX = Math.round(STAGE.lw * STAGE.showcaseLeftRatio);
    if (STAGE.showcaseCurrent && STAGE.showcaseCurrent.actor.actor_id !== newActor.actor_id) {
      const old = STAGE.showcaseCurrent;
      old.state = "exit";
      old.dir = "right";
      old.speed = 46;
      old.exitTarget = Math.min(STAGE.lw + 28, Math.round(STAGE.lw * (STAGE.showcaseLeftRatio + 0.34)) + 36);
      STAGE.showcaseExiting.push(old);
    }
    STAGE.showcaseCurrent = {
      actor: newActor,
      draftApp: null,
      x: -18,
      homeX: centerX,
      patrolMin: Math.max(22, centerX - 42),
      patrolMax: Math.min(STAGE.lw - 24, centerX + 42),
      dir: "right",
      state: "enter",
      timer: 0,
      frame: 1,
      frameTimer: 0,
      speed: 34,
    };
  }

  function setPreviewMood(mood) {
    STAGE.previewOverride = mood || null;
  }

  function update(dt) {
    STAGE.elapsed += dt;
    const lw = STAGE.lw;
    const lh = STAGE.lh;
    const wCode = effectiveWeather();
    const period = effectivePeriod();

    for (const c of STAGE.clouds) {
      c.x += c.spd * dt;
      if (c.x - c.w > lw + 12) c.x = -c.w - 8;
    }

    for (const p of STAGE.particles) {
      if (wCode === "rain") {
        p.x -= 28 * dt;
        p.y += 125 * dt;
      } else if (wCode === "snow") {
        p.x += Math.sin(STAGE.elapsed * 1.6 + p.phase) * 10 * dt - 4 * dt;
        p.y += 22 * dt;
      } else if (wCode === "sakura") {
        p.x += (-4.2 + Math.sin(STAGE.elapsed * 0.9 + p.phase) * 3.2) * dt;
        p.y += (5.8 + Math.cos(STAGE.elapsed * 0.7 + p.phase) * 1.6) * dt;
      } else if (period === "night") {
        p.x += Math.sin(STAGE.elapsed * 1.1 + p.phase) * 9 * dt;
        p.y += Math.cos(STAGE.elapsed * 0.9 + p.phase * 1.3) * 6 * dt;
      } else {
        p.x += Math.sin(STAGE.elapsed * 0.8 + p.phase) * 4 * dt;
        p.y -= 4 * dt;
      }
      if (p.y > lh + 8) { p.y = -6; p.x = Math.random() * (lw + 40); }
      if (p.x < -12) { p.x = lw + 10; }
      if (p.x > lw + 18) { p.x = -8; }
      if (p.y < -12) { p.y = lh - 20; }
    }

    if (STAGE.mode === "showcase") {
      for (let i = STAGE.showcaseExiting.length - 1; i >= 0; i--) {
        const w = STAGE.showcaseExiting[i];
        w.x += w.speed * dt;
        w.frameTimer += dt;
        if (w.frameTimer >= 0.14) {
          w.frameTimer = 0;
          w.frame = (w.frame + 1) % 4;
        }
        if (w.x >= (w.exitTarget || lw + 28)) {
          STAGE.showcaseExiting.splice(i, 1);
        }
      }
      const cur = STAGE.showcaseCurrent;
      if (cur) {
        const centerX = Math.round(lw * STAGE.showcaseLeftRatio);
        cur.homeX = centerX;
        cur.patrolMin = Math.max(22, centerX - 42);
        cur.patrolMax = Math.min(lw - 24, centerX + 42);
        if (cur.state === "enter") {
          cur.dir = "right";
          cur.x += cur.speed * dt;
          cur.frameTimer += dt;
          if (cur.frameTimer >= 0.15) {
            cur.frameTimer = 0;
            cur.frame = (cur.frame + 1) % 4;
          }
          if (cur.x >= cur.homeX) {
            cur.x = cur.homeX;
            cur.state = "idle";
            cur.dir = "down";
            cur.frame = 0;
            cur.timer = 1.2;
          }
        } else if (cur.state === "idle") {
          cur.frame = 0;
          cur.timer -= dt;
          if (cur.timer <= 0) {
            cur.state = "patrol";
            cur.dir = cur.x <= cur.homeX ? "right" : "left";
            cur.timer = 1.8 + Math.random() * 1.4;
          }
        } else {
          const step = cur.speed * dt * (cur.dir === "right" ? 1 : -1);
          cur.x += step;
          cur.frameTimer += dt;
          if (cur.frameTimer >= 0.18) {
            cur.frameTimer = 0;
            cur.frame = (cur.frame + 1) % 4;
          }
          if (cur.x >= cur.patrolMax) {
            cur.x = cur.patrolMax;
            cur.state = "idle";
            cur.dir = "down";
            cur.timer = 1.3;
          } else if (cur.x <= cur.patrolMin) {
            cur.x = cur.patrolMin;
            cur.state = "idle";
            cur.dir = "down";
            cur.timer = 1.3;
          }
        }
      }
    } else {
      for (const w of STAGE.paradeWalkers) {
        if (w.idleTimer > 0) {
          w.idleTimer -= dt;
          w.frame = 0;
          continue;
        }
        const vx = w.dir === "right" ? w.speed : -w.speed;
        w.x += vx * dt;
        w.frameTimer += dt;
        if (w.frameTimer >= 0.20) {
          w.frameTimer = 0;
          w.frame = (w.frame + 1) % 4;
        }
        if (w.dir === "right" && w.x > lw + 22) {
          w.dir = "left";
          w.idleTimer = 0.8 + Math.random() * 1.4;
        } else if (w.dir === "left" && w.x < -22) {
          w.dir = "right";
          w.idleTimer = 0.8 + Math.random() * 1.4;
        } else if (Math.random() < 0.0025) {
          w.idleTimer = 1.2 + Math.random() * 1.6;
        }
      }
    }
  }

  function drawLampGlow(ctx, gx, gy, radius) {
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    const rad = ctx.createRadialGradient(gx, gy, 2, gx, gy, radius);
    rad.addColorStop(0, "rgba(255, 220, 128, 0.48)");
    rad.addColorStop(0.5, "rgba(255, 184, 88, 0.16)");
    rad.addColorStop(1, "rgba(255, 184, 88, 0)");
    ctx.fillStyle = rad;
    ctx.fillRect(gx - radius, gy - radius, radius * 2, radius * 2);
    ctx.restore();
  }

  /* ── 远景层（远山、中景建筑/松林剪影、海面、温泉池、远景草坡）：不参与前景相场结雪，避免整山染白或遮挡前景步道 ── */
  function drawBackdropScenery(ctx, glows, W, H, sceneId, period, wCode) {
    const horizonY = Math.round(H * 0.60);
    const roadTop = Math.round(H * 0.72);
    const townBaseY = horizonY + 8;
    const litWin = period === "night" || period === "dusk";
    const isSnowy = sceneId === "onsen" || wCode === "snow";

    if (sceneId === "seaside") {
      const seaTop = horizonY - 2;
      const seaBands = period === "night"
        ? ["#182b4d", "#1e365e", "#244370"]
        : (period === "dusk" ? ["#4b4c72", "#785a70", "#a66c68"] : ["#397eb5", "#4c96cc", "#6cb2de"]);
      const sbH = Math.ceil((roadTop - seaTop) / seaBands.length);
      seaBands.forEach((col, i) => {
        ctx.fillStyle = col;
        const y = seaTop + i * sbH;
        ctx.fillRect(0, y, W, Math.min(roadTop - y, sbH + 1));
      });
      // 远方半岛与红白灯塔
      const islandCol = period === "night" ? "#222b44" : (period === "dusk" ? "#5c4a58" : "#5a8268");
      const ix = Math.round(W * 0.68), iw = Math.round(W * 0.26);
      ctx.fillStyle = islandCol;
      ctx.fillRect(ix, seaTop - 4, iw, 7);
      if (isSnowy) {
        ctx.fillStyle = period === "night" ? "#7e95b8" : "#dce8f5";
        ctx.fillRect(ix + 2, seaTop - 4, Math.max(4, iw - 4), 1);
      }
      const ltx = Math.round(W * 0.78);
      ctx.fillStyle = "#efe7d8";
      ctx.fillRect(ltx, seaTop - 22, 6, 18);
      ctx.fillStyle = "#c44d3e";
      ctx.fillRect(ltx, seaTop - 19, 6, 4);
      ctx.fillRect(ltx, seaTop - 11, 6, 4);
      ctx.fillStyle = litWin ? "#ffe88a" : "#7dc4e8";
      ctx.fillRect(ltx + 1, seaTop - 25, 4, 3);
      if (litWin) glows.push([ltx + 3, seaTop - 24, 24]);
      return;
    }

    // 陆地远山（按归一化宽度采样，确保不同宽高比下山势一致）
    const hillFar = sceneId === "onsen"
      ? (period === "night" ? "#2a3554" : "#8da2b8")
      : (period === "night" ? "#21284a" : (period === "dusk" ? "#6e4b66" : "#7fa5a8"));
    const hillMid = sceneId === "forest"
      ? (period === "night" ? "#172b28" : (period === "dusk" ? "#3c4b3c" : "#447a52"))
      : (period === "night" ? "#1d2a42" : (period === "dusk" ? "#543d54" : "#5e8f70"));
    const snowRim = period === "night" ? "#7388ab" : (period === "dusk" ? "#d6c0c8" : "#e2eef8");
    for (let x = 0; x < W; x += 2) {
      const nx = (x / W) * 356;
      const peakMul = sceneId === "onsen" ? 1.55 : 1.0;
      const h1 = Math.round((Math.sin(nx * 0.018 + 0.6) * 14 + Math.cos(nx * 0.008) * 9 + 18) * peakMul);
      ctx.fillStyle = hillFar;
      ctx.fillRect(x, horizonY - h1, 2, h1 + 12);
      if (sceneId === "onsen" && h1 > 26) {
        ctx.fillStyle = period === "night" ? "#8ca2c4" : "#eef6fc";
        ctx.fillRect(x, horizonY - h1, 2, Math.min(8, h1 - 24));
      } else if (wCode === "snow" && h1 > 24) {
        ctx.fillStyle = snowRim;
        ctx.fillRect(x, horizonY - h1, 2, 2);
      }
      const h2 = Math.round(Math.sin(nx * 0.025 + 2.4) * 9 + Math.cos(nx * 0.013) * 6 + 10);
      ctx.fillStyle = hillMid;
      ctx.fillRect(x, horizonY - h2 + 4, 2, h2 + 12);
    }

    // 中景建筑 / 松林剪影
    if (sceneId === "academy") {
      const wallSil = period === "night" ? "#23253b" : (period === "dusk" ? "#5e4652" : "#7c675e");
      const roofSil = period === "night" ? "#302438" : (period === "dusk" ? "#7a3b42" : "#9c5145");
      const silhouettes = [
        { rx: 0.06, w: 36, h: 24, tower: false },
        { rx: 0.19, w: 28, h: 32, tower: true },
        { rx: 0.32, w: 42, h: 22, tower: false },
        { rx: 0.50, w: 34, h: 26, tower: false },
        { rx: 0.66, w: 44, h: 24, tower: false },
        { rx: 0.82, w: 30, h: 30, tower: true },
      ];
      for (const s of silhouettes) {
        const bx = Math.round(W * s.rx);
        const by = townBaseY - s.h;
        ctx.fillStyle = wallSil;
        ctx.fillRect(bx, by + 6, s.w, s.h - 6);
        ctx.fillStyle = roofSil;
        ctx.fillRect(bx - 2, by + 2, s.w + 4, 6);
        ctx.fillRect(bx + 2, by - 1, s.w - 4, 4);
        if (wCode === "snow") {
          ctx.fillStyle = snowRim;
          ctx.fillRect(bx + 2, by - 1, s.w - 4, 1);
        }
        if (s.tower) {
          const tx = bx + Math.round(s.w / 2) - 5;
          ctx.fillStyle = wallSil;
          ctx.fillRect(tx, by - 11, 10, 11);
          ctx.fillStyle = roofSil;
          ctx.fillRect(tx - 1, by - 14, 12, 4);
          ctx.fillRect(tx + 2, by - 18, 6, 4);
          if (wCode === "snow") {
            ctx.fillStyle = snowRim;
            ctx.fillRect(tx + 2, by - 18, 6, 1);
          }
          ctx.fillStyle = litWin ? "#ffe28a" : "#dbe8f2";
          ctx.fillRect(tx + 3, by - 8, 4, 4);
        }
        ctx.fillStyle = litWin ? "#ffda78" : "rgba(218, 238, 252, 0.55)";
        for (let wx = bx + 5; wx < bx + s.w - 6; wx += 9) {
          ctx.fillRect(wx, by + 11, 4, 5);
          if (s.h >= 24) ctx.fillRect(wx, by + 19, 4, 4);
        }
      }
    } else if (sceneId === "onsen") {
      const wallSil = period === "night" ? "#262333" : "#6c5b52";
      const roofSil = period === "night" ? "#2a314a" : "#4a586e";
      for (const rx of [0.10, 0.42, 0.72]) {
        const bx = Math.round(W * rx), bw = 48, bh = 22, by = townBaseY - bh;
        ctx.fillStyle = wallSil;
        ctx.fillRect(bx + 4, by + 7, bw - 8, bh - 7);
        ctx.fillStyle = roofSil;
        ctx.fillRect(bx - 2, by + 4, bw + 4, 4);
        ctx.fillRect(bx + 4, by + 1, bw - 8, 4);
        ctx.fillStyle = period === "night" ? "#9cb4d4" : "#eef6fc";
        ctx.fillRect(bx + 2, by + 1, bw - 4, 2);
        ctx.fillStyle = litWin ? "#ffdc7d" : "#f2e6cc";
        for (let wx = bx + 9; wx < bx + bw - 10; wx += 11) {
          ctx.fillRect(wx, by + 11, 6, 6);
        }
      }
    } else if (sceneId === "forest") {
      const treeSil = period === "night" ? "#162626" : (period === "dusk" ? "#2f4238" : "#386b49");
      for (let x = 0; x < W; x += 12) {
        const th = 14 + ((x * 17) % 14);
        ctx.fillStyle = treeSil;
        ctx.fillRect(x + 4, townBaseY - th, 4, th + 2);
        ctx.fillRect(x + 2, townBaseY - th + 4, 8, th - 2);
        ctx.fillRect(x, townBaseY - th + 9, 12, th - 7);
        if (wCode === "snow") {
          ctx.fillStyle = snowRim;
          ctx.fillRect(x + 4, townBaseY - th, 4, 1);
        }
      }
    }

    // 中景草坡 / 雪坡（仅填充到步道上缘 roadTop，留出前景步道独立参与相场接雪）
    const grassMain = isSnowy
      ? (period === "night" ? "#566a87" : "#cddceb")
      : (period === "night" ? "#284438" : (period === "dusk" ? "#4c6344" : "#568c4c"));
    const grassDark = isSnowy
      ? (period === "night" ? "#42546e" : "#b2c6da")
      : (period === "night" ? "#1e332b" : (period === "dusk" ? "#3c4f37" : "#43723d"));
    ctx.fillStyle = grassMain;
    ctx.fillRect(0, townBaseY, W, Math.max(0, roadTop - townBaseY));
    ctx.fillStyle = grassDark;
    ctx.fillRect(0, townBaseY, W, 3);

    if (sceneId === "onsen") {
      const poolX = Math.round(W * 0.14), poolW = Math.round(W * 0.72);
      const poolY = horizonY + 10, poolH = Math.max(4, roadTop - poolY - 2);
      ctx.fillStyle = period === "night" ? "#315477" : "#6eb7c7";
      ctx.fillRect(poolX, poolY, poolW, poolH);
      ctx.fillStyle = period === "night" ? "#557896" : "#a2d4db";
      ctx.fillRect(poolX + 2, poolY, poolW - 4, 1);
    }
  }

  /* ── 前景相场图层（仅含前景步道/底缘地面 + 前景精灵）：上方保持透明空气边，让步道与树冠均匀接雪 ── */
  function drawSceneLayers(layers, glows, W, H, sceneId, period, wCode, atlas, hasAtlas) {
    const roadTop = Math.round(H * 0.72);
    const roadH = Math.round(H * 0.16);
    const propLineY = roadTop + 2;
    const litWin = period === "night" || period === "dusk";
    const isSnowy = sceneId === "onsen" || wCode === "snow";
    let ctx = layers.ground;

    // 1. 前景步道 + 下方草地/沙滩底缘（roadTop 以上保持透明，确保 SideView 步道顶面真实接雪）
    if (sceneId === "seaside") {
      const sandMain = period === "night" ? "#6d6056" : (period === "dusk" ? "#c29972" : "#e3cb9d");
      ctx.fillStyle = sandMain;
      ctx.fillRect(0, roadTop + roadH, W, H - (roadTop + roadH));
      const plankMain = period === "night" ? "#5b4130" : "#9c6b43";
      const plankHi = period === "night" ? "#74543d" : "#c48f5e";
      const plankSeam = "#2c1a12";
      ctx.fillStyle = plankSeam;
      ctx.fillRect(0, roadTop - 1, W, roadH + 2);
      ctx.fillStyle = plankMain;
      ctx.fillRect(0, roadTop, W, roadH);
      ctx.fillStyle = plankHi;
      ctx.fillRect(0, roadTop, W, 2);
      for (let sx = 0; sx < W; sx += 10) {
        ctx.fillStyle = plankSeam;
        ctx.fillRect(sx, roadTop, 1, roadH);
      }
    } else {
      const vergeMain = sceneId === "onsen"
        ? (period === "night" ? "#526582" : "#bfd1e2")
        : (period === "night" ? "#263f36" : (period === "dusk" ? "#485d42" : "#528449"));
      const vergeDark = sceneId === "onsen"
        ? (period === "night" ? "#3f506b" : "#a5bad0")
        : (period === "night" ? "#1d312a" : (period === "dusk" ? "#394b34" : "#3f6a39"));
      ctx.fillStyle = vergeDark;
      ctx.fillRect(0, roadTop + roadH, W, H - (roadTop + roadH));
      ctx.fillStyle = vergeMain;
      ctx.fillRect(0, roadTop + roadH + 4, W, Math.max(0, H - (roadTop + roadH + 4)));

      const roadBase = period === "night" ? "#4b4e63" : (period === "dusk" ? "#7a6d6c" : (sceneId === "onsen" ? "#848e99" : "#969089"));
      const roadHi = period === "night" ? "#5e627a" : (period === "dusk" ? "#948480" : (sceneId === "onsen" ? "#a2aeb8" : "#b3aba0"));
      const roadMortar = period === "night" ? "#2d3042" : (period === "dusk" ? "#524648" : "#6c655e");
      ctx.fillStyle = "#26160f";
      ctx.fillRect(0, roadTop - 1, W, 1);
      ctx.fillRect(0, roadTop + roadH, W, 1);
      ctx.fillStyle = roadMortar;
      ctx.fillRect(0, roadTop, W, roadH);
      for (let row = 0; row < 2; row++) {
        const sy = roadTop + 1 + row * Math.floor((roadH - 2) / 2);
        const sh = Math.floor((roadH - 3) / 2);
        const off = row * 9;
        for (let sx = -off; sx < W; sx += 18) {
          ctx.fillStyle = roadBase;
          ctx.fillRect(sx + 1, sy, 16, sh);
          ctx.fillStyle = roadHi;
          ctx.fillRect(sx + 1, sy, 15, 1);
        }
      }
      const tuftCol = isSnowy ? "#dce8f5" : (period === "night" ? "#345946" : "#70a85c");
      for (let gx = 4; gx < W; gx += 13) {
        ctx.fillStyle = tuftCol;
        ctx.fillRect(gx, roadTop - 1, 3, 2);
        ctx.fillRect(gx + 5, roadTop + roadH - 1, 2, 2);
      }
    }

    // 2. 按场景布置前景像素图集物件
    if (!hasAtlas) return;
    ctx = layers.props;

    if (sceneId === "academy") {
      for (let fx = 8; fx < W; fx += 16) {
        if (fx % 64 < 32) atlas.drawSprite(ctx, "props", "wood_fence", fx, propLineY - 14, 16, 16);
      }
      for (const t of [
        { rx: 0.08, sp: "sakura_tree", w: 44, h: 46 },
        { rx: 0.30, sp: "shade_tree", w: 44, h: 46 },
        { rx: 0.56, sp: "sakura_tree", w: 44, h: 46 },
        { rx: 0.84, sp: "pine_tree", w: 38, h: 46 },
      ]) {
        const tx = Math.round(W * t.rx) - Math.round(t.w / 2);
        const ty = propLineY - t.h + 4;
        ctx.fillStyle = "rgba(18, 12, 10, 0.28)";
        ctx.fillRect(tx + 8, propLineY - 2, t.w - 16, 4);
        atlas.drawSprite(ctx, "nature", t.sp, tx, ty, t.w, t.h);
      }
      atlas.drawSprite(ctx, "props", "park_bench", Math.round(W * 0.42) - 16, propLineY - 19, 32, 22);
      atlas.drawSprite(ctx, "nature", "flower_planter", Math.round(W * 0.20) - 16, propLineY - 18, 32, 22);
      const lampSp = litWin ? "street_lamp_on" : "street_lamp_off";
      for (const lrx of [0.16, 0.48, 0.74]) {
        const lx = Math.round(W * lrx) - 9, ly = propLineY - 31;
        atlas.drawSprite(ctx, "props", lampSp, lx, ly, 18, 34);
        if (litWin) glows.push([lx + 9, ly + 9, 26]);
      }
      for (let i = 0; i < 6; i++) {
        const fx = Math.round(((i * 0.17 + 0.05) % 0.94) * W);
        const fy = roadTop + roadH + 3 + (i % 2) * 5;
        atlas.drawSprite(ctx, "nature", i % 2 === 0 ? "flowers_a" : "flowers_b", fx, fy, 18, 16);
      }
    } else if (sceneId === "onsen") {
      for (let fx = 0; fx < W; fx += 16) {
        if (fx % 48 < 32) atlas.drawSprite(ctx, "props", "stone_wall_low", fx, propLineY - 12, 16, 14);
      }
      for (const rx of [0.09, 0.34, 0.62, 0.86]) {
        const tx = Math.round(W * rx) - 19, ty = propLineY - 42;
        ctx.fillStyle = "rgba(18, 16, 22, 0.28)";
        ctx.fillRect(tx + 6, propLineY - 2, 26, 4);
        atlas.drawSprite(ctx, "nature", "pine_tree", tx, ty, 38, 46);
      }
      for (const lrx of [0.20, 0.50, 0.76]) {
        const lx = Math.round(W * lrx) - 10, ly = propLineY - 25;
        atlas.drawSprite(ctx, "props", "stone_lantern", lx, ly, 20, 28);
        if (litWin) glows.push([lx + 10, ly + 13, 24]);
      }
      atlas.drawSprite(ctx, "props", "wooden_signpost", Math.round(W * 0.28) - 11, propLineY - 21, 22, 24);
      for (let i = 0; i < 5; i++) {
        const fx = Math.round(((i * 0.21 + 0.06) % 0.92) * W);
        atlas.drawSprite(ctx, "nature", "stones_clover", fx, roadTop + roadH + 4, 20, 16);
      }
    } else if (sceneId === "seaside") {
      for (let fx = 0; fx < W; fx += 16) {
        atlas.drawSprite(ctx, "props", "wood_fence", fx, propLineY - 14, 16, 16);
      }
      atlas.drawSprite(ctx, "props", "park_bench", Math.round(W * 0.26) - 16, propLineY - 19, 32, 22);
      atlas.drawSprite(ctx, "props", "park_bench", Math.round(W * 0.66) - 16, propLineY - 19, 32, 22);
      atlas.drawSprite(ctx, "nature", "flower_planter", Math.round(W * 0.46) - 16, propLineY - 18, 32, 22);
      const lampSp = litWin ? "street_lamp_on" : "street_lamp_off";
      for (const lrx of [0.14, 0.54, 0.84]) {
        const lx = Math.round(W * lrx) - 9, ly = propLineY - 31;
        atlas.drawSprite(ctx, "props", lampSp, lx, ly, 18, 34);
        if (litWin) glows.push([lx + 9, ly + 9, 26]);
      }
    } else {
      // forest 林间小径
      for (const t of [
        { rx: 0.06, sp: "pine_tree", w: 38, h: 46 },
        { rx: 0.22, sp: "shade_tree", w: 44, h: 46 },
        { rx: 0.48, sp: "shade_tree", w: 44, h: 46 },
        { rx: 0.68, sp: "pine_tree", w: 38, h: 46 },
        { rx: 0.88, sp: "shade_tree", w: 44, h: 46 },
      ]) {
        const tx = Math.round(W * t.rx) - Math.round(t.w / 2);
        const ty = propLineY - t.h + 4;
        ctx.fillStyle = "rgba(18, 12, 10, 0.28)";
        ctx.fillRect(tx + 8, propLineY - 2, t.w - 16, 4);
        atlas.drawSprite(ctx, "nature", t.sp, tx, ty, t.w, t.h);
      }
      atlas.drawSprite(ctx, "props", "stone_well", Math.round(W * 0.35) - 16, propLineY - 30, 32, 34);
      atlas.drawSprite(ctx, "props", "wooden_signpost", Math.round(W * 0.58) - 11, propLineY - 21, 22, 24);
      atlas.drawSprite(ctx, "nature", "bush_flower", Math.round(W * 0.14) - 11, propLineY - 17, 22, 20);
      atlas.drawSprite(ctx, "nature", "bush_green", Math.round(W * 0.78) - 11, propLineY - 17, 22, 20);
      for (let i = 0; i < 6; i++) {
        const fx = Math.round(((i * 0.16 + 0.04) % 0.94) * W);
        const fy = roadTop + roadH + 3 + (i % 2) * 4;
        atlas.drawSprite(ctx, "nature", i % 3 === 0 ? "stones_clover" : (i % 2 === 0 ? "flowers_a" : "flowers_b"), fx, fy, 18, 16);
      }
    }
  }

  let sceneLayers, activePhase, pendingPhase, failedPhaseKey, titleLane, glCanvas, glRenderer, hostResizeObserver;
  let weatherMood, cpuBlendCanvas;
  let glFailed = false;

  const ACCUMULATION_TAU_SECONDS = 18;
  const CPU_BLEND_MS = 650;

  function titleCoverage() {
    const seconds = Math.max(0, (performance.now() - weatherMood.startedAt) / 1000);
    // While weather continues, accumulate monotonically toward equilibrium without melting back.
    return 1 - Math.exp(-seconds / ACCUMULATION_TAU_SECONDS);
  }

  function clearPendingPhase() {
    if (!pendingPhase) return;
    clearTimeout(pendingPhase.timer);
    pendingPhase = null;
  }

  function clearTitlePhase() {
    clearPendingPhase();
    activePhase = null;
    weatherMood = null;
    cpuBlendCanvas = null;
    titleLane?.release();
  }

  function disposeWebGL() {
    if (!glCanvas) return;
    glCanvas.removeEventListener("webglcontextlost", loseWebGL);
    try {
      glRenderer?.dispose();
      glCanvas.getContext("webgl2")?.getExtension("WEBGL_lose_context")?.loseContext();
    } catch (error) {
      console.warn("[title_stage] WebGL2 cleanup failed", error);
    }
    glCanvas = glRenderer = null;
  }

  function loseWebGL(reason) {
    if (!glFailed) console.warn("[title_stage] Using CPU phase rendering after WebGL2 failure", reason);
    glFailed = true;
    disposeWebGL();
    if (activePhase?.cpu) global.PhaseWeather.setStatus("title", "cpu");
  }

  function updateTitlePhase(layers, wCode) {
    const phase = global.PhaseWeather;
    const mode = global.TerrainRenderer?.getVisualPrefs().phaseWeatherMode;
    if (!phase || mode === "off" || !phase.isWeathered(wCode)) {
      resetPhaseFailure();
      clearTitlePhase();
      disposeWebGL();
      phase?.setStatus("title", "idle");
      return;
    }
    if (weatherMood?.key !== layers.moodKey) {
      weatherMood = { key: layers.moodKey, startedAt: performance.now() };
    }
    if (activePhase?.key === layers.key && !pendingPhase) return;
    // If scene/period/weather actually changed (not just resize), clear stale scene immediately.
    if (activePhase && activePhase.moodKey !== layers.moodKey) {
      activePhase = null;
    }
    if (failedPhaseKey && failedPhaseKey !== layers.key) resetPhaseFailure();
    if (phase.workerUnavailable() || failedPhaseKey === layers.key) {
      if (pendingPhase) {
        clearPendingPhase();
        titleLane?.release();
      }
      if (!activePhase) phase.setStatus("title", "standard");
      return;
    }
    if (pendingPhase?.key === layers.key) return;
    clearPendingPhase();
    const job = pendingPhase = {
      key: layers.key,
      moodKey: layers.moodKey,
    };
    if (!activePhase) phase.setStatus("title", "baking");
    const delayMs = activePhase ? 220 : 120;
    job.timer = setTimeout(async () => {
      if (pendingPhase !== job) return;
      try {
        titleLane?.release();
        titleLane ||= phase.createLane();
        const input = phase.readLayers(layers.inputs);
        const stageIndex = Math.round(titleCoverage() * 3);
        const { baked, frame } = await titleLane.run({
          type: "title-bake", key: job.key, layers: input, weatherCode: wCode, stageIndex, time: STAGE.elapsed,
        }, input.map((layer) => layer.pixels.data.buffer));
        if (pendingPhase !== job) return;
        const cpu = phase.frameCanvas(frame);
        let usesWebGL = false;
        if (!glFailed) {
          try {
            // Recreate WebGL2 renderer cleanly on dimension changes to avoid stale FBO/viewport state.
            if (glCanvas && (glCanvas.width !== baked.width || glCanvas.height !== baked.height)) {
              disposeWebGL();
            }
            if (!glCanvas) {
              glCanvas = document.createElement("canvas");
              glCanvas.width = baked.width;
              glCanvas.height = baked.height;
              glCanvas.addEventListener("webglcontextlost", loseWebGL);
              glRenderer = global.XpritePhaseWebGL?.createPhaseWebGLRenderer(glCanvas);
            }
            if (!glRenderer) loseWebGL(new Error("WebGL2 phase renderer unavailable"));
            else {
              glRenderer.setScene(baked);
              usesWebGL = true;
            }
          } catch (error) {
            loseWebGL(error);
          }
        }
        activePhase = {
          key: job.key,
          moodKey: job.moodKey,
          cpu,
          stageIndex,
          usesWebGL,
          evaluating: false,
          cpuStatic: false,
        };
        pendingPhase = null;
        phase.setStatus("title", usesWebGL ? "webgl" : "cpu");
      } catch (error) {
        if (pendingPhase === job) {
          console.warn("[title_stage] Phase bake failed", error);
          pendingPhase = null;
          failedPhaseKey = job.key;
          if (!activePhase) phase.setStatus("title", "standard");
        }
      }
    }, delayMs);
  }

  function getSceneLayers(W, H, sceneId, period, wCode, atlas, hasAtlas) {
    const moodKey = [sceneId, period, wCode].join("|");
    const key = [W, H, moodKey, hasAtlas].join("|");
    if (sceneLayers?.key === key) return sceneLayers;
    const contexts = {};
    // Use "ground" for snow so continuous snowfall can blanket the entire promenade and grass.
    const groundRole = wCode === "snow" ? "ground" : "path";
    const inputs = [["water", "water", 1], ["ground", groundRole, 2], ["props", "prop", 4]].map(([id, role, zIndex]) => {
      const canvas = document.createElement("canvas");
      canvas.width = W;
      canvas.height = H;
      contexts[id] = canvas.getContext("2d");
      contexts[id].imageSmoothingEnabled = false;
      return { id, role, zIndex, grounded: id === "props", canvas };
    });
    const glows = [];
    drawSceneLayers(contexts, glows, W, H, sceneId, period, wCode, atlas, hasAtlas);
    return sceneLayers = { key, moodKey, inputs, glows };
  }

  function drawCpuPhase(ctx, current, W, H) {
    const { cpu, previousCpu, blendStartedAt } = current;
    const blend = previousCpu ? Math.min(1, (performance.now() - blendStartedAt) / CPU_BLEND_MS) : 1;
    if (blend >= 1) {
      current.previousCpu = null;
      ctx.drawImage(cpu, 0, 0, W, H);
      return;
    }

    // Blend the two transparent phase frames before compositing over the backdrop.
    const canvas = cpuBlendCanvas ||= document.createElement("canvas");
    if (canvas.width !== cpu.width || canvas.height !== cpu.height) {
      canvas.width = cpu.width;
      canvas.height = cpu.height;
    }
    const mix = canvas.getContext("2d");
    mix.clearRect(0, 0, canvas.width, canvas.height);
    mix.globalCompositeOperation = "source-over";
    mix.globalAlpha = 1 - blend;
    mix.drawImage(previousCpu, 0, 0);
    mix.globalCompositeOperation = "lighter";
    mix.globalAlpha = blend;
    mix.drawImage(cpu, 0, 0);
    ctx.drawImage(canvas, 0, 0, W, H);
  }

  function drawTitleSurface(ctx, layers, W, H, wCode) {
    if (!activePhase?.cpu) {
      for (const layer of layers.inputs) ctx.drawImage(layer.canvas, 0, 0);
      return false;
    }
    const time = STAGE.elapsed;
    const coverage = titleCoverage();
    const useGpuParticles = wCode !== "sakura";
    if (activePhase.usesWebGL && glRenderer && glCanvas) {
      try {
        glRenderer.render({
          ...global.PhaseWeather.titleFrameOptions(coverage, wCode),
          time,
          particles: useGpuParticles,
        });
        ctx.drawImage(glCanvas, 0, 0, glCanvas.width, glCanvas.height, 0, 0, W, H);
        return useGpuParticles;
      } catch (error) { loseWebGL(error); }
    }
    const cur = activePhase;
    const stageIndex = Math.round(coverage * 3);
    if (!pendingPhase && cur.key === layers.key && !cur.evaluating && !cur.cpuStatic && cur.stageIndex !== stageIndex) {
      cur.evaluating = true;
      titleLane.run({ type: "title-frame", key: cur.key, weatherCode: wCode, stageIndex, time }).then(({ frame }) => {
        if (activePhase !== cur) return;
        const cpu = global.PhaseWeather.frameCanvas(frame);
        cur.previousCpu = cur.cpu;
        cur.cpu = cpu;
        cur.blendStartedAt = performance.now();
        cur.stageIndex = stageIndex;
      }).catch((error) => {
        if (activePhase !== cur || error.name === "AbortError") return;
        console.warn("[title_stage] Phase frame failed", error);
        cur.cpuStatic = true;
      }).finally(() => { cur.evaluating = false; });
    }
    drawCpuPhase(ctx, cur, W, H);
    return false;
  }

  function drawSkyMotion(ctx, W, H, sceneId, period) {
    const horizonY = Math.round(H * 0.60);
    const roadTop = Math.round(H * 0.72);
    if (sceneId === "seaside") {
      const seaTop = horizonY - 2;
      ctx.fillStyle = period === "night" ? "#9cbce6" : (period === "dusk" ? "#ffd29e" : "#dff5ff");
      for (let i = 0; i < 24; i++) {
        const gx = Math.round(((i * 37 + STAGE.elapsed * (4 + (i % 3) * 2)) % (W + 20)) - 10);
        const gy = seaTop + 3 + (i % 5) * Math.max(3, Math.floor((roadTop - seaTop - 6) / 5));
        ctx.fillRect(gx, gy, 5 + (i % 3) * 2, 1);
      }
      const sx = Math.round(((W * 0.22 + STAGE.elapsed * 1.4) % (W * 0.6)) + W * 0.08);
      ctx.fillStyle = "#5c3b26";
      ctx.fillRect(sx, seaTop + 6, 10, 2);
      ctx.fillStyle = period === "night" ? "#a9b8d4" : "#fff7e8";
      ctx.fillRect(sx + 4, seaTop - 2, 1, 8);
      ctx.fillRect(sx + 5, seaTop, 4, 5);
    } else if (sceneId === "onsen") {
      ctx.fillStyle = "rgba(240, 248, 255, 0.28)";
      for (let i = 0; i < 9; i++) {
        const x = Math.round(W * (0.14 + i * 0.09) + Math.sin(STAGE.elapsed * 1.3 + i) * 3);
        const y = horizonY + 4 - Math.round((STAGE.elapsed * 8 + i * 11) % 24);
        ctx.fillRect(x, y, 5, 3);
      }
    }
  }

  /* ── 在全分辨率主画布上以严格整数倍率绘制角色与高清暖木名牌 ── */
  function drawActorOnPromenade(mainCtx, walker, groundLogicY) {
    const act = walker.actor;
    if (!act) return;
    const sc = STAGE.pixelScale || 3;
    const sx = STAGE.scaleX || sc;
    const sy = STAGE.scaleY || sc;
    const app = walker.draftApp || act.appearance;
    const dir = walker.dir || "down";
    const isIdle = walker.state === "idle" || (walker.idleTimer && walker.idleTimer > 0);
    const walkFrame = isIdle ? 0 : (walker.frame % 4);
    const fIdx = walkFrame === 1 ? 1 : (walkFrame === 3 ? 2 : 0);

    const cx = Math.round(walker.x * sx);
    const yBase = Math.round((groundLogicY + (walker.yOffset || 0)) * sy);

    mainCtx.fillStyle = "rgba(22, 12, 10, 0.34)";
    mainCtx.fillRect(cx - 6 * sc, yBase - 2 * sc, 12 * sc, 3 * sc);
    mainCtx.fillRect(cx - 8 * sc, yBase - 1 * sc, 16 * sc, 1 * sc);

    let drew = false;
    let drawnH = 22 * sc;
    let bobPx = 0;

    if (app && typeof global.pdSprite === "function") {
      try {
        const cf = app && app.custom_frames;
        const hasCustom = Boolean(cf && Array.isArray(cf.down) && cf.down.length >= 16);
        const hasExplicitRight = Boolean(hasCustom && Array.isArray(cf.right) && cf.right.length === cf.down.length);
        const renderDir = (hasCustom && !hasExplicitRight && (dir === "left" || dir === "right")) ? "down" : (dir === "down" ? "down" : dir);
        const renderFrame = (hasCustom && !hasExplicitRight) ? 0 : fIdx;

        const cv = global.pdSprite(app, renderDir, renderFrame, "", "");
        if (cv && cv.width > 0 && cv.height > 0) {
          const spriteIntScale = cv.height >= 48
            ? Math.max(1, Math.floor(sc / 2))
            : (cv.height >= 26 ? Math.max(2, sc - 1) : sc);
          const dw = cv.width * spriteIntScale;
          const dh = cv.height * spriteIntScale;
          drawnH = dh;
          bobPx = fIdx > 0 ? -spriteIntScale : 0;

          mainCtx.save();
          mainCtx.imageSmoothingEnabled = false;
          const dx = Math.round(cx - dw / 2);
          const dy = Math.round(yBase - dh + bobPx);
          if (hasCustom && !hasExplicitRight && dir === "left") {
            mainCtx.translate(dx + dw, dy);
            mainCtx.scale(-1, 1);
            mainCtx.drawImage(cv, 0, 0, dw, dh);
          } else {
            mainCtx.drawImage(cv, dx, dy, dw, dh);
          }
          mainCtx.restore();
          drew = true;
        }
      } catch (_) {}
    }

    if (!drew) {
      bobPx = fIdx > 0 ? -sc : 0;
      drawnH = 18 * sc;
      mainCtx.fillStyle = "#26160f";
      mainCtx.fillRect(cx - 5 * sc, yBase - 18 * sc + bobPx, 10 * sc, 17 * sc);
      mainCtx.fillStyle = "#f2d6c4";
      mainCtx.fillRect(cx - 3 * sc, yBase - 16 * sc + bobPx, 6 * sc, 6 * sc);
      mainCtx.fillStyle = "#e8846b";
      mainCtx.fillRect(cx - 4 * sc, yBase - 10 * sc + bobPx, 8 * sc, 7 * sc);
    }

    if (STAGE.mode === "showcase" && walker.state !== "exit") {
      const label = String(act.name || "");
      if (label) {
        mainCtx.save();
        mainCtx.font = "bold 12px \"Microsoft YaHei\", \"Segoe UI\", sans-serif";
        const tw = Math.max(44, Math.ceil(mainCtx.measureText(label).width) + 18);
        const th = 22;
        const nx = Math.round(cx - tw / 2);
        const ny = Math.max(10, Math.round(yBase - drawnH - th - 10 + bobPx));
        mainCtx.fillStyle = "rgba(18, 10, 8, 0.48)";
        mainCtx.fillRect(nx + 2, ny + 3, tw, th);
        mainCtx.fillStyle = "#26160f";
        mainCtx.fillRect(nx - 2, ny - 2, tw + 4, th + 4);
        mainCtx.fillStyle = "#9a653c";
        mainCtx.fillRect(nx, ny, tw, th);
        mainCtx.fillStyle = "#c89462";
        mainCtx.fillRect(nx, ny, tw, 2);
        mainCtx.fillStyle = "#2a1c16";
        mainCtx.fillRect(nx + 2, ny + 2, tw - 4, th - 4);
        mainCtx.textAlign = "center";
        mainCtx.textBaseline = "middle";
        mainCtx.fillStyle = "#1a0e0a";
        for (const [ox, oy] of [[-1, 0], [1, 0], [0, -1], [0, 1], [0, 2]]) {
          mainCtx.fillText(label, cx + ox, ny + th / 2 + oy);
        }
        mainCtx.fillStyle = "#fff5dc";
        mainCtx.fillText(label, cx, ny + th / 2);
        mainCtx.restore();
      }
    }
  }

  function drawLayerSky(ctx, W, H, period, wCode) {
    const skyPalettes = {
      dawn:  ["#52416e", "#8e5c7a", "#d98c7c", "#f5be8e", "#fbe2b2"],
      day:   ["#4b8cc8", "#6baad9", "#94c8e8", "#c2e2f2", "#e8f3eb"],
      dusk:  ["#332954", "#6e3d5e", "#b85c5e", "#e59262", "#f5c882"],
      night: ["#101226", "#181d3b", "#222a52", "#2d3866", "#3a4575"],
    };
    const bands = skyPalettes[period] || skyPalettes.day;
    const horizonY = Math.round(H * 0.62);
    ctx.fillStyle = bands[bands.length - 1];
    ctx.fillRect(0, 0, W, H);
    const bandH = Math.ceil(horizonY / bands.length);
    bands.forEach((col, i) => {
      ctx.fillStyle = col;
      ctx.fillRect(0, i * bandH, W, bandH + 1);
    });

    if (wCode === "rain") {
      ctx.fillStyle = period === "night" ? "rgba(18, 26, 44, 0.34)" : "rgba(76, 94, 118, 0.34)";
      ctx.fillRect(0, 0, W, horizonY);
    }

    if (period === "night") {
      for (const s of STAGE.stars) {
        const tw = Math.sin(STAGE.elapsed * 2.2 + s.phase);
        if (tw < -0.25) continue;
        ctx.fillStyle = tw > 0.5 ? "#fff7cf" : "#b8c7ee";
        ctx.fillRect(Math.round(s.rx * W), Math.round(s.ry * H), s.big ? 2 : 1, s.big ? 2 : 1);
      }
      const mx = Math.round(W * 0.74), my = Math.round(H * 0.16);
      ctx.fillStyle = "#fff1b8";
      ctx.fillRect(mx - 6, my - 6, 12, 12);
      ctx.fillStyle = bands[0];
      ctx.fillRect(mx - 2, my - 7, 10, 10);
    } else {
      const sunX = Math.round(W * (period === "dawn" ? 0.24 : (period === "dusk" ? 0.72 : 0.66)));
      const sunY = Math.round(H * (period === "day" ? 0.16 : 0.36));
      ctx.fillStyle = period === "day" ? "rgba(255, 246, 200, 0.22)" : "rgba(255, 198, 132, 0.25)";
      ctx.fillRect(sunX - 11, sunY - 11, 22, 22);
      ctx.fillStyle = period === "day" ? "#fff6c7" : "#ffd08a";
      ctx.fillRect(sunX - 6, sunY - 6, 12, 12);
    }

    const cloudCol = period === "night" ? "#36406b" : (period === "dusk" ? "#f0a888" : (wCode === "rain" ? "#9aa6b5" : "#fff9ef"));
    const cloudShadow = period === "night" ? "#242c4f" : (period === "dusk" ? "#b86b68" : (wCode === "rain" ? "#768294" : "#d8e6f0"));
    for (const c of STAGE.clouds) {
      const cx = Math.round(c.x), cy = Math.round(c.y);
      ctx.fillStyle = cloudShadow;
      ctx.fillRect(cx + 2, cy + 4, c.w - 4, c.h - 3);
      ctx.fillStyle = cloudCol;
      ctx.fillRect(cx, cy + 2, c.w, c.h - 4);
      ctx.fillRect(cx + 5, cy, c.w - 12, 4);
      ctx.fillRect(cx + 12, cy - 2, Math.max(8, c.w - 24), 3);
    }
  }

  function render() {
    const mainCtx = STAGE.ctx;
    const ctx = STAGE.sceneCtx;
    if (!mainCtx || !ctx || !STAGE.sceneCanvas) return;
    const W = STAGE.lw;
    const H = STAGE.lh;
    const sc = STAGE.pixelScale || 3;
    const sx = STAGE.scaleX || sc;
    const sy = STAGE.scaleY || sc;
    const sceneId = effectiveScene();
    const period = effectivePeriod();
    const wCode = effectiveWeather();
    const atlas = global.PixelAtlas;
    const hasAtlas = Boolean(atlas && atlas.isReady());

    ctx.imageSmoothingEnabled = false;

    const backdropGlows = [];
    drawLayerSky(ctx, W, H, period, wCode);
    drawBackdropScenery(ctx, backdropGlows, W, H, sceneId, period, wCode);
    drawSkyMotion(ctx, W, H, sceneId, period);
    const layers = getSceneLayers(W, H, sceneId, period, wCode, atlas, hasAtlas);
    updateTitlePhase(layers, wCode);
    const gpuParticles = drawTitleSurface(ctx, layers, W, H, wCode);
    for (const glow of backdropGlows) drawLampGlow(ctx, ...glow);
    for (const glow of layers.glows) drawLampGlow(ctx, ...glow);

    const shade = ctx.createLinearGradient(0, 0, W, 0);
    shade.addColorStop(0, "rgba(20, 12, 10, 0.26)");
    shade.addColorStop(0.55, "rgba(20, 12, 10, 0.05)");
    shade.addColorStop(1, "rgba(20, 12, 10, 0.22)");
    ctx.fillStyle = shade;
    ctx.fillRect(0, 0, W, H);

    mainCtx.imageSmoothingEnabled = false;
    mainCtx.clearRect(0, 0, STAGE.viewW, STAGE.viewH);
    mainCtx.drawImage(STAGE.sceneCanvas, 0, 0, W, H, 0, 0, STAGE.viewW, STAGE.viewH);

    const roadTop = Math.round(H * 0.72);
    const roadH = Math.round(H * 0.16);
    const walkY = roadTop + Math.round(roadH * 0.68);
    if (STAGE.mode === "showcase") {
      const actorsToDraw = [...STAGE.showcaseExiting];
      if (STAGE.showcaseCurrent) actorsToDraw.push(STAGE.showcaseCurrent);
      for (const w of actorsToDraw) {
        drawActorOnPromenade(mainCtx, w, walkY);
      }
    } else {
      const sorted = [...STAGE.paradeWalkers].sort((a, b) => (a.yOffset || 0) - (b.yOffset || 0));
      for (const w of sorted) {
        drawActorOnPromenade(mainCtx, w, walkY);
      }
    }

    if (!gpuParticles && (wCode !== "clear" || period === "night")) {
      const limit = wCode === "sakura" ? Math.min(20, STAGE.particles.length) : STAGE.particles.length;
      for (let i = 0; i < limit; i++) {
        const p = STAGE.particles[i];
        const px = Math.round(p.x * sx), py = Math.round(p.y * sy);
        if (wCode === "rain") {
          mainCtx.fillStyle = "rgba(186, 224, 255, 0.65)";
          mainCtx.fillRect(px, py, sc, 5 * sc);
        } else if (wCode === "snow") {
          mainCtx.fillStyle = "rgba(255, 255, 255, 0.85)";
          mainCtx.fillRect(px, py, p.size * sc, p.size * sc);
        } else if (wCode === "sakura") {
          mainCtx.fillStyle = i % 3 === 0 ? "#ffe0eb" : "#ffa8c5";
          mainCtx.fillRect(px, py, (i % 4 === 0 ? 2 : 1) * sc, sc);
        } else if (period === "night") {
          const glow = 0.4 + 0.55 * Math.sin(STAGE.elapsed * 3.1 + p.phase);
          mainCtx.fillStyle = "rgba(255, 232, 138, " + glow.toFixed(2) + ")";
          mainCtx.fillRect(px, py, p.size * sc, p.size * sc);
        }
      }
    }
  }

  function loop(ts) {
    if (!STAGE.active) return;
    if (!STAGE.lastTs) STAGE.lastTs = ts;
    const dt = Math.min(0.08, Math.max(0.001, (ts - STAGE.lastTs) / 1000));
    STAGE.lastTs = ts;
    update(dt);
    render();
    STAGE.rafId = requestAnimationFrame(loop);
  }

  function start(canvasEl) {
    if (canvasEl) {
      STAGE.canvas = canvasEl;
      STAGE.ctx = canvasEl.getContext("2d");
    }
    if (!STAGE.canvas || !STAGE.ctx) return;
    if (!STAGE.clouds.length) seedEnvironment();
    resize();
    if (!hostResizeObserver && typeof ResizeObserver === "function" && STAGE.canvas.parentElement) {
      hostResizeObserver = new ResizeObserver(() => {
        if (STAGE.active) resize();
      });
      hostResizeObserver.observe(STAGE.canvas.parentElement);
    }
    if (!STAGE.active) {
      STAGE.active = true;
      STAGE.lastTs = 0;
      STAGE.rafId = requestAnimationFrame(loop);
    }
  }

  function stop() {
    STAGE.active = false;
    if (STAGE.rafId) {
      cancelAnimationFrame(STAGE.rafId);
      STAGE.rafId = 0;
    }
    if (hostResizeObserver) {
      hostResizeObserver.disconnect();
      hostResizeObserver = null;
    }
    clearTitlePhase();
    disposeWebGL();
    sceneLayers = null;
    resetPhaseFailure();
    glFailed = false;
    global.PhaseWeather?.setStatus("title", "idle");
  }

  function resetPhaseFailure() {
    failedPhaseKey = null;
  }

  function refreshWeather() {
    if (!STAGE.active) return;
    resize();
    render();
  }

  window.addEventListener("resize", () => {
    if (STAGE.active) resize();
  });

  global.TitleStage = {
    SCENES,
    PERIODS,
    WEATHERS,
    getStagePrefs,
    saveStagePrefs,
    effectiveScene,
    effectivePeriod,
    effectiveWeather,
    start,
    stop,
    resize,
    refreshWeather,
    resetPhaseFailure,
    syncFromSnapshot,
    setShowcaseMode,
    setStageCenterRatio,
    focusActor,
    updateDraftAppearance,
    triggerActorArrival,
    setPreviewMood,
  };
})(window);
