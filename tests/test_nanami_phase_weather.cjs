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
  const context = vm.createContext({ Uint8ClampedArray });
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
    const space = { space_kind: "town", width: 72, height: 52 };
    assert.equal(phase.townEligible(space, "full", "rain"), true);
    assert.equal(phase.townEligible({ ...space, width: 73 }, "full", "rain"), false);
    assert.equal(phase.townEligible({ ...space, height: 53 }, "full", "rain"), false);
    assert.equal(phase.townEligible({ ...space, space_kind: "room" }, "full", "snow"), false);
    for (const mode of ["off", "title_only"]) assert.equal(phase.townEligible(space, mode, "sakura"), false);
    for (const code of ["clear", "cloudy"]) assert.equal(phase.townEligible(space, "full", code), false);
  });

  const assetBase = "http://localhost/plugins/nanami/world_canvas/js/";
  const version = JSON.parse(fs.readFileSync(path.join(root, "plugin.json"), "utf8")).version;
  const assetUrl = (name) => assetBase + name + "?v=" + version;
  const settle = () => new Promise((resolve) => setImmediate(resolve));

  test("a superseded Worker is released, stale job IDs are ignored and terrain timeout kills the bake", async () => {
    const workers = [];
    const timers = new Map();
    let nextTimer = 0;
    class BrowserWorker {
      constructor(url) {
        assert.equal(url, assetUrl("phase_bake_worker.js"));
        workers.push(this);
      }
      postMessage(job) {
        this.job = job;
        if (job.type === "init") {
          assert.equal(job.assets.core, assetUrl("vendor/xprite_phase_core.min.js"));
          assert.equal(job.assets.weather, assetUrl("phase_weather.js"));
          queueMicrotask(() => this.onmessage?.({ data: { type: "ready" } }));
        }
      }
      terminate() { this.terminated = true; }
    }
    const browser = vm.createContext({
      document: { currentScript: { src: assetUrl("phase_weather.js") } },
      URL, AbortController, Worker: BrowserWorker,
      setTimeout(fn, ms) { const id = ++nextTimer; timers.set(id, { fn, ms }); return id; },
      clearTimeout(id) { timers.delete(id); },
    });
    vm.runInContext(readScript(weatherFile), browser);
    const lane = browser.PhaseWeather.createLane();
    const bake = (width, height) => lane.run({ type: "town-bake", layers: [{ pixels: { width, height } }] });
    const old = bake(48 * 16, 36 * 16);
    await settle();
    assert.equal(workers[0].job.bakeLimitMs, 20000);
    const staleJobId = workers[0].job.jobId;
    const oldRejected = assert.rejects(old, { name: "AbortError" });
    lane.release();
    await oldRejected;
    assert.equal(workers[0].terminated, true);
    const pending = bake(72 * 16, 52 * 16);
    const timedOut = assert.rejects(pending, /Phase bake timed out/);
    await settle();
    const active = workers[1];
    assert.notEqual(active.job.jobId, staleJobId);
    active.onmessage({ data: { type: "result", jobId: staleJobId } });
    const [timeout] = timers.values();
    assert.equal(timers.size, 1);
    assert.equal(timeout.ms, active.job.bakeLimitMs);
    assert.ok(timeout.ms > 20000 && timeout.ms <= 45000);
    timeout.fn();
    await timedOut;
    assert.equal(active.terminated, true);
    assert.equal(timers.size, 0);

    const evaluation = bake(48 * 16, 36 * 16);
    const rejected = assert.rejects(evaluation, /Phase bake exceeded 20000 ms budget/);
    await settle();
    const worker = workers.at(-1);
    worker.onmessage({ data: { jobId: worker.job.jobId, type: "error", message: "Phase bake exceeded 20000 ms budget" } });
    await rejected;
    assert.equal(timers.size, 0);
  });

  test("startup waits 5000 ms, falls back to a versioned Blob bundle, and can re-probe after failure", async () => {
    const timers = new Map();
    const warnings = [];
    const fetched = [];
    const workers = [];
    const blobs = new Map();
    let nextTimer = 0;
    let rejectAssets = true;
    class BrowserURL extends URL {
      static createObjectURL(blob) {
        blobs.set("blob:phase-worker", blob);
        return "blob:phase-worker";
      }
      static revokeObjectURL(url) { blobs.delete(url); }
    }
    class BrowserWorker {
      constructor(url) {
        this.url = url;
        this.blob = blobs.get(url);
        workers.push(this);
      }
      async postMessage(job) {
        if (!this.blob) return;
        if (job.type === "init") {
          const worker = vm.createContext({
            postMessage: (data) => this.onmessage({ data }),
            importScripts() { assert.fail("Blob Worker must preload its dependencies"); },
          });
          worker.self = worker;
          vm.runInContext(await this.blob.text(), worker);
          worker.onmessage({ data: job });
        } else {
          this.onmessage({ data: { type: "result", jobId: job.jobId } });
        }
      }
      terminate() { this.terminated = true; }
    }
    const browser = vm.createContext({
      document: { currentScript: { src: assetUrl("phase_weather.js") } },
      URL: BrowserURL, Worker: BrowserWorker, AbortController, Blob,
      console: { warn: (...args) => warnings.push(args) },
      setTimeout(fn, ms) { const id = ++nextTimer; timers.set(id, { fn, ms }); return id; },
      clearTimeout(id) { timers.delete(id); },
      async fetch(url, { signal }) {
        assert.equal(signal.aborted, false);
        fetched.push(url);
        const script = new URL(url).pathname.slice(new URL(assetBase).pathname.length);
        if (rejectAssets && script === "vendor/xprite_phase_core.min.js") return { ok: false, status: 404 };
        return { ok: true, text: async () => readScript("js/" + script) };
      },
    });
    vm.runInContext(readScript(weatherFile), browser);
    const phase = browser.PhaseWeather;
    const lane = phase.createLane();
    const first = assert.rejects(lane.run({ type: "sprite" }), /Blob Worker startup failed: .* returned HTTP 404/);
    const [startupTimer] = timers.values();
    assert.equal(startupTimer.ms, 5000);
    startupTimer.fn();
    await first;
    assert.equal(workers[0].terminated, true);
    assert.equal(phase.workerUnavailable(), true);
    await assert.rejects(lane.run({ type: "sprite" }), /Phase Worker unavailable/);
    assert.equal(workers.length, 1);
    assert.match(warnings[0][1].message, /Worker initialization timed out/);

    rejectAssets = false;
    phase.resetWorkerAvailability();
    const recovered = lane.run({ type: "sprite" });
    const [retryTimer] = timers.values();
    assert.equal(retryTimer.ms, 5000);
    retryTimer.fn();
    assert.equal((await recovered).type, "result");
    assert.equal(workers[1].url, assetUrl("phase_bake_worker.js"));
    assert.equal(workers[2].url, "blob:phase-worker");
    assert.deepEqual(fetched, ["phase_bake_worker.js", "vendor/xprite_phase_core.min.js", "phase_weather.js",
      "phase_bake_worker.js", "vendor/xprite_phase_core.min.js", "phase_weather.js"].map(assetUrl));
    assert.equal(phase.workerUnavailable(), false);
    assert.equal(timers.size, 0);
    assert.equal(blobs.size, 0);
    lane.release();
  });

  function worldPhaseHarness() {
    const town = { space_id: "town", space_kind: "town", width: 48, height: 36 };
    const jobs = [];
    const stages = [];
    const warnings = [];
    const timers = new Map();
    let nextTimer = 0;
    const browser = vm.createContext({
      console: { warn: (...args) => warnings.push(args) },
      document: { hidden: false, createElement: () => ({ getContext: () => ({ drawImage() {} }) }) },
      performance, PHASE_SCALE: 3, town,
      state: { view: "world", uiMode: "build", autoLife: true, liveGeneration: 1, liveActor: "actor",
        windowSpaceId: town.space_id, snap: { active_actor_id: "actor", actors: [], simulation_minutes: 100 },
        terrainCache: {}, chatHistory: [] },
      uiModeSequence: 0,
      setTimeout(fn, ms) { const id = ++nextTimer; timers.set(id, { fn, ms }); return id; },
      clearTimeout(id) { timers.delete(id); },
      requestAnimationFrame: () => 1,
      el: () => ({ classList: { contains: () => true } }),
      runAction: async () => ({ live: { space_id: town.space_id, simulation_minutes: browser.minute } }),
      renderLiveActivity() {}, showPlayerGreeting() {},
      exportTownPhaseLayers: () => [{ pixels: { data: new Uint8ClampedArray(4) } }],
      PhaseWeather: { ...phase,
        createLane: () => ({
          async run(job) {
            jobs.push({ type: job.type, stageIndex: job.stageIndex });
            if (browser.failure) throw browser.failure;
            return { frame: { width: 1, height: 1 } };
          },
          release() {},
        }),
        frameCanvas: () => ({}),
        setStatus: (_, status) => { browser.status = status; },
        workerUnavailable: () => Boolean(browser.unavailable),
        resetWorkerAvailability: () => { browser.unavailable = false; },
      },
    });
    browser.window = browser;
    browser.PixelAtlas = {
      releaseWeatherJobs: () => { browser.spriteQueuesReleased = (browser.spriteQueuesReleased || 0) + 1; },
      retryWeatherJobs: () => { browser.spriteQueuesRetried = true; },
    };
    browser.TitleStage = { resetPhaseFailure: () => { browser.titleRetried = true; } };
    const phaseLogic = html.slice(html.indexOf("let townPhase,"), html.indexOf("function renderViewport()"));
    const polling = html.slice(html.indexOf("async function pollLive("), html.indexOf("function bindWorldFullscreen()"));
    vm.runInContext(phaseLogic + polling, browser);
    const stageLine = html.match(/^  const stageIndex = [^;]+;/m)[0];
    const viewport = vm.runInContext(`(space, phaseMode) => {
      const snap = state.snap;
      const wData = snap.weather;
      const phase = PhaseWeather;
      ${stageLine}
      syncTownPhase(space, null, null, 0, "geometry", wData.current, wData, stageIndex, phaseMode);
      return stageIndex;
    }`, browser);
    browser.renderViewport = () => stages.push(viewport(town, "full"));
    const flushBakes = async () => {
      for (const [id, timer] of timers) {
        if (timer.ms !== 0) continue;
        timers.delete(id);
        timer.fn();
      }
      await settle();
    };
    return { town, browser, viewport, jobs, stages, warnings, flushBakes };
  }

  test("clock-only autoLife polls advance all four town and sprite stages using retained bakes", async () => {
    for (const current of ["snow", "rain", "sakura"]) {
      const { browser, jobs, stages, flushBakes } = worldPhaseHarness();
      browser.state.snap.weather = { current, mode: "auto", intensity: 1, changed_sim_min: 100 };
      for (const minutes of [100, 115, 130, 145]) {
        browser.minute = minutes;
        await browser.pollLive(1);
        await flushBakes();
        assert.equal(browser.state.snap.simulation_minutes, minutes);
      }
      assert.deepEqual(stages, [0, 1, 2, 3]);
      assert.deepEqual(jobs.map(({ type }) => type), ["town-bake", "town-frame", "town-frame", "town-frame"]);
      assert.deepEqual(jobs.map(({ stageIndex }) => stageIndex), stages);
      assert.equal(vm.runInContext("spritePhaseKey", browser), `${current}|3`);
      assert.equal(browser.spriteQueuesReleased, 5); // Initial space reset and four sprite stages.
    }
  });

  test("the village uses live rain without requesting legacy prop readbacks", async () => {
    const { browser, town, viewport, jobs, flushBakes } = worldPhaseHarness();
    browser.state.snap.weather = { current:"rain", mode:"auto", intensity:1, changed_sim_min:100 };
    browser.state.snap.tycoon = { village:{} };
    for (const minute of [100,115,130,145]) {
      browser.state.snap.simulation_minutes = minute;
      assert.equal(viewport(town, "full"), null);
      await flushBakes();
    }
    assert.equal(jobs.length, 0);
    browser.state.snap.tycoon = {};
    assert.equal(viewport(town, "full"), 3);
    await flushBakes();
    assert.equal(jobs.length, 1);
  });

  test("town bake failure stays quiet until a weather, mode, space or explicit retry", async () => {
    const { browser, town, viewport, jobs, warnings, flushBakes } = worldPhaseHarness();
    browser.state.snap.weather = { current: "snow", mode: "auto", intensity: 1 };
    const draw = () => viewport(town, "full");
    browser.failure = new Error("Phase bake timed out");
    draw();
    await flushBakes();
    assert.equal(browser.status, "sprites");
    draw();
    draw();
    await flushBakes();
    assert.equal(jobs.length, 1);
    assert.equal(warnings.length, 1);
    assert.equal(warnings[0][1], browser.failure);

    browser.state.snap.weather.current = "sakura";
    draw();
    await flushBakes();
    assert.equal(jobs.length, 2);
    viewport(town, "off");
    draw();
    await flushBakes();
    assert.equal(jobs.length, 3);
    town.space_id = "another-town";
    draw();
    await flushBakes();
    assert.equal(jobs.length, 4);

    browser.unavailable = true;
    browser.failure = null;
    browser.retryPhaseWeather();
    draw();
    await flushBakes();
    assert.equal(jobs.length, 5);
    assert.equal(browser.status, "full");
    assert.equal(browser.unavailable, false);
    assert.equal(browser.spriteQueuesRetried, true);
    assert.equal(browser.titleRetried, true);
  });

  test("TitleStage suppresses repeated failed keys and honors worker availability and explicit retries", async () => {
    const timers = [];
    const warnings = [];
    const statuses = [];
    let attempts = 0;
    let unavailable = true;
    let failBake = true;
    const browser = vm.createContext({
      localStorage: { getItem: () => null },
      performance,
      console: { warn: (...args) => warnings.push(args) },
      setTimeout: (fn) => timers.push(fn),
      addEventListener() {},
      document: { createElement: () => ({ addEventListener() {}, removeEventListener() {}, getContext: () => null }) },
      XpritePhaseWebGL: { createPhaseWebGLRenderer() { throw new Error("WebGL2 allocation failed"); } },
      TerrainRenderer: { getVisualPrefs: () => ({ phaseWeatherMode: "full" }) },
      PhaseWeather: { isWeathered: phase.isWeathered, setStatus: (_, status) => statuses.push(status),
        workerUnavailable: () => unavailable, readLayers: () => [], frameCanvas: () => ({}),
        createLane: () => ({
          release() {},
          async run() {
            attempts++;
            if (failBake) throw new Error("Bake validation failed");
            return { baked: { width: 1, height: 1 }, frame: {} };
          },
        }),
      },
    });
    browser.window = browser;
    const title = readScript("js/title_stage.js").replace("global.TitleStage = {", "global.TitleStage = { updateTitlePhase,");
    vm.runInContext(title, browser);
    const { updateTitlePhase, resetPhaseFailure } = browser.TitleStage;
    const layers = { key: "snow", moodKey: "snow" };
    updateTitlePhase(layers, "snow");
    assert.equal(timers.length, 0);
    assert.equal(statuses.at(-1), "standard");

    unavailable = false;
    updateTitlePhase(layers, "snow");
    await timers.shift()();
    for (let i = 0; i < 120; i++) updateTitlePhase(layers, "snow");
    assert.equal(timers.length, 0);
    assert.equal(attempts, 1);
    assert.equal(warnings.length, 1);
    assert.equal(warnings[0][1].message, "Bake validation failed");
    assert.equal(statuses.at(-1), "standard");

    updateTitlePhase({ key: "rain", moodKey: "rain" }, "rain");
    await timers.shift()();
    failBake = false;
    resetPhaseFailure();
    updateTitlePhase({ key: "rain", moodKey: "rain" }, "rain");
    await timers.shift()();
    assert.equal(attempts, 3);
    assert.equal(statuses.at(-1), "cpu");
    assert.equal(warnings.at(-1)[1].message, "WebGL2 allocation failed");
  });

  test("atlas keeps the original sprite on phase failure and retries it after a settings refresh", async () => {
    const warnings = [];
    const original = { x: 2, y: 3, w: 1, h: 1 };
    const baked = {};
    let attempts = 0;
    const browser = vm.createContext({
      console: { warn: (...args) => warnings.push(args) },
      queueMicrotask,
      document: { readyState: "loading", addEventListener() {}, querySelectorAll: () => [],
        createElement: () => ({ getContext: () => ({ drawImage() {}, getImageData: () => ({ data: new Uint8Array(4) }) }) }) },
      Image: class {
        naturalWidth = 16;
        set src(url) { this.onload(); }
      },
      fetch: async () => ({ ok: true, json: async () => ({ atlases: { nature: { file: "atlas.png", sprites: { tree: original } } } }) }),
      PhaseWeather: { isWeathered: phase.isWeathered, workerUnavailable: () => false, frameCanvas: () => baked,
        createLane: () => ({
          release() {},
          async run() {
            if (++attempts === 1) throw new Error("Sprite phase evaluation failed");
            return { frame: {} };
          },
        }),
      },
    });
    browser.window = browser;
    vm.runInContext(readScript("js/pixel_atlas.js"), browser);
    const atlas = browser.PixelAtlas;
    await atlas.init();
    const getSprite = () => atlas.getWeatheredSprite("nature", "tree", "rain", 3);
    const first = getSprite();
    await settle();
    assert.equal(getSprite().img, first.img);
    await settle();
    assert.equal(attempts, 1);
    assert.equal(warnings.length, 1);
    assert.equal(warnings[0][1].message, "Sprite phase evaluation failed");
    atlas.retryWeatherJobs();
    getSprite();
    await settle();
    assert.equal(getSprite().img, baked);
    assert.equal(attempts, 2);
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

  async function createPhaseWorker(t) {
    const worker = new Worker(__filename);
    t.after(() => worker.terminate());
    worker.postMessage({ type: "init", assets: {
      core: pathToFileURL(path.join(web, coreFile)).href, weather: pathToFileURL(path.join(web, weatherFile)).href,
    } });
    assert.deepEqual(await once(worker, "message"), [{ type: "ready" }]);

    let nextJobId = 0;
    return (request, transfers = []) => new Promise((resolve, reject) => {
      const message = { jobId: ++nextJobId, ...request };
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
          return;
        }
        worker.off("message", receive);
        worker.off("error", fail);
        resolve({ ...data, bakeMs, resultMs: performance.now() - (bakedAt || started) });
      };
      worker.on("message", receive);
      worker.once("error", fail);
      worker.postMessage({ bakeLimitMs: 20000, ...message }, transfers);
    });
  }

  function titlePixels(W, H, groundRole = "path") {
    const ground = pixels(W, H, (x, y) => {
      if (y < 52) return null;
      if (y >= 72) return (x + 2 * y) % 11 < 3 ? [65, 106, 58, 255] : [82, 132, 73, 255];
      return (x + Math.floor(y / 6) * 8) % 16 === 0 || y % 6 === 0
        ? [78, 72, 67, 255] : [150, 144, 137, 255];
    });
    const props = pixels(W, H, (x, y) => {
      if ((x - 30) ** 2 + (y - 38) ** 2 < 15 ** 2) return y < 35 ? [90, 139, 67, 255] : [51, 94, 50, 255];
      if (x >= 28 && x <= 32 && y >= 38 && y < 57) return [98, 70, 44, 255];
      if ((x - 85) ** 2 / 16 ** 2 + (y - 47) ** 2 / 7 ** 2 < 1) return [72, 114, 65, 255];
      return null;
    });
    return [
      { id: "ground", role: groundRole, zIndex: 2, pixels: ground },
      { id: "props", role: "prop", zIndex: 4, grounded: true, pixels: props },
    ];
  }

  function titlePlayback({ useWebGL = true, run, weather = "snow" } = {}) {
    const jobs = [];
    const gpuFrames = [];
    const blends = [];
    const timers = new Map();
    const inflight = [];
    let timerId = 0;
    let clock = 0;
    const createCanvas = () => ({
      getContext: (kind) => kind === "2d" ? {
        fillRect() {}, clearRect() {},
        drawImage() { blends.push([this.globalCompositeOperation, this.globalAlpha]); },
      } : null,
      addEventListener() {}, removeEventListener() {},
    });
    const browser = vm.createContext({
      localStorage: { getItem: () => null },
      performance: { now: () => clock }, console: { warn() {} },
      setTimeout: (fn) => { const id = ++timerId; timers.set(id, fn); return id; },
      clearTimeout: (id) => timers.delete(id),
      requestAnimationFrame: () => 1, cancelAnimationFrame() {},
      document: { createElement: createCanvas }, addEventListener() {}, innerWidth: 360, innerHeight: 250,
      TerrainRenderer: { getVisualPrefs: () => ({ phaseWeatherMode: "full" }) },
      PhaseWeather: {
        ...phase, setStatus() {},
        readLayers: (layers) => {
          const ground = layers.find((layer) => layer.id === "ground") || layers[0];
          return titlePixels(ground.canvas.width, ground.canvas.height, ground.role);
        },
        frameCanvas: (frame) => frame,
        createLane: () => ({
          release() {},
          run(message, transfers) {
            jobs.push(message);
            const result = run ? run(message, transfers) : Promise.resolve({ baked: { width: 120, height: 88 }, frame: {} });
            inflight.push(result);
            return result;
          },
        }),
      },
      XpritePhaseWebGL: { createPhaseWebGLRenderer: () => useWebGL ? {
        setScene() {}, render: (options) => gpuFrames.push(options), dispose() {},
      } : null },
    });
    browser.window = browser;
    const title = readScript("js/title_stage.js").replace("global.TitleStage = {",
      "global.TitleStage = { getSceneLayers, updateTitlePhase, drawTitleSurface, STAGE,");
    vm.runInContext(title, browser);
    const stage = browser.TitleStage;
    const canvas = createCanvas();
    stage.start(canvas);
    function draw(seconds, { width = 120, height = 88, scene = "forest", period = "day", code = weather } = {}) {
      clock = seconds * 1000;
      stage.STAGE.elapsed = seconds;
      const layers = stage.getSceneLayers(width, height, scene, period, code, null, false);
      stage.updateTitlePhase(layers, code);
      stage.drawTitleSurface({ drawImage() {} }, layers, width, height, code);
      return layers;
    }
    async function flush() {
      for (const [id, fn] of timers) {
        timers.delete(id);
        await fn();
      }
      const results = await Promise.all(inflight.splice(0));
      await settle();
      return results;
    }
    return { jobs, gpuFrames, blends, draw, flush, stage, canvas };
  }

  function changedTitlePixels(first, last) {
    let changed = 0;
    for (let pixel = 0; pixel < first.length; pixel += 4) {
      if (Math.abs(first[pixel] - last[pixel]) + Math.abs(first[pixel + 1] - last[pixel + 1]) +
          Math.abs(first[pixel + 2] - last[pixel + 2]) >= 36) changed++;
    }
    return changed;
  }

  test("title WebGL options accumulate monotonically toward equilibrium for all weather", async (t) => {
    for (const weather of ["snow", "rain", "sakura"]) {
      const { draw, flush, gpuFrames } = titlePlayback({ weather });
      const layers = draw(0);
      await flush();
      for (const seconds of [0, 6, 15, 30, 60, 120, 240]) draw(seconds);
      const [early, soon, mid, deep, nearEq, eq, later] = gpuFrames;
      assert.ok(early.stage < soon.stage && soon.stage < mid.stage && mid.stage < deep.stage && deep.stage < nearEq.stage);
      assert.ok(nearEq.stage <= eq.stage && eq.stage <= later.stage);
      assert.ok(early.frontProgress < mid.frontProgress && mid.frontProgress < deep.frontProgress && deep.frontProgress <= later.frontProgress);
      assert.ok(eq.stage - early.stage > 2.5);
      assert.ok(eq.frontProgress - early.frontProgress > 0.75);
      // Once near equilibrium, coverage settles smoothly and never melts back.
      assert.ok(later.stage - eq.stage >= 0 && later.stage - eq.stage < 0.05);
      assert.ok(later.frontProgress - eq.frontProgress >= 0 && later.frontProgress - eq.frontProgress < 0.02);
      assert.equal(later.time, 240);
      assert.equal(early.particles, weather !== "sakura");
      const groundRole = layers.inputs.find((layer) => layer.id === "ground").role;
      assert.equal(groundRole, weather === "snow" ? "ground" : "path");
      const baked = core.createScenePhaseBaker(titlePixels(120, 88, groundRole)).bake({
        preset: phase.presetFor(weather), projection: core.SceneProjection.TopDown,
      });
      // Apply the actual render parameters to the vendored evaluator, without screen particles
      // so the pixel difference comes from the accumulation on the surface itself.
      const frames = [early, deep, eq, later].map((options) => core.evaluateSceneFrame(baked, { ...options, particles: false }).data);
      const buildup = changedTitlePixels(frames[0], frames[2]);
      t.diagnostic(`${weather}: ${buildup} pixels changed from start to equilibrium`);
      // Petals use a sparse litter mask, while the wet film and snow cover broad surfaces.
      assert.ok(buildup >= (weather === "sakura" ? 100 : 600), `${weather} buildup changed ${buildup} pixels`);
      if (weather === "snow") {
        for (const [from, to] of [[0, 52], [52, 72], [72, 88]]) {
          const covered = frames.map((frame) => {
            let count = 0;
            for (let i = from * 120 * 4; i < to * 120 * 4; i += 4) {
              if (frame[i] >= 184 && frame[i + 1] >= 198 && frame[i + 2] >= 220 && frame[i + 3] > 0) count++;
            }
            return count;
          });
          assert.ok(covered[1] > covered[0], `snow coverage grew by 30s from ${covered[0]} to ${covered[1]} in rows ${from}–${to}`);
          assert.ok(covered[2] >= covered[1] && covered[2] - covered[0] > 40, `snow coverage grew from ${covered[0]} to ${covered[2]} in rows ${from}–${to}`);
          assert.ok(covered[3] >= covered[2], `snow coverage did not melt back (${covered[2]} -> ${covered[3]}) in rows ${from}–${to}`);
          if (from >= 52) {
            const bandPixels = (to - from) * 120;
            assert.ok(covered[2] >= bandPixels * 0.9, `floor band ${from}–${to} reaches full snow blanket (${covered[2]}/${bandPixels})`);
          }
        }
      }
    }
  });

  test("title CPU playback advances through all four stages and holds at equilibrium", async (t) => {
    const run = await createPhaseWorker(t);
    for (const weather of ["snow", "rain", "sakura"]) {
      const { draw, flush, jobs, blends } = titlePlayback({ weather, run, useWebGL: false });
      draw(0);
      const [initial] = await flush();
      assert.equal(initial.type, "result", initial.message);
      let last = initial;
      for (const seconds of [6, 18, 40]) {
        draw(seconds);
        for (let i = 0; i < 30; i++) draw(seconds);
        const [updated] = await flush();
        assert.equal(updated.type, "result", updated.message);
        assert.equal(updated.bakeMs, undefined);
        assert.ok(changedTitlePixels(last.frame.data, updated.frame.data) > 0);
        last = updated;
      }
      assert.deepEqual(jobs.map((job) => job.stageIndex), [0, 1, 2, 3]);
      assert.deepEqual(jobs.map((job) => job.type), ["title-bake", "title-frame", "title-frame", "title-frame"]);
      blends.length = 0;
      draw(40.325);
      assert.deepEqual(blends, [["source-over", 0.5], ["lighter", 0.5]]);
      // Staying longer at equilibrium does not trigger melt-back or extra worker frames.
      draw(120);
      draw(240);
      await flush();
      assert.equal(jobs.length, 4);
    }
  });

  test("title resize keeps the clock and a different mood or restart begins at light coverage", async () => {
    const { draw, flush, gpuFrames, jobs, stage, canvas } = titlePlayback();
    const initial = draw(0);
    await flush();
    draw(15);
    const preResize = gpuFrames.at(-1);
    const resized = draw(15, { width: 150, height: 100 });
    assert.notEqual(resized.key, initial.key);
    assert.equal(resized.moodKey, initial.moodKey);
    assert.deepEqual(gpuFrames.at(-1), preResize);
    await flush();
    assert.equal(jobs.at(-1).stageIndex, 2);
    draw(15, { width: 150, height: 100 });
    assert.deepEqual(gpuFrames.at(-1), preResize);

    draw(16, { scene: "academy" });
    await flush();
    draw(16, { scene: "academy" });
    assert.equal(gpuFrames.at(-1).stage, 0.45);
    assert.equal(jobs.at(-1).stageIndex, 0);
    draw(216, { scene: "academy" });
    assert.ok(Math.abs(gpuFrames.at(-1).stage - 3.45) < 0.001);
    const rain = { scene: "academy", code: "rain" };
    draw(217, rain);
    await flush();
    draw(217, rain);
    assert.equal(gpuFrames.at(-1).stage, 0.45);
    assert.equal(jobs.at(-1).stageIndex, 0);
    draw(417, rain);
    assert.ok(Math.abs(gpuFrames.at(-1).stage - 3.3) < 0.001);
    stage.stop();
    stage.start(canvas);
    draw(418, rain);
    await flush();
    draw(418, rain);
    assert.equal(gpuFrames.at(-1).stage, 0.45);
    assert.equal(jobs.at(-1).stageIndex, 0);
  });

  test("real Worker bake and retained evaluation for 16px town layers, title and 44×46 atlas art", async (t) => {
    const job = await createPhaseWorker(t);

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
    const stale = await job({ type: "town-frame", key: "stale", jobId: 3, stageIndex: 1 });
    assert.equal(stale.type, "error");
    assert.match(stale.message, /Stale town geometry/);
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
    const overBudget = await job({ type: "town-bake", jobId: 7, key: "slow", weatherCode: "snow", stageIndex: 0,
      bakeLimitMs: 0.000001, layers: [{ id: "ground", role: "ground", pixels: pixels(16, 16, () => [0, 0, 0, 255]) }] });
    assert.equal(overBudget.type, "error");
    assert.match(overBudget.message, /Phase bake exceeded 0\.000001 ms budget/);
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
    const townFiles = ["architecture","rooms","decorate","planner","works","guide","council",
      "profiles","journal","festival","hud","audio","town","cafe","willow","ledger","labor","life"].map(name=>"js/tycoon/"+name+".js");
    const scripts = [coreFile, webglFile, weatherFile, workerFile, "js/title_stage.js", "js/pixel_atlas.js",
      "js/valley_art.js", ...townFiles, "js/terrain_autotile.js", "js/menu_boxes.js", "js/reference_skin.js"].map((file) => path.join(web, file));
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
    const localScripts = [...html.matchAll(/<script src="(js\/[^"?]+)([^"]*)">/g)];
    assert.equal(localScripts.length, 8+townFiles.length);
    assert.ok(localScripts.some(([,file])=>file==="js/reference_skin.js"));
    for (const script of townFiles) {
      assert.ok(localScripts.some(([, file]) => file === script),script);
    }
    assert.ok(localScripts.some(([, file]) => file === "js/valley_art.js"));
    for (const css of ["tycoon","town_hud","willow","reference_skin"]) {
      assert.ok(html.includes(`css/${css}.css?v=${version}`));
      assert.ok(fs.existsSync(path.join(web,"css",css+".css")));
    }
    for (const [, file, query] of localScripts) {
      assert.equal(query, `?v=${version}`, file);
      assert.ok(fs.existsSync(path.join(web, file)), file);
    }
    assert.doesNotMatch(html, /<(?:script|link)\b[^>]*(?:src|href)\s*=\s*["']?(?:https?:)?\/\//i);
    for (const entry of fs.readdirSync(root, { withFileTypes: true, recursive: true })) {
      assert.notEqual(entry.name, "node_modules", entry.parentPath);
    }
  });
}
