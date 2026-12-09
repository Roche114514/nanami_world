import { execSync } from 'node:child_process';
import { copyFile, mkdir, mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

// Run from any directory with Node 20+ and npm. Only these generated files ship.
const output = fileURLToPath(new URL('../web/js/vendor/', import.meta.url));
const staging = await mkdtemp(join(tmpdir(), 'nanami-xprite-vendor-'));
let esbuild;
try {
  execSync('npm install --registry=https://registry.npmjs.org/ --no-save --no-package-lock --no-audit --no-fund @xprite/phase@0.1.0 @xprite/lighter@0.1.2 esbuild@0.25.12', {
    cwd: staging,
    stdio: 'inherit',
  });
  const modules = join(staging, 'node_modules');
  esbuild = await import(pathToFileURL(join(modules, 'esbuild/lib/main.js')));
  await mkdir(output, { recursive: true });
  const entries = [
    ['core', 'XpritePhaseCore', `
      export { bakeScenePhase, createScenePhaseBaker, evaluateSceneFrame,
        PhasePresetId, PHASE_PRESETS, resolvePhasePreset, LayerRole, SceneProjection,
        WaterPhaseMode } from '@xprite/phase';`],
    ['webgl', 'XpritePhaseWebGL', `export { createPhaseWebGLRenderer } from '@xprite/phase/webgl';`],
  ];
  for (const [name, globalName, contents] of entries) {
    await esbuild.build({
      stdin: { contents, resolveDir: staging },
      outfile: join(output, `xprite_phase_${name}.min.js`),
      globalName,
      footer: { js: `globalThis.${globalName} = ${globalName};` },
      banner: { js: '/*! @xprite/phase 0.1.0 (8df777daf7a79591cdc8582dce0e9b4cccc920ce), @xprite/lighter 0.1.2. MIT. See LICENSE.xprite-phase.txt. */' },
      format: 'iife',
      platform: 'browser',
      target: 'es2020',
      bundle: true,
      minify: true,
    });
  }
  // The bundled lighter dependency carries the identical MIT notice.
  await copyFile(join(modules, '@xprite/phase/LICENSE'), join(output, 'LICENSE.xprite-phase.txt'));
} finally {
  await esbuild?.stop();
  await rm(staging, { recursive: true, force: true, maxRetries: 10 });
}
