"""Timed keyboard crossings, with other saves, events and a running clock.

Run with Python, Playwright and installed Edge. Uses an isolated data root.
The webview transport is a loopback Playwright route, not the desktop shell.
"""
import argparse
import json
import statistics
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.parse import unquote, urlparse

from _shinsekai import WORLD_CODE
from plugins.nanami_world.plugin import NanamiWorldPlugin
from sdk.register import PluginCapabilityRegistry


def run(plugin, registry, browser, count, repeats, living):
    actions = {a.id: a.run for p in registry.frontend_config_contributions
               if p.page_id == "world_canvas" for a in p.actions}
    engine = plugin._engine
    for i in range(count-1):
        engine.create_tycoon("archive"+str(i), mode="town", start="settlement", seed=i+1)
    info = engine.create_tycoon("河岸", mode="town", start="grown", seed=42, living=living)
    rid = info["realm_id"]
    sid = rid+"_market"
    pid = engine.player_actor_id(rid)
    lot = next(b for b in engine._world["spaces"][rid]["buildings"] if b["interior_space_id"] == sid)
    # Realistic history. A portal crossing should not re-read years of events.
    with engine._events_path.open("ab") as fh:
        fh.write((json.dumps({"kind":"example","payload":{"text":"a"*96}}).encode()+b"\n")*22000)
    print("bytes", engine._world_path.stat().st_size, engine._events_path.stat().st_size, flush=True)
    costs, replies, errors = {}, [], []

    def track(name):
        original = getattr(engine, name)
        def timed(*args, **kwargs):
            start = time.perf_counter()
            try:
                return original(*args, **kwargs)
            finally:
                costs.setdefault(name, []).append((time.perf_counter()-start)*1000)
        setattr(engine, name, timed)

    for key in ("snapshot_for_ui","_save_world_locked","read_recent_events",
                "player_interact_front","_advance_tycoon_locked","list_host_characters"):
        track(key)
    web = (WORLD_CODE/"web").resolve()

    def route(request):
        url = urlparse(request.request.url)
        path = unquote(url.path).lstrip("/")
        if url.hostname=="localhost" and "/actions/" in path:
            key=path.rsplit("/",1)[-1]
            start=time.perf_counter()
            result=actions[key](request.request.post_data_json["values"])
            if not result["ok"]:
                errors.append((key,result.get("error")))
            if key=="player_interact":
                replies.append([round((time.perf_counter()-start)*1000,1),
                                len(json.dumps(result,ensure_ascii=False).encode())])
            request.fulfill(json={"result":result})
            return
        asset=(web/path).resolve()
        if url.hostname=="localhost" and asset.is_relative_to(web) and asset.is_file():
            request.fulfill(path=asset)
        else:
            request.fulfill(status=404,body="")

    def speed(value):
        rev = engine.tycoon_status(rid)["revision"]
        engine.tycoon_command(dict(realm_id=rid,operation="speed",speed=value,
                                   command_id=f"v{rev}",expected_revision=rev))

    speed(0)
    path=engine.plan_actor_route(pid,rid,lot["door_x"],lot["door_y"]-1,reach=0,stride=100,avoid_actors=True)
    assert path
    for (a,b),(x,y) in zip(path,path[1:]):
        assert engine.step_player_move(pid,x-a,y-b,space_id=rid)["moved"]
    page=browser.new_page(viewport={"width":1280,"height":720})
    if living:
        from experiment_tycoon_council_ui import install_meter
        install_meter(page)
    page.set_default_timeout(8000)
    page.route("**/*",route)
    page.on("pageerror",lambda err:errors.append(str(err)))
    try:
        page.goto("http://localhost/world.html?view=world&space_id="+rid)
        page.wait_for_function("()=>state.snap?.tycoon?.realm_id && window.CafeUI")
        page.wait_for_timeout(750)
        page.evaluate("()=>{closeModal();setUiMode('roam')}")
        page.wait_for_function("()=>ROAM_POS.active && !roamSpawnInFlight")
        if living:
            # Use a genuine keyboard gesture before sampling the post-gain bus.
            page.keyboard.press("Shift")
            page.wait_for_function("()=>TownAudio.settings().playing && townSignal()>0.0001")
        page.evaluate("""()=>{
          window.crossings=[];
          addEventListener('keydown',e=>{
            if(e.key!=='e'||e.repeat)return;
            const sid=state.windowSpaceId,t=performance.now(),row={gap:0};
            let previous=t;
            function sample(){
              const now=performance.now();
              row.gap=Math.max(row.gap,Math.round(now-previous));
              previous=now;
            }
            window.crossings.push(row);
            function first(){
              sample();
              if(sid===state.windowSpaceId||!ROAM_POS.active||roamInteractBusy||ROAM_POS.sid!==state.windowSpaceId)
                return requestAnimationFrame(first);
              row.ready=Math.round(performance.now()-t);
              const x=ROAM_POS.gx,y=ROAM_POS.gy;
              function step(){
                sample();
                if(ROAM_POS.gx!==x||ROAM_POS.gy!==y||ROAM_POS.moving){
                  row.move=Math.round(performance.now()-t);return;
                }
                requestAnimationFrame(step);
              }
              requestAnimationFrame(()=>{row.frame=Math.round(performance.now()-t);step()});
            }
            requestAnimationFrame(first);
          },true);
        }""")
        for rate in (1,8):
            speed(rate)
            costs.clear()
            replies.clear()
            for n in range(2*repeats):
                direction="w" if n%2 else "s"
                page.keyboard.down(direction)
                page.wait_for_function("()=>state.playerPrompt?.kind==='portal'")
                page.keyboard.up(direction)
                page.wait_for_function("()=>!ROAM_POS.moving")
                page.keyboard.press("e")
                page.wait_for_function("()=>window.crossings.at(-1)?.ready>0")
                # Actually take a step, then face the door for the return trip.
                page.keyboard.down(direction)
                page.wait_for_function("()=>window.crossings.at(-1)?.move>0")
                page.keyboard.up(direction)
                if living:
                    audio = page.evaluate("()=>TownAudio.settings()")
                    assert audio["now"] == "willow" and audio["playing"] and audio["starts"] == 1, audio
                    page.wait_for_function("()=>townSignal()>0.0001")
                page.wait_for_function("()=>!ROAM_POS.moving")
            rows=page.evaluate("()=>window.crossings.splice(0)")
            print("speed",rate,"ms max frame gap/ready/next painted frame/movement",rows,
                  "request ms/bytes",replies,flush=True)
            print("median/max ms",{k:(round(statistics.median(v),1),round(max(v),1))
                                    for k,v in list(costs.items()) if v},flush=True)
            assert len(replies)==len(rows)==2*repeats and not errors, errors
            if living:
                print("Audible loop after each crossing", audio["now"], "starts",audio["starts"],flush=True)
    except Exception:
        print("page",errors,page.evaluate("""()=>[state.uiMode,state.windowSpaceId,
          state.playerPrompt,ROAM_POS,window.crossings]"""))
        raise
    finally:
        page.close()


def main():
    from playwright.sync_api import sync_playwright
    args = argparse.ArgumentParser()
    args.add_argument("--worlds",type=int,default=8)
    args.add_argument("--pairs",type=int,default=4)
    args.add_argument("--chat",action="store_true")
    args.add_argument("--living",action="store_true")
    cfg=args.parse_args()
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        registry=PluginCapabilityRegistry()
        plugin=NanamiWorldPlugin()
        registry.set_settings_ui_plugin_context(plugin.plugin_id,plugin.plugin_version)
        plugin.initialize(registry,WORLD_CODE,SimpleNamespace(project_data_dir=Path(temp)))
        try:
            if cfg.chat:
                plugin._on_init_chat(SimpleNamespace(character_names=["晨星"]))
            browser=pw.chromium.launch(channel="msedge",headless=True)
            try:
                run(plugin,registry,browser,cfg.worlds,cfg.pairs,cfg.living)
            finally:
                browser.close()
        finally:
            plugin.shutdown()


if __name__=="__main__":
    main()
