const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const localHtml = path.join(__dirname, "../web/world.html");
const installedHtml = path.join(__dirname, "../nanami_world/web/world.html");
const html = fs.readFileSync(fs.existsSync(localHtml) ? localHtml : installedHtml, "utf8").replace(/\r\n/g, "\n");

function section(from, to) {
  const start = html.indexOf(from);
  assert(start >= 0, from);
  const end = html.indexOf(to, start + from.length);
  assert(end > start, to);
  return html.slice(start, end);
}

function element() {
  const classes = new Set(["hidden"]);
  return {
    children: [], dataset: {}, style: {}, offsetWidth: 115, offsetHeight: 150,
    classList: {
      add: (name) => classes.add(name),
      remove: (name) => classes.delete(name),
      contains: (name) => classes.has(name),
    },
    appendChild(child) { this.children.push(child); },
    replaceChildren(...children) { this.children = children; },
  };
}

function entity(entity_id, x, y, traits = {}, z = 0) {
  return { entity_id, name: entity_id, space_id: "room", x, y, z, traits };
}

function setup(entities, actors = []) {
  const player = { actor_id: "player", name: "旅行者", is_player: true, space_id: "room", x: 4, y: 4, facing: "right" };
  const space = { space_id: "room", width: 14, height: 10 };
  const state = { playerId: player.actor_id, uiMode: "roam", view: "world", playerPrompt: null, playerPrompts: [],
    snap: { space, active_space_id: space.space_id, entities, actors: [player, ...actors], spaces: [space] } };
  const ROAM_POS = { active: true, sid: space.space_id, gx: 4, gy: 4, dir: "right" };
  const popup = element(), modal = element();
  popup.parentElement = { getBoundingClientRect: () => ({ left: 30, top: 100, width: 500, height: 350 }) };
  const calls = { interact: [], talk: [], pickup: [], info: [], renders: 0, hud: 0 };
  const bindings = {};
  const context = vm.createContext({
    state, ROAM_POS, keysHeld: [], dirMap: { w: [0, -1] },
    el: (id) => ({ "roam-action-popover": popup, "modal-mask": modal })[id],
    document: { createElement: element, activeElement: null },
    window: { addEventListener(event, callback) { bindings[event] = callback; } },
    renderViewport() { calls.renders++; },
    updateRoamPromptUi() { calls.hud++; },
    inventoryCommand(...args) { calls.pickup.push(args); },
    openRoamEntityInfo(...args) { calls.info.push(args); },
  });
  vm.runInContext([
    section("function selectRoamPrompt(", "function isCellWalkableLocal("),
    section("function entityFootprintDistance(", "function setUiMode("),
    section("function hitTestCanvas(", "const RELIEF_TOOLS"),
    section('  window.addEventListener("keydown", (ev) => {\n    if (state.view !== "world" || state.uiMode !== "roam")', '  window.addEventListener("keyup"'),
  ].join("\n"), context);
  // Preserve the original collision behavior for the actor approach exception.
  context.isCellWalkableLocal = () => true;
  const click = (x, y, button = 0) => context.handleRoamCanvasClick({ x, y },
    { button, clientX: 505, clientY: 420 }, (...args) => calls.interact.push(args), (actor) => calls.talk.push(actor));
  const key = (value) => {
    let prevented = false;
    bindings.keydown({ key: value, preventDefault() { prevented = true; } });
    return prevented;
  };
  return { context, player, state, ROAM_POS, calls, popup, modal, click, key };
}

test("roam ranks targets by front, distance, priority, and z before filtering look-only props", () => {
  const npc = { actor_id: "npc", name: "邻居", space_id: "room", x: 5, y: 4 };
  const { context, state } = setup([
    entity("decor-front", 5, 4), entity("lower", 5, 4, { switchable: {} }),
    entity("upper", 5, 4, { inscribable: {} }, 1), entity("on-player", 4, 4, { portable: { weight: "light" } }),
    entity("side", 4, 5, { container: {} }), entity("distant", 6, 5, { switchable: {} }),
  ], [npc]);
  context.refreshLocalRoamPrompt();
  assert.equal(Array.from(state.playerPrompts, (prompt) => prompt.target_id).join(), "upper,lower,npc,on-player,side");
  assert.equal(state.playerPrompt.target_id, "upper");
  state.snap.entities.find((item) => item.entity_id === "side").traits.container.is_open = true;
  context.refreshLocalRoamPrompt();
  assert.equal(state.playerPrompts.find((prompt) => prompt.target_id === "side").label, "查看箱内「side」");
  state.snap.actors.pop();
  state.snap.entities = [entity("facing", 5, 4), entity("on-player", 4, 4)];
  context.refreshLocalRoamPrompt();
  assert.equal(state.playerPrompts.length, 1);
  assert.equal(state.playerPrompt.target_id, "on-player");
  assert.equal(state.playerPrompt.action, "look");
});

test("Q and wheel cycling update the highlight and selection stays sticky after movement", () => {
  const { context, state, ROAM_POS, calls, modal, key } = setup([
    entity("door", 5, 4, { portal: { target_space_id: "next" } }),
    entity("note", 3, 4, { inscribable: {} }), entity("lamp", 4, 5, { switchable: {} }),
  ]);
  state.snap.spaces.push({ space_id: "next", name: "隔壁" });
  context.refreshLocalRoamPrompt();
  assert.equal(state.playerPrompt.target_id, "door");
  assert.equal(key("q"), true);
  assert.equal(state.playerPrompt.target_id, "note");
  assert.equal(calls.renders, 1);
  ROAM_POS.dir = "down";
  context.refreshLocalRoamPrompt();
  assert.equal(state.playerPrompts[0].target_id, "lamp");
  assert.equal(state.playerPrompt.target_id, "note");
  let wheelPrevented = false;
  context.handleRoamCandidateWheel({ deltaY: -10, preventDefault() { wheelPrevented = true; } });
  assert.equal(wheelPrevented, true);
  assert.equal(state.playerPrompt.target_id, "door");
  context.document.activeElement = { tagName: "INPUT" };
  assert.equal(key("q"), false);
  context.document.activeElement = null;
  modal.classList.remove("hidden");
  assert.equal(key("q"), false);
  assert.equal(context.cycleRoamPrompt(-1), false);
  assert.equal(state.playerPrompt.target_id, "door");
  modal.classList.add("hidden");
  ROAM_POS.gx = 3;
  context.refreshLocalRoamPrompt();
  assert.equal(state.playerPrompt.target_id, "note");
  assert.ok(calls.hud >= 5);
});

test("only roam clicks open the popover, and stacked actionable objects outrank inert scenery", () => {
  const { state, popup, click, key, calls } = setup([
    entity("roof", 1, 1), entity("wall", 2, 2), entity("facade", 3, 3),
    entity("heavy", 4, 5, { portable: { weight: "heavy" } }),
    entity("desk", 5, 4, { surface: {} }),
    entity("lamp", 5, 4, { switchable: { provides_light: true } }),
    entity("letter", 5, 4, { portable: { weight: "light" }, inscribable: {} }, 1),
    entity("upper-decor", 5, 4, {}, 1),
    entity("distant", 10, 4, { activity: { domain: "reading" } }),
  ]);
  const hidden = () => popup.classList.contains("hidden");
  for (const [x, y] of [[0, 0], [1, 1], [2, 2], [3, 3], [4, 5]]) {
    click(x, y);
    assert.equal(hidden(), true);
  }
  click(5, 4, 2);
  assert.equal(hidden(), true);
  click(5, 4);
  assert.equal(hidden(), false);
  assert.deepEqual(popup.children.map((child) => child.textContent), ["letter", "阅读 / 留字修改", "拾取", "查看信息"]);
  assert.equal(popup.style.left, "352px");
  assert.equal(popup.style.top, "162px");
  popup.children[1].onclick();
  assert.equal(hidden(), true);
  assert.equal(calls.interact[0][0].target_id, "letter");
  assert.equal(calls.interact[0][1], "read");
  click(5, 4);
  popup.children[2].onclick();
  assert.equal(calls.pickup[0][0], "pickup");
  assert.equal(calls.pickup[0][1].entity_id, "letter");
  click(10, 4);
  assert.equal(popup.children[1].textContent, "需靠近至 1 格内");
  assert.equal(popup.children[2].disabled, true);
  assert.equal(popup.children[3].disabled, false);
  popup.children[3].onclick();
  assert.equal(calls.info[0][3], false);
  assert.equal(hidden(), true);
  for (const dismiss of [() => click(0, 0), () => key("Escape"), () => key("w")]) {
    click(5, 4);
    dismiss();
    assert.equal(hidden(), true);
  }
  for (const mode of ["play", "build"]) {
    state.uiMode = mode;
    click(5, 4);
    assert.equal(hidden(), true);
  }
});

test("NPC canvas clicks still go to the chat or inspect handler", () => {
  const actor = { actor_id: "npc", name: "邻居", space_id: "room", x: 5, y: 4 };
  const { click, calls, popup } = setup([entity("lamp", 5, 4, { switchable: {} })], [actor]);
  click(5, 4);
  assert.deepEqual(calls.talk, [actor]);
  assert.equal(popup.classList.contains("hidden"), true);
});

test("stage-wrap wheel scrolling stays native while the candidate strip handles its wheel", () => {
  const { context, state } = setup([
    entity("note", 5, 4, { inscribable: {} }), entity("lamp", 4, 5, { switchable: {} }),
  ]);
  const canvas = {};
  let frameWheel, nativePrevented = false;
  context.stageWrap = {
    contains: (target) => target === canvas,
    parentElement: { addEventListener(event, handler) { assert.equal(event, "wheel"); frameWheel = handler; } },
  };
  vm.runInContext(section('    stageWrap.parentElement.addEventListener("wheel"', '\n  }'), context);
  context.refreshLocalRoamPrompt();
  frameWheel({ target: canvas, deltaY: 1, deltaX: 0, preventDefault() { nativePrevented = true; } });
  assert.equal(nativePrevented, false);
  assert.equal(state.playerPrompt.target_id, "note");
  const stripWheel = { deltaY: 1, deltaX: 0, preventDefault() { this.defaultPrevented = true; } };
  context.handleRoamCandidateWheel(stripWheel);
  frameWheel(stripWheel);
  assert.equal(stripWheel.defaultPrevented, true);
  assert.equal(state.playerPrompt.target_id, "lamp");
});

test("reader renders escaped text and sends player-scoped edits with the original entry", async () => {
  const { context, state } = setup([]);
  const own = { actor_id: "player", by: "Former name", text: "<原文>", ts: 7 };
  const other = { actor_id: "npc", by: "旅行者", text: "同名角色的注释", ts: 8 };
  const book = entity("信件", 5, 4, { inscribable: { entries: [own, other] } });
  book.detail = "<正文>";
  let modal, request;
  const edit = { dataset: { noteOp: "edit", noteIndex: "0" } };
  context.el = (id) => ({
    "modal-body": { querySelectorAll: () => modal.body.includes("data-note-op") ? [edit] : [] },
    "roam-note-entry-0": { value: "修改后的正文" },
  })[id];
  context.showModal = (title, body, footer) => {
    state.modalCleanup?.();
    modal = { title, body, footer };
  };
  context.closeModal = () => state.modalCleanup?.();
  context.runAction = (name, payload, apply) => {
    request = { name, payload, apply };
    const entries = [{ ...own, text: payload.text }, other];
    return Promise.resolve({ note_entity: { ...book, traits: { inscribable: { entries } } } });
  };
  context.applyEntityDelta = () => {};
  context.applyPlayerInventory = () => {};
  vm.runInContext(section("function esc(", "function toast(")
    + section("function openRoamReader(", "function openNoteModal("), context);
  context.openRoamReader(book);
  assert.equal(modal.title, "信件");
  assert.match(modal.body, /&lt;正文&gt;/);
  assert.match(modal.body, /&lt;原文&gt;/);
  assert.match(modal.body, /同名角色的注释/);
  assert.equal((modal.body.match(/data-note-op="edit"/g) || []).length, 1);
  await edit.onclick();
  assert.equal(request.name, "player_note");
  assert.equal(request.apply, false);
  assert.equal(request.payload.player_id, "player");
  assert.equal(request.payload.expected_entry, own);
  assert.match(modal.body, /修改后的正文/);

  state.snap.external_overlay = { view_only: true };
  context.openRoamReader(book);
  assert.doesNotMatch(modal.body, /data-note-op|roam-note-new/);
  assert.match(modal.body, /&lt;原文&gt;/);
});
