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
    info = call("tycoon_create",name="岸边镇",mode="town",seed=cfg.seed,start="grown" if cfg.work else "wilderness",
                living=True,story=not (cfg.construction or cfg.work or cfg.outdoors),companion="" if cfg.work else companion)["tycoon"]
    rid, friend = info["realm_id"], info["village"]["friend"]
    sid, pid = rid+"_home", engine.player_actor_id(rid)
    call("tycoon_clock",operation="speed",speed=0,realm_id=rid,expected_revision=info["revision"],command_id="pause")
    world = (WORLD_CODE/"web").resolve()
    page = browser.new_page(viewport=dict(width=cfg.width,height=cfg.height))
    page.set_default_timeout(8500)
    errors, interactions = [], []
    stale_boost = []
    page.on("pageerror",lambda er: errors.append(str(er)))
    page.on("console",lambda msg: errors.append(msg.text[:240]) if msg.type=="error" and "rafTick" in msg.text else None)

    def route(req):
        url = urlparse(req.request.url)
        path = unquote(url.path).lstrip("/")
        if url.hostname=="localhost" and "/actions/" in path:
            op = path.rsplit("/",1)[-1]
            try:
                values = req.request.post_data_json["values"]
                boost = cfg.work and op=="tycoon_town" and values.get("operation")=="assist"
                speed = op=="tycoon_clock" and values.get("operation")=="speed"
                if boost and values["facility"]=="wood" and "wood" not in stale_boost:
                    # Force a revision change between showing the prompt and E.
                    command("production",item="grain",goal=18)
                if cfg.machines and speed and not values["speed"] and "tycoon_clock" not in stale_boost:
                    command("production",item="grain",goal=18)
                v = call(op,allow_stale=boost or speed or values.get("operation") in
                         ("start_work","field_action","gather_node","cargo"),**values)
                if v.get("code")=="stale_revision":
                    stale_boost.append(values.get("facility",op))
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

    def at(x,y,room=rid):
        # Stage the start of an independent test route. Only the real keyboard
        # crosses the tent threshold, hits furniture or activates an object.
        engine.place_actor(pid,room,x,y)
        page.goto("http://localhost/world.html?view=world&space_id="+room)
        if cfg.work:
            wait("()=>CafeUI.current()?.village")
            js("()=>{if(state.uiMode!=='roam')setUiMode('roam');TownLife.frame()}")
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

    serial=0
    def command(op, **values):
        nonlocal serial
        serial+=1
        return call("tycoon_town", operation=op, realm_id=rid, command_id=f"setup-{op}-{serial}",
                    expected_revision=engine.tycoon_status(rid)["revision"], **values)["tycoon"]

    def screen_point(x,y):
        return js("""([x,y])=>{
          const wrap=el("stage-wrap"),rect=wrap.getBoundingClientRect();
          const p=canvasScrollPoint(el("world-canvas"),state.snap.space,x,y);
          return [p.x+rect.left-wrap.scrollLeft,p.y+rect.top-wrap.scrollTop];
        }""",[x,y])

    def tap(x, y, button="left"):
        cx,cy=screen_point(x,y)
        page.mouse.click(cx,cy,button=button)

    def choose(key):
        """Q cycles overlapping physical prompts, including a pile on a stump."""
        for _ in range(15):
            if js("k=>[state.playerPrompt?.use,state.playerPrompt?.target_id].includes(k)",key):
                return
            press("q")
        raise AssertionError((key,js("()=>state.playerPrompts")))

    def no_book():
        page.wait_for_timeout(220)
        assert not js("()=>TownLife.reading()"),page.locator("#willow-bend").inner_text()
        assert not errors,errors

    def outdoors():
        command("policy",rule="autonomy",enabled=False)
        o=info["outdoors"]
        bed=o["beds"]["garden"]
        x,y=bed["x"],bed["y"]
        tile=f"garden/{x}/{y}"
        def stage(value):
            wait("k=>CafeUI.current().outdoors.beds.garden.cells[0].stage===k",arg=value)
            no_book()
        at(x,y-1)
        choose(tile)
        shot("soil")
        page.mouse.move(*screen_point(x+1,y))
        tip=page.wait_for_selector("#willow-bend .work-tip")
        assert "左键 翻土" in tip.inner_text() and "右键 安排" in tip.inner_text()
        shot("hover")
        page.keyboard.down("e")
        assert not tip.is_visible()
        stage("tilled")
        walk("d",545)
        page.keyboard.up("e")
        shot("held")
        row=js("()=>CafeUI.current().outdoors.beds.garden.cells.slice(0,3).map(c=>c.stage)")
        assert row==["tilled"]*3,row
        at(x,y-1)
        choose(tile)
        press("e")
        stage("sown")
        shot("sown")
        wx,wy=info["development"]["nodes"]["well"]
        at(wx,wy+1)
        choose("well")
        press("e")
        wait("()=>CafeUI.current().outdoors.water===16")
        no_book()
        at(x,y-1)
        choose(tile)
        press("e")
        stage("wet")
        shot("watered")
        if friend:
            press("f")
            page.wait_for_selector(".menu.dispatch")
            shot("handover")
            click("invite:"+friend+":garden")
            wait("f=>CafeUI.current().outdoors.focus[f]==='garden'",arg=friend)
            ready()
            with engine._lock:
                engine._advance_tycoon_locked(rid,115)
            at(x,y-1)
            choose(tile)
            assert js("()=>CafeUI.current().outdoors.beds.garden.cells.every(c=>c.stage==='wet')")
            shot("growing")
        with engine._lock:
            engine._advance_tycoon_locked(rid,o["grow"])
        at(x,y-1)
        choose(tile)
        shot("harvest")
        press("e")
        stage("cut")
        assert js("()=>CafeUI.current().outdoors.pack.grain") == 1
        press("b")
        page.wait_for_selector("#inv-pack")
        shot("materials")
        press("Escape")
        ready()
        press("f")
        page.wait_for_selector(".menu.dispatch")
        shot("field-menu")
        press("Escape")
        ready()
        tree=next(k for k,n in o["nodes"].items() if n.get("native") and n["x"]==x and n["y"]==y-5)
        at(x-1,y-5)
        choose(tree)
        shot("tree")
        page.keyboard.down("e")
        wait("k=>CafeUI.current().outdoors.nodes[k].due>0",arg=tree)
        page.keyboard.up("e")
        no_book()
        assert js("()=>CafeUI.current().outdoors.pack.wood") == 4
        shot("stump")
        click("route:depot")
        wait("()=>TownLabor.goal()?.key==='depot'")
        shot("delivery-guide")
        press("Escape")
        ready()
        press("g")
        wait("()=>!TownLabor.active()&&Object.keys(CafeUI.current().outdoors.piles).length===2")
        choose("pile")
        press("f")
        page.wait_for_selector(".menu.dispatch")
        shot("piles")
        press("Escape")
        ready()
        for n in (1,0):
            choose("pile")
            press("e")
            wait("n=>!TownLabor.active()&&Object.keys(CafeUI.current().outdoors.piles).length===n",arg=n)
        # A left click walks to a non-adjacent loose resource, then picks it up.
        at(x,y-1)
        tap(x+3,y-1)
        wait("()=>CafeUI.current().outdoors.pack.wood===5")
        no_book()
        shot("walked")
        for job in ("wood","stone"):
            tx,ty=info["development"]["nodes"][job]
            at(tx-1,ty)
            choose(job)
            shot(job+"-yard")
            tap(tx,ty,"right")
            page.wait_for_selector(".menu.dispatch")
            shot(job+"-orders")
            press("Escape")
            ready()
        tx,ty=info["development"]["nodes"]["depot"]
        at(tx,ty+1)
        choose("depot")
        press("e")
        wait("()=>!Object.keys(CafeUI.current().outdoors.pack).length")
        no_book()
        assert engine.tycoon_status(rid)["development"]["stock"]["wood"]==info["development"]["stock"]["wood"]+5
        shot("delivered")
        press("f")
        page.wait_for_selector(".menu.dispatch")
        click("craft:cart")
        wait("()=>CafeUI.current().outdoors.cart")
        ready()
        shot("cart")
        at(46,56)
        choose("n46_55")
        page.keyboard.down("e")
        wait("()=>!TownLabor.active()&&CafeUI.current().outdoors.pack.stone===6")
        page.keyboard.up("e")
        no_book()
        shot("quarry-cart")
        click("drop")
        wait("()=>!TownLabor.active()&&Object.keys(CafeUI.current().outdoors.piles).length===1")
        no_book()
        if friend:
            choose("pile")
            press("f")
            click("invite:"+friend+":haul")
            wait("f=>CafeUI.current().development.errands[f]==='haul'",arg=friend)
            ready()
            before=engine.tycoon_status(rid)["development"]["stock"]["stone"]
            with engine._lock:
                engine._advance_tycoon_locked(rid,100)
            after=engine.tycoon_status(rid)
            assert after["development"]["stock"]["stone"]==before+6 and not after["outdoors"]["piles"]
        validate(engine._world)

    def wild():
        command("policy",rule="autonomy",enabled=False)
        at(27,45)
        choose("river")
        press("e")
        wait("()=>!TownLabor.active()&&CafeUI.current().outdoors.water===16")
        no_book()
        shot("riverside")
        at(43,22)
        edge="edge/42/22"
        choose(edge)
        assert js("()=>!isCellWalkableLocal(42,22,state.playerId)")
        press("e")
        wait("k=>!TownLabor.active()&&CafeUI.current().outdoors.nodes[k]?.cut===1",arg=edge)
        choose(edge)
        shot("pine")
        page.keyboard.down("e")
        wait("k=>!TownLabor.active()&&CafeUI.current().outdoors.nodes[k]?.due>0",arg=edge)
        page.keyboard.up("e")
        no_book()
        assert js("()=>isCellWalkableLocal(42,22,state.playerId)")
        choose(edge)
        press("e")
        wait("k=>!TownLabor.active()&&CafeUI.current().outdoors.nodes[k]?.due===1800",arg=edge)
        shot("sapling")
        at(46,56)
        choose("n46_55")
        page.keyboard.down("e")
        wait("()=>!TownLabor.active()&&CafeUI.current().outdoors.heavy.item==='stone'")
        page.keyboard.up("e")
        shot("heavy")
        press("h")
        wait("()=>TownLabor.goal()?.key==='depot'")
        sx,sy=info["development"]["nodes"]["stone"]
        at(sx-1,sy)
        choose("stone")
        press("e")
        wait("()=>!TownLabor.active()&&!CafeUI.current().outdoors.heavy.item")
        assert js("()=>Object.values(CafeUI.current().outdoors.piles).some(p=>p.yard==='stone'&&p.collect&&p.quantity===6)")
        shot("stockpile")
        with engine._lock:
            engine._advance_tycoon_locked(rid,1440)
        at(43,22)
        choose(edge)
        assert js("()=>!isCellWalkableLocal(42,22,state.playerId)")
        shot("regrowth")
        validate(engine._world)

    def machines():
        command("policy",rule="autonomy",enabled=False)
        for job in ("sawmill","mill","bakery","furniture"):
            command("construct",facility=job)
            command("mayor",facility="build",manual=False)
            with engine._lock:
                engine._advance_tycoon_locked(rid,160)
            assert job in engine.tycoon_status(rid)["development"]["built"]
        d=engine.tycoon_status(rid)["development"]
        assert d["stock"]["wood"]==1
        def station(job):
            b=d["built"][job]
            e=engine._world["entities"][b["station"]]
            at(e["x"],e["y"]+1,b["space_id"])
            choose(b["station"])
            assert js("()=>TownLabor.jobFor(state.playerPrompt)") == job
        station("sawmill")
        assert "还缺木材" in page.locator(".labor-detail").inner_text()
        press("e")
        no_book()
        assert js("()=>TownLabor.goal()?.key")== "wood"
        shot("shortage")
        tree=d["workplaces"]["wood"]
        p=tree["spot"]
        at(p["x"],p["y"]+p["footprint"][1])
        choose(tree["resource"])
        page.keyboard.down("e")
        wait("()=>!TownLabor.active()&&CafeUI.current().outdoors.pack.wood===4")
        page.keyboard.up("e")
        for job in ("sawmill","furniture","mill","bakery"):
            station(job)
            shot(job+"-idle")
            raw,n,product,total,_=d["recipes"][job]
            stock=engine.tycoon_status(rid)["development"]["stock"]
            if job in ("sawmill","mill"):
                e=engine._world["entities"][d["built"][job]["station"]]
                tap(e["x"],e["y"],"right")
                button=page.wait_for_selector('#willow-bend .menu [data-life="operate"]')
                if job=="sawmill":
                    assert "随身" in button.inner_text()
                    shot("sawmill-personal")
                    press("Escape")
                    ready()
                    tap(e["x"],e["y"])
                else:
                    assert "仓库" in button.inner_text()
                    button.click()
            else:
                press("e")
            wait("j=>!TownLabor.active()&&CafeUI.current().development.mayor===j",arg=job)
            no_book()
            if job=="sawmill":
                assert not js("()=>CafeUI.current().outdoors.pack.wood")
                assert js("()=>CafeUI.current().development.stock.wood")==1
            else:
                wait("()=>CafeUI.current().development.manual_step?.kind==='load'")
                at(5,6,rid+"_warehouse")
                wait("()=>CafeUI.current().development.manual_step?.kind==='work'")
                assert engine.tycoon_status(rid)["development"]["stock"][raw]==stock[raw]-n
                station(job)
            wait("()=>document.querySelector('#willow-bend .prompt').innerText.includes('加快')")
            js("()=>CafeUI.command('speed',{speed:3})")
            page.keyboard.down("e")
            shot(job+"-processing")
            wait("()=>CafeUI.current().development.manual_step?.kind==='return'")
            page.keyboard.up("e")
            no_book()
            assert engine.tycoon_status(rid)["development"]["stock"][product]==stock[product]
            at(5,6,rid+"_warehouse")
            wait("()=>!CafeUI.current().development.mayor")
            assert js("()=>CafeUI.command('speed',{speed:0})")
            assert engine.tycoon_status(rid)["clock"]["speed"]==0
            no_book()
            assert engine.tycoon_status(rid)["development"]["stock"][product]==stock[product]+total
        assert "tycoon_clock" in stale_boost
        shot("workshop-delivered")
        validate(engine._world)

    def work():
        command("policy",rule="autonomy",enabled=False)
        aid=next(a for a,w in info["development"]["site_workers"].items() if not w["block"])
        actor=engine._world["actors"][aid]
        at(actor["x"],actor["y"]+1)
        tap(actor["x"],actor["y"])
        click("jobs:"+aid)
        assert page.locator("#willow-bend .job-pins button:visible").count()==4
        assert "物资搬运" in page.locator(".field-pick").inner_text()
        shot("work-picker")
        tap(*info["development"]["nodes"]["stone"])
        wait("a=>CafeUI.current().development.errands?.[a]==='stone'",arg=aid)
        ready()
        sx,sy=info["development"]["nodes"]["stone"]
        wx,wy=info["development"]["nodes"]["wood"]
        at(sx-1,sy)
        tap(sx,sy,"right")
        click("crew:stone")
        click("uninvite:"+aid+":stone")
        ready()
        assert not engine.tycoon_status(rid)["development"]["errands"]
        at(wx-1,wy)
        choose("wood")
        press("f")
        click("crew:wood")
        shot("work-crew")
        click("invite:"+aid+":wood")
        ready()
        tap(wx,wy,"right")
        click("crew:wood")
        click("uninvite:"+aid+":wood")
        ready()
        tap(wx,wy,"right")
        shot("work-wood")
        click("labor:wood")
        ready()
        def approach():
            t=engine.tycoon_status(rid)["development"]["target"]
            at(t["x"],t["y"]+t.get("footprint",[1,1])[1],t["space_id"])
        approach()
        wait("()=>document.querySelector('#willow-bend .prompt').innerText.includes('加快伐木')")
        press("e")
        wait("()=>CafeUI.current().development.manual_step?.spent>=5")
        assert "wood" in stale_boost
        press("e")
        no_book()
        shot("work-boost")
        js("()=>CafeUI.command('speed',{speed:3})")
        wait("()=>CafeUI.current().development.manual_step?.kind==='return'")
        press("e")
        no_book()
        shot("work-delivery")
        at(5,6,rid+"_warehouse")
        wait("()=>!CafeUI.current().development.mayor")
        no_book()
        assert engine.tycoon_status(rid)["development"]["stock"]["wood"]==24
        at(5,7,rid+"_kitchen")
        choose(info["development"]["built"]["kitchen"]["stove"])
        shot("work-kitchen")
        press("e")
        wait("()=>CafeUI.current().development.manual_step?.kind==='load'")
        no_book()
        at(5,6,rid+"_warehouse")
        wait("()=>CafeUI.current().development.manual_step?.target==='stove'")
        press("e")
        no_book()
        at(5,7,rid+"_kitchen")
        wait("()=>document.querySelector('#willow-bend .prompt').innerText.includes('加快做饭')")
        press("e")
        no_book()
        shot("work-cooking")
        wait("()=>CafeUI.current().development.manual_step?.kind==='return'")
        press("e")
        no_book()
        walk("w",230)
        wait("()=>!CafeUI.current().development.mayor")
        no_book()
        assert engine.tycoon_status(rid)["development"]["stock"]["meal"]==8
        field=info["outdoors"]["beds"]["farm"]
        at(field["x"],field["y"])
        choose(f"garden/{field['x']}/{field['y']}")
        press("f")
        click("labor:farm")
        ready()
        approach()
        wait("()=>document.querySelector('#willow-bend .prompt').innerText.includes('加快播种')")
        press("e")
        no_book()
        shot("work-sowing")
        wait("()=>!CafeUI.current().development.mayor&&CafeUI.current().development.ready>0")
        no_book()
        shot("work-growing")
        south=info["outdoors"]["beds"]["south"]
        at(south["x"],south["y"])
        choose(f"garden/{south['x']}/{south['y']}")
        press("f")
        page.wait_for_selector(".menu.dispatch")
        assert "农舍南畦" in page.locator(".menu.dispatch").inner_text()
        shot("south-bed")
        click("labor:farm")
        wait("()=>CafeUI.current().development.manual_step?.bed==='south'")
        wait("()=>!CafeUI.current().development.mayor")
        no_book()
        assert js("()=>CafeUI.current().outdoors.beds.south.cells.every(c=>c.stage==='wet')")
        shot("both-beds")
        js("()=>TownLife.open('work','farm')")
        page.wait_for_selector("#willow-bend .book")
        report=page.locator("#willow-bend .book .entry").all_inner_texts()
        assert all(any(bed in row and "生长 8" in row and "分钟" in row for row in report)
                   for bed in ("北畦","南畦")),report
        shot("bed-report")
        press("Escape")
        ready()
        at(sx-1,sy)
        choose("stone")
        press("f")
        click("labor:stone")
        ready()
        approach()
        wait("()=>document.querySelector('#willow-bend .prompt').innerText.includes('加快采石')")
        press("e")
        wait("()=>CafeUI.current().development.manual_step?.kind==='return'")
        no_book()
        at(5,6,rid+"_warehouse")
        wait("()=>!CafeUI.current().development.mayor")
        no_book()
        assert engine.tycoon_status(rid)["development"]["stock"]["stone"]==20

    def construction():

        command("policy",rule="autonomy",enabled=False)
        at(*info["village"]["camp"]["points"]["mayor"])
        js("()=>TownLife.open('build','hut')")
        click("site:hut")
        page.click('[data-vp="ok"]')
        wait("()=>!ValleyPlan.active()&&CafeUI.current().development.project.key==='hut'")
        lot=engine.tycoon_status(rid)["development"]["project"]["lot"]
        site=(lot["ext_x"]+2,lot["ext_y"]+2)
        tap(*site,button="right")
        page.wait_for_selector(".menu.dispatch")
        press("Escape")
        ready()
        at(*info["village"]["camp"]["points"]["mayor"])
        tap(*info["village"]["camp"]["points"]["friend"])
        page.wait_for_selector(".menu.dispatch")
        shot("resident-menu")
        click("jobs:"+friend)
        assert page.locator(".field-pick .answer").count()==4
        assert "麦田农舍" in page.locator(".field-pick").inner_text()
        shot("early-work")
        press("Escape")
        ready()
        tap(*info["village"]["camp"]["points"]["friend"])
        click("choose:"+friend)
        shot("site-picker")
        tap(*site)
        wait("id=>CafeUI.current().development.project.helpers?.includes(id)",arg=friend)
        ready()
        at(lot["door_x"],lot["door_y"]-1)
        tap(*site,button="right")
        shot("site-assigned")
        click("uninvite:"+friend)
        ready()
        tap(*site,button="right")
        shot("site-menu")
        click("invite:"+friend)
        ready()
        assert friend in engine.tycoon_status(rid)["development"]["project"]["helpers"]
        tap(*site,button="right")
        click("uninvite:"+friend)
        ready()
        tap(*site,button="right")
        click("labor:build")
        ready()
        wait("()=>CafeUI.current().development.build_step?.kind==='load'")
        press("e")
        no_book()
        for n in range(3):
            d=engine.tycoon_status(rid)["development"]
            t=d["target"]
            at(t["x"],t["y"]+1)
            press("e")
            no_book()
            wait("()=>CafeUI.current().development.build_step?.kind==='carry'")
            press("e")
            no_book()
            if not n:shot("carrying")
            t=engine.tycoon_status(rid)["development"]["target"]
            at(t["x"],t["y"])
            press("e")
            no_book()
            wait("()=>CafeUI.current().development.build_step?.kind!=='carry'")
        wait("()=>document.querySelector('#willow-bend .prompt').innerText.includes('加快施工')")
        before=js("()=>CafeUI.current().development.project.progress")
        press("e")
        wait("n=>CafeUI.current().development.project.progress>=n+5",arg=before)
        no_book()
        shot("building")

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
        if cfg.wild:
            return wild()
        if cfg.outdoors:
            return outdoors()
        if cfg.machines:
            return machines()
        if cfg.work:
            return work()
        if cfg.construction:
            return construction()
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
        wait("()=>CafeUI.current().village.camp.bucket&&CafeUI.current().outdoors.water===16")
        no_book()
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
    args.add_argument("--construction",action="store_true")
    args.add_argument("--work",action="store_true")
    args.add_argument("--outdoors",action="store_true")
    args.add_argument("--wild",action="store_true")
    args.add_argument("--machines",action="store_true")
    args.add_argument("--chat",action="store_true")
    args.add_argument("--zoom",type=float)
    cfg = args.parse_args()
    cfg.work |= cfg.machines
    cfg.outdoors |= cfg.wild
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
