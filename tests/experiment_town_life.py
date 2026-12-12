"""Headless Edge walkthrough of the real riverbank UI against an isolated plugin."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.parse import unquote, urlparse

from _shinsekai import WORLD_CODE
from plugins.nanami_world.plugin import NanamiWorldPlugin
from sdk.register import PluginCapabilityRegistry


def run(plugin, registry, browser, cfg):
    actions = {a.id: a.run for page in registry.frontend_config_contributions
               if page.page_id == "world_canvas" for a in page.actions}
    engine = plugin._engine
    web = (WORLD_CODE / "web").resolve()
    errors = []
    if cfg.installed:
        # Isolated, read-only source packs. Do not write screenshots of them.
        cfg.menu, cfg.out = True, None
        for row in cfg.rows:
            imported = actions["import_actor"](dict(name=row["name"],host_character=row["name"],
                space_id="room_default",use_llm=False,use_web=False,map_style="portrait",sprite_mode="host_pack"))
            assert imported.get("ok")
    options = {"living": True, "seed": cfg.seed, "start": cfg.start, "mode": "town", "story": True,
               "companion": "local" if cfg.start == "wilderness" and not cfg.solo else ""}
    rid = "" if cfg.menu else engine.create_tycoon("浅湾镇", **options)["realm_id"]

    def route(request):
        url = urlparse(request.request.url)
        path = unquote(url.path).lstrip("/")
        if url.hostname == "localhost" and "/actions/" in path:
            key = path.rsplit("/", 1)[-1]
            values = request.request.post_data_json["values"]
            result = actions[key](values)
            if not result["ok"]:
                errors.append([key, result.get("error")])
            request.fulfill(json={"result": result})
            return
        asset = (web / path).resolve()
        if url.hostname == "localhost" and asset.is_relative_to(web) and asset.is_file():
            request.fulfill(path=asset)
        else:
            request.fulfill(status=404, body="")

    page = browser.new_page(viewport={"width": cfg.width, "height": cfg.height})
    page.set_default_timeout(7000)
    page.route("**/*", route)

    def error(err):
        if len(errors) < 5:
            print("PAGE ERROR", err.stack, flush=True)
        errors.append(str(err))
    page.on("pageerror", error)
    page.on("console", lambda m: errors.append(m.text[:180]) if m.type=="error" and "rafTick" in m.text else None)

    def verify_ground():
        """Check partial repaints against an independent full render in this browser."""
        comparison = page.evaluate("""()=>{
            const cache=state.terrainCache, layer=cache.ground;
            if (!layer) throw Error("Missing valley ground");
            const {width:w,height:h}=layer.canvas;
            const fresh=WillowArt.street(null,cache.space,state.snap.palette,layer.key,
                cache.geometryKey,w,h,spaceTopPad(cache.space));
            const pixels=canvas=>new Uint32Array(canvas.getContext('2d').getImageData(0,0,w,h).data.buffer);
            const actual=pixels(layer.canvas),expected=pixels(fresh.canvas);
            const box=[w,h,0,0];
            let count=0;
            for(let i=0;i<actual.length;i++){
                if(actual[i]===expected[i])continue;
                const x=i%w,y=Math.floor(i/w);
                count++;
                box[0]=Math.min(box[0],x);box[1]=Math.min(box[1],y);
                box[2]=Math.max(box[2],x);box[3]=Math.max(box[3],y);
            }
            const rows=(l,k)=>JSON.stringify(Array.from({length:cache.space.height},(_,y)=>l.ambientArt[k][y]||[]));
            return {pixels:count,box:count?box:[],grass:rows(layer,'grass')===rows(fresh,'grass'),
                    water:rows(layer,'rows')===rows(fresh,'rows')};
        }""")
        assert not comparison["pixels"] and comparison["grass"] and comparison["water"], comparison
        print("Ground matches full render.", flush=True)

    def shot(name):
        page.wait_for_timeout(320)
        if cfg.ground and name in ("hut", "moved", "proceeds", "flower", "return"):
            verify_ground()
        if cfg.out:
            cfg.out.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=cfg.out / (name + ".png"), animations="disabled")
        if cfg.installed:
            print("role pack UI:", name, flush=True)
            return
        print(name, page.evaluate("""()=>[state.uiMode, state.zoom, state.snap?.space?.name, CafeUI.current()?.clock,
             document.querySelector("#willow-bend .prompt")?.innerText]"""), flush=True)

    def click(action):
        page.locator(f'#willow-bend [data-life="{action}"]:visible').first.click()
    try:
        if cfg.menu:
            page.goto("http://localhost/world.html")
            page.click("#btn-mm-town")
            assert page.input_value("#cf-start") == "wilderness"
            assert not page.is_checked("#cf-legacy")
            page.select_option("#cf-start", cfg.start)
            if cfg.solo:
                page.select_option("#cf-companion", "")
            elif cfg.installed and cfg.start=="wilderness":
                assert page.input_value("#cf-companion").startswith("actor-")
                page.wait_for_function("()=>document.querySelector('#tg-intro .signature img')?.naturalWidth>0")
                ids=page.locator("#cf-companion option").evaluate_all("ls=>ls.map(x=>x.value).filter(x=>x.startsWith('actor-'))")
                assert len(ids)==len(cfg.rows)
                for chosen in ids:
                    page.select_option("#cf-companion", chosen)
                    page.wait_for_function("()=>document.querySelector('#tg-intro .signature img')?.naturalHeight>0")
            elif cfg.start == "wilderness":
                assert page.input_value("#cf-companion") == "local"
            shot("new")
            page.get_by_text("创建并进入", exact=True).last.click()
        else:
            page.goto("http://localhost/world.html?view=world&space_id=" + rid)
        page.wait_for_function("()=>window.CafeUI?.current()?.village")
        rid = page.evaluate("()=>CafeUI.current().realm_id")
        page.wait_for_timeout(550)
        shot("start")
        if cfg.album:
            page.evaluate("()=>CafeUI.command('speed',{speed:0})")
            if cfg.start=="wilderness":
                page.evaluate("()=>CafeUI.command('camp',{choice:'soup',self_work:false})")
            for name,minute in (("sundown",1085),("night",1200),("summer",7*1440+890),
                                ("autumn",14*1440+890),("winter",21*1440+890)):
                with engine._lock:
                    current=engine.tycoon_status(rid)["clock"]["minute"]
                    assert current<minute
                    engine._advance_tycoon_locked(rid,minute-current)
                page.evaluate("()=>runAction('get_world_snapshot',{space_id:state.windowSpaceId,street_only:true})")
                page.wait_for_function("n=>CafeUI.current().clock.minute===n",arg=minute)
                if page.is_visible("#willow-bend .dialogue"):
                    click("close")
                shot(name)
                if cfg.start=="wilderness" and name=="sundown":
                    click("fireside")
                    shot("evening")
                    click("promise:yes")
                    page.wait_for_function("()=>CafeUI.current().village.camp.sunset.answer.length>0")
            assert not errors, errors[:4]
            return
        if cfg.start == "wilderness":
            page.wait_for_function("()=>ROAM_POS.active && !roamSpawnInFlight")
            page.keyboard.press("e")
            page.wait_for_selector("#willow-bend .dialogue:visible")
            if cfg.installed and not cfg.solo:
                page.wait_for_function("()=>document.querySelector('#willow-bend .dialogue img.face')?.naturalWidth>0")
                info=engine.tycoon_status(rid)
                assert "actor-"+info["residents"][info["village"]["friend"]]["source_actor_id"] == chosen
            shot("talk")
            if cfg.first:
                assert not errors, errors[:4]
                return
            page.wait_for_function("()=>CafeUI.current().clock.reading")
            frozen = engine.tycoon_status(rid)["clock"]["minute"]
            page.wait_for_timeout(1200)
            assert frozen == engine.tycoon_status(rid)["clock"]["minute"]
            if cfg.soup:
                if not cfg.solo:
                    click("self:me")
                click("camp:soup")
                page.wait_for_function("()=>CafeUI.current().village.camp.task.manual && !TownLife.reading()")
                shot("manual")
                direction = "a" if page.evaluate("()=>CafeUI.current().village.camp.points.fire[0]<64") else "d"
                page.keyboard.down(direction)
                page.wait_for_function("()=>Math.abs(CafeUI.current().village.camp.points.fire[0]-ROAM_POS.gx)<=1")
                page.keyboard.up(direction)
                page.wait_for_function("()=>!state._roamSyncBusy && !ROAM_POS.moving")
                shot("fire")
                page.keyboard.press("e")
                page.wait_for_function("()=>CafeUI.current().village.assisted>0")
                page.wait_for_function("()=>!CafeUI.current().village.camp.seed", timeout=16000)
                shot("soup")
                assert not errors, errors[:5]
                return
            click("camp:sow")
            page.wait_for_function("()=>CafeUI.current().village.camp.task.key==='sow'")
            shot("sowing")
            click("speed")
            click("rate:8")
            page.wait_for_function("()=>CafeUI.current().village.camp.plot==='sown'", timeout=16000)
            shot("sown")
        click("open:today")
        shot("book")
        for key in ("build", "work", "people", "money"):
            click("open:" + key)
            shot(key)
        if cfg.market:
            # All town decisions (including time skips) go through the same UI as a player.
            assert cfg.start == "settlement"
            click("open:people")
            click("focus:food")
            page.wait_for_function("()=>CafeUI.current().village.focus==='food'")

            def tomorrow():
                old = engine.tycoon_status(rid)["today"]["day"]
                click("open:today")
                click("morning")
                page.wait_for_function("d=>CafeUI.current().today.day===d+1 && TownLife.reading()",
                                       arg=old, timeout=35000)
                page.wait_for_selector("#willow-bend .book")
                return engine.tycoon_status(rid)

            for key in ("farm", "mill", "bakery"):
                click("open:build")
                click("category:food")
                click("open:build:" + key)
                if key == "bakery":
                    shot("partnership")
                click(("offer:" if key=="bakery" else "site:") + key)
                page.wait_for_function("()=>ValleyPlan.active() && CafeUI.current().clock.reading")
                page.click('[data-vp="ok"]')
                page.wait_for_function("()=>!ValleyPlan.active() && !TownLife.reading()")
                page.keyboard.press("j")
                info = tomorrow()
                assert key in info["development"]["built"], key
                assert not any(row.get("level") for row in info["plans"].values())
            click("open:money")
            click("history")
            page.wait_for_selector("#tj-day")
            shot("invite")
            page.click("[data-outing=fair]")
            page.wait_for_function("()=>CafeUI.current().outings.plan?.event==='fair'")
            page.wait_for_selector("[data-outing='']")
            shot("fair")
            page.click("#modal-close")
            page.keyboard.press("j")
            assert tomorrow()["outings"]["current"]=="fair"
            page.keyboard.press("Escape")
            page.wait_for_function("()=>!CafeUI.current().clock.reading")
            page.evaluate("()=>ValleyPlan.view('business',{x:64,y:48})")
            click("speed")
            click("rate:8")
            page.wait_for_function("()=>Object.keys(CafeUI.current().outings.visitors).length>0", timeout=65000)
            shot("guests")
            page.wait_for_function("()=>CafeUI.current().today.tourism.served>=3", timeout=55000)
            page.keyboard.press("j")
            click("open:money")
            shot("proceeds")
            latest = engine.tycoon_status(rid)
            firm = latest["village"]["firms"]["bakery"]
            assert latest["today"]["tourism"]["income"]==18
            assert firm["sales"]>=18 and firm["tax"]>=3 and firm["owner_income"]>0
            assert "累计税收" in page.inner_text("#willow-bend .book")
            click("report")
            page.wait_for_selector("#tn-ledger li")
            shot("transactions")
            page.click("#modal-close")
            print("OPEN DAY",latest["today"]["tourism"],firm["sales"],firm["tax"],firm["owner_income"])
            assert not errors, errors[:4]
            return
        if cfg.panels:
            assert cfg.start in ("settlement","grown")
            click("open:build")
            click("open:build:park")
            click("garden:south")
            assert page.locator("#willow-bend .tabs .exit").is_visible()
            shot("park")
            click("park:south:buy")
            page.wait_for_function("()=>!TownLife.reading()&&CafeUI.current().village.park?.side==='south'")
            assert engine.tycoon_status(rid)["today"]["construction"] == 236
            shot("flower")
            page.keyboard.press("j")
            click("open:people")
            for enabled in ("false", "true"):
                click("rule:exports")
                page.wait_for_function("""on=>document.querySelector('[data-life="rule:exports"]')
                                       ?.getAttribute('aria-pressed')===on""", arg=enabled)
                assert engine.tycoon_status(rid)["village"]["exports"] == (enabled == "true")
            click("manage:hire")
            page.wait_for_selector("#tn-letter strong")
            assert page.input_value("#tm-job") == "auto"
            page.wait_for_function("()=>CafeUI.current().clock.reading")
            shot("hire")
            page.click('#tm-hire button[data-op="recruit"]')
            page.wait_for_function("()=>Object.keys(CafeUI.current().residents).length===5")
            page.wait_for_selector("#tm-living .tm-tenant:nth-child(5)")
            shot("housing")
            page.locator("#tm-living [data-op=profile]").last.click()
            page.wait_for_selector("#tr-sheet")
            page.click("[data-say='你有什么心愿？']")
            page.wait_for_function("()=>document.querySelector('#tr-reply').innerText.length>3")
            shot("profile")
            page.click("#modal-close")
            for k,outer in [("history","#tj-page"),("manage:arts","#tf-main"),("report","#tn-ledger li")]:
                page.keyboard.press("j")
                click("open:money")
                click(k)
                page.wait_for_selector(outer)
                shot(k.split(":")[-1])
                if k=="history":
                    page.click("[data-journal=chapter]")
                    shot("chapter")
                if k=="report":
                    entries = page.inner_text("#tn-ledger")
                    assert "带入积蓄" in entries and "街角公园" in entries
                    assert "236 G" in entries
                page.click("#modal-close")
            assert not errors, errors[:4]
            return
        if cfg.extended:
            click("open:people")
            friend = page.evaluate("()=>CafeUI.current().village.friend || Object.keys(CafeUI.current().residents)[0]")
            if friend:
                click("speak:" + friend)
                click("ask")
                page.fill(".dialogue .ask input[type=text]", "你还记得那天吗？")
                page.keyboard.press("Enter")
                page.wait_for_function("()=>document.querySelector('.ask input').value===''")
                shot("offline")
                if cfg.start == "wilderness":
                    assert "留种" in page.inner_text(".dialogue .line")
                page.keyboard.press("Escape")
                page.wait_for_function("()=>!CafeUI.current().clock.reading")
                page.keyboard.press("j")
            else:
                click("open:today")
            click("morning")
            page.wait_for_function("()=>CafeUI.current().today.day>=2", timeout=25000)
            shot("morning")
            if cfg.start == "wilderness":
                click("tend")
                click("do:" + friend if friend else "do")
                if not friend:
                    page.keyboard.press("j")
                    click("handover")
                page.wait_for_function("()=>CafeUI.current().village.camp.plot==='watered'", timeout=25000)
                shot("watered")
                if page.is_visible(".dialogue"):
                    click("open:today")
                else:
                    page.keyboard.press("j")
            click("open:build")
            click("category:home")
            click("site:hut")
            page.wait_for_function("()=>ValleyPlan.active()&&CafeUI.current().clock.reading")
            shot("lot")
            if cfg.start == "settlement" and cfg.seed == 42 and not cfg.menu:
                for _ in range(2):
                    page.click('[data-vp="find"]')
                    assert page.is_enabled('[data-vp="ok"]')
                page.keyboard.press("r")
                page.click('[data-vp="find"]')
                assert page.is_enabled('[data-vp="ok"]')
                for _ in range(3):
                    page.keyboard.press("r")
                page.evaluate("()=>ValleyPlan.view('business',{x:50,y:53})")
                page.wait_for_timeout(400)
                def cell(x, y):
                    return page.evaluate("""args=>{
                      const [x,y]=args, c=el('world-canvas'),b=c.getBoundingClientRect();
                      return [b.left+(x+.5)*TILE*b.width/c.width,
                       b.top+(tileTopY(state.snap.space,x,y)+spaceTopPad(state.snap.space)+TILE/2)*b.height/c.height]
                    }""", [x, y])
                page.mouse.click(*cell(50,53))
                shot("north")
                assert page.is_enabled('[data-vp="ok"]')
                assert page.is_visible('[data-vp="spur"]')
                page.click('[data-vp="spur"]')
                assert "243" in page.inner_text('[data-vp="ok"]')
                page.click('[data-vp="spur"]')
                assert "240" in page.inner_text('[data-vp="ok"]')
            page.click('[data-vp="ok"]')
            page.wait_for_function("()=>!ValleyPlan.active() && !CafeUI.current().clock.reading")
            shot("site")
            click("speed")
            click("rate:8")
            page.wait_for_function("()=>CafeUI.current().development.huts.length>0", timeout=80000)
            shot("hut")
            if cfg.start == "settlement" and cfg.seed == 42 and not cfg.menu:
                page.mouse.click(*cell(48,54))
                page.click('[data-vp="move"]',timeout=3000)
                page.wait_for_function("()=>ValleyPlan.active()&&CafeUI.current().clock.reading")
                assert page.is_enabled('[data-vp="ok"]')
                assert not page.is_visible('[data-vp="rotate"]')
                shot("moving")
                page.click('[data-vp="ok"]')
                page.wait_for_function("""()=>!ValleyPlan.active() && state.snap.space.buildings.some(
                  b=>b.interior_space_id.endsWith('_hut1')&&(b.x!==47||b.y!==50))""")
                shot("moved")
                page.keyboard.press("j")
                click("open:build")
                click("category:home")
                click("site:hut")
                assert page.is_enabled('[data-vp="ok"]')
                shot("second-hut")
                page.click('[data-vp="cancel"]')
                page.evaluate("""()=>{
                  const b=state.snap.space.buildings.find(b=>b.interior_space_id.endsWith('_hut1'));
                  ValleyPlan.view('business',{x:b.x+3,y:b.y+3})
                }""")
            page.click("#tm-pins [data-site^=hut]")
            page.wait_for_selector("#willow-bend .book")
            page.keyboard.press("Escape")
            click("mode")
            page.wait_for_function("()=>state.uiMode==='roam' && ROAM_POS.active")
            shot("return")
        assert not errors, errors[:5]
    except Exception:
        print("ERRORS", errors[:5], flush=True)
        print(page.evaluate("""()=>[TownLife.reading(),state.uiMode,ROAM_POS.x, ROAM_POS.y,
          keysHeld,state._roamSyncBusy,CafeUI.current()?.village?.camp?.task]"""))
        shot("problem")
        raise
    finally:
        page.close()


def main():
    from playwright.sync_api import sync_playwright
    args = argparse.ArgumentParser()
    args.add_argument("--out", type=Path)
    args.add_argument("--width", type=int, default=1024)
    args.add_argument("--height", type=int, default=600)
    args.add_argument("--start", default="wilderness")
    args.add_argument("--solo", action="store_true")
    args.add_argument("--chat", action="store_true")
    args.add_argument("--first", action="store_true")
    args.add_argument("--menu", action="store_true")
    args.add_argument("--installed", action="store_true")
    args.add_argument("--album", action="store_true")
    args.add_argument("--panels", action="store_true")
    args.add_argument("--ground", action="store_true", help="Compare street paint and ambient effects with a full redraw.")
    args.add_argument("--market", action="store_true", help="Start a private bakery, invite guests and inspect the tax ledger (settlement).")
    args.add_argument("--extended", action="store_true")
    args.add_argument("--soup", action="store_true")
    args.add_argument("--seed", type=int, default=42)
    cfg = args.parse_args()
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        registry = PluginCapabilityRegistry()
        plugin = NanamiWorldPlugin()
        registry.set_settings_ui_plugin_context(plugin.plugin_id, plugin.plugin_version)
        data=Path(temp) / "data"
        data.mkdir()
        if cfg.installed:
            from experiment_tycoon_characters import fixture, sample
            cfg.rows=sample(True)
            assert cfg.rows
            fixture(data,cfg.rows,True)
        plugin.initialize(registry, WORLD_CODE, SimpleNamespace(project_data_dir=data))
        try:
            if cfg.chat:
                plugin._on_init_chat(SimpleNamespace(character_names=["晨星"]))
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                run(plugin, registry, browser, cfg)
            finally:
                browser.close()
        finally:
            plugin.shutdown()


if __name__ == "__main__":
    main()
