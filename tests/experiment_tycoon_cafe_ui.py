"""Optional browser replay. Run with Playwright and Edge, outside the unittest suite."""
import os
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.parse import unquote, urlparse

from _shinsekai import WORLD_CODE
from plugins.nanami_world.plugin import NanamiWorldPlugin
from sdk.register import PluginCapabilityRegistry


def replay(plugin, actions, browser):
    web = (WORLD_CODE / "web").resolve()
    engine = plugin._engine
    errors = []
    door_frames = []

    def route(request_route):
        request = request_route.request
        url = urlparse(request.url)
        path = unquote(url.path).lstrip("/")
        if url.hostname == "localhost" and "/actions/" in path:
            action = path.rsplit("/", 1)[-1]
            result = actions[action](request.post_data_json["values"])
            if action=="enter_portal" or result.get("interaction",{}).get("kind")=="entered_space":
                door_frames.append("town_frame" in result)
            if not result["ok"]:
                errors.append((action, result["error"]))
            request_route.fulfill(json={"result": result})
            return
        asset = (web / path).resolve()
        if url.hostname == "localhost" and asset.is_relative_to(web) and asset.is_file():
            request_route.fulfill(path=asset)
        else:
            request_route.fulfill(status=404, body="")

    def window(query=""):
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(10000)
        page.route("**/*", route)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto("http://localhost/world.html" + query)
        return page

    def click(page, selector):
        with page.expect_response(lambda r: "/actions/tycoon_" in r.url and not r.url.endswith("_status")):
            page.click(selector)
        page.wait_for_timeout(150)

    def advance_to(minute):
        # The test clock runs on the same engine path as normal play.
        with engine._lock:
            left = minute - engine.tycoon_status(rid)["clock"]["minute"]
            assert left >= 0
            while left:
                left -= engine._advance_tycoon_locked(rid, left)

    if "--town" in sys.argv:
        profile = engine.import_actor(name="晨星", host_character="晨星", space_id="room_default")
    first = window()
    if "--guide" not in sys.argv:
        first.click("#btn-mm-new-world")
        first.click("#nw-cafe")
    if "--town" in sys.argv:
        def screenshot(page, name):
            if os.environ.get("TOWN_SHOTS"):
                page.screenshot(path=Path(os.environ["TOWN_SHOTS"]) / (name + ".png"))

        def cell(page, x, y, clicks=1):
            px, py = page.evaluate("""([x,y])=>{
                const c=document.getElementById("world-canvas"), rect=c.getBoundingClientRect();
                const sp=state.snap.space;
                return [rect.left+(x+.5)*TILE*c.clientWidth/c.width,
                    rect.top+(tileTopY(sp,x,y)+TILE/2+spaceTopPad(sp))*c.clientHeight/c.height];
            }""", [x,y])
            page.mouse.click(px,py,click_count=clicks)

        if "--guide" in sys.argv:
            # Drive the actual objective buttons. Advance only the simulation clock between clicks.
            def guide(cmd):
                return '#tg-task [data-tg="'+cmd+'"]'

            def pause():
                first.wait_for_selector('#cafe-bar [data-speed="3"][aria-pressed="true"]')
                click(first,'#cafe-bar [data-speed="0"]')
                first.wait_for_selector('#cafe-bar [data-speed="0"][aria-pressed="true"]')

            def work(key,minutes):
                click(first,guide("work/"+key))
                pause()
                end=engine.tycoon_status(rid)["clock"]["minute"]+minutes
                advance_to(end)
                first.wait_for_function("m=>state.snap.tycoon.clock.minute>=m",arg=end)

            for index,start in enumerate(("wilderness","settlement","grown")):
                if index:
                    first.close()
                    if index == 1:
                        plugin._on_init_chat(SimpleNamespace(character_names=["晨星"]))
                    first=window()
                first.wait_for_selector("#btn-mm-town")
                if not index:
                    screenshot(first,"entry")
                first.click("#btn-mm-town")
                if index:
                    first.wait_for_selector("#tg-saves")
                    assert first.locator("#tg-saves button").count()==index
                    first.get_by_text("新建小镇",exact=True).last.click()
                assert first.input_value("#cf-start")=="wilderness"
                first.check("#cf-legacy")
                first.select_option("#cf-start",start)
                first.fill("#cf-name",("松风营地","晨光小镇","花见街")[index])
                assert first.locator("#tg-intro").is_visible()
                screenshot(first,start+"-intro")
                first.get_by_text("创建并进入",exact=True).last.click()
                first.wait_for_selector("#tg-task")
                rid=first.evaluate("state.snap.tycoon.realm_id")
                click(first,'#cafe-bar [data-speed="0"]')
                screenshot(first,start)
                blocked=first.evaluate("""()=>[...document.querySelectorAll("#tm-pins [data-site]")]
                    .filter(btn=>{
                        const r=btn.getBoundingClientRect();
                        return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)!==btn;
                    }).map(btn=>btn.dataset.site)""")
                assert first.locator("#tm-pins [data-site]").count()==(7 if start=="grown" else 1)
                assert not blocked,(start,blocked)
                first.click(guide("hide"))
                assert first.locator("#tg-task").is_hidden()
                first.click("#cf-guide")
                first.wait_for_selector("#tg-current")
                assert first.locator(".tg-links button").count()==6
                screenshot(first,start+"-route")
                first.get_by_text("返回地图",exact=True).last.click()
                first.wait_for_selector("#tg-task")
                if start=="wilderness":
                    work("wood",50)
                    assert engine.tycoon_status(rid)["development"]["stock"]["wood"]==10
                if start!="grown":
                    key="hut" if not index else "cafe"
                    first.click(guide("site/"+key))
                    first.wait_for_selector('[data-vp="ok"]')
                    assert first.locator("#tg-task").is_hidden()
                    screenshot(first,start+"-lot")
                    click(first,'[data-vp="ok"]')
                    first.wait_for_selector(guide("work/build"))
                    assert first.locator("#modal-mask").is_hidden()
                    screenshot(first,start+"-project")
                    work("build",115)
                    first.wait_for_selector('[data-site="'+("hut1" if not index else key)+'"]',state="attached")
                if start!="settlement":
                    work("trade",65)
                    assert engine.tycoon_status(rid)["today"]["exports"]==(100 if not index else 250)
                if start=="wilderness":
                    first.click(guide("menu/hire"))
                    first.wait_for_selector("#tm-hire")
                    click(first,'[data-op="recruit"]')
                    assert len(engine.tycoon_status(rid)["residents"])==1
                    first.click("#modal-close")
                    work("wood",50)
                    if engine.tycoon_status(rid)["development"]["stock"]["wood"]<6:
                        work("wood",50)
                    work("stone",50)
                    first.click(guide("site/cafe"))
                    click(first,'[data-vp="ok"]')
                    work("build",120)
                    first.click(guide("menu/hire"))
                    first.wait_for_selector("#tm-hire")
                    assert first.input_value("#tm-job")=="cafe"
                    click(first,'[data-op="recruit"]')
                    first.click("#modal-close")
                if start=="settlement":
                    first.click(guide("menu/cafe"))
                    click(first,'.tm-cafe [data-resident$="_r0"]')
                    first.click("#modal-close")
                click(first,guide("speed/3"))
                first.wait_for_selector(guide("speed/8"))
                advance_to(2315 if start=="wilderness" else 875)
                first.wait_for_selector(guide("report"))
                assert engine.tycoon_status(rid)["plans"]["cafe"]["served"]>0
                screenshot(first,start+"-served")
                first.click(guide("report"))
                first.wait_for_selector("#cf-report")
                assert "咖啡馆" in first.locator("#cf-report").inner_text()
                first.click("#modal-close")
                assert not errors,errors
                print("镇长指引通过",start)

            first.close()
            first=window()
            first.click("#btn-mm-town")
            first.wait_for_selector("#tg-saves")
            screenshot(first,"continue")
            first.locator("#tg-saves button").filter(has_text="花见街").click()
            first.wait_for_selector(guide("report"))
            assert first.evaluate("state.snap.tycoon.realm_id")==rid
            assert not errors,errors
            print("主菜单直接进入与继续经营通过")
            return

        if any(flag in sys.argv for flag in ("--tour","--traffic","--doors")):
            first.close()
            result = actions["tycoon_create"](dict(mode="town",start="grown",name="晨光小镇",seed=42))
            rid = result["tycoon"]["realm_id"]

            def town_action(operation, **params):
                rev = engine.tycoon_status(rid)["revision"]
                response = actions["tycoon_town"](dict(realm_id=rid,operation=operation,expected_revision=rev,
                                                        command_id="tour-"+str(rev),**params))
                assert response["ok"],response

            def show(sid, name):
                page = window("?view=world&space_id="+sid)
                page.wait_for_selector("#cf-work")
                page.wait_for_timeout(650)
                screenshot(page,name)
                return page

            def walk(mayor,where,x,y):
                cells=engine.plan_actor_route(mayor,where,x,y,reach=0,stride=100,avoid_actors=True)
                assert cells and cells[-1]==(x,y),(where,x,y,cells)
                for (u,v),(i,j) in zip(cells,cells[1:]):
                    assert engine.step_player_move(mayor,i-u,j-v,space_id=where)["moved"]

            paused = actions["tycoon_clock"](dict(realm_id=rid,operation="speed",expected_revision=0,
                                                   speed=0,command_id="tour-pause"))
            assert paused["ok"],paused
            if "--doors" in sys.argv:
                from statistics import median
                sid=rid+"_market"
                mayor=engine.player_actor_id(rid)
                lot=next(b for b in engine._world["spaces"][rid]["buildings"] if b["interior_space_id"]==sid)
                assert lot["entrance_side"]=="north"
                walk(mayor,rid,lot["door_x"],lot["door_y"]-1)
                page=show(rid,"doors")
                page.click('[data-vp="life"]')
                page.click('[data-uimode="roam"]')
                page.wait_for_function("()=>ROAM_POS.active && !roamSpawnInFlight")
                page.evaluate("""()=>{
                    window.durations=[];
                    window.measureDoor=dest=>{
                        const start=performance.now();
                        window.crossing=true;
                        function painted(){
                            if(state.snap.space.space_id===dest && (state.uiMode!=='roam' ||
                                ROAM_POS.sid===dest && ROAM_POS.active && !roamInteractBusy)){
                                durations.push(Math.round(performance.now()-start));
                                window.crossing=false;
                            }else requestAnimationFrame(painted);
                        }
                        requestAnimationFrame(painted);
                    };
                }""")
                for n in range(14):
                    dest=rid if n%2 else sid
                    if n<8:
                        button="w" if n%2 else "s"
                        page.keyboard.down(button)
                        page.wait_for_function("()=>state.playerPrompt?.kind==='portal'")
                        page.keyboard.up(button)
                        page.wait_for_function("()=>!ROAM_POS.moving")
                    elif n==8:
                        page.click('[data-uimode="play"]')
                        page.wait_for_function("()=>state.uiMode==='play'")
                    if "--changes" in sys.argv:
                        # Another window changed production just before the crossing.
                        town_action("production",facility="",item="grain",goal=17+n)
                    if n<8:
                        page.evaluate("dest=>measureDoor(dest)",dest)
                        page.keyboard.press("e")
                    else:
                        page.evaluate("""dest=>{
                            measureDoor(dest);
                            const door=state.snap.entities.find(e=>e.traits?.portal?.target_space_id===dest);
                            runDoorTransition(door.entity_id);
                        }""",dest)
                    page.wait_for_function("()=>!window.crossing")
                    page.wait_for_timeout(120)
                ms=page.evaluate("window.durations")
                assert len(door_frames)==14 and all(door_frames),door_frames
                assert not errors,errors
                print("过门毫秒",ms,"漫游中位数",median(ms[:8]),"观察中位数",median(ms[8:]),"最长",max(ms))
                return

            if "--traffic" in sys.argv:
                mayor=engine.player_actor_id(rid)
                actors=engine._world["actors"]
                resident=rid+"_r0"
                page=show(rid,"plaza")
                page.click('[data-uimode="roam"]')
                page.wait_for_function("()=>ROAM_POS.active && !roamSpawnInFlight")
                assert page.evaluate("()=>isCellWalkableLocal(62,48) && state.playerPrompts.some(p=>p.kind==='actor')")
                page.keyboard.down("s")
                page.wait_for_function("()=>ROAM_POS.gy>=49")
                page.keyboard.up("s")
                page.wait_for_function("()=>!ROAM_POS.moving && !roamSyncInFlight && !roamSyncQueue.length")
                assert engine._world["actors"][mayor]["y"]>48 and actors[resident]["y"]==48
                assert not errors,errors
                print("街上穿过居民通过")
                screenshot(page,"through")
                page.close()
                advance_to(1390)
                actors=engine._world["actors"]
                sid=rid+"_home"
                bedid=engine._world["tycoon_by_realm"][rid]["residents"][resident]["bed"]
                bed=engine._world["entities"][bedid]
                assert actors[resident]["resting_on_id"]==bedid
                bx,by=bed["x"],bed["y"]

                walk(mayor,rid,50,47)
                assert engine.player_interact_front(mayor,facing="up")["kind"]=="entered_space"
                walk(mayor,sid,bx,by+2)
                page=show(sid,"occupied")
                page.click('[data-uimode="roam"]')
                page.wait_for_function("()=>ROAM_POS.active && !roamSpawnInFlight")
                page.keyboard.down("w")
                page.wait_for_function("y=>ROAM_POS.gy===y",arg=by)
                page.keyboard.up("w")
                page.wait_for_function("()=>!ROAM_POS.moving && !roamSyncInFlight && !roamSyncQueue.length")
                actors=engine._world["actors"]
                assert (actors[mayor]["x"],actors[mayor]["y"])==(bx,by)
                assert bed["traits"]["restable"]["occupied_by"]==resident
                # Observe the actual canvas pass. A change to either the bed or actor depth
                # must not put the mattress or its sleeping occupant in front of the mayor.
                order=page.evaluate("""([bedId,tenantId])=>{
                  const order=[], sprite=pdSprite, base=drawEntityBase;
                  const person=id=>state.snap.actors.find(a=>a.actor_id===id).appearance;
                  const main=person(state.playerId),npc=person(tenantId);
                  try{
                    drawEntityBase=(ctx,e,...args)=>{if(e.entity_id===bedId)order.push('bed');return base(ctx,e,...args)};
                    pdSprite=(a,...args)=>{if(a===main)order.push('mayor'); if(a===npc)order.push('resident');return sprite(a,...args)};
                    renderViewport();
                    return order;
                  }finally{pdSprite=sprite;drawEntityBase=base;}
                }""",[bedid,resident])
                print("同格绘制顺序",order)
                screenshot(page,"on-bed")
                assert order==["bed","resident","mayor"],order
                page.keyboard.down("s")
                page.wait_for_function("y=>ROAM_POS.gy>=y+2",arg=by)
                page.keyboard.up("s")
                page.wait_for_function("()=>!ROAM_POS.moving && !roamSyncInFlight && !roamSyncQueue.length")
                assert engine._world["actors"][mayor]["y"]>=by+2
                assert actors[resident]["resting_on_id"]==bedid
                assert not errors,errors
                print("已占床位自由穿行、床头人物遮挡回放通过")
                return

            town_action("construct",facility="hut",lot=dict(x=42,y=63,side="west"))
            town_action("mayor",facility="build")
            advance_to(555)
            town_action("construct",facility="hut",lot=dict(x=34,y=63,side="east"))
            town_action("mayor",facility="build")
            advance_to(635)
            show(rid+"_cafe","service").close()
            advance_to(750)
            page = show(rid,"noon")
            page.click('[data-vp="business"]')
            page.wait_for_timeout(220)
            screenshot(page,"district")
            page.click('[data-vp="roofs"]')
            screenshot(page,"interiors")
            page.click('[data-vp="roofs"]')
            page.click('[data-vp="life"]')
            page.mouse.move(600,330)
            page.mouse.wheel(0,-100)
            page.wait_for_function("()=>state.zoom>1")
            page.mouse.down(button="middle")
            page.mouse.move(920,180,steps=4)
            page.mouse.up(button="middle")
            page.evaluate("scrollToCell(40.5,66,false)")
            page.wait_for_timeout(300)
            screenshot(page,"side-doors")
            for n,x in ((1,42),(2,39)):
                sid = rid+"_hut"+str(n)
                cell(page,x,66,2)
                page.wait_for_function("sid=>state.snap.space.space_id===sid",arg=sid)
                page.wait_for_timeout(500)
                assert page.evaluate("TownRooms.project(state.snap).opened.size")==1
                screenshot(page,"hut"+str(n))
                page.click('[data-vp="return"]')
                page.wait_for_function("rid=>state.snap.space.space_id===rid",arg=rid)
                page.evaluate("scrollToCell(40.5,66,false)")
                page.wait_for_timeout(250)
            page.close()
            plugin._on_init_chat(SimpleNamespace(character_names=["测试员"]))
            advance_to(1390)
            home = show(rid+"_home","night")
            assert home.evaluate("state.snap.actors.filter(a=>a.space_id===state.snap.active_space_id && a.posture==='resting').length") == 4
            home.click('[data-vp="decorate"]')
            bed = home.evaluate("""() => state.snap.street_view.rooms[state.snap.space.space_id].fixtures
                .find(f => f.design === 'bed' && f.edit_lock)""")
            rect = home.locator("#rd-map").bounding_box()
            home.mouse.click(rect["x"]+(bed["x"]+.5)*rect["width"]/13,
                             rect["y"]+(bed["y"]+.5)*rect["height"]/11)
            assert "正在使用" in home.locator("#rd-info").inner_text()
            assert home.locator('[data-edit="turn"]').is_disabled()
            home.keyboard.press("r")
            assert home.locator("#modal-foot .primary").is_disabled()
            screenshot(home,"occupied")
            # The active sketch should learn that the resident has left.
            advance_to(2050)
            home.wait_for_function("""() => !document.querySelector('[data-edit="turn"]').disabled""")
            assert "正在使用" not in home.locator("#rd-info").inner_text()
            home.close()
            assert not errors,errors
            print("双向侧门、缩放拖动、日间营业和夜间公寓回放通过")
            return

        if "--rooms" in sys.argv:
            first.check("#cf-legacy")
            first.select_option("#cf-start","grown")
            first.get_by_text("创建并进入", exact=True).last.click()
            first.wait_for_selector('[data-vp="roofs"]')
            rid = next(iter(engine._world["tycoon_by_realm"]))
            click(first,'#cafe-bar [data-speed="0"]')
            street = engine._world["spaces"][rid]
            assert street["width"] == 128 and street["height"] == 96
            lots = {b["interior_space_id"]: b for b in street["buildings"]}
            sid = rid+"_cafe"
            b = lots[sid]
            first.click('[data-vp="business"]')
            first.wait_for_timeout(350)
            screenshot(first,"street")
            first.click('[data-vp="roofs"]')
            assert first.evaluate("TownRooms.project(state.snap).opened.size") == len(lots)
            screenshot(first,"cutaway")
            first.click('[data-vp="roofs"]')
            cell(first,b["x"]+2,b["y"]+3)
            first.wait_for_selector('[data-vp="decorate"]')
            assert first.evaluate("TownRooms.project(state.snap).opened.size") == 1
            first.click('[data-vp="decorate"]')
            first.wait_for_selector("#rd-map")

            def edit(x,y):
                rect = first.locator("#rd-map").bounding_box()
                first.mouse.click(rect["x"]+(x+.5)*rect["width"]/b["w"],
                                  rect["y"]+(y+.5)*rect["height"]/b["h"])

            # Use the actual layout. The room seed may mirror the counter.
            counter = first.evaluate("""sid => state.snap.street_view.rooms[sid].fixtures
                .find(f => f.design === 'bar')""", sid)
            edit(counter["x"],counter["y"])
            assert "2×1" in first.locator("#rd-selection").inner_text()
            first.keyboard.press("r")
            assert "1×2" in first.locator("#rd-selection").inner_text()
            assert first.locator('[data-edit="store"]').is_disabled()
            first.keyboard.press("Control+z")
            first.keyboard.press("Control+Shift+z")
            edit(counter["x"],counter["y"]+1)
            assert "1×2" in first.locator("#rd-selection").inner_text()
            first.keyboard.press("Control+z")
            assert first.locator("#modal-foot .primary").is_disabled()
            first.click('[data-edit="walls"]')
            first.click('[data-option="wood_wall"]')
            edit(4,5)
            assert "门厅" in first.locator("#rd-info").inner_text()
            first.click('[data-option="remove"]')
            edit(4,5)
            assert "门厅" not in first.locator("#rd-info").inner_text()
            first.click('[data-edit="items"]')
            first.click('[data-option="plant"]')
            edit(4,5)
            assert "门厅" in first.locator("#rd-info").inner_text()
            assert first.locator("#modal-foot .primary").is_disabled()
            first.get_by_text("撤销",exact=True).last.click()
            first.click('[data-option="plant"]')
            edit(4,1)
            first.click('[data-edit="walls"]')
            first.click('[data-option="teal"]')
            first.click('[data-edit="floor"]')
            first.click('[data-option="tatami"]')
            edit(4,4)
            first.click('[data-edit="accents"]')
            first.click('[data-option="flowers"]')
            edit(4,4)
            first.click('[data-edit="items"]')
            screenshot(first,"renovation")
            assert not first.locator("#modal-foot .primary").is_disabled(), first.locator("#rd-info").inner_text()
            click(first,"#modal-foot .primary")
            first.wait_for_selector("#modal-mask",state="hidden")
            assert engine.tycoon_status(rid)["today"]["renovation"] == 12
            assert engine._world["spaces"][sid]["tiles"]["4,4"]=="tatami"
            before = {k:(v["space_id"],v["x"],v["y"]) for k,v in engine._world["actors"].items()}
            first.click('[data-vp="visit"]')
            first.wait_for_selector('[data-vp="return"]')
            first.wait_for_timeout(500)
            assert first.evaluate("state.snap.space.space_id")==sid
            screenshot(first,"renovated")
            first.click('[data-vp="return"]')
            first.wait_for_function("() => state.snap.space.space_id===state.snap.tycoon.realm_id")
            assert before == {k:(v["space_id"],v["x"],v["y"]) for k,v in engine._world["actors"].items()}
            plugin._on_init_chat(SimpleNamespace(character_names=["测试员"]))
            second = window("?view=world&space_id="+sid)
            second.wait_for_selector('[data-vp="decorate"]')
            second.click('[data-vp="decorate"]')
            assert second.evaluate("state.snap.street_view.rooms[state.snap.space.space_id].wall")== "teal"
            first.click('[data-vp="business"]')
            cell(first,b["x"]+2,b["y"]+3)
            first.click('[data-vp="decorate"]')
            first.click('[data-edit="walls"]')
            first.click('[data-option="cedar"]')
            assert not first.locator("#modal-foot .primary").is_disabled()
            second.get_by_text("恢复初始布局",exact=True).click()
            click(second,"#modal-foot .primary")
            second.wait_for_selector("#modal-mask",state="hidden")
            assert len(engine._world["tycoon_by_realm"][rid]["rooms"][sid]["stored"])==1
            second.close()
            first.wait_for_function("() => document.getElementById('rd-info').textContent.includes('已在别处更新')")
            assert first.locator("#modal-foot .primary").is_disabled()
            first.locator("#modal-foot").get_by_text("取消",exact=True).click()
            first.click('[data-vp="unpin"]')
            # Walk the mayor to one step short of the trade post's north porch.
            market = lots[rid+"_market"]
            x,y = market["door_x"], market["door_y"]
            assert market["entrance_side"] == "north"
            mayor = engine.player_actor_id(rid)
            route_to_market = engine.plan_actor_route(mayor, rid, x, y-2, reach=0, stride=40, avoid_actors=True)
            assert route_to_market[-1] == (x,y-2)
            for (u,v),(i,j) in zip(route_to_market,route_to_market[1:]):
                assert engine.step_player_move(mayor,i-u,j-v,space_id=rid)["moved"]
            first.click('[data-vp="life"]')
            first.click('[data-uimode="roam"]')
            first.wait_for_function("() => ROAM_POS.active && !roamSpawnInFlight")
            first.wait_for_timeout(1800)
            screenshot(first, "market-facade")
            first.keyboard.down("s")
            first.wait_for_function("y => ROAM_POS.gy===y",arg=y-1)
            first.keyboard.up("s")
            first.wait_for_function("() => state.playerPrompt?.kind==='portal' && !ROAM_POS.moving")
            assert first.evaluate("TownRooms.project(state.snap).roomLayers[0].cut.w") == 3
            screenshot(first, "foyer")
            first.keyboard.press("e")
            first.wait_for_function("sid => ROAM_POS.active && ROAM_POS.sid===sid",arg=rid+"_market")
            first.wait_for_timeout(450)
            assert first.evaluate("[ROAM_POS.gx,ROAM_POS.gy,ROAM_POS.dir]") == [x-market["x"],1,"down"]
            screenshot(first,"market-inside")
            first.keyboard.down("w")
            first.wait_for_function("() => ROAM_POS.dir==='up'")
            first.keyboard.up("w")
            first.wait_for_function("() => state.playerPrompt?.kind==='portal'")
            first.keyboard.press("e")
            first.wait_for_function("sid => ROAM_POS.active && ROAM_POS.sid===sid",arg=rid)
            assert first.evaluate("[ROAM_POS.gx,ROAM_POS.gy,ROAM_POS.dir]") == [x,y-1,"up"]
            assert not errors,errors
            print("揭顶观察、跨窗口装修与收纳、漫游北门预览及进出通过")
            return

        if "--grown" in sys.argv:
            first.check("#cf-legacy")
            first.select_option("#cf-start","grown")
            first.get_by_text("创建并进入", exact=True).last.click()
            first.wait_for_selector('#tm-pins [data-site="kitchen"]')
            rid = next(iter(engine._world["tycoon_by_realm"]))
            click(first,'#cafe-bar [data-speed="0"]')
            first.click('[data-vp="business"]')
            first.wait_for_timeout(500)
            screenshot(first,"grown")
            first.click('#tm-pins [data-site="kitchen"]')
            first.fill("#tw-meal","16")
            click(first,'[data-work="goal"][data-key="meal"]')
            assert engine.tycoon_status(rid)["development"]["goal"]["meal"]==16
            first.click('[data-work="tab"][data-key="staff"]')
            screenshot(first,"people")
            staff = first.locator('.tw-staff').last
            staff.locator("input").fill("6")
            click(first,'[data-work="wage"][data-key$="_r3"]')
            assert list(engine.tycoon_status(rid)["residents"].values())[-1]["wage"]==6
            first.click('#modal-close')
            plugin._on_init_chat(SimpleNamespace(character_names=["测试员"]))
            advance_to(630)
            for k in ("cafe","kitchen","home","warehouse"):
                page = window("?view=world&space_id=" + rid+"_"+k)
                page.wait_for_selector("#cf-work")
                page.wait_for_timeout(500)
                screenshot(page, "inside-"+k)
                page.close()
            assert not errors,errors
            print("成熟小镇 · 产量与时薪调整、室内查看通过")
            return

        if "--pioneer" in sys.argv:
            assert "晨星" in first.locator("#cf-companion").inner_text()
            screenshot(first,"creation")
            first.get_by_text("创建并进入", exact=True).last.click()
            first.wait_for_selector("#cf-work")
            rid = next(iter(engine._world["tycoon_by_realm"]))
            assert not engine.tycoon_status(rid)["residents"]
            first.click("#cf-work")
            screenshot(first,"handbook")
            first.click('[data-work="mode"]')
            first.wait_for_function("() => ROAM_POS.active")
            first.click("#cf-work")
            click(first,'[data-work="do"][data-key="wood"]')
            advance_to(368)
            first.locator("#cf-counter").get_by_text("请靠近",exact=False).wait_for()
            assert engine.tycoon_status(rid)["development"]["stock"]["wood"] == 6
            screenshot(first,"manual")
            first.click("#cf-work")
            click(first,'[data-work="mode"]')
            advance_to(405)
            first.locator("#cf-counter").get_by_text("木 10",exact=False).wait_for()
            first.click("#cf-work")
            first.click('[data-work="site"][data-key="hut"]')
            click(first,'[data-vp="ok"]')
            click(first,'[data-work="do"][data-key="build"]')
            advance_to(434)
            first.wait_for_timeout(1250)
            screenshot(first,"works")
            advance_to(510)
            first.wait_for_selector('[data-site="hut1"]')
            first.click("#cf-work")
            first.click('[data-key="trade"][data-work="tab"]')
            screenshot(first,"trade")
            click(first,'[data-key="trade"][data-work="do"]')
            advance_to(550)
            assert engine.tycoon_status(rid)["today"]["exports"]==100
            first.wait_for_timeout(1200)
            screenshot(first,"pioneer")
            assert not errors,errors
            print("荒地开局、采集、施工、出口回放通过")
            return

        def finish_build(page,key):
            click(page, '[data-work="do"][data-key="build"]')
            click(page, '#cafe-bar [data-speed="0"]')
            advance_to(engine.tycoon_status(rid)["clock"]["minute"] + 110)
            page.wait_for_selector('[data-site="'+key+'"]',state="attached")
            page.click('[data-site="'+key+'"]')

        first.check("#cf-legacy")
        first.select_option("#cf-start","settlement")
        first.get_by_text("创建并进入", exact=True).last.click()
        first.wait_for_selector('[data-vp="cafe"]')
        first.wait_for_function("""() => [...PD_ANIM.values()].some(p => p.moving &&
            (Math.abs(p.cx - Math.round(p.cx)) > .1 || Math.abs(p.cy - Math.round(p.cy)) > .1))""")
        first.click('#cafe-bar [data-speed="0"]')
        screenshot(first, "town-start")
        first.click('[data-vp="plan"]')
        screenshot(first,"town-valley")
        first.click('[data-vp="business"]')
        first.click('[data-vp="arcade"]')
        rid = next(iter(engine._world["tycoon_by_realm"]))
        click(first, '.tm-arcade [data-op="defer"]')
        assert first.locator('.tm-arcade [data-op="construct"]').count() == 0
        first.click("#modal-close")
        first.click('[data-vp="cafe"]')
        assert "边喝咖啡边聊天" in first.locator(".tm-cafe").inner_text()
        screenshot(first, "town-wishes")
        aid = next(iter(engine.tycoon_status(rid)["residents"]))
        reply = actions["chat_in_world"]({"actor_id":aid, "space_id":rid, "text":"你需要什么？"})
        assert "咖啡" in reply["chat_result"]["reply"], reply
        first.click('.tm-cafe [data-op="construct"]')
        first.click('[data-vp="rotate"]')
        first.click('[data-vp="rotate"]')
        first.keyboard.press("r")
        first.keyboard.press("r")
        screenshot(first, "town-siting")
        click(first, '[data-vp="ok"]')
        finish_build(first,"cafe")
        click(first, '.tm-cafe [data-resident$="_r0"]')
        screenshot(first, "town-cafe")
        first.locator("#modal-foot button").first.click()
        click(first, '[data-op="next_day"]')
        assert engine.tycoon_status(rid)["last"]["facilities"]["cafe"]["served"] == 3
        first.click("#modal-close")
        first.click('#tm-pins [data-site="home"]')
        first.wait_for_selector("#tm-living")
        click(first, '#cf-panel [data-op="relocate"]')
        first.locator("#tm-living").get_by_text(re.compile("好友|相识|陌生")).first.wait_for()
        screenshot(first, "town-housing")
        first.locator("#modal-foot button").last.click()
        plugin._on_init_chat(SimpleNamespace(character_names=["测试员"]))
        second = window("?view=world&space_id=" + rid)
        second.click('#tm-pins [data-site="cafe"]')
        click(second, '.tm-cafe [data-op="expand"]')
        second.locator("#modal-foot button").first.click()
        click(second, '[data-op="next_day"]')
        click(second, '[data-op="next_day"]')
        second.click('[data-open="arcade"]')
        click(second, '.tm-arcade [data-op="resume"]')
        second.click('.tm-arcade [data-op="construct"]')
        click(second, '[data-vp="ok"]')
        finish_build(second,"arcade")
        assert second.locator('.tm-arcade [data-resident$="_r0"]').is_disabled()
        second.click('#cf-panel [data-op="roster"]')
        second.wait_for_selector("#tm-candidate")
        assert "角色管理 · 晨星" in second.locator("#tm-candidate").inner_text()
        second.click("#modal-close")
        second.close()
        second = window()
        second.click("#btn-hub-char-mgr")
        second.click("#btn-cm-town")
        second.get_by_text("选择岗位和床位", exact=True).click()
        second.wait_for_selector("#tm-candidate")
        assert second.locator("#tm-candidate option:checked").inner_text() == "角色管理 · 晨星"
        assert "专精" in second.locator("#tm-skill").inner_text()
        screenshot(second, "town-recruit")
        click(second, '#cf-panel [data-op="recruit"]')
        assert len(engine.tycoon_status(rid)["residents"]) == 5
        assert any(r.get("source_actor_id") == profile["actor_id"] for r in engine.tycoon_status(rid)["residents"].values())
        second.locator("#tm-living").get_by_text("晨星", exact=True).wait_for()
        second.locator("#modal-foot button").last.click()
        click(second, '[data-op="next_day"]')
        first.locator("#tm-result").get_by_text("第 4 天", exact=False).wait_for()
        screenshot(first, "town-office")
        second.click('#cf-panel [data-op="report"]')
        second.wait_for_selector("#cf-report")
        second.click('#tm-orders summary')
        assert "原料 #" in second.locator("#cf-report").inner_text()
        assert "较上日" in second.locator("#cf-report").inner_text()
        screenshot(second, "town-report")
        second.click("#modal-close")
        second.wait_for_timeout(500)
        second.click('[data-vp="business"]')
        screenshot(second, "town-map")
        second.click('#tm-pins [data-site="arcade"]')
        first.click('[data-open="arcade"]')
        click(second, '#tm-transfer [data-op="transfer"]')
        first.locator(".tm-arcade .tm-current").get_by_text("小满").wait_for()
        second.click("#modal-close")
        second.click('[data-vp="buy_land"]')
        cell(second, 61, 20)
        screenshot(second,"town-land")
        click(second, '[data-vp="ok"]')
        assert 39 in engine.tycoon_status(rid)["land"]["owned"]
        from plugins.nanami_world.tycoon.planning import Planner, GROUND
        with engine._lock:
            planner = Planner(engine._simulation_locked(rid))
            x,y = next((x,y) for y in [46,49] for x in range(57,71)
                       if planner.tile(x,y) in GROUND and (x,y) not in planner.props)
        second.click('[data-vp="pave"]')
        cell(second,x,y)
        cell(second,x,y)
        screenshot(second,"town-road")
        click(second,'[data-vp="ok"]')
        assert engine.tycoon_status(rid)["today"]["planning"] == 163
        first.wait_for_function("() => state.snap.tycoon.today.planning === 163")
        assert engine._world["spaces"][rid]["tiles"][f"{x},{y}"] == "cobble"
        hub = window()
        hub.click("#btn-hub-char-mgr")
        hub.wait_for_selector("#cm-actor-list .cm-actor-row")
        names = hub.locator("#cm-actor-list").inner_text()
        assert names.count("晨星") == 1 and not any(n in names for n in ("小满","小禾","夏树","阿澄")), names
        screenshot(hub, "town-characters")
        for page in (hub, second, first):
            page.close()
        assert not errors, errors
        print("Edge", browser.version, "镇长双窗口回放通过", engine.tycoon_status(rid)["accounts"])
        return

    first.select_option("#cf-mode", "cafe")
    first.get_by_text("创建并进入", exact=True).last.click()
    first.wait_for_selector("#cf-panel")
    rid = next(iter(engine._world["tycoon_by_realm"]))
    click(first, '#cf-panel [data-speed="0"]')
    for op in ("coffee_beans", "milk", "brew", "cancel_brew", "brew", "open"):
        click(first, f'#cf-panel [data-op="{op}"]')
    click(first, '#cf-panel [data-speed="8"]')
    first.locator("#cf-inventory").get_by_text("拿铁 1 杯").wait_for()
    click(first, '#cf-panel [data-speed="0"]')
    advance_to(520)
    first.locator("#cf-line").get_by_text("排队 2 人").wait_for()
    first.click("#modal-close")
    first.click('#cafe-bar [data-op="panel"]')
    click(first, '#cf-panel [data-op="sell"]')
    first.click('#cf-panel [data-op="report"]')
    first.wait_for_selector("#cf-report")
    assert "利润 15 G" in first.locator("#cf-report").inner_text()
    first.click("#modal-close")

    plugin._on_init_chat(SimpleNamespace(character_names=["测试员"]))
    sid = engine.tycoon_status(rid)["shop"]["space_id"]
    second = window("?view=world&space_id=" + sid)
    second.wait_for_selector("#cafe-bar")
    second.click('#cafe-bar [data-op="panel"]')
    click(second, '#cf-panel [data-op="hire"]')
    for op in ("upgrade", "undo_machine", "redo_machine", "helper"):
        click(second, f'#cf-panel [data-op="{op}"]')
    second.check("#cf-warehouse")
    click(second, '#cf-panel [data-op="milk"]')
    click(second, '#cf-panel [data-op="haul"]')
    assert engine.tycoon_status(rid)["storage"]["milk"] == 10
    advance_to(550)
    assert "haul" not in engine.tycoon_status(rid)["shop"]
    assert len(engine.tycoon_status(rid)["employees"]) == 2
    assert len(engine._tycoon_clocks[rid].clients) == 2
    assert engine.tycoon_status(rid)["slots"] == 2
    advance_to(1410)
    second.locator("#cf-head").get_by_text("23:30").wait_for()
    click(second, '#cf-panel [data-op="skip_night"]')
    click(second, '#cf-panel [data-op="open"]')
    first.locator("#cf-date").get_by_text("第 2 天").wait_for()
    assert engine.tycoon_status(rid)["clock"]["minute"] == 1800
    assert engine.tycoon_status(rid)["accounts"]["treasury"] == 19530
    assert engine.tycoon_status(rid)["shop"]["open"]
    second.click("#modal-close")
    for page, count in ((second, 1), (first, 0)):
        with page.expect_response(lambda r: r.url.endswith("tycoon_status") and r.request.post_data_json["values"].get("leave")):
            page.click("#btn-go-hub")
        timer = engine._tycoon_clocks.get(rid)
        assert (len(timer.clients) if timer else 0) == count
    assert not errors, errors
    print("Edge", browser.version, "双窗口回放通过", engine.tycoon_status(rid)["accounts"])


def main():
    from playwright.sync_api import sync_playwright

    with TemporaryDirectory() as temp, sync_playwright() as pw:
        if "--town" in sys.argv:
            cfg = Path(temp)/"config"
            cfg.mkdir()
            (cfg/"characters.yaml").write_text("- name: 晨星\n  character_brief: 喜欢读书\n", encoding="utf8")
        plugin = NanamiWorldPlugin()
        registry = PluginCapabilityRegistry()
        registry.set_settings_ui_plugin_context(plugin.plugin_id, plugin.plugin_version)
        plugin.initialize(registry, WORLD_CODE, SimpleNamespace(project_data_dir=Path(temp)))
        try:
            actions = {a.id: a.run for p in registry.frontend_config_contributions
                       if p.page_id == "world_canvas" for a in p.actions}
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                replay(plugin, actions, browser)
            finally:
                browser.close()
        finally:
            plugin.shutdown()


if __name__ == "__main__":
    main()
