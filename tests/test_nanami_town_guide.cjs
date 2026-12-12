const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

function townWindow() {
  const nodes = {};
  const document = {
    getElementById(id) { return nodes[id] ||= {addEventListener(){}}; },
    querySelectorAll() { return []; }
  };
  const root = path.join(__dirname, "../web/js/tycoon");
  const state = {view:"world", uiMode:"play"};
  const context = vm.createContext({document, state, esc:String, window:{}});
  for (const file of ["rooms.js","guide.js"]) {
    vm.runInContext(fs.readFileSync(path.join(root,file), "utf8"),context);
  }
  return {nodes, state, ...context.window};
}

test("all four bed cells and fractional entry stay above a sleeping tenant", () => {
  const {TownRooms} = townWindow();
  const bed = {ent:{x:3,y:2,_fixture:{design:"bed"}}, fw:2,fh:2,yBottom:4};
  for (const x of [2.8,3,4,4.2]) {
    for (const y of [1.7,2,3,3.1]) {
      const sleeper={act:{},st:{cx:3,cy:2},yBottom:4.06};
      const mayor={act:{is_player:true},st:{cx:x,cy:y},yBottom:y+1.12};
      TownRooms.layerMayor([bed,sleeper,mayor]);
      assert(mayor.yBottom>sleeper.yBottom);
      assert.equal(sleeper.yBottom,4.06);
    }
  }
  const behind={act:{is_player:true},st:{cx:3,cy:1},yBottom:2.12};
  TownRooms.layerMayor([bed,behind]);
  assert.equal(behind.yBottom,2.12);
  const passing={act:{},st:{cx:3.2,cy:1.3},yBottom:2.42};
  TownRooms.layerMayor([behind,passing]);
  assert(behind.yBottom>passing.yBottom && passing.sharedTile);
});

test("door frames keep terrain, update residents and lights, and reject missing artwork", () => {
  const {TownRooms} = townWindow();
  const street={space_id:"town",tiles:{"0,0":"grass"},buildings:[{interior_space_id:"home"}]};
  const home={space_id:"home",tiles:{"0,0":"tatami"}};
  const lamp={space_id:"town",entity_id:"lamp",sprite:{frames:{}},detail:"private",traces:["old"],
    x:2,y:3,z:0,traits:{switchable:{is_on:false}}};
  const start={space:street,spaces:[street,home],tycoon:{realm_id:"town",revision:1},
    street_view:{layout:"map-a",outdoors:[]},actors:[{actor_id:"old",space_id:"town"}],entities:[lamp]};
  const live={entity_id:"lamp",x:2,y:3,z:0,traits:{switchable:{is_on:true}}};
  const frame={realm_space_id:"town",active_space_id:"home",spaces:[{space_id:"town"},{space_id:"home"}],
    tycoon:{realm_id:"town",revision:2},actors:[{actor_id:"new",space_id:"home"}],
    street_view:{layout:"map-a",outdoors:[live]}, entities:[]};
  const room=TownRooms.hydrate(start,frame);
  assert.equal(room.space.tiles,home.tiles);
  assert.equal(room.spaces[0].tiles,street.tiles);
  assert.equal(room.actors.length,1);
  assert.equal(room.actors[0].actor_id,"new");
  const projection=room.street_view.outdoors[0];
  assert.equal(projection.sprite,lamp.sprite);
  assert.equal(projection.traits.switchable.is_on,true);
  assert.equal(lamp.traits.switchable.is_on,false);
  assert(!("detail" in projection || "traces" in projection));
  assert.equal(TownRooms.cache(room).street,true);
  const exit={...frame,active_space_id:"town",street_view:{layout:"map-a",outdoors:[]},
    entities:[{...live,street_ref:true,detail:"",traces:[]}]};
  const outside=TownRooms.hydrate(room,exit);
  assert.equal(outside.entities[0].sprite,lamp.sprite);
  assert.equal(outside.entities[0].detail,"");
  assert(!("street_ref" in outside.entities[0]));
  assert.equal(TownRooms.hydrate({...room},exit),null); // directly opened with no complete street
  assert.equal(TownRooms.hydrate(start,{...frame,realm_space_id:"neighbor"}),null);
  assert.equal(TownRooms.hydrate(start,{...frame,street_view:{layout:"new-map"}}),null);
  assert.equal(TownRooms.hydrate(start,{...exit,entities:[{street_ref:true,entity_id:"new"}]}),null);
});

test("the next step accounts for manual work, materials on the way, staffing and closure", () => {
  const {TownGuide,state,nodes}=townWindow();
  const d={start:"settlement",player:"mayor",mayor:"build",manual:true,tasks:{},activity:"等待建材",
    project:{key:"cafe",delivered:{wood:0,stone:0},progress:0},beds:2,huts:[],roles:{},
    plans:{cafe:{name:"咖啡馆",wood:6,stone:4,build:1200,work:40}},goods:{wood:"木材",stone:"石料"},
    stock:{wood:2,stone:4},jobs:{build:"施工"}};
  const cafe={level:0,petition:{},opens:9,queue:[],cost:16,price:25};
  const town={realm_id:"town",development:d,plans:{cafe},accounts:{treasury:1300},
    clock:{minute:420,speed:1},residents:{a:{wallet:100},b:{wallet:100}}};
  state.snap={tycoon:town};
  const card=nodes["tg-task"];
  function step(action) {
    TownGuide.update(town,false);
    assert(card.innerHTML.includes('data-tg="'+action+'"'),card.innerHTML);
  }
  state.uiMode="roam";
  step("work/wood");
  assert(card.innerHTML.includes("4 份木材"));
  d.tasks.a={phase:"carry",item:"wood",quantity:4};
  step("auto");
  assert(!card.hidden);
  town.clock.speed=0;
  step("speed/3");
  d.mayor="";
  step("work/build");
  assert(card.hidden);
  state.uiMode="play";
  d.project={};
  cafe.level=1;
  d.roles={a:"wood",b:"stone"};
  step("menu/staff");
  d.beds=3;
  step("menu/hire");
  delete d.roles.a;
  step("menu/cafe");
  cafe.worker="a";
  town.clock.minute=900;
  step("speed/3");
  assert(card.innerHTML.includes("明早"));
  cafe.served=1;
  step("report");
  TownGuide.leave();
  assert(card.hidden);
});

test("five starting plans recommend feasible work, follow shortages and retain the chosen route", () => {
  const {TownGuide} = townWindow();
  const cafe={level:0,petition:{},opens:9,queue:[],cost:16,price:25};
  const arcade={...cafe,opens:15,name:"游戏厅",price:20,cost:13};
  const d={start:"settlement",player:"m",mayor:"",manual:false,tasks:{},project:{},beds:8,huts:[],roles:{},
    built:{},stock:{wood:20,stone:16,grain:6,meal:0},sold:[],orders:0,meals:0,goal:{meal:12},
    goods:{wood:"木材",stone:"石料",grain:"小麦",meal:"热饭"},export:"wood",
    contracts:{wood:[4,100],stone:[4,120],grain:[6,250],meal:[6,400]},
    plans:{cafe:{name:"咖啡馆",wood:6,stone:4,build:1200,work:40},arcade:{name:"游戏厅",wood:8,stone:6,build:1500,work:45},
      kitchen:{name:"食堂",wood:6,stone:4,build:420},hut:{name:"木屋",wood:6,stone:2,build:240},
      farm:{name:"农舍",wood:4,stone:2,build:300},market:{name:"贸易站",wood:8,stone:4,build:480}},
    council:{priority:"",first:{}}};
  const town={development:d,plans:{cafe,arcade},accounts:{treasury:4400},
    clock:{minute:360,speed:0},residents:{a:{wallet:100},b:{wallet:100}}};
  const step=()=>TownGuide.task(town,false);
  assert.equal(step().cmd,"meeting");
  for(const key of ["cafe","arcade","kitchen","hut"]){
    d.council.priority=key;
    assert.equal(step().cmd,"site/"+key);
  }
  d.council.priority="trade";
  assert.equal(step().cmd,"work/trade");
  d.orders=1;
  assert.equal(step().cmd,"site/market");
  d.council.priority="arcade";
  d.stock.wood=4;
  assert.equal(step().cmd,"work/wood");
  d.stock.wood=20;
  arcade.level=1;
  assert.equal(step().cmd,"menu/arcade");
  arcade.worker="b";
  assert.match(step().text,/15:00/);
  arcade.served=1;
  assert.equal(step().cmd,"report");
  d.council.priority="hut";
  d.huts=["hut1"];
  assert.equal(step().cmd,"menu/hire");
  d.council.priority="kitchen";
  d.built.kitchen={};
  assert.equal(step().extra[1],"cook");
  d.stock.grain=1;
  assert.equal(step().cmd,"site/farm");
  d.built.farm={};
  assert.equal(step().cmd,"work/farm");
  d.meals=1;
  assert.equal(step().cmd,"report");
});

test("town theme survives 8x, events and dusk, never opens an audio device before a gesture", () => {
  const data=new Map();
  const localStorage={getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v)};
  const document={hidden:false,getElementById:()=>null};
  const window={state:{soundEnabled:false}};
  let devices=0;
  window.AudioContext=class{constructor(){devices++;}};
  const context=vm.createContext({window,document,localStorage,clearTimeout,setTimeout,performance});
  vm.runInContext(fs.readFileSync(path.join(__dirname,"../web/js/tycoon/audio.js"),"utf8"),context);
  const a=window.TownAudio;
  const info={realm_id:"t",mode:"town",clock:{minute:0,speed:8},outings:{current:""}};
  for(const [minute,part] of [[0,"night"],[359,"night"],[360,"morning"],[539,"morning"],[540,"day"],
                              [899,"day"],[900,"afternoon"],[1080,"dusk"],[1259,"dusk"],[1260,"night"]]){
    info.clock.minute=minute;
    a.sync(info);
    assert.equal(a.dayPart(minute),part);
    assert.equal(a.settings().target,"willow");
  }
  info.outings.current="fair";
  info.clock.minute=1440+540;
  a.sync(info);
  assert.equal(a.settings().target,"willow");
  info.outings.current="";
  info.arts={programme:{kind:"concert",started:true,minutes:1}};
  info.clock.minute=1440+1140;
  a.sync(info);
  assert.equal(a.settings().target,"willow");
  a.set({volume:8,effects:-1});
  assert.equal(a.settings().volume,1);
  assert.equal(a.settings().effects,0);
  assert.equal(devices,0);
  a.leave();
  assert.equal(a.settings().target,"");
  const mp3=fs.readFileSync(path.join(__dirname,"../web/assets/town/willow.mp3"));
  assert.ok(mp3.length>100000);
  assert.ok(mp3[0]===255||mp3.toString("ascii",0,3)==="ID3");
});
