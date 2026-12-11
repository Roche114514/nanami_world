"use strict";

let town = null;
let title = null;

function visibleLayers(layers) {
  const visible = layers.filter(({ pixels }) => {
    const data = pixels.data;
    for (let i = 3; i < data.length; i += 4) {
      if (data[i]) return true;
    }
    return false;
  });
  return visible.length ? visible : layers.slice(0, 1);
}

self.onmessage = ({ data: job }) => {
  if (job.type === "init") {
    try {
      if (!self.XpritePhaseCore || !self.PhaseWeather) importScripts(job.assets.core, job.assets.weather);
      if (!self.XpritePhaseCore || !self.PhaseWeather) throw new Error("Phase Worker dependencies did not load");
      self.postMessage({ type: "ready" });
    } catch (error) {
      self.postMessage({ type: "error", message: error.message || String(error) });
    }
    return;
  }

  const { jobId, weatherCode, stageIndex } = job;
  const isTitle = job.type === "title-bake" || job.type === "title-frame";
  const core = self.XpritePhaseCore;
  const phase = self.PhaseWeather;
  try {
    const started = performance.now();
    let baked;
    if (job.type === "town-frame") {
      if (town?.key !== job.key) throw new Error("Stale town geometry");
      baked = town.baked;
    } else if (job.type === "title-frame") {
      if (title?.key !== job.key) throw new Error("Stale title geometry");
      baked = title.baked;
    } else {
      if (!Number.isFinite(job.bakeLimitMs) || job.bakeLimitMs <= 0) throw new Error("Invalid phase bake budget");
      const preset = phase.presetFor(weatherCode, core);
      if (!preset) throw new Error("Weather has no phase preset");
      const options = {
        preset,
        // Title promenade sits in front of the treeline (3/4 view); TopDown avoids SideView
        // projecting infinite vertical tree shadows down across the walkway and foreground grass.
        projection: core.SceneProjection.TopDown,
        layeredCoupling: job.type === "town-bake",
      };
      if (job.type === "town-bake") town = null;
      if (isTitle) title = null;
      baked = job.type === "sprite" ? core.bakeScenePhase(job.layers, options)
        : core.createScenePhaseBaker(visibleLayers(job.layers)).bake(options);
      const bakeMs = performance.now() - started;
      if (bakeMs > job.bakeLimitMs) {
        throw new Error(`Phase bake exceeded ${job.bakeLimitMs} ms budget (took ${Math.ceil(bakeMs)} ms)`);
      }
      self.postMessage({ jobId, type: "baked", bakeMs });
      if (job.type === "town-bake") {
        town = { key: job.key, baked, weatherCode };
      }
      if (isTitle) title = { key: job.key, baked, weatherCode };
    }
    const effWeather = weatherCode || (job.type === "town-frame" ? town?.weatherCode : title?.weatherCode) || "snow";
    const frameOptions = isTitle ? phase.titleFrameOptions((stageIndex ?? 0) / 3, effWeather)
      : phase.frameOptions(stageIndex, effWeather);
    const frame = core.evaluateSceneFrame(baked, { ...frameOptions, time: job.time || 0 });
    const result = { jobId, type: "result", frame };
    if (job.type === "title-bake") result.baked = baked;
    self.postMessage(result, [frame.data.buffer]);
  } catch (error) {
    self.postMessage({ jobId, type: "error", message: error.message || String(error) });
  }
};
