const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const localHtml = path.join(__dirname, "../web/world.html");
const installedHtml = path.join(__dirname, "../nanami_world/web/world.html");
const html = fs.readFileSync(fs.existsSync(localHtml) ? localHtml : installedHtml, "utf8");

function section(start, end) {
  const first = html.indexOf(start);
  const last = html.indexOf(end, first);
  assert(first >= 0 && last > first, `Missing world script section: ${start}`);
  return html.slice(first, last);
}

function startRoam(x, y, { entities = [], posture = "standing", restingOn = null } = {}) {
  const space = {
    space_id: "town",
    width: 7,
    height: 7,
    elevations: { "2,2": 1, "3,2": 1, "4,2": 1, "2,3": 1 },
    stairs: { "2,3": "both", "3,2": "ns" },
  };
  const player = {
    actor_id: "player", space_id: "town", x: Math.round(x), y: Math.round(y), move_seq: 0,
    posture, resting_on_id: restingOn,
  };
  const state = {
    playerId: player.actor_id,
    uiMode: "roam",
    snap: { space, active_space_id: space.space_id, actors: [player], entities },
  };
  const position = { active: true, sid: space.space_id, x, y, gx: player.x, gy: player.y, dir: "down", dist: 0 };
  const sent = [];
  let serverX = player.x, serverY = player.y;
  const context = {
    state,
    ROAM_POS: position,
    keysHeld: [],
    roamSyncQueue: [],
    roamSpawnInFlight: null,
    roamInteractBusy: false,
    refreshLocalRoamPrompt() {},
    resolveTileMeta(_space, tx, ty) {
      return { tid: "stone_tile", meta: { walkable: tx !== 5 || ty !== 2 } };
    },
    SoundFX: { footstep() {} },
    AmbientFX: { footprint() {} },
    performance,
  };
  const roam = vm.runInNewContext(
    section("function isCellWalkableLocal(", "function refreshLocalRoamPrompt(") +
    section("function applyEntityDelta(", "function itemSprite(") +
    section("function cellElev(", "function sampleSmoothElev(") +
    section("  const dirMap = ", "  let lastRafAt = ") +
    section("  const ROAM_SPEED = ", "  const flushRoamSync = ") +
    section("  const updateRoamMotion = ", "  const codeDirMap = ") +
    "({ keysHeld, roamSyncQueue, updateRoamMotion, canStepElevLocal })",
    context,
  );
  context.flushRoamSync = () => {
    for (const [dx, dy] of roam.roamSyncQueue.splice(0)) {
      const nx = serverX + dx, ny = serverY + dy;
      assert.equal(Math.abs(dx) + Math.abs(dy), 1);
      assert(roam.canStepElevLocal(space, serverX, serverY, nx, ny));
      assert(context.isCellWalkableLocal(nx, ny));
      sent.push([dx, dy]);
      serverX = nx;
      serverY = ny;
    }
  };
  return {
    sent, player, position, context,
    move(keys, frames = 1) {
      roam.keysHeld.splice(0, roam.keysHeld.length, ...keys);
      for (let i = 0; i < frames; i++) roam.updateRoamMotion(1 / 60);
      assert.deepEqual([player.x, player.y], [serverX, serverY]);
      assert.equal(player.move_seq, sent.length);
      return [player.x, player.y];
    },
  };
}

test("residents can share a district tile with the mayor without opening a wall", () => {
  const run = startRoam(2, 5);
  const snap = run.context.state.snap;
  snap.actors.push({actor_id:"guest",space_id:"town",x:3,y:5});
  assert.equal(run.context.isCellWalkableLocal(3,5),false);
  snap.street_view = {};
  assert.equal(run.context.isCellWalkableLocal(3,5),true);
  snap.entities.push({entity_id:"wall",space_id:"town",x:4,y:5,z:0,solid:true,traits:{}});
  assert.deepEqual(run.move(["d"],30),[3,5]);
  assert.equal(run.context.isCellWalkableLocal(4,5),false);
  assert.equal(run.context.isCellWalkableLocal(5,2),false);
});

test("a player can turn between offset stairs while overlapping the corner", () => {
  const roam = startRoam(2.37, 2.76);
  assert.deepEqual(roam.move(["d"], 5), [3, 3]);
  assert.deepEqual(roam.move(["w"], 10), [3, 2]);
  assert.deepEqual(roam.sent, [[1, 0], [0, -1]]);
});

for (const [furniture, posture] of [["sofa", "sitting"], ["bed", "resting"]]) {
  test(`fractional WASD movement releases the ${furniture} before any grid step`, () => {
    const restable = { occupied_by: "player" };
    const ent = { entity_id: furniture, space_id: "town", x: 1, y: 5, traits: { restable } };
    const roam = startRoam(1, 5, { entities: [ent], posture, restingOn: furniture });

    assert.deepEqual(roam.move(["d"]), [1, 5]);
    assert.deepEqual(roam.sent, []);
    assert.equal(roam.player.posture, "standing");
    assert.equal(roam.player.resting_on_id, null);
    assert.equal(restable.occupied_by, null);
    roam.move([]);

    // A poll before the first grid step can still contain the old server state.
    Object.assign(roam.player, { posture, resting_on_id: furniture });
    restable.occupied_by = "player";
    roam.context.reconcileLocalRoamRest(roam.player);
    assert.equal(roam.player.posture, "standing");
    assert.equal(roam.player.resting_on_id, null);
    assert.equal(restable.occupied_by, null);

    Object.assign(roam.player, { posture, resting_on_id: furniture, last_act: { verb: "open", seq: 1 } });
    restable.occupied_by = "player";
    roam.context.reconcileLocalRoamRest(roam.player);
    assert.equal(roam.player.resting_on_id, null);
    assert.equal(restable.occupied_by, null);

    Object.assign(roam.player, { posture, resting_on_id: furniture, last_act: { verb: "rest", seq: 2 } });
    restable.occupied_by = "player";
    roam.context.reconcileLocalRoamRest(roam.player);
    assert.equal(roam.player.resting_on_id, furniture);
    assert.equal(restable.occupied_by, "player");
  });
}

test("roam movement sync replaces posture and accepts a null resting target", async () => {
  const player = { actor_id: "player", posture: "resting", resting_on_id: "bed", move_seq: 0 };
  const context = {
    state: { playerId: "player", uiMode: "roam", snap: { actors: [player], active_space_id: "room" } },
    ROAM_POS: { active: true, sid: "room" },
    roamSyncQueue: [[1, 0]], roamSyncInFlight: null, roamInteractBusy: false,
    uiModeSequence: 0,
    reconcileLocalRoamRest() {},
    runAction: async () => ({
      space_id: "room", moved: true, move_seq: 1, posture: "standing", resting_on_id: null,
    }),
  };
  const flush = vm.runInNewContext(
    section("  const flushRoamSync = ", "  const updateRoamMotion = ") + "flushRoamSync", context,
  );
  flush();
  await context.roamSyncInFlight;
  assert.equal(player.posture, "standing");
  assert.equal(player.resting_on_id, null);
  assert.equal(player.move_seq, 1);
});

test("a door closed beside the fractional roam hitbox leaves room to walk away", () => {
  const door = { entity_id: "door", space_id: "town", x: 1, y: 4, traits: { portal: { is_open: true } } };
  const roam = startRoam(1, door.y + 0.55, { entities: [door] });
  assert.equal(roam.context.roamHitboxIsWalkable(roam.position.x, roam.position.y), true);

  const closed = { ...door, solid: true, traits: { portal: { is_open: false } } };
  roam.context.applyEntityDelta({ space_id: "town", entities: [closed], removed_entity_ids: [] });
  assert.equal(roam.position.y, 4.79);
  assert.equal(roam.position.gy, 5);
  assert.equal(roam.context.roamHitboxIsWalkable(roam.position.x, roam.position.y), true);
  assert.deepEqual(roam.move(["w"], 3), [1, 5]);
  assert.deepEqual(roam.move(["s"], 8), [1, 6]);
  assert.deepEqual(roam.sent, [[0, 1]]);

  // Movement also recovers if the closed door arrived during a full entity refresh.
  const alreadyClosed = startRoam(1, door.y + 0.55, { entities: [closed] });
  assert.deepEqual(alreadyClosed.move(["s"], 8), [1, 6]);
});

test("an open linked space-transition portal door still has collision in roam mode", () => {
  const linkedDoor = {
    entity_id: "front_door", space_id: "town", x: 1, y: 4, solid: false,
    traits: { portal: { target_space_id: "home", is_open: true } },
  };
  const roam = startRoam(1, 5, { entities: [linkedDoor] });
  roam.context.state.snap.spaces = [{ space_id: "town" }, { space_id: "home" }];
  assert.equal(roam.context.isCellWalkableLocal(1, 4), false);
  assert.deepEqual(roam.move(["w"], 12), [1, 5]);
  assert.deepEqual(roam.sent, []);
});

test("inspector door actions refuse remote actors and wait for the roam player's grid sync", async () => {
  const door = { entity_id: "door", space_id: "room", x: 4, y: 4, traits: { portal: {} } };
  const player = { actor_id: "player", space_id: "room", x: 2, y: 3 };
  const npc = { actor_id: "npc", space_id: "room", x: 2, y: 4 };
  const state = {
    uiMode: "play", playerId: "player",
    snap: { space: { space_id: "room" }, entities: [door], actors: [npc, player], active_actor_id: "npc" },
  };
  const actions = [], toasts = [];
  const context = {
    state, ROAM_POS: { active: true, sid: "room", gx: 2, gy: 3 },
    roamInteractBusy: false, roamSyncInFlight: null,
    runAction: async (id, values) => { actions.push([id, values.actor_id, values.action]); return {}; },
    toast: (message) => toasts.push(message),
  };
  const interact = vm.runInNewContext(
    section("function entityFootprintDistance(", "function releaseLocalRoamRest(") +
    section("function doorInteractionInReach(", "function canvasCellFromEvent(") +
    "interactAndToast", context,
  );
  await interact("door", "open");
  npc.x = 3;
  await interact("door", "close");

  state.uiMode = "roam";
  await interact("door", "open");
  context.ROAM_POS.gx = 3;
  let finishStep;
  context.roamSyncInFlight = new Promise((resolve) => {
    finishStep = () => {
      player.x = 3;
      context.roamSyncInFlight = null;
      resolve();
    };
  });
  const opening = interact("door", "open");
  assert.deepEqual(actions, [["entity_ui_interact", "npc", "close"]]);
  finishStep();
  await opening;
  assert.deepEqual(actions, [["entity_ui_interact", "npc", "close"], ["entity_ui_interact", "player", "open"]]);
  assert.equal(toasts.length, 2);
  assert.match(toasts[0], /离门太远了/);
  assert.match(toasts[1], /离门太远了/);
});

test("embedded doors use an adjacent wall backdrop and portal doors skip the shadow", () => {
  const door = { x: 4, y: 4, tags: ["door"], traits: { portal: {} } };
  const frames = [];
  const ctx = { fillRect: (...args) => frames.push(args) };
  const space = { wall_rows: 0, tiles: { "4,4": "wood_floor" } };
  const drawBase = vm.runInNewContext(
    section("function drawEntityBase(", "function exportTownPhaseLayers(") + "drawEntityBase",
    {
      TILE: 48,
      reliefTile: (sp, x, y) => sp.tiles[`${x},${y}`] === "brick_wall"
        ? { tid: "brick_wall", y, custom: true, meta: { is_wall: true } } : null,
      drawCellTile: (_ctx, tid, _x, _y, _wallRows, px, py) => frames.push([tid, px, py]),
    },
  );
  drawBase(ctx, door, space, {}, 192, 192, 48, 48);
  assert.deepEqual(frames, []);
  space.tiles["3,4"] = space.tiles["5,4"] = "brick_wall";
  drawBase(ctx, door, space, {}, 192, 192, 48, 48);
  assert.deepEqual(frames, [["brick_wall", 192, 192]]);
  delete space.tiles["3,4"];
  delete space.tiles["5,4"];
  space.tiles["4,3"] = space.tiles["4,5"] = "brick_wall";
  drawBase(ctx, door, space, {}, 192, 192, 48, 48);
  assert.deepEqual(frames[1], ["brick_wall", 192, 192]);
  assert.equal(space.tiles["4,4"], "wood_floor");
  drawBase(ctx, { ...door, traits: {} }, space, {}, 192, 192, 48, 48);
  assert.deepEqual(frames[2], [198, 234, 36, 4]);
});

test("both stair steps in one frame are sent in the validated order", () => {
  const roam = startRoam(2.46, 2.54);
  assert.deepEqual(roam.move(["d", "w"]), [3, 2]);
  assert.deepEqual(roam.sent, [[1, 0], [0, -1]]);
});

test("a bare cliff edge and a wall still block player steps", () => {
  const roam = startRoam(4, 2);
  assert.deepEqual(roam.move(["s"], 16), [4, 2]);
  assert.deepEqual(roam.move(["d"], 16), [4, 2]);
  assert.deepEqual(roam.sent, []);
});

test("room locks allow one-way exit and entry with a carried key", () => {
  const zone = { zone_id: "private", x: 3, y: 1, w: 2, h: 3 };
  const space = { zones: [zone] };
  const avatar = { actor_id: "player" };
  const portal = { is_locked: true, room_zone_id: "private", key_tag: "room_key_tag" };
  const canOpen = vm.runInNewContext(
    section("function canOpenRoomDoorLocal(", "function refreshLocalRoamPrompt(") + "canOpenRoomDoorLocal",
    { state: { snap: { entities: [] } } },
  );
  assert.equal(canOpen(space, portal, avatar, 2, 2), false);
  assert.equal(canOpen(space, portal, avatar, 3, 2), true);
  avatar.room_keys = [{ key_tag: "room_key_tag" }];
  assert.equal(canOpen(space, portal, avatar, 2, 2), true);
});
