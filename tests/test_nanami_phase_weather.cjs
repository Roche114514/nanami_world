const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { once } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { pathToFileURL } = require("node:url");
const vm = require("node:vm");
const { isMainThread, parentPort, Worker } = require("node:worker_threads");

const root = path.join(__dirname, "..");
const web = path.join(root, "web");
const coreFile = "js/vendor/xprite_phase_core.min.js";
const webglFile = "js/vendor/xprite_phase_webgl.min.js";
const weatherFile = "js/phase_weather.js";
const workerFile = "js/phase_bake_worker.js";

function readScript(file) {
  return fs.readFileSync(path.join(web, file), "utf8");
}

if (!isMainThread) {
  global.self = global;
  global.postMessage = (data, transfer) => parentPort.postMessage(data, transfer);
  global.importScripts = (...urls) => {
    for (const url of urls) vm.runInThisContext(fs.readFileSync(new URL(url), "utf8"), { filename: url });
  };
  vm.runInThisContext(readScript(workerFile), { filename: workerFile });
  parentPort.on("message", (data) => global.onmessage({ data }));
} else {
  const context = vm.createContext({});
  for (const file of [coreFile, webglFile, weatherFile]) vm.runInContext(readScript(file), context);
  const { XpritePhaseCore: core, XpritePhaseWebGL: webgl, PhaseWeather: phase } = context;
  const html = fs.readFileSync(path.join(web, "world.html"), "utf8");

  test("offline IIFEs expose the installed phase APIs without DOM or module loading", () => {
    for (const name of ["createScenePhaseBaker", "bakeScenePhase", "evaluateSceneFrame", "resolvePhasePreset"]) {
      assert.equal(typeof core[name], "function");
    }
    assert.equal(typeof webgl.createPhaseWebGLRenderer, "function");
    assert.equal(webgl.createPhaseWebGLRenderer({ getContext: () => null }), null);
    assert.match(readScript("js/vendor/LICENSE.xprite-phase.txt"), /MIT License\s+Copyright \(c\) 2026 rhinoc/);
  });

  test("snow, rain and liquid-water sakura map to real presets and four accumulation stages", () => {
    assert.equal(phase.presetFor("snow"), core.PhasePresetId.WinterSnow);
    assert.equal(phase.presetFor("rain"), core.PhasePresetId.NightRain);
    const sakura = phase.presetFor("sakura");
    const autumn = core.PHASE_PRESETS[core.PhasePresetId.AutumnLeaves];
    assert.equal(sakura.operators.groundMode, autumn.operators.groundMode);
    assert.equal(sakura.operators.propMode, autumn.operators.propMode);
    assert.equal(sakura.particleKind, "none");
    assert.equal(sakura.operators.waterMode, core.WaterPhaseMode.FloatingLitter);
    assert.equal(sakura.operators.preserveWaterBaseHue, true);
    const hex = (rgba) => "#" + rgba.slice(0, 3).map((value) => value.toString(16).padStart(2, "0")).join("");
    assert.deepEqual([...new Set(sakura.overlayRamp.map(hex))].reverse(), ["#ffe6ef", "#ffb8d0", "#f28cb1", "#c96488"]);
    const snow = { current: "snow", mode: "auto", intensity: 1, changed_sim_min: 100 };
    assert.deepEqual([50, 100, 114, 115, 130, 145, 1000].map((minutes) => phase.accumulationStage(snow, minutes)),
      [0, 0, 0, 1, 2, 3, 3]);
    assert.equal(phase.accumulationStage({ ...snow, intensity: 0.5 }, 130), 1);
    assert.equal(phase.accumulationStage({ current: "snow", mode: "snow", intensity: 0.6, changed_sim_min: 100 }, 100), 1);
    assert.equal(phase.accumulationStage({ current: "rain", mode: "auto", intensity: 1 }, 45), 3);
    assert.ok(phase.frameOptions(0, "snow").frontProgress >= 0.5);
    assert.ok(phase.frameOptions(3, "snow").stage > phase.frameOptions(0, "snow").stage);
    for (const code of ["clear", "cloudy", "unknown", "constructor"]) {
      assert.equal(phase.presetFor(code), null);
      assert.equal(phase.accumulationStage({ ...snow, current: code }, 200), null);
    }
  });

  test("full terrain is gated by mode, weather, space type and both map dimensions", () => {
    const space = { space_kind: "town", width: 64, height: 48 };
    assert.equal(phase.townEligible(space, "full", "rain"), true);
    assert.equal(phase.townEligible({ ...space, width: 65 }, "full", "rain"), false);
    assert.equal(phase.townEligible({ ...space, height: 49 }, "full", "rain"), false);
    assert.equal(phase.townEligible({ ...space, space_kind: "room" }, "full", "snow"), false);
    for (const mode of ["off", "title_only"]) assert.equal(phase.townEligible(space, mode, "sakura"), false);
    for (const code of ["clear", "cloudy"]) assert.equal(phase.townEligible(space, "full", code), false);
  });

  test("a superseded Worker is released, stale job IDs are ignored and terrain timeout kills the bake", async () => {
    const workers = [];
    const timers = new Map();
    let nextTimer = 0;
    class BrowserWorker {
      constructor(url) {
        assert.equal(url, "js/phase_bake_worker.js");
        workers.push(this);
      }
      postMessage(job) {
        this.job = job;
        if (job.type === "init") queueMicrotask(() => this.onmessage?.({ data: { type: "ready" } }));
      }
      terminate() { this.terminated = true; }
    }
    const browser = vm.createContext({
      document: { currentScript: { src: "http://localhost/js/phase_weather.js" } },
      URL, AbortController, Worker: BrowserWorker,
      setTimeout(fn, ms) { const id = ++nextTimer; timers.set(id, { fn, ms }); return id; },
      clearTimeout(id) { timers.delete(id); },
    });
    vm.runInContext(readScript(weatherFile), browser);
    const lane = browser.PhaseWeather.createLane();
    const ready = () => new Promise((resolve) => setImmediate(resolve));
    const old = lane.run({ type: "town-bake" });
    await ready();
    const staleJobId = workers[0].job.jobId;
    const oldRejected = assert.rejects(old, { name: "AbortError" });
    lane.release();
    await oldRejected;
    assert.equal(workers[0].terminated, true);
    const pending = lane.run({ type: "town-bake" });
    const timedOut = assert.rejects(pending, /Phase bake timed out/);
    await ready();
    const active = workers[1];
    assert.notEqual(active.job.jobId, staleJobId);
    active.onmessage({ data: { type: "result", jobId: staleJobId } });
    const [timeout] = timers.values();
    assert.equal(timers.size, 1);
    assert.equal(timeout.ms, 8000);
    timeout.fn();
    await timedOut;
    assert.equal(active.terminated, true);
    assert.equal(timers.size, 0);
  });

  test("existing visual preferences get full weather and valid modes survive reload", () => {
    let stored = '{"pixelScale":4,"enableRichTiles":false}';
    const localStorage = {
      getItem: () => stored,
      setItem(key, value) {
        assert.equal(key, "nanami_world_visual_prefs_v1");
        stored = value;
      },
    };
    const readPrefs = () => {
      const window = {};
      vm.runInNewContext(readScript("js/terrain_autotile.js"), { window, localStorage });
      return window.TerrainRenderer;
    };
    assert.equal(readPrefs().getVisualPrefs().phaseWeatherMode, "full");
    assert.equal(readPrefs().getVisualPrefs().pixelScale, 4);
    assert.equal(readPrefs().getVisualPrefs().enableRichTiles, false);
    for (const mode of ["off", "title_only", "full"]) {
      readPrefs().saveVisualPrefs({ phaseWeatherMode: mode });
      assert.equal(readPrefs().getVisualPrefs().phaseWeatherMode, mode);
    }
    assert.equal(readPrefs().saveVisualPrefs({ phaseWeatherMode: "invalid" }).phaseWeatherMode, "full");
  });

  function pixels(width, height, paint) {
    const data = new Uint8ClampedArray(width * height * 4);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const color = paint(x, y);
        if (color) data.set(color, (x + y * width) * 4);
      }
    }
    return { width, height, data };
  }

  test("real Worker bake and retained evaluation for 16px town layers, title and 44×46 atlas art", async (t) => {
    const worker = new Worker(__filename);
    t.after(() => worker.terminate());
    worker.postMessage({ type: "init", assets: {
      core: pathToFileURL(path.join(web, coreFile)).href, weather: pathToFileURL(path.join(web, weatherFile)).href,
    } });
    assert.deepEqual(await once(worker, "message"), [{ type: "ready" }]);

    const job = (message, transfers = []) => new Promise((resolve, reject) => {
      const started = performance.now();
      let bakeMs, bakedAt;
      const fail = (error) => {
        worker.off("message", receive);
        reject(error);
      };
      const receive = (data) => {
        if (data.jobId !== message.jobId) return;
        if (data.type === "baked") {
          bakeMs = data.bakeMs;
          bakedAt = performance.now();
          if (message.type === "town-bake" && bakeMs > 8000) fail(new Error(`Synthetic town bake took ${bakeMs} ms`));
          return;
        }
        worker.off("message", receive);
        worker.off("error", fail);
        resolve({ ...data, bakeMs, resultMs: performance.now() - (bakedAt || started) });
      };
      worker.on("message", receive);
      worker.once("error", fail);
      worker.postMessage(message, transfers);
    });

    const W = 12 * 16, H = 10 * 16;
    const lake = (x, y) => x >= 64 && x < 128 && y >= 96 && y < 144;
    const ground = pixels(W, H, (x, y) => lake(x, y) ? null : [54 + (x % 16 === 0 ? 13 : 0), 104, 54, 255]);
    const layers = [
      { id: "ground", role: core.LayerRole.Ground, zIndex: 0, pixels: ground },
      { id: "water", role: core.LayerRole.Water, zIndex: 1, pixels: pixels(W, H, (x, y) => lake(x, y) && [54, 124, 178, 255]) },
      { id: "cliffs", role: core.LayerRole.Prop, zIndex: 2, grounded: true,
        pixels: pixels(W, H, (x, y) => y > 70 && y < 80 && x < 64 && [120, 87, 63, 255]) },
      { id: "buildings", role: core.LayerRole.Prop, zIndex: 3, grounded: true,
        pixels: pixels(W, H, (x, y) => x >= 20 && x < 91 && y >= 16 && y < 60 && [126, 47 + y, 45, 255]) },
    ];
    const base = ground.data.slice();
    const townPromise = job({ type: "town-bake", key: "town|snow", jobId: 1, weatherCode: "snow", stageIndex: 0, layers },
      layers.map((layer) => layer.pixels.data.buffer));
    assert.equal(ground.data.byteLength, 0);
    const town = await townPromise;
    const accumulated = await job({ type: "town-frame", key: "town|snow", jobId: 2, stageIndex: 3 });
    assert.equal(town.type, "result");
    assert.equal(accumulated.type, "result");
    assert.equal(accumulated.bakeMs, undefined);
    assert.equal(accumulated.frame.width, W);
    assert.equal(accumulated.frame.height, H);
    assert.notDeepEqual(accumulated.frame.data, town.frame.data);
    assert.notDeepEqual(accumulated.frame.data, base);
    assert.deepEqual((await job({ type: "town-frame", key: "stale", jobId: 3, stageIndex: 1 })).type, "error");
    t.diagnostic(`${W}×${H} four-layer town: bake ${town.bakeMs.toFixed(1)} ms, first evaluation ${town.resultMs.toFixed(1)} ms, retained evaluation ${accumulated.resultMs.toFixed(1)} ms`);

    const sprite = pixels(44, 46, (x, y) => {
      if ((x - 22) ** 2 + (y - 18) ** 2 < 18 ** 2) return y < 15 ? [77, 119, 66, 255] : [56, 105, 59, 255];
      if (x >= 18 && x <= 26 && y >= 18 && y < 43) return [105, 75, 48, 255];
      return null;
    });
    const original = sprite.data.slice();
    const spriteResult = await job({ type: "sprite", jobId: 4, weatherCode: "sakura", stageIndex: 3, layers: sprite }, [sprite.data.buffer]);
    assert.equal(spriteResult.type, "result");
    assert.equal(spriteResult.frame.width, 44);
    assert.equal(spriteResult.frame.height, 46);
    assert.notDeepEqual(spriteResult.frame.data, original);
    assert.equal(spriteResult.frame.data[3], 0);
    t.diagnostic(`44×46 sprite: bake ${spriteResult.bakeMs.toFixed(1)} ms, evaluation ${spriteResult.resultMs.toFixed(1)} ms`);

    const prop = pixels(64, 48, (x, y) => x > 8 && x < 44 && y > 10 && y < 41 && [88, 105, 67, 255]);
    const title = await job({ type: "title-bake", key: "title|rain", jobId: 5, weatherCode: "rain", stageIndex: 2,
      layers: [{ id: "props", role: "prop", zIndex: 4, grounded: true, pixels: prop }] }, [prop.data.buffer]);
    assert.equal(title.type, "result");
    assert.equal(title.baked.preset.id, core.PhasePresetId.NightRain);
    assert.equal(title.baked.bakes[0].phaseMapTexture.data.length, 64 * 48 * 4);
    assert.equal((await job({ type: "title-frame", key: "title|rain", jobId: 6, stageIndex: 3 })).type, "result");
  });

  test("all elevation levels and scene padding align at integer 3×", () => {
    const constants = html.match(/^const (?:TILE|PHASE_TILE|PHASE_SCALE|NATIVE_ELEV_LIFT_PX|ELEV_LIFT_PX) = .+$/gm).join("\n");
    const { TILE, PHASE_TILE, PHASE_SCALE, NATIVE_ELEV_LIFT_PX, ELEV_LIFT_PX } =
      vm.runInNewContext(constants + "\n({ TILE, PHASE_TILE, PHASE_SCALE, NATIVE_ELEV_LIFT_PX, ELEV_LIFT_PX })");
    assert.equal(ELEV_LIFT_PX, 9);
    assert.equal(PHASE_SCALE, 3);
    for (let level = 0; level <= 16; level++) {
      for (let row = 0; row < 48; row++) {
        assert.equal(row * TILE - level * ELEV_LIFT_PX, (row * PHASE_TILE - level * NATIVE_ELEV_LIFT_PX) * PHASE_SCALE);
      }
      assert.equal(level * ELEV_LIFT_PX, level * NATIVE_ELEV_LIFT_PX * PHASE_SCALE);
    }
  });

  test("modified scripts parse, world loads only local script and stylesheet assets, and no node_modules ship", () => {
    const scripts = [coreFile, webglFile, weatherFile, workerFile, "js/title_stage.js", "js/pixel_atlas.js",
      "js/terrain_autotile.js", "js/menu_boxes.js"].map((file) => path.join(web, file));
    scripts.push(path.join(root, "tools/build_xprite_vendor.mjs"));
    for (const file of scripts) {
      const result = spawnSync(process.execPath, ["--check", file], { encoding: "utf8" });
      assert.equal(result.status, 0, result.stderr);
    }
    const inline = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].map((match) => match[1]).filter((code) => code.trim());
    assert(inline.length > 0);
    for (const code of inline) {
      const result = spawnSync(process.execPath, ["--check"], { input: code, encoding: "utf8" });
      assert.equal(result.status, 0, result.stderr);
    }
    assert.doesNotMatch(html, /<(?:script|link)\b[^>]*(?:src|href)\s*=\s*["']?(?:https?:)?\/\//i);
    for (const entry of fs.readdirSync(root, { withFileTypes: true, recursive: true })) {
      assert.notEqual(entry.name, "node_modules", entry.parentPath);
    }
  });
}
