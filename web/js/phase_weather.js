(function (global) {
  "use strict";

  const workerScript = global.document?.currentScript?.src;
  const presetIds = Object.freeze({ snow: "winter-snow", rain: "night-rain", sakura: "autumn-leaves" });
  const sakuraPalette = Object.freeze(["#ffe6ef", "#ffb8d0", "#f28cb1", "#c96488"]);
  const isWeathered = (code) => Object.prototype.hasOwnProperty.call(presetIds, code);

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
      space.width > 0 && space.height > 0 && space.width <= 72 && space.height <= 52;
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

  function titleFrameOptions(coverage, code) {
    const amount = Math.max(0, Math.min(1, coverage));
    const peak = frameOptions(3, code);
    // Both renderers use stage / 4 to reveal ranked ground and prop pixels.
    // The title starts with a dusting, below the world's first accumulation stage.
    return {
      stage: 0.45 + (peak.stage - 0.45) * amount,
      frontProgress: 0.12 + (peak.frontProgress - 0.12) * amount,
      particles: false,
    };
  }

  const WORKER_INIT_LIMIT_MS = 5000;
  const TOWN_BAKE_MIN_MS = 20000;
  const TOWN_BAKE_MAX_MS = 45000;
  const TITLE_BAKE_LIMIT_MS = 15000;
  const FRAME_LIMIT_MS = 8000;

  function bakeLimitFor(message) {
    if (message.type === "town-bake") {
      const { width, height } = message.layers[0].pixels;
      const areaRatio = width * height / (48 * 36 * 16 ** 2);
      return Math.min(TOWN_BAKE_MAX_MS, Math.max(TOWN_BAKE_MIN_MS, Math.ceil(TOWN_BAKE_MIN_MS * areaRatio)));
    }
    return message.type === "title-bake" ? TITLE_BAKE_LIMIT_MS : FRAME_LIMIT_MS;
  }

  function releasedError() {
    return Object.assign(new Error("Phase Worker released"), { name: "AbortError" });
  }

  async function fetchWorkerSources(urls, signal) {
    const controller = new AbortController();
    const abort = () => controller.abort();
    const timer = setTimeout(abort, WORKER_INIT_LIMIT_MS);
    signal.addEventListener("abort", abort, { once: true });
    try {
      return await Promise.all(urls.map(async (url) => {
        const response = await fetch(url, { signal: controller.signal });
        if (!response.ok) throw new Error(`${url} returned HTTP ${response.status}`);
        return response.text();
      }));
    } catch (error) {
      if (signal.aborted) throw releasedError();
      if (controller.signal.aborted) throw new Error("Blob Worker asset download timed out");
      throw error;
    } finally {
      clearTimeout(timer);
      signal.removeEventListener("abort", abort);
      controller.abort();
    }
  }

  async function openWorker(signal) {
    const script = new URL(workerScript);
    const version = script.searchParams.get("v");
    const assetUrl = (path) => {
      const asset = new URL(path, script);
      if (version !== null) asset.searchParams.set("v", version);
      return asset.href;
    };
    const url = assetUrl("phase_bake_worker.js");
    const assets = {
      core: assetUrl("vendor/xprite_phase_core.min.js"),
      weather: assetUrl("phase_weather.js"),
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
      const abort = () => finish(releasedError());
      const timer = setTimeout(() => finish(new Error("Worker initialization timed out")), WORKER_INIT_LIMIT_MS);
      if (signal.aborted) return abort();
      signal.addEventListener("abort", abort, { once: true });
      worker.onmessage = ({ data }) => finish(data?.type === "ready" ? null : new Error(data?.message || "Worker initialization failed"));
      worker.onerror = (event) => {
        event.preventDefault();
        finish(new Error(event.message || "Worker startup failed"));
      };
      worker.onmessageerror = () => finish(new Error("Worker initialization message failed"));
      try { worker.postMessage({ type: "init", assets }); }
      catch (error) { finish(error); }
    });

    try {
      return await initialize(new Worker(url));
    } catch (directError) {
      if (signal.aborted) throw releasedError();
      console.warn("[phase_weather] Direct Worker startup failed; trying Blob Worker", directError);
      try {
        // Load the same assets into the Blob so its worker does not need to import scripts.
        const sources = await fetchWorkerSources([url, assets.core, assets.weather], signal);
        if (signal.aborted) throw releasedError();
        const blobUrl = URL.createObjectURL(new Blob([sources.join("\n;\n")], { type: "text/javascript" }));
        try { return await initialize(new Worker(blobUrl)); }
        finally { URL.revokeObjectURL(blobUrl); }
      } catch (blobError) {
        if (signal.aborted) throw releasedError();
        throw new Error(`Blob Worker startup failed: ${blobError.message}`);
      }
    }
  }

  let nextJobId = 0;
  let workerUnavailable = false;
  let workerEverReady = false;
  let probeGeneration = 0;

  function resetWorkerAvailability() {
    probeGeneration++;
    workerUnavailable = false;
  }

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
      const bakeLimitMs = bakeLimitFor(message);
      const current = operation = new AbortController();
      const { signal } = current;
      const jobId = ++nextJobId;
      try {
        if (!worker) {
          const generation = probeGeneration;
          try {
            const started = await openWorker(signal);
            if (signal.aborted) {
              started.terminate();
              throw releasedError();
            }
            worker = started;
            workerEverReady = true;
            workerUnavailable = false;
          } catch (error) {
            if (!signal.aborted && !workerEverReady && generation === probeGeneration) workerUnavailable = true;
            throw error;
          }
        }
        return await new Promise((resolve, reject) => {
          const activeWorker = worker;
          const isFrame = message.type.endsWith("-frame");
          const timeout = (step, limit) => setTimeout(() => finish(new Error(`Phase ${step} timed out (${limit} ms)`)), limit);
          let timer = timeout(isFrame ? "evaluation" : "bake", bakeLimitMs);
          const abort = () => finish(releasedError());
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
            finish(new Error(event.message || "Phase Worker failed"));
          };
          activeWorker.onmessageerror = () => finish(new Error("Phase Worker message failed"));
          activeWorker.onmessage = ({ data }) => {
            if (data?.jobId !== jobId) return;
            if (data.type === "baked") {
              clearTimeout(timer);
              timer = timeout("evaluation", FRAME_LIMIT_MS);
            } else {
              finish(data.type === "result" ? null : new Error(data.message || "Phase evaluation failed"), data);
            }
          };
          try { activeWorker.postMessage({ ...message, jobId, bakeLimitMs }, transfer); }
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
    isWeathered, presetFor, sakuraPalette, accumulationStage, townEligible, frameOptions, titleFrameOptions,
    createLane, readLayers, frameCanvas, setStatus, resetWorkerAvailability,
    getStatus: (track) => status[track],
    workerUnavailable: () => workerUnavailable,
  };
})(globalThis);
