(function (global) {
  "use strict";

  const workerScript = global.document?.currentScript?.src;
  const presetIds = Object.freeze({ snow: "winter-snow", rain: "night-rain", sakura: "autumn-leaves" });
  const sakuraPalette = Object.freeze(["#ffe6ef", "#ffb8d0", "#f28cb1", "#c96488"]);
  const isWeathered = (code) => Object.hasOwn(presetIds, code);

  function presetFor(code, core = global.XpritePhaseCore) {
    if (!isWeathered(code)) return null;
    if (code !== "sakura") return presetIds[code];
    const autumn = core.resolvePhasePreset(core.PhasePresetId.AutumnLeaves);
    const [pale, pink, rose, dark] = sakuraPalette.map((hex) => [
      parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5), 16), 255,
    ]);
    return {
      ...autumn,
      id: "nanami-sakura",
      name: "Sakura Petals",
      operators: { ...autumn.operators, waterMode: core.WaterPhaseMode.FloatingLitter, preserveWaterBaseHue: true },
      overlayRamp: [dark, rose, pink, pale, pale],
      waterRamp: [...autumn.waterRamp.slice(0, 2), rose, pink, pale],
      rimColor: pale,
      overhangColor: rose,
      baseOklabShift: [0, 1, 0, 0],
      glowColor: pink,
      particleKind: "none",
    };
  }

  function accumulationStage(weather, simMinutes) {
    if (!isWeathered(weather?.current)) return null;
    const elapsed = Math.max(0, (Number(simMinutes) || 0) - (Number(weather.changed_sim_min) || 0));
    const intensity = Math.max(0, Math.min(1, Number(weather.intensity) || 0));
    // At full intensity, each step advances every 15 simulated minutes; locked heavy weather starts richer.
    const base = weather?.mode && weather.mode !== "auto" && intensity >= 0.55 ? 1 : 0;
    return Math.min(3, base + Math.floor(elapsed * intensity / 15));
  }

  function townEligible(space, mode, code) {
    return mode === "full" && isWeathered(code) && space?.space_kind === "town" &&
      space.width > 0 && space.height > 0 && space.width <= 64 && space.height <= 48;
  }

  const STAGE_CURVES = Object.freeze({
    snow: [
      { stage: 1.9, frontProgress: 0.52 },
      { stage: 2.4, frontProgress: 0.68 },
      { stage: 2.9, frontProgress: 0.82 },
      { stage: 3.45, frontProgress: 0.95 },
    ],
    rain: [
      { stage: 1.6, frontProgress: 0.48 },
      { stage: 2.2, frontProgress: 0.66 },
      { stage: 2.8, frontProgress: 0.82 },
      { stage: 3.3, frontProgress: 0.94 },
    ],
    sakura: [
      { stage: 1.5, frontProgress: 0.44 },
      { stage: 2.05, frontProgress: 0.62 },
      { stage: 2.6, frontProgress: 0.78 },
      { stage: 3.15, frontProgress: 0.92 },
    ],
  });

  function frameOptions(stageIndex, code = "snow") {
    const idx = Math.max(0, Math.min(3, Math.floor(Number(stageIndex) || 0)));
    const curve = STAGE_CURVES[code] || STAGE_CURVES.snow;
    return { ...curve[idx], particles: false };
  }

  async function openWorker(signal) {
    const url = new URL("phase_bake_worker.js", workerScript);
    const assets = {
      core: new URL("vendor/xprite_phase_core.min.js", url).href,
      weather: new URL("phase_weather.js", url).href,
    };
    const initialize = (worker) => new Promise((resolve, reject) => {
      const finish = (error) => {
        clearTimeout(timer);
        signal.removeEventListener("abort", abort);
        worker.onmessage = worker.onerror = worker.onmessageerror = null;
        if (error) {
          worker.terminate();
          reject(error);
        } else resolve(worker);
      };
      const abort = () => finish(signal.reason);
      const timer = setTimeout(() => finish(new Error("Worker initialization timed out")), 2000);
      if (signal.aborted) return abort();
      signal.addEventListener("abort", abort, { once: true });
      worker.onmessage = ({ data }) => finish(data.type === "ready" ? null : new Error("Worker initialization failed"));
      worker.onerror = (event) => {
        event.preventDefault();
        finish(new Error("Worker startup failed"));
      };
      worker.onmessageerror = () => finish(new Error("Worker initialization message failed"));
      try { worker.postMessage({ type: "init", assets }); }
      catch (error) { finish(error); }
    });

    try {
      return await initialize(new Worker("js/phase_bake_worker.js"));
    } catch {
      signal.throwIfAborted();
      const response = await fetch(url, { signal: AbortSignal.any([signal, AbortSignal.timeout(2000)]) });
      if (!response.ok) throw new Error("Worker script unavailable");
      const blobUrl = URL.createObjectURL(new Blob([await response.text()], { type: "text/javascript" }));
      try { return await initialize(new Worker(blobUrl)); }
      finally { URL.revokeObjectURL(blobUrl); }
    }
  }

  let nextJobId = 0;
  let workerUnavailable = false;
  let workerEverReady = false;
  const TOWN_BAKE_LIMIT_MS = 8000;
  const TITLE_BAKE_LIMIT_MS = 15000;

  // Separate lanes keep a slow town bake from delaying the menu or sprite jobs.
  function createLane() {
    let worker, operation;
    function release() {
      operation?.abort();
      if (worker) worker.terminate();
      worker = null;
      operation = null;
    }
    async function run(message, transfer = []) {
      if (!workerScript || workerUnavailable) throw new Error("Phase Worker unavailable");
      if (operation) throw new Error("Phase Worker busy");
      const current = operation = new AbortController();
      const { signal } = current;
      const jobId = ++nextJobId;
      try {
        if (!worker) {
          try {
            const started = await openWorker(signal);
            if (signal.aborted) {
              started.terminate();
              signal.throwIfAborted();
            }
            worker = started;
            workerEverReady = true;
          } catch (error) {
            if (!signal.aborted && !workerEverReady) workerUnavailable = true;
            throw error;
          }
        }
        return await new Promise((resolve, reject) => {
          const activeWorker = worker;
          const bakeLimit = message.type === "town-bake"
            ? TOWN_BAKE_LIMIT_MS
            : (message.type === "title-bake" ? TITLE_BAKE_LIMIT_MS : 8000);
          let timer = setTimeout(() => finish(new Error("Phase bake timed out")), bakeLimit);
          const abort = () => finish(signal.reason);
          const finish = (error, data) => {
            clearTimeout(timer);
            signal.removeEventListener("abort", abort);
            activeWorker.onmessage = activeWorker.onerror = activeWorker.onmessageerror = null;
            if (error) {
              activeWorker.terminate();
              if (worker === activeWorker) worker = null;
              reject(error);
            } else resolve(data);
          };
          signal.addEventListener("abort", abort, { once: true });
          activeWorker.onerror = (event) => {
            event.preventDefault();
            finish(new Error("Phase Worker failed"));
          };
          activeWorker.onmessageerror = () => finish(new Error("Phase Worker message failed"));
          activeWorker.onmessage = ({ data }) => {
            if (data.jobId !== jobId) return;
            if (data.type === "baked") {
              if (data.bakeMs > bakeLimit) return finish(new Error("Phase bake timed out"));
              clearTimeout(timer);
              timer = setTimeout(() => finish(new Error("Phase evaluation timed out")), 8000);
            } else {
              finish(data.type === "result" ? null : new Error("Phase evaluation failed"), data);
            }
          };
          try { activeWorker.postMessage({ ...message, jobId }, transfer); }
          catch (error) { finish(error); }
        });
      } finally {
        if (operation === current) operation = null;
      }
    }
    return { run, release };
  }

  function readLayers(layers) {
    return layers.map(({ canvas, ...layer }) => ({
      ...layer,
      pixels: canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height),
    }));
  }

  function frameCanvas(frame) {
    const canvas = document.createElement("canvas");
    canvas.width = frame.width;
    canvas.height = frame.height;
    canvas.getContext("2d").putImageData(new ImageData(frame.data, frame.width, frame.height), 0, 0);
    return canvas;
  }

  const status = { title: "idle", town: "idle" };
  function setStatus(track, value) {
    if (status[track] === value) return;
    status[track] = value;
    global.dispatchEvent(new Event("phase-weather-status"));
  }

  global.PhaseWeather = {
    isWeathered, presetFor, sakuraPalette, accumulationStage, townEligible, frameOptions,
    createLane, readLayers, frameCanvas, setStatus,
    getStatus: (track) => status[track],
    workerUnavailable: () => workerUnavailable,
  };
})(globalThis);
