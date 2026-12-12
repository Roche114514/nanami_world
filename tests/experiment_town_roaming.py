"""Isolated Edge + registered SDK actions. WASD/E/Q in the camp and a test role."""
import argparse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import unquote, urlparse

from playwright.sync_api import sync_playwright

from experiment_tycoon_characters import WORLD_CODE, directory, fixture, runtime, sample
from plugins.nanami_world.tycoon.state import validate


def playback(plugin, call, browser, cfg, card):
    engine = plugin._engine
    companion = "local"
    if not cfg.local:
        actor = call("import_actor",name=card["name"],host_character=card["name"],use_llm=False,use_web=False,
                     space_id="room_default",map_style="portrait",sprite_mode="host_pack")["actor"]
        companion = "actor-"+actor["actor_id"]
    info = call("tycoon_create",name="岸边镇",mode="town",seed=cfg.seed,start="wilderness",
                living=True,story=True,companion=companion)["tycoon"]
    rid, friend = info["realm_id"], info["village"]["friend"]
    sid, pid = rid+"_home", engine.player_actor_id(rid)
    call("tycoon_clock",operation="speed",speed=0,realm_id=rid,expected_revision=info["revision"],command_id="pause")
    world = (WORLD_CODE/"web").resolve()
    page = browser.new_page(viewport=dict(width=cfg.width,height=cfg.height))
    page.set_default_timeout(8500)
    errors, interactions = [], []
    page.on("pageerror",lambda er: errors.append(str(er)))
    page.on("console",lambda msg: errors.append(msg.text[:240]) if msg.type=="error" and "rafTick" in msg.text else None)

    def route(req):
        url = urlparse(req.request.url)
        path = unquote(url.path).lstrip("/")
        if url.hostname=="localhost" and "/actions/" in path:
            op = path.rsplit("/",1)[-1]
            try:
                v = call(op,**req.request.post_data_json["values"])
            except Exception as er:
                errors.append((op,str(er)))
                req.abort()
                return
            if op=="player_interact":
                interactions.append(v["interaction"])
            req.fulfill(json={"result":v})
            return
        f = (world/path).resolve()
        if url.hostname=="localhost" and f.is_relative_to(world) and f.is_file():
            req.fulfill(path=f)
        else:
            req.fulfill(status=404,body="")

    page.route("**/*",route)
    wait, js, press = page.wait_for_function,page.evaluate,page.keyboard.press

    def shot(label):
        page.wait_for_timeout(275)
        if cfg.out:
            cfg.out.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=cfg.out/(label+".png"))
        print(label,js("""()=>[ROAM_POS.gx,ROAM_POS.gy,CafeUI.current().clock.minute,
              document.querySelector("#willow-bend .prompt")?.innerText.replaceAll("\\n"," "),
              state.playerPrompt?.use||state.playerPrompt?.action]"""),flush=True)
        assert not errors,errors
        assert not js("""()=>[...document.querySelectorAll('#willow-bend .dialogue:not([hidden]), #modal-mask:not(.hidden) #modal-card')]
           .some(n=>{const b=n.getBoundingClientRect();return b.x < -1||b.right>innerWidth+1||b.bottom>innerHeight+1})"""),label

    def click(key):
        page.locator(f'#willow-bend [data-life="{key}"]:visible').first.click()

    def walk(key,ms):
        page.keyboard.down(key)
        page.wait_for_timeout(ms)
        page.keyboard.up(key)
        wait("()=>!ROAM_POS.moving&&!state._roamSyncBusy")
        page.wait_for_timeout(120)

    def at(x,y):
        # Stage the start of an independent test route. Only the real keyboard
        # crosses the tent threshold, hits furniture or activates an object.
        engine.place_actor(pid,rid,x,y)
        page.goto("http://localhost/world.html?view=world&space_id="+rid)
        wait("()=>ROAM_POS.active&&CafeUI.current()?.village")
        wait("p=>ROAM_POS.gx===p[0]&&ROAM_POS.gy===p[1]",arg=[x,y])
        page.wait_for_timeout(400)

    def target(verb):
        wait("v=>[state.playerPrompt?.action,state.playerPrompt?.use,state.playerPrompt?.kind].includes(v)",arg=verb)

    def ready():
        wait("()=>!TownLife.reading()&&!state._roamSyncBusy&&!CafeUI.current().clock.reading&&document.querySelector('#modal-mask').classList.contains('hidden')")

    def enter():
        press("e")
        wait("sid=>ROAM_POS.sid===sid&&state.windowSpaceId===sid",arg=sid)
        wait("()=>TownRooms.project(state.snap).roomLayers.length===1")
        ready()

    def verify_blocks():
        assert js("""()=>state.snap.street_view.roam.blocks.every(([x,y])=>
                      !isCellWalkableLocal(x,y,state.playerId))""")

    def check_woods():
        # An isolated wildwood tile has a crown wider and taller than the
        # tile. A grass repaint after the crown used to erase all these pixels.
        visible = js("""()=>{
          const sp={...state.snap.space,width:12,height:10,buildings:[],tiles:{},
            stairs:{},elevations:{},valley_seed:42};
          for(let y=0;y<10;y++)for(let x=0;x<12;x++)sp.tiles[x+","+y]="grass";
          const draw=(forest)=>{
            sp.tiles["5,5"]=forest?"wildwood":"grass";
            const cv=document.createElement("canvas");
            cv.width=192;cv.height=160;
            const ctx=cv.getContext("2d");
            ctx.scale(1/3,1/3);
            ValleyArt.landscape(ctx,sp,TILE,{x0:0,y0:0,x1:12,y1:10},WillowArt.ground);
            return new Uint32Array(ctx.getImageData(0,0,192,160).data.buffer);
          };
          const withTree=draw(true), lawn=draw(false);
          let crown=0;
          for(let y=56;y<80;y++)for(let x=68;x<108;x++){
            const i=y*192+x;
            if(withTree[i]!==lawn[i])crown++;
          }
          return crown;
        }""")
        assert visible>50,visible
        print("Visible canopy above the forest tile",visible,flush=True)

    def check_companion():
        points = info["village"]["camp"]["points"]
        at(*points["mayor"])
        press("e")
        page.wait_for_selector('[data-life="camp:sow"]')
        assert page.inner_text(".dialogue .line")==info["residents"][friend]["lines"]["story"]
        shot("overture")
        click("ask")
        page.fill(".ask input[type=text]","你好")
        press("Enter")
        wait("()=>document.querySelector('.ask input').value===''")
        assert "搭档" in page.inner_text(".dialogue .line")
        shot("voice")
        switch = page.get_by_role("switch",name="使用大模型")
        def saved(enabled):
            wait("""on=>{const t=document.querySelector('.ask [role=switch]');
                return t&&!t.disabled&&t.checked===on&&CafeUI.current().village.dialogue_model===on}""",arg=enabled)
        def message():
            page.fill(".ask input[type=text]","你好")
            press("Enter")
            wait("()=>document.querySelector('.ask input').value===''")
        saved(False)
        with patch("plugins.nanami_world.text_compiler._ask_llm_json") as adapter:
            adapter.return_value = {"reply":"我在河边等你。"}
            switch.check()
            saved(True)
            shot("model-on")
            message()
            saved(True)
            assert "我在河边等你" in page.inner_text(".dialogue .line")
            click("quick:最近过得怎么样？")
            wait("()=>document.querySelector('.ask [role=switch]')?.disabled===false")
            saved(True)
            assert adapter.call_count==2
            press("Escape")
            ready()
            at(*points["mayor"])
            press("e")
            click("ask")
            saved(True)
            adapter.side_effect = TimeoutError
            message()
            saved(True)
            assert "本地回复" in page.inner_text("#town-model-tip")
            switch.uncheck()
            saved(False)
            message()
            saved(False)
            assert adapter.call_count==3
            assert "搭档" in page.inner_text(".dialogue .line")
            shot("model-off")
        press("Escape")
        ready()
        press("j")
        click("open:people")
        click("profile:"+friend)
        page.click(".tr-voice summary")
        page.select_option("#tr-tone",label="礼貌")
        page.fill("#tr-first","在下")
        page.fill("#tr-address","阁下")
        shot("register")
        page.locator("#modal-foot .primary").click()
        wait("id=>CafeUI.current().residents[id].speech.address==='阁下'",arg=friend)
        page.wait_for_selector("#tr-question")
        page.fill("#tr-question","你好")
        press("Enter")
        wait("()=>document.querySelector('#tr-reply')?.textContent.includes('阁下')")
        page.click("#modal-close")
        ready()
    try:
        home = engine._world["spaces"][rid]["buildings"][0]
        if not cfg.local:
            check_companion()
        at(home["door_x"],home["door_y"]+1)
        if cfg.zoom:
            js("k=>setZoom(k)",cfg.zoom)
        walk("w",240)
        target("portal")
        verify_blocks()
        assert js("()=>!TownRooms.project(state.snap).roomLayers.length")
        zoom = js("()=>state.zoom")
        shot("threshold")
        check_woods()
        enter()
        verify_blocks()
        shot("interior")
        if not cfg.zoom:
            assert js("()=>state.zoom")>zoom
        bed = next(e for e in engine._world["entities"].values() if e["space_id"]==sid and e["name"]=="镇长行军床")
        side, other = ("d","a") if bed["x"] else ("a","d")
        walk("w",650)
        walk(side,430)
        target("sleep")
        assert js("()=>ROAM_POS.gx===2&&ROAM_POS.gy===0")
        assert js("()=>state.playerPrompt.target_id")==bed["entity_id"]
        shot("bed")
        press("e")
        page.wait_for_selector('[data-life="repose:dawn"]')
        shot("sleep-choice")
        press("Escape")
        ready()
        assert js("()=>CafeUI.current().clock.minute")==1000
        press("q")
        target("private")
        press("e")
        wait("()=>!state._roamSyncBusy")
        shot("private")
        assert interactions[-1]["target"]["use"]=="private"
        press("q")
        target("sleep")
        press("e")
        page.wait_for_selector('[data-life="repose:dawn"]')
        press("e")
        page.wait_for_selector("#willow-bend .resting:visible")
        shot("night")
        ready()
        assert js("()=>CafeUI.current().clock.minute")==1800
        shot("morning")
        press("e")
        page.wait_for_selector('[data-life="repose:hour"]')
        press("ArrowRight")
        assert js("()=>document.activeElement.dataset.life")=="repose:hour"
        press("Enter")
        wait("()=>CafeUI.current().clock.minute===1860")
        ready()
        walk("s",780)
        walk(side,520)
        target("turn_off")
        press("e")
        target("turn_on")
        shot("lamp")
        press("e")
        target("turn_off")
        walk(other,850)
        target("open")
        press("e")
        page.wait_for_selector("#inv-chest")
        shot("drawer")
        press("Escape")
        ready()
        walk("s",380)
        walk(other,300)
        target("interact")
        press("e")
        wait("()=>state.snap.entities.some(e=>e.blueprint_id==='default_plant'&&e.traits.activity.progress===1)")
        shot("plant")
        walk(side,380)
        target("portal")
        press("e")
        wait("r=>ROAM_POS.sid===r&&state.windowSpaceId===r",arg=rid)
        ready()
        shot("street")
        assert abs(js("()=>state.zoom")-zoom)<.002
        assert js("()=>!TownRooms.project(state.snap).roomLayers.length")
        def outdoor(key):
            obj = js("k=>state.snap.street_view.roam.spots.find(o=>o.use===k)",key)
            at(obj["x"],obj["y"]+1)
            walk("w",230)
            target(key)
            press("e")

        outdoor("boxes")
        click("local:book")
        page.wait_for_selector("#inv-pack .has-item")
        shot("bag")
        page.locator("#inv-actions button").first.click()
        page.wait_for_selector("#roam-note-new")
        assert "麦苗" in page.inner_text("#modal-body")
        page.fill("#roam-note-new","今天打算去井边。")
        page.locator("#modal-foot .primary").click()
        page.wait_for_selector("#roam-note-entry-1")
        shot("note")
        page.click("#modal-close")
        ready()
        outdoor("well")
        click("local:bucket")
        wait("()=>CafeUI.current().village.camp.bucket")
        ready()
        outdoor("planter")
        click("local:flowers")
        wait("()=>!CafeUI.current().village.camp.bucket")
        ready()
        shot("flowers")
        outdoor("lumber")
        click("local:bundle")
        wait("()=>CafeUI.current().village.camp.firewood_day>0")
        ready()
        outdoor("bench")
        click("repose:quarter")
        wait("()=>CafeUI.current().clock.minute===1875")
        ready()
        shot("bench")
        assert not errors,errors
        validate(engine._world)
    except Exception:
        if cfg.out and not page.is_closed():
            page.screenshot(path=cfg.out/"failure.png")
        print("Errors",errors[:4],flush=True)
        raise
    finally:
        page.close()


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--width",type=int,default=1200)
    args.add_argument("--height",type=int,default=710)
    args.add_argument("--seed",type=int,default=42)
    args.add_argument("--out",type=Path)
    args.add_argument("--local",action="store_true")
    args.add_argument("--chat",action="store_true")
    args.add_argument("--zoom",type=float)
    cfg = args.parse_args()
    if cfg.out:
        cfg.out = cfg.out.resolve()
        cfg.out.mkdir(parents=True,exist_ok=True)
    card = sample(False)[0]
    card.update(name="榛榛",brief="喜欢画画。",setting="说话风格俏皮，称呼玩家为搭档，自称咱。")
    with directory() as data:
        fixture(data,[card],False)
        with runtime(data) as (plugin,call),sync_playwright() as pw,\
                patch("plugins.nanami_world.text_compiler._ask_llm_json") as model:
            if cfg.chat:
                plugin._on_init_chat(SimpleNamespace(character_names=["榛榛"]))
            browser = pw.chromium.launch(channel="msedge",headless=True)
            try:
                playback(plugin,call,browser,cfg,card)
                model.assert_not_called()
            finally:
                browser.close()


if __name__=="__main__":
    main()
