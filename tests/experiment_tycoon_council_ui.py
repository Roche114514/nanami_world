"""Play the council, new jobs, profiles and daybook against a live isolated plugin and Edge."""
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse, unquote
import os
import sys

from experiment_tycoon_characters import WORLD_CODE, directory, fixture, runtime, sample, validate


def play(browser, chat, choice="arcade", width=1280, height=720):
    web = (WORLD_CODE/"web").resolve()
    with directory() as data:
        fixture(data, sample(False), False)
        with runtime(data) as (plugin, call):
            if chat:
                plugin._on_init_chat(SimpleNamespace(character_names=["清筝"]))
            call("import_actor", name="清筝",host_character="清筝", space_id="room_default",
                 use_llm=False, use_web=False, sprite_mode="host_pack", map_style="portrait")
            context = browser.new_context(viewport=dict(width=width, height=height))
            page = context.new_page()
            if choice=="audio":
                install_meter(page)
            if choice=="festival":
                # A second command resumes 3x after the mayor takes a job. An eager
                # advance click must not land while this response is in flight.
                page.add_init_script("""
                    const send=window.fetch;
                    window.resumeLocks=[];
                    window.fetch=async function(url,options){
                      const reply=await send.call(this,url,options);
                      if(String(url).includes("/actions/tycoon_clock") &&
                          JSON.parse(options.body).values.speed===3){
                        await new Promise(done=>setTimeout(done,320));
                        const button=document.querySelector('#tg-task [data-tg="advance"]');
                        window.resumeLocks.push(!button || button.disabled);
                      }
                      return reply;
                    };
                """)
            page.set_default_timeout(8500)
            issues = []
            page.on("pageerror", lambda exc: issues.append(str(exc)))

            def route(r):
                u = urlparse(r.request.url)
                path = unquote(u.path).lstrip("/")
                if u.hostname=="localhost" and "/actions/" in path:
                    name = path.rsplit("/",1)[-1]
                    try:
                        response = call(name, **r.request.post_data_json["values"])
                    except Exception as exc:
                        issues.append((name,str(exc)))
                        response = dict(ok=False,error=str(exc))
                    r.fulfill(json={"result":response})
                    return
                asset = (web / path).resolve()
                if u.hostname=="localhost" and asset.is_relative_to(web) and asset.is_file():
                    r.fulfill(path=asset)
                else:
                    r.fulfill(status=404,body="")

            def picture(label):
                if os.environ.get("TOWN_SHOTS"):
                    root = Path(os.environ["TOWN_SHOTS"])
                    root.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=root / f"{choice}-{width}-{label}.png")

            def click(s):
                page.click(s)
                page.wait_for_timeout(120)

            def guide(cmd):
                return '#tg-task [data-tg="'+cmd+'"]'

            def step():
                click(guide("advance"))
                page.wait_for_function("()=>CafeUI.current().clock.speed===0")
                page.wait_for_timeout(150)

            page.route("**/*",route)
            try:
                page.goto("http://localhost/world.html")
                click("#btn-mm-town")
                page.check("#cf-legacy")
                page.select_option("#cf-start","grown" if choice in ("festival","audio") else "settlement")
                click('#modal-foot .primary')
                page.wait_for_selector("#tg-task" if choice in ("festival","audio") else guide("meeting"))
                rid=page.evaluate("()=>CafeUI.current().realm_id")
                def info():
                    return plugin._engine.tycoon_status(rid)
                click('#cafe-bar [data-speed="0"]')
                picture("opening")
                if choice=="audio":
                    audio_check(page, click, info, picture, plugin._engine, rid, route, issues)
                    print("通过 经营音频")
                    return
                if choice=="festival":
                    festival(page,click,info,picture,step,guide)
                    locks = page.evaluate("()=>window.resumeLocks")
                    assert locks and all(locks), locks
                    validate(plugin._engine._world)
                    assert not issues,issues
                    print("通过 文娱经营",info()["arts"]["earnings"],info()["today"]["day"])
                    return
                click(guide("meeting"))
                assert page.locator("[data-agenda]").count()==5
                click('[data-agenda="'+choice+'"]')
                if choice=="arcade":
                    page.check("#tc-ship")
                picture("meeting")
                click("#tc-vote")
                if choice=="trade":
                    click(guide("work/trade"))
                    step()
                    assert info()["today"]["exports"]==100
                else:
                    click('[data-vp="ok"]')
                    click(guide("work/build"))
                    step()
                    assert not info()["development"]["project"]
                    if choice=="arcade":
                        step()
                        assert info()["today"]["exports"]==100
                    if choice in ("arcade","cafe"):
                        click(guide("menu/"+choice))
                        click('[data-op="assign"]:enabled')
                        click("#modal-close")
                        step()
                        assert info()["plans"][choice]["served"]>=1
                    elif choice=="kitchen":
                        click(guide("cook"))
                        click("[data-cook]")
                        step()
                        assert info()["development"]["meals"]>0
                    elif choice=="hut":
                        click(guide("menu/hire"))
                        assert "清筝" in page.locator("#tm-candidate option:checked").inner_text()
                        assert "热饭" in page.locator("#tr-hint").inner_text()
                        cabin = page.locator("#tm-vacancy option").filter(has_text="木屋").first
                        page.select_option("#tm-vacancy", cabin.get_attribute("value"))
                        click('[data-op="recruit"]')
                        click("#modal-close")
                        assert len(info()["residents"])==5
                        guest_id = next(a for a,r in info()["residents"].items() if r["source"]=="pack")
                        assert info()["residents"][guest_id]["room"]==rid+"_hut1"
                        page.wait_for_function("""()=>document.querySelector('[data-site="hut1"]')?.textContent.includes('1 人')""")
                picture("outcome")
                if choice in ("cafe","arcade","kitchen"):
                    click(guide("report"))
                    page.wait_for_selector("#cf-report")
                    picture("daybook")
                    click("#modal-close")
                click('#cafe-bar [data-op="panel"]')
                click("#tm-people")
                assert page.locator("#tr-list .tr-face > *").count()==len(info()["residents"])
                if choice=="hut":
                    page.wait_for_function("""aid=>document.querySelector('[data-profile="'+aid+'"] img')?.naturalWidth>0""",arg=guest_id)
                picture("handbook")
                click("#tr-list button")
                page.fill("#tr-hobby","画地图")
                click('#modal-foot .primary')
                page.wait_for_function("()=>Object.values(CafeUI.current().residents)[0].profile.hobby==='画地图'")
                click('#tr-talk [data-say="今天建了什么？"]')
                page.wait_for_function("()=>document.getElementById('tr-reply').textContent.length>1")
                page.fill("#tr-question","周末有游客来吗？")
                page.press("#tr-question","Enter")
                page.wait_for_function("()=>document.getElementById('tr-reply').textContent.includes('位游客')")
                picture("profile")
                click("#modal-close")
                assert not issues, issues
                validate(plugin._engine._world)
                print("通过", choice, width, "有聊天" if chat else "无聊天", info()["today"]["cash"])
            except Exception:
                picture("failed")
                print("页面错误",issues,page.evaluate("()=>window.TownAudio?.settings()"))
                raise
            finally:
                context.close()


def festival(page,click,info,picture,step,guide):
    def desk(button):
        click('#cafe-bar [data-op="panel"]')
        click(button)

    desk("#tm-journal")
    click('[data-journal="chapter"]')
    picture("chapter")
    click('[data-journal="calendar"]')
    picture("calendar")
    click('[data-outing="games"]')
    page.wait_for_selector('[data-outing=""]')
    assert info()["outings"]["plan"]==dict(day=2,event="games")
    click('#modal-close')
    for key in ("studio","hall"):
        desk("#tm-arts")
        click(f'[data-build="{key}"]')
        click('[data-vp="ok"]')
        click(guide("work/build"))
        for _ in range(15):
            step()
            if not info()["development"]["project"]:
                break
        assert key in info()["development"]["built"],info()["development"]["activity"]
        picture(key)
    for key in ("stream","practice","concert","merch"):
        desk("#tm-arts")
        if key in ("stream","practice"):
            page.select_option("#tf-other",info()["arts"]["available"][1])
            page.fill("#tf-title","星空晚风")
        click(f'[data-arts="{key}"]')
        page.wait_for_selector("#tf-status")
        if key=="concert":
            picture("tickets")
            click('[data-arts="cancel"]')
            page.wait_for_selector("#tf-title")
            assert info()["today"]["arts"]["refund"]>0
            click('[data-arts="concert"]')
            page.wait_for_selector("#tf-status")
        click('#modal-close')
        before=info()["today"]["day"]
        desk('[data-op="next_day"]')
        page.wait_for_function("n=>CafeUI.current().today.day>n",arg=before)
        assert info()["arts"]["history"][-1]["result"]=="完成",info()["arts"]["history"][-1]
        if key=="practice":
            assert info()["last"]["tourism"]["served"]>0
        if key=="concert":
            click('#cf-panel [data-op="report"]')
            page.wait_for_selector("#cf-report")
            picture("concert")
        click("#modal-close")
    desk("#tm-arts")
    picture("history")
    assert info()["arts"]["sold"]>0
    click("#modal-close")
    desk('[data-open="cafe"]')
    for level in range(2,5):
        click('[data-op="expand"]')
        page.wait_for_function("n=>CafeUI.current().plans.cafe.level===n",arg=level)
    click("#modal-close")
    picture("level4")


def audio_check(page, click, info, picture, engine, rid, route, issues):
    def stats():
        return page.evaluate("()=>TownAudio.settings()")

    def played():
        page.wait_for_function("()=>TownAudio.settings().now==='willow'&&TownAudio.settings().playing")
        state=stats()
        assert abs(state["duration"]-36*420/88)<.1 and not state["failed"],state
        assert state["starts"]==1,state
        page.wait_for_function("()=>window.townSignal()>0.0001")
        print("播放",state["title"],round(state["duration"],2),flush=True)

    def advance(n):
        with engine._lock:
            engine._advance_tycoon_locked(rid,n)
        page.evaluate("()=>runAction('get_world_snapshot',{space_id:state.windowSpaceId})")

    played()
    click("#btn-town-bgm")
    assert not stats()["playing"]
    click("#btn-town-bgm")
    played()
    click("#btn-ingame-settings")
    click('#ig-settings-host [data-stab="audio"]')
    page.locator("#ig-rng-town-bgm").fill("35")
    page.locator("#ig-rng-effects").fill("60")
    assert stats()["volume"]==.35 and stats()["effects"]==.6
    picture("audio")
    click("#modal-close")
    click('#cafe-bar [data-op="journal"]')
    click('[data-outing="games"]')
    page.wait_for_selector('[data-outing=""]')
    click("#modal-close")
    for n in (180, 360, 180, 180, 540):
        advance(n)
        played()
    assert stats()["effectCount"]>=3,stats()
    assert info()["today"]["day"]==2
    validate(engine._world)
    page.evaluate("()=>window.dispatchEvent(new Event('pagehide'))")
    assert not stats()["playing"]
    page.evaluate("()=>window.dispatchEvent(new Event('pageshow'))")
    played()
    second=page.context.new_page()
    try:
        second.on("pageerror", lambda exc: issues.append(str(exc)))
        second.set_default_timeout(8500)
        second.route("**/*",route)
        second.goto("http://localhost/world.html")
        second.click("#btn-mm-town")
        second.click('#tg-saves [data-town-index="0"]')
        second.wait_for_function("()=>TownAudio.settings().playing")
        page.wait_for_function("()=>TownAudio.settings().yielded&&!TownAudio.settings().playing")
        prefs=second.evaluate("()=>TownAudio.settings()")
        assert prefs["effects"]==.6 and prefs["volume"]==.35 and prefs["now"]=="willow"
        page.bring_to_front()
        click("#cf-guide")
        played()
        second.wait_for_function("()=>TownAudio.settings().yielded&&!TownAudio.settings().playing")
        click("#modal-close")
    finally:
        second.close()
    click("#btn-go-hub")
    page.wait_for_function("()=>!TownAudio.settings().playing")
    assert not issues,issues


def install_meter(page):
    # Read the output bus after its gain, while leaving the original speakers connected.
    page.add_init_script("""
      const orig=AudioNode.prototype.connect;
      let meter;
      AudioNode.prototype.connect=function(...args){
        if(args[0]===this.context.destination&&this.context.sampleRate===32000){
          meter=this.context.createAnalyser();
          meter.fftSize=2048;
          orig.call(this,meter);
        }
        return orig.apply(this,args);
      };
      window.townSignal=()=>{
        if(!meter)return 0;
        const samples=new Float32Array(meter.fftSize);
        meter.getFloatTimeDomainData(samples);
        return Math.sqrt(samples.reduce((s,f)=>s+f*f,0)/samples.length);
      };
    """)


def main():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        edge=pw.chromium.launch(channel="msedge",headless=True)
        try:
            if "--audio" in sys.argv or "--all" in sys.argv:
                play(edge,False,"audio",1100,720)
            if "--audio" in sys.argv:
                return
            if "--festival" in sys.argv or "--all" in sys.argv:
                play(edge,True,"festival",1280,760)
            if "--festival" in sys.argv:
                return
            if "--pack" in sys.argv:
                play(edge,True,"hut",1024,640)
                return
            play(edge,False)
            play(edge,True,"kitchen",800,600)
            if "--all" in sys.argv:
                for i,key in enumerate(("trade","hut","cafe")):
                    play(edge,bool(i%2),key,1024,640)
        finally:
            edge.close()


if __name__=="__main__":
    main()
