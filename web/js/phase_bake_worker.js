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
      importScripts(job.assets.core, job.assets.weather);
      self.postMessage({ type: "ready" });
    } catch {
      self.postMessage({ type: "error" });
    }
    return;
  }

  const { jobId, weatherCode, stageIndex } = job;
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
      const preset = phase.presetFor(weatherCode, core);
      if (!preset) throw new Error("Weather has no phase preset");
      const isTitle = job.type === "title-bake";
      const options = {
        preset,
        projection: isTitle ? core.SceneProjection.SideView : core.SceneProjection.TopDown,
        layeredCoupling: job.type === "town-bake",
      };
      if (job.type === "town-bake") town = null;
      if (isTitle) title = null;
      baked = job.type === "sprite" ? core.bakeScenePhase(job.layers, options)
        : core.createScenePhaseBaker(visibleLayers(job.layers)).bake(options);
      const bakeMs = performance.now() - started;
      self.postMessage({ jobId, type: "baked", bakeMs });
      if (job.type === "town-bake") {
        if (bakeMs > 8000) return;
        town = { key: job.key, baked, weatherCode };
      }
      if (isTitle) title = { key: job.key, baked, weatherCode };
    }
    const effWeather = weatherCode || (job.type === "town-frame" ? town?.weatherCode : title?.weatherCode) || "snow";
    const frame = core.evaluateSceneFrame(baked, { ...phase.frameOptions(stageIndex, effWeather), time: job.time || 0 });
    const result = { jobId, type: "result", frame };
    if (job.type === "title-bake") result.baked = baked;
    self.postMessage(result, [frame.data.buffer]);
  } catch {
    self.postMessage({ jobId, type: "error" });
  }
};
