/* pixel_atlas.js — 统一像素颗粒度图集加载器、户外精灵自动匹配与 24x24 UI 图标渲染 */
(function (global) {
  "use strict";

  const MANIFEST_URL = "assets/atlas_manifest.json";
  const WEATHERED_LIMIT = 64;
  const weatheredSprites = new Map();
  const spriteQueue = new Map();
  let spriteLane, activeSpriteJob;
  const state = {
    ready: false,
    loading: false,
    manifest: null,
    images: new Map(),
    listeners: new Set(),
    tintedRoofCache: new Map(),
  };

  function notifyReady() {
    for (const fn of state.listeners) {
      try { fn(); } catch (error) { console.warn("[pixel_atlas] Atlas ready callback failed", error); }
    }
  }

  function loadImage(src) {
    return new Promise((resolve) => {
      const img = new Image();
      img.decoding = "async";
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      img.src = src;
    });
  }

  async function init() {
    if (state.ready || state.loading) return;
    state.loading = true;
    try {
      const resp = await fetch(MANIFEST_URL, { cache: "no-store" });
      if (!resp.ok) throw new Error("manifest http " + resp.status);
      const manifest = await resp.json();
      state.manifest = manifest;
      const entries = Object.entries(manifest.atlases || {});
      await Promise.all(entries.map(async ([key, info]) => {
        if (!info || !info.file) return;
        const img = await loadImage(info.file);
        if (img && img.naturalWidth > 0) {
          state.images.set(key, img);
        }
      }));
      state.ready = state.images.size > 0;
    } catch (err) {
      console.warn("[PixelAtlas] load failed, falling back to procedural rendering:", err);
      state.ready = false;
    } finally {
      state.loading = false;
      if (state.ready) {
        renderAllUiIcons();
        notifyReady();
      }
    }
  }

  function onReady(fn) {
    if (typeof fn !== "function") return;
    state.listeners.add(fn);
    if (state.ready) {
      try { fn(); } catch (error) { console.warn("[pixel_atlas] Atlas ready callback failed", error); }
    }
  }

  async function bakeNextSprite() {
    const phase = global.PhaseWeather;
    if (activeSpriteJob || !spriteQueue.size || phase.workerUnavailable()) return;
    const [key, job] = spriteQueue.entries().next().value;
    spriteQueue.delete(key);
    activeSpriteJob = job;
    let canvas = null;
    try {
      const { sprite, weatherCode, stageIndex } = job;
      const source = document.createElement("canvas");
      source.width = sprite.w;
      source.height = sprite.h;
      const ctx = source.getContext("2d");
      ctx.drawImage(sprite.img, sprite.x, sprite.y, sprite.w, sprite.h, 0, 0, sprite.w, sprite.h);
      const pixels = ctx.getImageData(0, 0, sprite.w, sprite.h);
      spriteLane ||= phase.createLane();
      const { frame } = await spriteLane.run({ type: "sprite", layers: pixels, weatherCode, stageIndex }, [pixels.data.buffer]);
      canvas = phase.frameCanvas(frame);
    } catch (error) {
      if (activeSpriteJob !== job) return;
      console.warn("[pixel_atlas] Sprite phase bake failed for " + key, error);
    }
    if (activeSpriteJob !== job) return;
    activeSpriteJob = null;
    weatheredSprites.set(key, canvas);
    if (weatheredSprites.size > WEATHERED_LIMIT) weatheredSprites.delete(weatheredSprites.keys().next().value);
    if (canvas || phase.workerUnavailable()) global.requestPhaseViewportRedraw?.();
    void bakeNextSprite();
  }

  function getWeatheredSprite(atlasName, spriteName, weatherCode, stageIndex) {
    const sprite = getSprite(atlasName, spriteName);
    const phase = global.PhaseWeather;
    if (!sprite || !Number.isInteger(stageIndex) || stageIndex < 0 || stageIndex > 3 ||
        !phase?.isWeathered(weatherCode) || phase.workerUnavailable() ||
        (atlasName !== "nature" && atlasName !== "props")) return sprite;
    const key = [atlasName, spriteName, weatherCode, stageIndex].join("|");
    if (weatheredSprites.has(key)) {
      const canvas = weatheredSprites.get(key);
      weatheredSprites.delete(key);
      weatheredSprites.set(key, canvas);
      return canvas ? { ...sprite, img: canvas, x: 0, y: 0 } : sprite;
    }
    if (activeSpriteJob?.key !== key && !spriteQueue.has(key) && spriteQueue.size < WEATHERED_LIMIT) {
      spriteQueue.set(key, { key, sprite, weatherCode, stageIndex });
      if (!activeSpriteJob && spriteQueue.size === 1) queueMicrotask(bakeNextSprite);
    }
    return sprite;
  }

  function releaseWeatherJobs() {
    spriteQueue.clear();
    activeSpriteJob = null;
    spriteLane?.release();
  }

  function retryWeatherJobs() {
    releaseWeatherJobs();
    for (const [key, canvas] of weatheredSprites) {
      if (!canvas) weatheredSprites.delete(key);
    }
  }

  function getSprite(atlasName, spriteName) {
    if (!state.ready || !state.manifest) return null;
    const atlas = state.manifest.atlases && state.manifest.atlases[atlasName];
    const img = state.images.get(atlasName);
    if (!atlas || !img || !atlas.sprites || !atlas.sprites[spriteName]) return null;
    const s = atlas.sprites[spriteName];
    return { img, x: s.x, y: s.y, w: s.w, h: s.h, meta: s };
  }

  function drawSprite(ctx, atlasName, spriteName, dx, dy, dw, dh) {
    const sp = getSprite(atlasName, spriteName);
    if (!sp) return false;
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(
      sp.img,
      sp.x, sp.y, sp.w, sp.h,
      Math.round(dx), Math.round(dy), Math.round(dw), Math.round(dh)
    );
    ctx.restore();
    return true;
  }

  /* 将 24x24 精确九宫格切片绘制到 Canvas（零接缝整数缩放） */
  function draw9Slice(ctx, sliceName, x, y, w, h, scale) {
    const sp = getSprite("ui_9slice", sliceName);
    if (!sp) return false;
    const sc = Math.max(1, Math.round(scale || 2));
    const s = sp.meta.slice || 8;
    const d = s * sc;
    const midSw = sp.w - s * 2;
    const midSh = sp.h - s * 2;
    const midDw = Math.max(0, Math.round(w) - d * 2);
    const midDh = Math.max(0, Math.round(h) - d * 2);
    const rx = Math.round(x);
    const ry = Math.round(y);
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    // 4 corners
    ctx.drawImage(sp.img, sp.x, sp.y, s, s, rx, ry, d, d);
    ctx.drawImage(sp.img, sp.x + sp.w - s, sp.y, s, s, rx + d + midDw, ry, d, d);
    ctx.drawImage(sp.img, sp.x, sp.y + sp.h - s, s, s, rx, ry + d + midDh, d, d);
    ctx.drawImage(sp.img, sp.x + sp.w - s, sp.y + sp.h - s, s, s, rx + d + midDw, ry + d + midDh, d, d);
    // 4 edges
    if (midDw > 0) {
      ctx.drawImage(sp.img, sp.x + s, sp.y, midSw, s, rx + d, ry, midDw, d);
      ctx.drawImage(sp.img, sp.x + s, sp.y + sp.h - s, midSw, s, rx + d, ry + d + midDh, midDw, d);
    }
    if (midDh > 0) {
      ctx.drawImage(sp.img, sp.x, sp.y + s, s, midSh, rx, ry + d, d, midDh);
      ctx.drawImage(sp.img, sp.x + sp.w - s, sp.y + s, s, midSh, rx + d + midDw, ry + d, d, midDh);
    }
    // center
    if (midDw > 0 && midDh > 0) {
      ctx.drawImage(sp.img, sp.x + s, sp.y + s, midSw, midSh, rx + d, ry + d, midDw, midDh);
    }
    ctx.restore();
    return true;
  }

  /* 将 DOM 中所有 <canvas data-atlas-icon="..."> 渲染为严格整数像素图标 */
  function renderIconCanvas(cv) {
    if (!cv || !state.ready) return;
    const name = cv.dataset.atlasIcon;
    if (!name) return;
    const sp = getSprite("ui_icons", name);
    if (!sp) return;
    const scale = Math.max(1, Math.round(Number(cv.dataset.iconScale || 1)));
    const tw = sp.w * scale;
    const th = sp.h * scale;
    if (cv.width !== tw || cv.height !== th) {
      cv.width = tw;
      cv.height = th;
    }
    const ctx = cv.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, tw, th);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(sp.img, sp.x, sp.y, sp.w, sp.h, 0, 0, tw, th);
  }

  function renderAllUiIcons(root) {
    if (!state.ready) return;
    const scope = root || document;
    scope.querySelectorAll("canvas[data-atlas-icon]").forEach(renderIconCanvas);
  }

  function createIconCanvas(iconName, scale, extraClass) {
    const sc = Math.max(1, Math.round(Number(scale || 1)));
    const cv = document.createElement("canvas");
    cv.className = "atlas-ico" + (extraClass ? " " + extraClass : "");
    cv.dataset.atlasIcon = iconName;
    cv.dataset.iconScale = String(sc);
    cv.width = 24 * sc;
    cv.height = 24 * sc;
    cv.setAttribute("aria-hidden", "true");
    if (state.ready) renderIconCanvas(cv);
    return cv;
  }

  /* 根据户外实体 blueprint_id / tags / 名称智能匹配 Codex 精绘像素图集（自定义造物与室内家具不受影响） */
  function matchOutdoorEntitySprite(ent, space, lighting) {
    if (!state.ready || !ent) return null;
    // 若用户手动上传了自定义静态图片，优先尊重用户图片
    const spObj = ent.sprite || {};
    if (spObj.kind === "image" && spObj.data_url) return null;

    const bp = String(ent.blueprint_id || "").toLowerCase();
    const nm = String(ent.name || "").toLowerCase();
    const tags = Array.isArray(ent.tags) ? ent.tags.map((t) => String(t).toLowerCase()) : [];
    const isTown = Boolean(space && space.space_kind === "town");
    const hasTag = (t) => tags.includes(t);
    const isOutdoor = isTown || hasTag("outdoor");
    if (!isOutdoor) return null;
    if (bp.includes("stones_clover")) return { atlas: "nature", sprite: "stones_clover", kind: "prop" };

    const isNight = Boolean(lighting && (lighting.period === "night" || lighting.period === "dusk" || lighting.is_dark));
    const swOn = ent.traits && ent.traits.switchable ? Boolean(ent.traits.switchable.is_on) : isNight;

    // 树木类（支持树冠自然超出 2x2 占地并保留底部锚点）
    if (bp.includes("sakura_tree") || nm.includes("樱花树") || nm.includes("樱树")) {
      return { atlas: "nature", sprite: "sakura_tree", kind: "tree", canopyRatio: 0.56 };
    }
    if (bp.includes("pine_tree") || nm.includes("松树") || nm.includes("杉树") || nm.includes("针叶树")) {
      return { atlas: "nature", sprite: "pine_tree", kind: "tree", canopyRatio: 0.56 };
    }
    if (bp.includes("shade_tree") || hasTag("tree") || nm.includes("大树") || nm.includes("行道树") || nm.includes("绿树") || nm.includes("浓荫树")) {
      return { atlas: "nature", sprite: "shade_tree", kind: "tree", canopyRatio: 0.56 };
    }

    // 灌木 / 花槽 / 草花
    if (bp.includes("flower_planter") || nm.includes("花槽") || nm.includes("花箱") || nm.includes("花坛")) {
      return { atlas: "nature", sprite: "flower_planter", kind: "prop" };
    }
    if (bp.includes("bush") || nm.includes("灌木")) {
      return { atlas: "nature", sprite: nm.includes("花") ? "bush_flower" : "bush_green", kind: "prop" };
    }

    // 路灯 & 石灯笼
    if (bp.includes("stone_lantern") || nm.includes("石灯笼")) {
      return { atlas: "props", sprite: "stone_lantern", kind: "lamp", lit: swOn || isNight };
    }
    if (bp.includes("street_lamp") || bp.includes("lamp_post") || (hasTag("lamp") && isTown) || nm.includes("路灯") || nm.includes("街灯")) {
      return { atlas: "props", sprite: (swOn || isNight) ? "street_lamp_on" : "street_lamp_off", kind: "lamp", lit: swOn || isNight };
    }

    // 栅栏 / 矮石墙
    if (bp.includes("wood_fence") || (hasTag("fence") && !hasTag("stone")) || nm.includes("木栅栏") || nm.includes("木篱笆")) {
      return { atlas: "props", sprite: "wood_fence", kind: "fence" };
    }
    if (bp.includes("stone_wall_low") || (hasTag("fence") && hasTag("stone")) || nm.includes("矮石墙") || nm.includes("石围栏")) {
      return { atlas: "props", sprite: "stone_wall_low", kind: "fence" };
    }

    // 长椅 / 告示牌 / 石井 / 贩卖机
    if (bp.includes("park_bench") || hasTag("bench") || nm.includes("长椅")) {
      return { atlas: "props", sprite: "park_bench", kind: "prop" };
    }
    if (bp.includes("wooden_signpost") || hasTag("sign") || nm.includes("路牌") || nm.includes("布告栏") || nm.includes("告示牌")) {
      return { atlas: "props", sprite: "wooden_signpost", kind: "prop" };
    }
    if (bp.includes("stone_well") || nm.includes("石井") || nm.includes("水井")) {
      return { atlas: "props", sprite: "stone_well", kind: "prop" };
    }
    if (bp.includes("vending_machine") || nm.includes("贩卖机") || nm.includes("售货机")) {
      return { atlas: "props", sprite: "vending_machine", kind: "prop" };
    }

    return null;
  }

  /* 按屋顶颜色自动匹配最契合的 32x32 瓦片纹理（红陶 / 雪松木 / 学院石板） */
  function pickRoofTextureName(roofColor) {
    const hex = String(roofColor || "").trim().toLowerCase();
    const m = /^#([0-9a-f]{6})$/.exec(hex);
    if (!m) return "roof_terracotta";
    const r = parseInt(m[1].slice(0, 2), 16);
    const g = parseInt(m[1].slice(2, 4), 16);
    const b = parseInt(m[1].slice(4, 6), 16);
    // 偏冷蓝/青灰 -> 石板瓦
    if (b >= r - 8 && b >= g - 12) return "roof_slate";
    // 偏暖棕/赭黄 -> 雪松木瓦
    if (g > b + 22 && r - g < 55) return "roof_wood";
    // 偏砖红/珊瑚 -> 红陶瓦
    return "roof_terracotta";
  }

  /* 缓存按建筑主色轻微润色的瓦片图块，既保留瓦片质感又区分各建筑配色 */
  function getTintedRoofTile(roofColor) {
    const baseName = pickRoofTextureName(roofColor);
    const sp = getSprite("architecture", baseName);
    if (!sp) return null;
    const key = baseName + "|" + String(roofColor || "");
    if (state.tintedRoofCache.has(key)) return state.tintedRoofCache.get(key);
    const cv = document.createElement("canvas");
    cv.width = sp.w;
    cv.height = sp.h;
    const ctx = cv.getContext("2d");
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(sp.img, sp.x, sp.y, sp.w, sp.h, 0, 0, sp.w, sp.h);
    if (roofColor && /^#[0-9a-fA-F]{6}$/.test(roofColor)) {
      ctx.save();
      ctx.globalCompositeOperation = "source-atop";
      ctx.globalAlpha = 0.24;
      ctx.fillStyle = roofColor;
      ctx.fillRect(0, 0, sp.w, sp.h);
      ctx.restore();
    }
    state.tintedRoofCache.set(key, cv);
    return cv;
  }

  global.PixelAtlas = {
    init,
    onReady,
    isReady: () => state.ready,
    getSprite,
    getWeatheredSprite,
    releaseWeatherJobs,
    retryWeatherJobs,
    drawSprite,
    draw9Slice,
    renderIconCanvas,
    renderAllUiIcons,
    createIconCanvas,
    matchOutdoorEntitySprite,
    pickRoofTextureName,
    getTintedRoofTile,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => { void init(); });
  } else {
    void init();
  }
})(window);
