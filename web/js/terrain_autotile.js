/* terrain_autotile.js — 16x16 严格像素颗粒度自动拼接地形、建筑立体檐口与六层光影阴影管线 */
(function (global) {
  "use strict";

  const STORAGE_KEY = "nanami_world_visual_prefs_v1";
  const DEFAULT_PREFS = {
    pixelScale: 3,       // 整数倍缩放（2 / 3 / 4），严禁 Mixels
    enableShadows: true, // L2 建筑投影与物件/角色接触阴影
    enableAtmosphere: true, // L6 窗光、街灯光晕、室内斜射光束与柔暗角
    enableRichTiles: true,  // L1 16x16 多变体与边缘自动拼接
    phaseWeatherMode: "full",
  };
  const phaseModes = ["off", "title_only", "full"];

  let visualPrefs = loadVisualPrefs();

  function loadVisualPrefs() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        return {
          pixelScale: [2, 3, 4].includes(Number(parsed.pixelScale)) ? Number(parsed.pixelScale) : 3,
          enableShadows: parsed.enableShadows !== false,
          enableAtmosphere: parsed.enableAtmosphere !== false,
          enableRichTiles: parsed.enableRichTiles !== false,
          phaseWeatherMode: phaseModes.includes(parsed.phaseWeatherMode) ? parsed.phaseWeatherMode : DEFAULT_PREFS.phaseWeatherMode,
        };
      }
    } catch (_) {}
    return { ...DEFAULT_PREFS };
  }

  function saveVisualPrefs(patch) {
    visualPrefs = { ...visualPrefs, ...(patch || {}) };
    if (![2, 3, 4].includes(Number(visualPrefs.pixelScale))) visualPrefs.pixelScale = 3;
    if (!phaseModes.includes(visualPrefs.phaseWeatherMode)) visualPrefs.phaseWeatherMode = DEFAULT_PREFS.phaseWeatherMode;
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(visualPrefs));
    } catch (_) {}
    return { ...visualPrefs };
  }

  function getVisualPrefs() {
    return { ...visualPrefs };
  }

  /* 确定性坐标哈希（0..255），确保同一坐标永远渲染相同草簇/碎石/木纹 */
  function tileHash(x, y, salt) {
    let h = ((x * 374761393) ^ (y * 668265263) ^ ((salt || 0) * 1442695041)) >>> 0;
    h = Math.imul(h ^ (h >>> 13), 1274126177) >>> 0;
    return (h ^ (h >>> 16)) & 255;
  }

  function parseHex(hex) {
    const m = /^#([0-9a-fA-F]{6})$/.exec(String(hex || "").trim());
    if (!m) return null;
    return [
      parseInt(m[1].slice(0, 2), 16),
      parseInt(m[1].slice(2, 4), 16),
      parseInt(m[1].slice(4, 6), 16),
    ];
  }

  function shadeHex(hex, delta) {
    const rgb = parseHex(hex);
    if (!rgb) return hex || "#6b705c";
    const c = (v) => Math.max(0, Math.min(255, Math.round(v + delta)));
    return "rgb(" + c(rgb[0]) + "," + c(rgb[1]) + "," + c(rgb[2]) + ")";
  }

  function mixHex(hexA, hexB, t) {
    const a = parseHex(hexA);
    const b = parseHex(hexB);
    if (!a || !b) return hexA || hexB || "#6b705c";
    const m = (i) => Math.round(a[i] + (b[i] - a[i]) * t);
    return "rgb(" + m(0) + "," + m(1) + "," + m(2) + ")";
  }

  /* 按 16x16 逻辑像素格绘制单个像素块（自动对齐整数倍 S/16，绝不产生 Mixels） */
  function pRect(ctx, ox, oy, unit, gx, gy, gw, gh, color) {
    ctx.fillStyle = color;
    ctx.fillRect(
      Math.round(ox + gx * unit),
      Math.round(oy + gy * unit),
      Math.max(1, Math.round(gw * unit)),
      Math.max(1, Math.round(gh * unit))
    );
  }

  /* ── L1: 16x16 高层次像素地块渲染（告别单调棋盘纯色块） ── */
  function drawRichCellTile(ctx, rawTid, x, y, wallRows, px, py, pal, tileSize, tileMap) {
    if (!visualPrefs.enableRichTiles) return false;
    const S = tileSize || 48;
    const unit = S / 16;
    const hasExplicit = Boolean(rawTid && tileMap && tileMap.has(rawTid));
    const tid = hasExplicit ? rawTid : ((y >= 0 && y < wallRows) ? "wood_wall" : "wood_floor");
    if (tid === "void") {
      ctx.clearRect(px, py, S, S);
      return true;
    }

    const meta = (tileMap && tileMap.get(tid)) || {
      texture: tid === "wood_wall" ? "wood" : "planks",
      is_wall: tid === "wood_wall",
      main: tid === "wood_wall" ? pal.room.wall_base : pal.room.floor_a,
      alt: tid === "wood_wall" ? pal.room.wall_trim : pal.room.floor_b,
      accent: "#a3704c",
    };

    const usesRoomColors = !hasExplicit || tid === "wood_floor";
    const baseMain = usesRoomColors ? (meta.is_wall ? pal.room.wall_base : pal.room.floor_a) : meta.main;
    const baseAlt = usesRoomColors ? (meta.is_wall ? pal.room.wall_trim : pal.room.floor_b) : (meta.alt || shadeHex(baseMain, -10));
    const accent = meta.accent || shadeHex(baseMain, 18);
    const tex = meta.texture || "planks";
    const h0 = tileHash(x, y, 1);
    const h1 = tileHash(x, y, 2);
    const h2 = tileHash(x, y, 3);

    // 1) 墙体（含墙顶厚度线、分层砖/木纹、底部踢脚线与墙脚压暗）
    if (meta.is_wall) {
      ctx.fillStyle = baseMain;
      ctx.fillRect(px, py, S, S);

      if (tex === "brick") {
        const mortar = shadeHex(baseMain, -22);
        const hi = shadeHex(baseMain, 14);
        const lo = shadeHex(baseMain, -10);
        // 三层错缝红砖/石砖
        pRect(ctx, px, py, unit, 0, 5, 16, 1, mortar);
        pRect(ctx, px, py, unit, 0, 10, 16, 1, mortar);
        pRect(ctx, px, py, unit, 7, 1, 1, 4, mortar);
        pRect(ctx, px, py, unit, 3, 6, 1, 4, mortar);
        pRect(ctx, px, py, unit, 11, 6, 1, 4, mortar);
        pRect(ctx, px, py, unit, 6, 11, 1, 3, mortar);
        // 砖面微弱明暗层次
        pRect(ctx, px, py, unit, 1, 2, 5, 1, hi);
        pRect(ctx, px, py, unit, 9, 2, 5, 1, hi);
        pRect(ctx, px, py, unit, 4, 7, 6, 1, hi);
        pRect(ctx, px, py, unit, 12, 7, 3, 2, lo);
        pRect(ctx, px, py, unit, 1, 11, 4, 2, lo);
      } else if (tex === "glass") {
        pRect(ctx, px, py, unit, 1, 1, 14, 12, shadeHex(baseMain, 10));
        pRect(ctx, px, py, unit, 3, 2, 2, 8, "rgba(255,255,255,0.34)");
        pRect(ctx, px, py, unit, 6, 4, 1, 6, "rgba(255,255,255,0.22)");
        pRect(ctx, px, py, unit, 0, 0, 16, 1, baseAlt);
        pRect(ctx, px, py, unit, 0, 0, 1, 16, baseAlt);
      } else {
        // 护墙板 / 室内木墙护壁纹理
        const plankLine = shadeHex(baseMain, -14);
        const hi = shadeHex(baseMain, 10);
        for (let gx = 4; gx < 16; gx += 4) {
          pRect(ctx, px, py, unit, gx, 2, 1, 11, plankLine);
        }
        pRect(ctx, px, py, unit, 1, 3, 2, 1, hi);
        pRect(ctx, px, py, unit, 9, 6, 2, 1, hi);
        pRect(ctx, px, py, unit, 0, 9, 16, 1, shadeHex(baseMain, -18));
      }
      // 墙顶帽檐（亮边 + 顶描边）与底部实木踢脚线
      pRect(ctx, px, py, unit, 0, 0, 16, 1, "#26160f");
      pRect(ctx, px, py, unit, 0, 1, 16, 1, shadeHex(baseMain, 20));
      pRect(ctx, px, py, unit, 0, 13, 16, 1, shadeHex(baseAlt, 14));
      pRect(ctx, px, py, unit, 0, 14, 16, 2, baseAlt);
      return true;
    }

    // 2) 室外草地与花草地（无生硬棋盘格，改用柔和自然色块 + 多变体草叶/小花）
    if (tex === "grass" || tex === "flowers") {
      // 微弱柔和自然起伏，替代高对比棋盘格
      const softBase = mixHex(baseMain, baseAlt, (h0 % 5) * 0.12);
      ctx.fillStyle = softBase;
      ctx.fillRect(px, py, S, S);

      // 有机草地明暗斑块（让大片草地有微起伏层次）
      const patchDark = shadeHex(baseMain, -11);
      const patchLight = shadeHex(baseMain, 11);
      if (h0 < 95) {
        pRect(ctx, px, py, unit, (h1 % 10) + 1, (h2 % 10) + 1, 4, 2, patchDark);
        pRect(ctx, px, py, unit, (h1 % 10) + 2, (h2 % 10), 2, 1, patchDark);
      } else if (h0 > 170) {
        pRect(ctx, px, py, unit, (h2 % 9) + 2, (h1 % 9) + 2, 4, 2, patchLight);
      }

      // 确定性草簇纹理（2~3 簇 V 形像素草芽）
      const bladeHi = shadeHex(baseMain, 22);
      const bladeLo = shadeHex(baseMain, -18);
      const bx1 = 2 + (h1 % 5);
      const by1 = 3 + (h2 % 5);
      pRect(ctx, px, py, unit, bx1, by1, 1, 2, bladeLo);
      pRect(ctx, px, py, unit, bx1 + 1, by1 + 1, 1, 1, bladeLo);
      pRect(ctx, px, py, unit, bx1 + 2, by1, 1, 2, bladeHi);

      if (h0 % 3 !== 0) {
        const bx2 = 9 + (h2 % 4);
        const by2 = 9 + (h1 % 4);
        pRect(ctx, px, py, unit, bx2, by2 + 1, 1, 1, bladeLo);
        pRect(ctx, px, py, unit, bx2 + 1, by2, 1, 2, bladeHi);
      }

      // 花草地：多种配色小花簇 + 绿叶底座（不再是两颗呆板像素点）
      if (tex === "flowers") {
        const palettes = [
          ["#ffe580", "#fff7d1", "#e6a838"],
          ["#ffb3c8", "#fff0f5", "#e06d94"],
          ["#a8dcff", "#eef8ff", "#5c9ed6"],
          ["#fff8e6", "#ffffff", "#f0c85a"],
        ];
        const fp1 = palettes[h0 % palettes.length];
        const fp2 = palettes[(h1 + 1) % palettes.length];
        const fx1 = 3 + (h1 % 4);
        const fy1 = 4 + (h2 % 4);
        pRect(ctx, px, py, unit, fx1 - 1, fy1 + 1, 3, 1, bladeLo);
        pRect(ctx, px, py, unit, fx1, fy1, 1, 1, fp1[0]);
        pRect(ctx, px, py, unit, fx1 + 1, fy1, 1, 1, fp1[1]);
        pRect(ctx, px, py, unit, fx1, fy1 - 1, 1, 1, fp1[1]);
        pRect(ctx, px, py, unit, fx1, fy1 + 1, 1, 1, fp1[2]);

        const fx2 = 10 + (h2 % 3);
        const fy2 = 10 + (h0 % 3);
        pRect(ctx, px, py, unit, fx2 - 1, fy2 + 1, 3, 1, bladeLo);
        pRect(ctx, px, py, unit, fx2, fy2, 1, 1, fp2[0]);
        pRect(ctx, px, py, unit, fx2 + 1, fy2, 1, 1, fp2[1]);
      }
      return true;
    }

    // 3) 石板路 / 鹅卵石路（错缝石块 + 暖灰/冷灰石砖色阶 + 缝隙高光与细裂纹）
    if (tex === "stone" || tex === "cobble") {
      const mortar = shadeHex(baseMain, -24);
      const hi = shadeHex(baseMain, 16);
      const mid = mixHex(baseMain, baseAlt, (h0 % 3) * 0.25);
      const lo = shadeHex(baseMain, -10);
      ctx.fillStyle = mortar;
      ctx.fillRect(px, py, S, S);

      // 四块错缝圆角石板
      const blocks = (x + y) % 2 === 0
        ? [[1, 1, 7, 6], [9, 1, 6, 6], [1, 8, 5, 7], [7, 8, 8, 7]]
        : [[1, 1, 5, 6], [7, 1, 8, 6], [1, 8, 7, 7], [9, 8, 6, 7]];
      blocks.forEach(([bx, by, bw, bh], i) => {
        const bhv = tileHash(x * 3 + i, y * 5 + i, 7);
        const col = bhv < 70 ? lo : (bhv > 185 ? mixHex(baseMain, hi, 0.45) : mid);
        pRect(ctx, px, py, unit, bx, by, bw, bh, col);
        // 顶部与左侧 1px 暖光倒角
        pRect(ctx, px, py, unit, bx, by, bw - 1, 1, hi);
        pRect(ctx, px, py, unit, bx, by, 1, bh - 1, shadeHex(baseMain, 10));
        // 右下暗边
        pRect(ctx, px, py, unit, bx + 1, by + bh - 1, bw - 1, 1, shadeHex(baseMain, -16));
      });
      // 偶发青苔或碎石斑点
      if (h0 < 36) {
        pRect(ctx, px, py, unit, 8, 7, 2, 1, "#6a8a52");
      }
      return true;
    }

    // 4) 水面（多层深浅水色 + 像素波纹高光）
    if (tex === "water") {
      ctx.fillStyle = baseMain;
      ctx.fillRect(px, py, S, S);
      const deep = shadeHex(baseMain, -14);
      const glint = shadeHex(accent, 22);
      pRect(ctx, px, py, unit, 0, 8, 16, 8, mixHex(baseMain, deep, 0.35));
      const rx1 = 2 + (h1 % 6);
      const ry1 = 3 + (h2 % 4);
      pRect(ctx, px, py, unit, rx1, ry1, 4, 1, glint);
      pRect(ctx, px, py, unit, rx1 + 1, ry1 + 1, 2, 1, accent);
      const rx2 = 7 + (h2 % 5);
      const ry2 = 10 + (h1 % 4);
      pRect(ctx, px, py, unit, rx2, ry2, 5, 1, accent);
      return true;
    }

    // 5) 榻榻米（编织包边 + 柔和蔺草纹理）
    if (tex === "tatami") {
      ctx.fillStyle = (x + y) % 2 === 0 ? baseMain : mixHex(baseMain, baseAlt, 0.55);
      ctx.fillRect(px, py, S, S);
      const trim = accent || "#46593b";
      pRect(ctx, px, py, unit, 0, 0, 16, 1, trim);
      pRect(ctx, px, py, unit, 0, 15, 16, 1, trim);
      pRect(ctx, px, py, unit, 0, 0, 1, 16, shadeHex(trim, -14));
      pRect(ctx, px, py, unit, 15, 0, 1, 16, shadeHex(trim, -14));
      for (let gy = 3; gy <= 12; gy += 3) {
        pRect(ctx, px, py, unit, 2, gy, 12, 1, "rgba(255,255,255,0.08)");
      }
      return true;
    }

    // 6) 地毯（织纹边饰 + 中心微纹理）
    if (tex === "carpet") {
      ctx.fillStyle = baseMain;
      ctx.fillRect(px, py, S, S);
      pRect(ctx, px, py, unit, 0, 1, 16, 1, accent);
      pRect(ctx, px, py, unit, 0, 14, 16, 1, accent);
      pRect(ctx, px, py, unit, 2, 4, 12, 8, mixHex(baseMain, baseAlt, 0.35));
      if ((x + y) % 2 === 0) {
        pRect(ctx, px, py, unit, 7, 7, 2, 2, shadeHex(accent, 14));
      }
      return true;
    }

    // 7) 沙地 / 树叶地
    if (tex === "sand") {
      ctx.fillStyle = mixHex(baseMain, baseAlt, (h0 % 4) * 0.14);
      ctx.fillRect(px, py, S, S);
      pRect(ctx, px, py, unit, 2 + (h1 % 6), 4 + (h2 % 4), 4, 1, shadeHex(baseMain, 14));
      pRect(ctx, px, py, unit, 7 + (h2 % 5), 11 + (h1 % 3), 3, 1, shadeHex(baseMain, -12));
      pRect(ctx, px, py, unit, 4 + (h0 % 8), 9 + (h1 % 4), 1, 1, accent);
      return true;
    }
    if (tex === "leaves") {
      ctx.fillStyle = baseMain;
      ctx.fillRect(px, py, S, S);
      pRect(ctx, px, py, unit, 1, 2, 6, 5, shadeHex(baseMain, 12));
      pRect(ctx, px, py, unit, 8, 6, 6, 5, accent);
      pRect(ctx, px, py, unit, 2, 9, 5, 4, shadeHex(baseMain, -14));
      pRect(ctx, px, py, unit, 0, 14, 16, 2, "rgba(18,12,10,0.28)");
      return true;
    }

    // 8) 默认：室内实木地板（错缝长木板 + 木节/钉孔 + 暖光高光）
    const seam = shadeHex(baseMain, -20);
    const hi = shadeHex(baseMain, 12);
    const plankA = baseMain;
    const plankB = mixHex(baseMain, baseAlt, 0.55);
    ctx.fillStyle = plankA;
    ctx.fillRect(px, py, S, S);
    // 4 条横向错缝木板
    pRect(ctx, px, py, unit, 0, 4, 16, 4, plankB);
    pRect(ctx, px, py, unit, 0, 12, 16, 4, plankB);
    for (const gy of [0, 4, 8, 12]) {
      pRect(ctx, px, py, unit, 0, gy, 16, 1, seam);
      pRect(ctx, px, py, unit, 0, gy + 1, 16, 1, hi);
    }
    // 错位竖向接缝 + 小钉点
    const j1 = (x * 5 + 3) % 12 + 2;
    const j2 = (x * 7 + 9) % 12 + 2;
    pRect(ctx, px, py, unit, j1, 0, 1, 4, seam);
    pRect(ctx, px, py, unit, j2, 8, 1, 4, seam);
    pRect(ctx, px, py, unit, (j1 + 6) % 14 + 1, 4, 1, 4, seam);
    pRect(ctx, px, py, unit, (j2 + 5) % 14 + 1, 12, 1, 4, seam);
    if (h0 < 90) {
      pRect(ctx, px, py, unit, (h1 % 12) + 2, 2, 2, 1, shadeHex(baseMain, -12));
    }
    return true;
  }

  /* ── L1.5: 47-tile 风格无缝边界自动拼接（草缘探入石板路、水岸浅滩、墙脚压暗） ── */
  function isGrassLike(tile) {
    if (!tile || !tile.meta) return false;
    const t = tile.meta.texture;
    return t === "grass" || t === "flowers" || tile.tid === "grass" || tile.tid === "flower_grass";
  }

  function isRoadLike(tile) {
    if (!tile || !tile.meta) return false;
    const t = tile.meta.texture;
    return t === "stone" || t === "cobble" || tile.tid === "stone_tile" || tile.tid === "cobble" || tile.tid === "brick_road";
  }

  function drawAutotileBlend(ctx, space, grid, x, y, px, py, tileSize) {
    if (!visualPrefs.enableRichTiles) return;
    const tile = grid[y]?.[x];
    if (!tile) return;
    const S = tileSize || 48;
    const unit = S / 16;
    const n = grid[y - 1]?.[x];
    const s = grid[y + 1]?.[x];
    const w = grid[y]?.[x - 1];
    const e = grid[y]?.[x + 1];
    const h = tileHash(x, y, 19);

    // 1) 石板路紧邻草地：绘制路沿石微阴影 + 探入路边的像素草齿（打破生硬直线接缝！）
    if (isRoadLike(tile)) {
      const grassCol = "#4f8648";
      const grassHi = "#6ba65c";
      const curbShadow = "rgba(28, 18, 14, 0.24)";
      if (isGrassLike(n)) {
        pRect(ctx, px, py, unit, 0, 0, 16, 1, curbShadow);
        for (let gx = 1 + (h % 2); gx < 15; gx += 4) {
          pRect(ctx, px, py, unit, gx, 0, 2, 1, grassCol);
          if ((gx + h) % 3 === 0) pRect(ctx, px, py, unit, gx + 1, 1, 1, 1, grassHi);
        }
      }
      if (isGrassLike(s)) {
        pRect(ctx, px, py, unit, 0, 15, 16, 1, curbShadow);
        for (let gx = 2; gx < 15; gx += 4) {
          pRect(ctx, px, py, unit, gx, 15, 2, 1, grassCol);
        }
      }
      if (isGrassLike(w)) {
        pRect(ctx, px, py, unit, 0, 0, 1, 16, curbShadow);
        for (let gy = 2; gy < 15; gy += 4) {
          pRect(ctx, px, py, unit, 0, gy, 1, 2, grassCol);
          if ((gy + h) % 3 === 0) pRect(ctx, px, py, unit, 1, gy, 1, 1, grassHi);
        }
      }
      if (isGrassLike(e)) {
        pRect(ctx, px, py, unit, 15, 0, 1, 16, curbShadow);
        for (let gy = 1 + (h % 2); gy < 15; gy += 4) {
          pRect(ctx, px, py, unit, 15, gy, 1, 2, grassCol);
        }
      }
    }

    // 2) 水体紧邻陆地：绘制细腻的沙岸/浅水泡边与暗岸投影
    if (tile.tid === "water" || tile.meta?.texture === "water") {
      const shoreDark = "rgba(22, 34, 46, 0.34)";
      const foam = "rgba(224, 248, 255, 0.62)";
      const isLand = (other) => other && other.tid !== "water" && other.meta?.texture !== "water";
      if (isLand(n)) {
        pRect(ctx, px, py, unit, 0, 0, 16, 2, shoreDark);
        pRect(ctx, px, py, unit, 1, 2, 14, 1, foam);
      }
      if (isLand(s)) {
        pRect(ctx, px, py, unit, 0, 15, 16, 1, foam);
      }
      if (isLand(w)) {
        pRect(ctx, px, py, unit, 0, 0, 1, 16, shoreDark);
        pRect(ctx, px, py, unit, 1, 1, 1, 14, foam);
      }
      if (isLand(e)) {
        pRect(ctx, px, py, unit, 15, 0, 1, 16, foam);
      }
    }

    // 3) 室内墙脚投射柔和 2 阶 AO 阴影到地板上（提升房间立体感）
    if (space && space.space_kind !== "town" && !tile.meta?.is_wall) {
      if (n && n.meta?.is_wall) {
        pRect(ctx, px, py, unit, 0, 0, 16, 1, "rgba(24, 15, 12, 0.34)");
        pRect(ctx, px, py, unit, 0, 1, 16, 1, "rgba(24, 15, 12, 0.16)");
      }
      if (w && w.meta?.is_wall) {
        pRect(ctx, px, py, unit, 0, 0, 1, 16, "rgba(24, 15, 12, 0.22)");
      }
    }
  }

  /* ── L1.8: 16x16 整数网格自动拼接连片阶梯（告别搓衣板与竖纹箱，智能按实际高差方向渲染） ── */
  const STAIR_PAL = {
    wood:  { hi: "#e6be86", base: "#be8a55", mid: "#a67342", lo: "#8b5c33", riser: "#53321d", railHi: "#d4a26a", railMid: "#8a5732", railLo: "#4c2c18" },
    stone: { hi: "#e5e0d5", base: "#beb8ae", mid: "#a6a098", lo: "#8c8682", riser: "#555059", railHi: "#d6d0c5", railMid: "#8e8886", railLo: "#4f4a54" },
    sand:  { hi: "#f4d7a7", base: "#d6a875", mid: "#be8f5e", lo: "#a3754a", riser: "#6e492e", railHi: "#ebc994", railMid: "#b58352", railLo: "#664228" },
    brick: { hi: "#dd917d", base: "#b86352", mid: "#9e4f42", lo: "#823d34", riser: "#52231f", railHi: "#cc7d6c", railMid: "#8c4338", railLo: "#4d211d" },
  };

  function hasStairDropLink(a, b, orient) {
    if (!a || !b || !a.meta?.walkable || !b.meta?.walkable) return false;
    if (a.level - b.level !== 1) return false;
    return a.stair === orient || a.stair === "both" || b.stair === orient || b.stair === "both";
  }

  function stairDropInfo(grid, x, y) {
    const t = grid[y]?.[x];
    if (!t || !t.meta?.walkable) return { s: false, n: false, e: false, w: false };
    const north = grid[y - 1]?.[x];
    const south = grid[y + 1]?.[x];
    const west = grid[y]?.[x - 1];
    const east = grid[y]?.[x + 1];
    return {
      s: hasStairDropLink(t, south, "ns"),
      n: hasStairDropLink(t, north, "ns"),
      e: hasStairDropLink(t, east, "ew"),
      w: hasStairDropLink(t, west, "ew"),
    };
  }

  /* 绘制南侧悬崖立面上的连续阶梯延展（无 12px 缝隙，与台面踏步浑然一体） */
  function drawEnhancedStairFace(ctx, grid, x, y, px, py, faceHeight, style, TILE) {
    const info = stairDropInfo(grid, x, y);
    if (!info.s || faceHeight <= 0) return false;
    const t = grid[y]?.[x];
    const west = grid[y]?.[x - 1];
    const east = grid[y]?.[x + 1];
    const westInfo = west && west.level === t.level ? stairDropInfo(grid, x - 1, y) : { s: false };
    const eastInfo = east && east.level === t.level ? stairDropInfo(grid, x + 1, y) : { s: false };
    const joinW = Boolean(westInfo.s);
    const joinE = Boolean(eastInfo.s);

    const pal = STAIR_PAL[style] || STAIR_PAL.stone;
    const unit = TILE / 16;
    const xStart = joinW ? 0 : 2;
    const xEnd = joinE ? 16 : 14;
    const spanW = xEnd - xStart;
    const faceRows = Math.max(2, Math.round(faceHeight / unit));

    ctx.save();
    // 两侧立体侧帮（仅最左/最右端绘制，中间无缝连片！）
    if (!joinW) {
      pRect(ctx, px, py, unit, 0, 0, 2, faceRows, pal.railLo);
      pRect(ctx, px, py, unit, 0, 0, 1, faceRows, "#26160f");
      pRect(ctx, px, py, unit, 1, 0, 1, Math.max(1, faceRows - 1), pal.railMid);
    }
    if (!joinE) {
      pRect(ctx, px, py, unit, 14, 0, 2, faceRows, pal.railLo);
      pRect(ctx, px, py, unit, 15, 0, 1, faceRows, "#26160f");
      pRect(ctx, px, py, unit, 14, 0, 1, Math.max(1, faceRows - 1), pal.railMid);
    }
    // 底部最后一级台阶过渡 + 落地阴影
    pRect(ctx, px, py, unit, xStart, 0, spanW, faceRows, pal.lo);
    pRect(ctx, px, py, unit, xStart, 0, spanW, 1, pal.mid);
    if (faceRows >= 2) {
      pRect(ctx, px, py, unit, xStart, faceRows - 1, spanW, 1, pal.riser);
    }
    // 阶梯落脚处向下方投射 1u 淡影
    ctx.fillStyle = "rgba(22, 14, 12, 0.24)";
    ctx.fillRect(Math.round(px + xStart * unit), Math.round(py + faceHeight), Math.round(spanW * unit), Math.max(2, Math.round(unit)));
    ctx.restore();
    return true;
  }

  /* 绘制 16x16 自动拼接连片阶梯顶面（4 级厚实明暗踏步 + 侧帮 + 东西向 3/4 透视侧裙） */
  function drawEnhancedStairTop(ctx, grid, x, y, px, py, style, TILE) {
    const t = grid[y]?.[x];
    if (!t) return false;
    const info = stairDropInfo(grid, x, y);
    const hasNS = info.s || info.n;
    const hasEW = info.e || info.w;
    if (!hasNS && !hasEW) return true; // 无实际高差连接时不画多余搓衣板！

    const pal = STAIR_PAL[style] || STAIR_PAL.stone;
    const unit = TILE / 16;
    const h = tileHash(x, y, 71);
    const stepTones = [pal.hi, pal.base, pal.mid, pal.lo];

    ctx.save();
    // 1) 南北向连片阶梯（优先，若仅南北向或双高差转角）
    if (hasNS && !hasEW) {
      const west = grid[y]?.[x - 1];
      const east = grid[y]?.[x + 1];
      const wInfo = west && west.level === t.level ? stairDropInfo(grid, x - 1, y) : {};
      const eInfo = east && east.level === t.level ? stairDropInfo(grid, x + 1, y) : {};
      const joinW = Boolean((info.s && wInfo.s) || (info.n && wInfo.n));
      const joinE = Boolean((info.s && eInfo.s) || (info.n && eInfo.n));
      const xStart = joinW ? 0 : 2;
      const xEnd = joinE ? 16 : 14;
      const spanW = xEnd - xStart;

      // 4 级厚实踏步（每级 4u = 12px，严格对齐 16x16 像素网格）
      for (let i = 0; i < 4; i++) {
        const gy = i * 4;
        // 若向南下坡(info.s)：上亮下暗(0->3)；若向北下坡(info.n)：下亮上暗(3->0)
        const toneIdx = info.s ? i : (3 - i);
        const treadCol = stepTones[toneIdx];
        pRect(ctx, px, py, unit, xStart, gy, spanW, 4, treadCol);
        // 踏面顶缘亮边（高光倒角）
        pRect(ctx, px, py, unit, xStart, gy, spanW, 1, i === 0 && info.s ? "#fff2d2" : pal.hi);
        // 踏步竖直立面（深色台阶踢面）
        pRect(ctx, px, py, unit, xStart, gy + 3, spanW, 1, pal.riser);
        // 木/石微纹理（打破死板纯色横条）
        const grainX = xStart + ((h + i * 5) % Math.max(2, spanW - 2));
        pRect(ctx, px, py, unit, grainX, gy + 1, 2, 1, pal.lo);
      }

      // 仅在联排最左/最右端绘制立体木/石侧帮护沿 + 外侧淡投影
      if (!joinW) {
        pRect(ctx, px, py, unit, 0, 0, 2, 16, pal.railMid);
        pRect(ctx, px, py, unit, 0, 0, 1, 16, "#26160f");
        pRect(ctx, px, py, unit, 1, 0, 1, 15, pal.railHi);
        pRect(ctx, px, py, unit, 1, 15, 1, 1, pal.railLo);
        // 侧帮内侧向踏步投射 1u 柔和暗边
        pRect(ctx, px, py, unit, 2, 0, 1, 16, "rgba(26, 14, 10, 0.20)");
      }
      if (!joinE) {
        pRect(ctx, px, py, unit, 14, 0, 2, 16, pal.railMid);
        pRect(ctx, px, py, unit, 15, 0, 1, 16, "#26160f");
        pRect(ctx, px, py, unit, 14, 0, 1, 15, pal.railHi);
        pRect(ctx, px, py, unit, 14, 15, 1, 1, pal.railLo);
      }
      ctx.restore();
      return true;
    }

    // 2) 东西向连片阶梯（带明确高低明暗坡度 + 上下侧帮 + 3/4 阶梯底缘透视侧裙！）
    if (hasEW && !hasNS) {
      const north = grid[y - 1]?.[x];
      const south = grid[y + 1]?.[x];
      const nInfo = north && north.level === t.level ? stairDropInfo(grid, x, y - 1) : {};
      const sInfo = south && south.level === t.level ? stairDropInfo(grid, x, y + 1) : {};
      const joinN = Boolean((info.e && nInfo.e) || (info.w && nInfo.w));
      const joinS = Boolean((info.e && sInfo.e) || (info.w && sInfo.w));
      const yStart = joinN ? 0 : 2;
      const yEnd = joinS ? 16 : 13; // 留出底部 3u 画立体阶梯侧裙透视
      const spanH = Math.max(4, yEnd - yStart);
      const descEast = Boolean(info.e); // true = 左高右低；false = 右高左低

      for (let i = 0; i < 4; i++) {
        const gx = i * 4;
        const stepIdx = descEast ? i : (3 - i); // 0=最高最亮 -> 3=最低最暗
        const treadCol = stepTones[stepIdx];
        pRect(ctx, px, py, unit, gx, yStart, 4, spanH, treadCol);
        // 踏面高光边（靠高处一侧亮、靠低处一侧深色立面）
        if (descEast) {
          pRect(ctx, px, py, unit, gx, yStart, 1, spanH, pal.hi);
          pRect(ctx, px, py, unit, gx + 3, yStart, 1, spanH, pal.riser);
        } else {
          pRect(ctx, px, py, unit, gx + 3, yStart, 1, spanH, pal.hi);
          pRect(ctx, px, py, unit, gx, yStart, 1, spanH, pal.riser);
        }
        // 踏面细微木/石横纹
        const gyTex = yStart + ((h + i * 3) % Math.max(2, spanH - 2));
        pRect(ctx, px, py, unit, gx + 1, gyTex, 2, 1, pal.lo);

        // 底部 3/4 视角阶梯侧裙（越高一侧侧裙越厚，阶梯式逐级下降，一眼看出坡度！）
        if (!joinS) {
          const skirtH = Math.max(1, 3 - Math.floor(stepIdx * 0.75));
          pRect(ctx, px, py, unit, gx, yEnd, 4, skirtH, pal.railLo);
          pRect(ctx, px, py, unit, gx, yEnd, 4, 1, pal.railMid);
          if (skirtH < 3) {
            pRect(ctx, px, py, unit, gx, yEnd + skirtH, 4, 1, "rgba(22, 14, 12, 0.25)");
          }
        }
      }

      // 上缘立体侧帮（仅最北端绘制）
      if (!joinN) {
        pRect(ctx, px, py, unit, 0, 0, 16, 2, pal.railMid);
        pRect(ctx, px, py, unit, 0, 0, 16, 1, "#26160f");
        pRect(ctx, px, py, unit, 0, 1, 16, 1, pal.railHi);
        pRect(ctx, px, py, unit, 0, 2, 16, 1, "rgba(26, 14, 10, 0.22)");
      }
      // 落脚侧柔和接地阴影
      if (descEast) {
        pRect(ctx, px, py, unit, 15, yStart, 1, spanH, "rgba(20, 12, 10, 0.26)");
      } else {
        pRect(ctx, px, py, unit, 0, yStart, 1, spanH, "rgba(20, 12, 10, 0.26)");
      }
      ctx.restore();
      return true;
    }

    // 3) 真正的双高差转角阶梯（同格同时连接南北与东西高差）：中心平台 + 双向规整踏步，零重影
    pRect(ctx, px, py, unit, 0, 0, 16, 16, pal.base);
    pRect(ctx, px, py, unit, 2, 2, 12, 12, pal.hi);
    pRect(ctx, px, py, unit, 3, 3, 10, 10, pal.base);
    if (info.s) {
      pRect(ctx, px, py, unit, 1, 10, 14, 3, pal.mid);
      pRect(ctx, px, py, unit, 1, 13, 14, 2, pal.lo);
      pRect(ctx, px, py, unit, 1, 15, 14, 1, pal.riser);
    }
    if (info.n) {
      pRect(ctx, px, py, unit, 1, 3, 14, 3, pal.mid);
      pRect(ctx, px, py, unit, 1, 0, 14, 3, pal.lo);
    }
    if (info.e) {
      pRect(ctx, px, py, unit, 11, 1, 3, 14, pal.mid);
      pRect(ctx, px, py, unit, 14, 1, 2, 14, pal.lo);
      pRect(ctx, px, py, unit, 15, 1, 1, 14, pal.riser);
    }
    if (info.w) {
      pRect(ctx, px, py, unit, 2, 1, 3, 14, pal.mid);
      pRect(ctx, px, py, unit, 0, 1, 2, 14, pal.lo);
      pRect(ctx, px, py, unit, 0, 1, 1, 14, pal.riser);
    }
    ctx.restore();
    return true;
  }

  /* ── L2 & L3: 城镇建筑立体屋顶、瓦片图集、花窗门廊与统一 315° 落地长阴影 ── */
  function townBuildingBounds(b, space, TILE, tileTopYFn) {
    const bx = Number(b.x || 0) * TILE;
    const by = tileTopYFn(space, Number(b.x || 0), Number(b.y || 0));
    const bw = Math.max(1, Number(b.w || 1)) * TILE;
    const bh = Math.max(1, Number(b.h || 1)) * TILE;
    const unit = TILE / 16;
    const roofH = Math.max(TILE, Math.round(bh * 0.56 / unit) * unit);
    const ov = 2 * unit;
    return { bx, by, bw, bh, roofH, rx: bx - ov, ry: by - ov, rw: bw + ov * 2, rh: roofH + ov };
  }

  function drawEnhancedTownBuildingBody(octx, b, space, lighting, tileSize, tileTopYFn) {
    const TILE = 16;
    const scale = tileSize / TILE;
    const nativeTopY = (sp, x, y) => tileTopYFn(sp, x, y) / scale;
    const { bx, by, bw, bh, roofH, rx, ry, rw, rh } = townBuildingBounds(b, space, TILE, nativeTopY);
    const wallH = Math.max(0, bh - roofH);
    const unit = TILE / 16;
    const warmWindow = lighting.period === "night" || lighting.period === "dusk";
    const roofCol = b.roof_color || "#a85646";
    const atlas = global.PixelAtlas;
    const hasAtlas = Boolean(atlas && atlas.isReady());

    octx.save();
    octx.scale(scale, scale);
    octx.imageSmoothingEnabled = false;

    // 1. L2 建筑投射到地面的统一 315° 右下像素长阴影
    if (visualPrefs.enableShadows) {
      const shRight = Math.round(unit * 4);
      const shDown = Math.round(unit * 3);
      octx.fillStyle = "rgba(22, 14, 12, 0.32)";
      // 右侧立面长影
      octx.fillRect(bx + bw, by + Math.round(unit * 3), shRight, bh - Math.round(unit * 2));
      // 底部地面长影
      octx.fillRect(bx + Math.round(unit * 3), by + bh, bw + shRight - Math.round(unit * 3), shDown);
      // 柔和外扩一圈淡影
      octx.fillStyle = "rgba(22, 14, 12, 0.14)";
      octx.fillRect(bx + bw + shRight, by + Math.round(unit * 4), Math.round(unit * 2), bh - Math.round(unit * 2));
      octx.fillRect(bx + Math.round(unit * 4), by + bh + shDown, bw + shRight - Math.round(unit * 2), Math.round(unit * 1.5));
    }

    // 2. 建筑墙体立面质感优化（给下方立面补上檐口压暗投影 + 木框角柱 + 踢脚石基）
    if (wallH > 4) {
      // 屋檐投向墙面上部的深色压暗带
      if (visualPrefs.enableShadows) {
        octx.fillStyle = "rgba(24, 14, 12, 0.38)";
        octx.fillRect(bx, by + roofH, bw, Math.round(unit * 2.5));
        octx.fillStyle = "rgba(24, 14, 12, 0.16)";
        octx.fillRect(bx, by + roofH + Math.round(unit * 2.5), bw, Math.round(unit * 1.5));
      }
      // 墙脚石质台基
      octx.fillStyle = "rgba(38, 22, 15, 0.55)";
      octx.fillRect(bx, by + bh - Math.round(unit * 2), bw, Math.round(unit * 2));
      octx.fillStyle = "rgba(255, 240, 215, 0.18)";
      octx.fillRect(bx, by + bh - Math.round(unit * 2.5), bw, Math.max(1, Math.round(unit * 0.7)));
      // 左右原木角柱
      const postW = Math.round(unit * 1.5);
      octx.fillStyle = "#5e3a22";
      octx.fillRect(bx, by + roofH, postW, wallH);
      octx.fillRect(bx + bw - postW, by + roofH, postW, wallH);
      octx.fillStyle = "#9a653c";
      octx.fillRect(bx + 1, by + roofH, Math.max(1, Math.round(unit * 0.7)), wallH);
    }

    // 3. 屋顶主体：外描边 + 瓦片图集平铺（回退到层次瓦片绘制）
    // 屋顶深棕外描边
    octx.fillStyle = "#26160f";
    octx.fillRect(rx - Math.round(unit), ry - Math.round(unit), rw + Math.round(unit * 2), rh + Math.round(unit * 2));

    const roofTile = hasAtlas ? atlas.getTintedRoofTile(roofCol) : null;
    if (roofTile) {
      octx.save();
      octx.beginPath();
      octx.rect(rx, ry, rw, rh);
      octx.clip();
      const tileDraw = Math.round(roofTile.width * unit);
      for (let ty = ry; ty < ry + rh; ty += tileDraw) {
        for (let tx = rx; tx < rx + rw; tx += tileDraw) {
          octx.drawImage(roofTile, tx, ty, tileDraw, tileDraw);
        }
      }
      octx.restore();
    } else {
      octx.fillStyle = roofCol;
      octx.fillRect(rx, ry, rw, rh);
      for (let ty = ry + Math.round(unit * 4); ty < ry + rh - Math.round(unit * 3); ty += Math.round(unit * 4)) {
        octx.fillStyle = "rgba(24, 14, 10, 0.18)";
        octx.fillRect(rx, ty, rw, Math.max(1, Math.round(unit)));
      }
    }

    // 屋脊立体亮梁 + 底部檐口木封檐板（极大增强层次感）
    octx.fillStyle = shadeHex(roofCol, 34);
    octx.fillRect(rx, ry, rw, Math.round(unit * 2));
    octx.fillStyle = "rgba(255, 245, 224, 0.34)";
    octx.fillRect(rx, ry, rw, Math.max(1, Math.round(unit)));
    // 檐口木板 + 阴影线
    octx.fillStyle = "#5e3a22";
    octx.fillRect(rx, ry + rh - Math.round(unit * 2), rw, Math.round(unit * 2));
    octx.fillStyle = "#c89462";
    octx.fillRect(rx, ry + rh - Math.round(unit * 2), rw, Math.max(1, Math.round(unit * 0.8)));

    // 屋顶装饰：宽建筑放烟囱或屋顶老虎窗
    if (hasAtlas && Number(b.w || 1) >= 4) {
      const bHash = tileHash(Number(b.x || 0), Number(b.y || 0), 41);
      if (bHash % 2 === 0) {
        const chW = Math.round(16 * unit);
        const chH = Math.round(20 * unit);
        atlas.drawSprite(octx, "architecture", "chimney", rx + rw - chW - Math.round(unit * 5), ry - Math.round(unit * 7), chW, chH);
      } else {
        const dmW = Math.round(24 * unit);
        const dmH = Math.round(22 * unit);
        atlas.drawSprite(octx, "architecture", "roof_dormer", rx + Math.round(unit * 5), ry - Math.round(unit * 4), dmW, dmH);
      }
    }

    // 4. 立面花窗、拱形木门与咖啡馆遮阳棚
    const bName = String(b.name || "");
    const isShopLike = /咖啡|店|茶|甜品|食堂|餐|面包|cafe|shop/i.test(bName);
    const doorCellX = Number(b.door_x);
    const doorCellY = Number(b.door_y);
    const bottomRow = Number(b.y || 0) + Number(b.h || 1) - 1;

    if (wallH >= Math.round(TILE * 0.55)) {
      const winSprite = warmWindow ? "win_night" : "win_day";
      for (let wxCell = Number(b.x || 0); wxCell < Number(b.x || 0) + Number(b.w || 1); wxCell++) {
        const isDoorCol = wxCell === doorCellX && bottomRow === doorCellY;
        const cellPx = wxCell * TILE;
        if (isDoorCol) {
          if (hasAtlas) {
            const dw = Math.round(18 * unit);
            const dh = Math.min(wallH, Math.round(22 * unit));
            atlas.drawSprite(octx, "architecture", "door_wood", cellPx + Math.round((TILE - dw) / 2), by + bh - dh, dw, dh);
            if (isShopLike) {
              const aw = Math.round(30 * unit);
              const ah = Math.round(14 * unit);
              atlas.drawSprite(octx, "architecture", "cafe_awning", cellPx + Math.round((TILE - aw) / 2), by + roofH - Math.round(unit * 2), aw, ah);
            }
          }
          continue;
        }
        if ((wxCell - Number(b.x || 0)) % 2 === 1) {
          if (hasAtlas) {
            const ww = Math.round(16 * unit);
            const wh = Math.min(wallH - Math.round(unit * 2), Math.round(18 * unit));
            const wy = by + roofH + Math.max(Math.round(unit * 2), Math.round((wallH - wh) / 2));
            atlas.drawSprite(octx, "architecture", winSprite, cellPx + Math.round((TILE - ww) / 2), wy, ww, wh);
            // 夜晚窗户暖黄光晕记录，在 L6 层叠加柔和发光
          } else {
            const wx = cellPx + Math.round(unit * 4);
            const wy = by + roofH + Math.round(unit * 3);
            octx.fillStyle = "#26160f";
            octx.fillRect(wx, wy, Math.round(unit * 8), Math.round(unit * 6));
            octx.fillStyle = warmWindow ? "#ffe484" : "#9cd4ec";
            octx.fillRect(wx + Math.round(unit), wy + Math.round(unit), Math.round(unit * 6), Math.round(unit * 4));
          }
        }
      }
    }

    octx.restore();
  }

  function drawEnhancedTownBuildingSign(octx, b, space, TILE, topEdge, W, tileTopYFn) {
    const { bx, bw, ry, rh } = townBuildingBounds(b, space, TILE, tileTopYFn);
    octx.save();
    // 暖木黄铜建筑铭牌（双层描边清晰文字）
    const signText = (b.icon ? b.icon + " " : "") + String(b.name || "建筑");
    octx.font = "bold 12px \"Microsoft YaHei\", \"Segoe UI\", sans-serif";
    const sw = Math.min(bw + 24, Math.max(78, Math.ceil(octx.measureText(signText).width) + 20));
    const sh = 22;
    const sx = Math.max(4, Math.min(W - sw - 4, bx + Math.round((bw - sw) / 2)));
    const sy = Math.max(topEdge + 4, ry + Math.round(rh * 0.38) - Math.round(sh / 2));

    // 铭牌小投影
    octx.fillStyle = "rgba(16, 10, 8, 0.45)";
    octx.fillRect(sx + 2, sy + 3, sw, sh);
    // 暖木底牌 + 铜边
    octx.fillStyle = "#26160f";
    octx.fillRect(sx - 2, sy - 2, sw + 4, sh + 4);
    octx.fillStyle = "#7a4c2d";
    octx.fillRect(sx, sy, sw, sh);
    octx.fillStyle = "#c89462";
    octx.fillRect(sx, sy, sw, 2);
    octx.fillStyle = "#2b1b14";
    octx.fillRect(sx + 2, sy + 2, sw - 4, sh - 4);
    // 4 角黄铜铆钉
    octx.fillStyle = "#f5d37a";
    octx.fillRect(sx + 2, sy + 2, 2, 2);
    octx.fillRect(sx + sw - 4, sy + 2, 2, 2);
    octx.fillRect(sx + 2, sy + sh - 4, 2, 2);
    octx.fillRect(sx + sw - 4, sy + sh - 4, 2, 2);

    octx.textAlign = "center";
    octx.textBaseline = "middle";
    // 1px 深色文字描边 + 亮羊皮纸字
    octx.fillStyle = "#180d09";
    for (const [ox, oy] of [[-1, 0], [1, 0], [0, -1], [0, 1], [0, 2]]) {
      octx.fillText(signText, sx + sw / 2 + ox, sy + sh / 2 + oy);
    }
    octx.fillStyle = "#fff3d6";
    octx.fillText(signText, sx + sw / 2, sy + sh / 2);

    octx.restore();
  }

  function drawEnhancedTownBuilding(octx, b, space, lighting, TILE, topEdge, W, H, tileTopYFn) {
    drawEnhancedTownBuildingBody(octx, b, space, lighting, TILE, tileTopYFn);
    drawEnhancedTownBuildingSign(octx, b, space, TILE, topEdge, W, tileTopYFn);
  }

  /* ── L2: 物件与角色像素阶梯椭圆接触阴影（彻底解决贴纸漂浮感） ── */
  function drawPixelEllipseShadow(ctx, cx, cy, rx, ry, alpha) {
    if (!visualPrefs.enableShadows) return;
    ctx.save();
    ctx.fillStyle = "rgba(20, 12, 10, " + (alpha != null ? alpha : 0.30) + ")";
    const x0 = Math.round(cx);
    const y0 = Math.round(cy);
    const rxi = Math.max(4, Math.round(rx));
    const ryi = Math.max(2, Math.round(ry));
    // 三层像素阶梯椭圆（严格直角像素风）
    ctx.fillRect(x0 - Math.round(rxi * 0.65), y0 - ryi, Math.round(rxi * 1.3), ryi * 2);
    ctx.fillRect(x0 - Math.round(rxi * 0.88), y0 - Math.round(ryi * 0.7), Math.round(rxi * 1.76), Math.max(2, Math.round(ryi * 1.4)));
    ctx.fillRect(x0 - rxi, y0 - Math.round(ryi * 0.38), rxi * 2, Math.max(2, Math.round(ryi * 0.76)));
    ctx.restore();
  }

  /* ── L3 & L4: 使用 Codex 像素图集绘制户外实体（带接触阴影 + 树冠自然高度） ── */
  function drawAtlasEntityIfMatched(ctx, ent, space, lighting, dx, dy, dw, dh, TILE, weatherCode, stageIndex) {
    const atlas = global.PixelAtlas;
    if (!atlas || !atlas.isReady()) return false;
    const match = atlas.matchOutdoorEntitySprite(ent, space, lighting);
    if (!match) return false;
    const weathered = space?.space_kind === "town" && visualPrefs.phaseWeatherMode === "full" && stageIndex != null;
    const sp = weathered ? atlas.getWeatheredSprite(match.atlas, match.sprite, weatherCode, stageIndex)
      : atlas.getSprite(match.atlas, match.sprite);
    if (!sp) return false;

    const unit = TILE / 16;
    const drawW = Math.round(sp.w * unit);
    const drawH = Math.round(sp.h * unit);
    const drawX = Math.round(dx + (dw - drawW) / 2);
    const drawY = Math.round(dy + dh - drawH + Math.round(unit * 1.5));

    // L2 接触阴影
    if (match.kind === "tree") {
      drawPixelEllipseShadow(ctx, dx + dw / 2 + unit * 2, dy + dh - unit * 2, drawW * 0.38, unit * 4.5, 0.30);
    } else if (match.kind === "lamp") {
      drawPixelEllipseShadow(ctx, dx + dw / 2 + unit, dy + dh - unit * 1.5, unit * 5, unit * 2.2, 0.32);
    } else if (match.kind === "fence") {
      drawPixelEllipseShadow(ctx, dx + dw / 2, dy + dh - unit, dw * 0.48, unit * 2, 0.24);
    } else {
      drawPixelEllipseShadow(ctx, dx + dw / 2 + unit, dy + dh - unit * 1.5, Math.min(dw, drawW) * 0.44, unit * 2.8, 0.28);
    }

    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(sp.img, sp.x, sp.y, sp.w, sp.h, drawX, drawY, drawW, drawH);
    ctx.restore();
    return { drawX, drawY, drawW, drawH, match };
  }

  /* ── L6: 大气光影层（昼夜暖黄窗灯/街灯光晕 + 白天室内窗户斜射光束 + 柔和暗角） ── */
  function drawAtmosphericLayer(ctx, snap, space, lighting, TILE, W, H, topEdge, tileTopYFn) {
    if (!visualPrefs.enableAtmosphere || !space) return;
    const period = (lighting && lighting.period) || "day";
    const isWarmGlow = period === "night" || period === "dusk";
    const isDaySun = period === "day" || period === "dawn";

    // The valley reuses the same three light pools at each window and lamp.
    const pool = (x, y, r, key, stops) => {
      if (snap.tycoon?.village && global.WillowArt) {
        const light = global.WillowArt.halo(key, r, 4, stops);
        ctx.drawImage(light, x - light.width / 2, y - light.height / 2);
        return;
      }
      const g = ctx.createRadialGradient(x, y, 4, x, y, r);
      for (const [at, col] of stops) g.addColorStop(at, col);
      ctx.fillStyle = g;
      ctx.fillRect(x - r, y - r, r * 2, r * 2);
    };
    ctx.save();
    if (space.space_kind === "town") {
      // 室外黄昏/夜晚：路灯与建筑窗灯的暖黄外溢光晕
      if (isWarmGlow) {
        ctx.globalCompositeOperation = "lighter";
        // 建筑窗灯光晕
        for (const b of (space.buildings || [])) {
          if (snap.opened?.has(b.interior_space_id)) continue;
          const bx = Number(b.x || 0) * TILE;
          const by = tileTopYFn(space, Number(b.x || 0), Number(b.y || 0));
          const bw = Math.max(1, Number(b.w || 1)) * TILE;
          const bh = Math.max(1, Number(b.h || 1)) * TILE;
          const roofH = Math.max(TILE, Math.round(bh * 0.56));
          for (let wxCell = Number(b.x || 0); wxCell < Number(b.x || 0) + Number(b.w || 1); wxCell++) {
            if (wxCell === Number(b.door_x) && Number(b.y || 0) + Number(b.h || 1) - 1 === Number(b.door_y)) continue;
            if ((wxCell - Number(b.x || 0)) % 2 !== 1) continue;
            const cx = wxCell * TILE + TILE / 2;
            const cy = by + roofH + Math.round((bh - roofH) * 0.65);
            pool(cx, cy, TILE * 1.15, "window-" + period, [
              [0, period === "night" ? "rgba(255, 206, 112, 0.34)" : "rgba(255, 198, 108, 0.20)"],
              [0.55, period === "night" ? "rgba(255, 174, 82, 0.12)" : "rgba(255, 174, 82, 0.06)"],
              [1, "rgba(255, 174, 82, 0)"],
            ]);
          }
        }
        // 路灯与石灯笼光池
        for (const ent of (snap.entities || [])) {
          if (ent.space_id !== space.space_id) continue;
          const bp = String(ent.blueprint_id || "").toLowerCase();
          const nm = String(ent.name || "");
          const isLamp = bp.includes("lamp") || bp.includes("lantern") || nm.includes("路灯") || nm.includes("石灯笼");
          if (!isLamp) continue;
          const sw = ent.traits && ent.traits.switchable;
          if (sw && sw.is_on === false) continue;
          const cx = (ent.x + 0.5) * TILE;
          const cy = tileTopYFn(space, ent.x, ent.y) + TILE * 0.25;
          const r = TILE * 1.65;
          pool(cx, cy, r, "lamp", [
            [0, "rgba(255, 224, 138, 0.36)"],
            [0.45, "rgba(255, 188, 96, 0.14)"],
            [1, "rgba(255, 188, 96, 0)"],
          ]);
        }
      }
    } else if (isDaySun) {
      // 室内白天：北墙中央窗户斜射到地板的柔和暖光束
      const cols = Number(space.width || 0);
      if (cols >= 6) {
        const winCellX = Math.max(1, Math.min(cols - 3, Math.floor(cols / 2) - 1));
        const sx = winCellX * TILE + 8;
        const sw = TILE * 2 - 16;
        const sy = TILE - 4;
        const beamH = TILE * 2.3;
        const grad = ctx.createLinearGradient(sx, sy, sx + TILE * 0.9, sy + beamH);
        grad.addColorStop(0, period === "dawn" ? "rgba(255, 212, 166, 0.22)" : "rgba(255, 246, 210, 0.18)");
        grad.addColorStop(1, "rgba(255, 246, 210, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.lineTo(sx + sw, sy);
        ctx.lineTo(sx + sw + TILE * 0.7, sy + beamH);
        ctx.lineTo(sx + TILE * 0.45, sy + beamH);
        ctx.closePath();
        ctx.fill();
      }
    }

    // 极轻度画布边缘温暖暗角，增强画面聚焦感
    ctx.globalCompositeOperation = "source-over";
    const vg = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.34, W / 2, H / 2, Math.max(W, H) * 0.78);
    vg.addColorStop(0, "rgba(0,0,0,0)");
    vg.addColorStop(1, period === "night" ? "rgba(10, 8, 18, 0.32)" : "rgba(24, 15, 10, 0.16)");
    ctx.fillStyle = vg;
    ctx.fillRect(0, topEdge, W, H - topEdge);
    ctx.restore();
  }

  global.TerrainRenderer = {
    getVisualPrefs,
    saveVisualPrefs,
    drawRichCellTile,
    drawAutotileBlend,
    drawEnhancedStairFace,
    drawEnhancedStairTop,
    drawEnhancedTownBuilding,
    drawEnhancedTownBuildingBody,
    drawEnhancedTownBuildingSign,
    drawPixelEllipseShadow,
    drawAtlasEntityIfMatched,
    drawAtmosphericLayer,
  };
})(window);
