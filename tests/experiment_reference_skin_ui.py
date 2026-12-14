"""Exercise the installed page and plugin in a temporary project, with synthetic artwork."""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlparse, unquote
import os

from playwright.sync_api import sync_playwright
from experiment_tycoon_characters import directory, runtime, WORLD_CODE
from test_reference_skin import prepare, skins, SheetAdapter


def check_menu_roster(page, shot):
    """Check the rendered row and one actual promenade frame after removal."""
    pending = page.locator("#cm-host-list .cm-host-row", has_text="初南")
    pending.wait_for()
    assert pending.evaluate("""row => {
        const normal = getComputedStyle(document.querySelector('.cm-actor-row:not(.active)'));
        const name = row.querySelector('span');
        return name.clientWidth > 0 && getComputedStyle(name).color === normal.color
            && getComputedStyle(row).backgroundColor === normal.backgroundColor;
    }""")
    shot("host-row")
    pending.get_by_role("button", name="导入").click()
    imported = page.locator("#cm-actor-list .cm-actor-row", has_text="初南")
    imported.click()
    page.locator("#cm-hero-name", has_text="初南").wait_for()
    page.click("#btn-cm-remove")
    page.click("#modal-foot .danger")
    pending.wait_for()
    assert imported.count() == 0
    page.click("#btn-menu-box-close")
    page.wait_for_function("() => state.view === 'hub'")
    # Observe drawing rather than only checking the character manager's count.
    frame = page.evaluate("""async () => {
        const actors = state.snap.actors, drawn = [], draw = window.pdSprite;
        window.pdSprite = (app, ...rest) => {
            drawn.push(actors.find(a => a.appearance === app)?.actor_id);
            return draw(app, ...rest);
        };
        try { await new Promise(requestAnimationFrame); }
        finally { window.pdSprite = draw; }
        return {drawn, players:actors.filter(a => a.is_player).length,
                expected:getCmManagedActors(state.snap).list.map(a => a.actor_id)};
    }""")
    assert frame["players"] == 3 and len(frame["expected"]) == 2, frame
    assert sorted(frame["drawn"]) == sorted(frame["expected"]), frame
    shot("parade")
    page.click("#btn-hub-char-mgr")


def run(browser, chat):
    web = (WORLD_CODE/"web").resolve()
    model = SheetAdapter()
    with directory() as data, patch.object(skins, "host_generator", side_effect=lambda: nullcontext(model)):
        prepare(data)
        with runtime(data) as (plugin, call):
            if chat:
                plugin._on_init_chat(SimpleNamespace(character_names=["清筝"]))
            engine = plugin._engine
            engine.ensure_player_avatar(space_id="room_default")
            for i in range(2):
                town = call("tycoon_create", mode="town", start="settlement", seed=72+i)["tycoon"]
                engine.ensure_player_avatar(space_id=town["realm_id"])
            engine.switch_space("room_default")
            actor = call("import_actor", host_character="清筝", use_llm=False, map_style="doll")["actor"]
            page = browser.new_page(viewport=dict(width=1120 if chat else 1280, height=720))
            page.set_default_timeout(7200)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))

            def route(r):
                u = urlparse(r.request.url)
                path = unquote(u.path).lstrip("/")
                if u.hostname == "localhost" and "/actions/" in path:
                    name = path.rsplit("/", 1)[-1]
                    try:
                        response = call(name, **r.request.post_data_json["values"])
                    except Exception as exc:
                        errors.append((name, str(exc)))
                        response = dict(ok=False, error=str(exc))
                    r.fulfill(json={"result": response})
                    return
                asset = (web/path).resolve()
                if u.hostname == "localhost" and asset.is_relative_to(web) and asset.is_file():
                    r.fulfill(path=asset)
                else:
                    r.fulfill(status=404, body="")

            def shot(label):
                if os.environ.get("NANAMI_SKIN_SHOTS"):
                    page.screenshot(path=WORLD_CODE/"tmp"/f"ref-{label}.png")

            def stored():
                return next(a for a in plugin._engine.list_actors() if a["actor_id"] == actor["actor_id"])["appearance"]

            page.route("**/*", route)
            try:
                page.goto("http://localhost/world.html?view=characters")
                check_menu_roster(page, shot)
                page.locator(".cm-actor-row", has_text="清筝").first.click()
                page.click("#btn-cm-reference")
                toggles = page.locator("#sr-skills input")
                toggles.first.wait_for()
                assert toggles.count() == 3 and page.locator("#sr-skills input:checked").count() == 3
                for box in toggles.all():
                    box.uncheck()
                page.locator("#sr-thumbs button").nth(1).click()
                assert page.locator("#sr-skills input:checked").count() == 0
                page.click("#sr-run")
                page.locator("#sr-directions canvas").first.wait_for()
                assert page.locator("#sr-colors").is_hidden()
                assert "方案 1" in page.locator("#sr-options").inner_text()
                for box in toggles.all():
                    box.check()
                page.select_option('#sr-parts [aria-label="发型"]', "bob")
                page.select_option('#sr-parts [aria-label="服装"]', "uniform")
                page.select_option('#sr-parts [aria-label="配饰"]', "bow")
                page.click("#sr-run")
                page.locator("#sr-colors").wait_for()
                assert "突出轮廓" in page.locator("#sr-options").inner_text()
                page.locator("#sr-options button").nth(1).click()
                shot("quick")
                page.select_option('#sr-parts [aria-label="发型"]', "fluffy")
                page.select_option('#sr-parts [aria-label="服装"]', "highcollar")
                page.select_option('#sr-parts [aria-label="配饰"]', "shades")
                page.click("#sr-extra summary")
                page.select_option('#sr-gear [aria-label="身形"]', "tall")
                page.click("#sr-run")
                page.wait_for_function("()=>document.querySelector('#sr-size').textContent.includes('24 × 36')")
                assert page.locator("#sr-worn").inner_text() == "修长身形"
                assert page.locator("#sr-directions canvas").count() == 4
                shot("tall")
                page.select_option('#sr-gear [aria-label="身形"]', "regular")
                page.click("#sr-extra summary")
                page.select_option('#sr-parts [aria-label="配饰"]', "bow")
                page.select_option('#sr-parts [aria-label="发型"]', "buns")
                page.select_option('#sr-parts [aria-label="服装"]', "layered")
                page.click("#sr-run")
                page.locator('#sr-colors [aria-label="衣身颜色"]').wait_for()
                before = page.locator("#sr-options canvas").evaluate_all("items=>items.map(c=>c.toDataURL())")
                page.locator('#sr-colors [aria-label="衣身颜色"]').evaluate(
                    "el=>{el.value='#1fa357';el.dispatchEvent(new Event('change'))}")
                after = page.locator("#sr-options canvas").evaluate_all("items=>items.map(c=>c.toDataURL())")
                assert all(a != b for a, b in zip(before, after))
                page.get_by_text("还原配色", exact=True).click()
                assert before == page.locator("#sr-options canvas").evaluate_all("items=>items.map(c=>c.toDataURL())")
                page.select_option('#sr-parts [aria-label="服装"]', "wide")
                page.select_option('#sr-parts [aria-label="配饰"]', "ribbon")
                page.click("#sr-extra summary")
                page.select_option("#sr-gear [name=hat]", "rabbit")
                page.select_option("#sr-gear [name=bag]", "satchel")
                page.select_option("#sr-gear [name=prop]", "wheel")
                page.click("#sr-run")
                page.get_by_text("点击候选预览四向。", exact=True).wait_for()
                assert page.locator("#sr-worn").inner_text() == "兔耳帽 · 邮差包 · 纺车"
                assert page.locator("#sr-options canvas").first.get_attribute("height") == "40"
                page.select_option("#sr-gear [name=prop]", "none")
                page.click("#sr-run")
                page.wait_for_function("()=>document.querySelector('#sr-size').textContent.includes('24 × 40')")
                assert page.locator("#sr-worn").inner_text() == "兔耳帽 · 邮差包"
                page.check("#sr-vision")
                page.click('#skin-ref [data-mode="pixel"]')
                assert page.locator("#sr-vision").is_hidden() and page.locator("#sr-tools").is_hidden()
                assert page.locator("#sr-extra").is_hidden() and page.locator("#sr-parts").is_hidden()
                page.click("#sr-run")
                page.locator("#sr-options button:enabled").nth(1).click()
                assert page.locator("#sr-options canvas").count() == 3
                assert page.locator("#sr-options canvas").first.get_attribute("height") == "48"
                assert page.locator("#sr-directions canvas").count() == 0
                assert page.locator("#sr-turn").is_visible()
                shot("pixel")
                page.click('#skin-ref [data-mode="chibi"]')
                assert page.locator("#sr-assist").input_value() == "local"
                assert page.locator("#sr-brief").is_hidden()
                assert page.locator("#sr-vision").is_hidden()
                assert page.locator("#sr-tools").is_hidden()
                page.click("#sr-run")
                page.locator("#sr-directions canvas").first.wait_for()
                assert page.locator("#sr-directions canvas").count() == 4
                assert page.locator("#sr-turn").is_hidden()
                assert page.locator("#sr-options canvas").first.get_attribute("width") == "40"
                assert "本地绘制" in page.locator("#sr-status").inner_text()
                shot("chibi")
                page.select_option("#sr-assist", "text")
                assert "不发送图片" in page.locator("#sr-note").inner_text()
                page.select_option("#sr-assist", "vision")
                assert "多模态" in page.locator("#sr-note").inner_text()
                page.fill("#sr-brief", "蓝发，高筒靴")
                with patch.object(skins.text_compiler, "_ask_llm_json",
                                  return_value={"boot":6, "colors":{"hair_color":"#5362a7"}}) as ask:
                    page.click("#sr-run")
                    page.wait_for_function("()=>document.querySelector('#sr-status').textContent.includes('看图 LLM')")
                    assert ask.call_count == 1
                    assert "蓝发，高筒靴" in ask.call_args.args[1]
                assert page.locator('#sr-colors [aria-label="头发颜色"]').input_value() == "#5362a7"
                page.click("#sr-cancel")
                assert stored() == actor["appearance"]
                assert not model.requests
                page.click("#btn-cm-reference")
                page.click('#skin-ref [data-mode="detail"]')
                toggles.first.uncheck()
                page.click("#sr-run")
                page.locator("#sr-options button:enabled").nth(1).click()
                page.click("#sr-turn")
                if chat:
                    page.wait_for_function("()=>pendingSkinJobs.size>0")
                    page.click("#sr-cancel")
                    page.click("#btn-cm-reference")
                page.locator("#sr-directions canvas").first.wait_for()
                assert not toggles.first.is_checked()
                shot("detail")
                page.click("#sr-apply")
                assert stored() == actor["appearance"]
                page.click("#btn-cm-ap-save")
                page.wait_for_function("()=>!document.querySelector('#btn-cm-ap-save').disabled")
                assert stored()["custom_frames"]["w"] == 32 and len(model.requests) == 2
                assert stored()["custom_frames"]["left"]
                page.click("#btn-cm-ap-studio")
                page.locator("#sk-pv-left").wait_for()
                page.locator("#modal-foot .primary").click()
                page.locator("#sk-pv-left").wait_for(state="hidden")
                assert stored()["custom_frames"]["left"] and stored()["custom_frames"]["outlined"]
                page.click("#btn-cm-import-actor")
                page.locator("#imp-host-grid label", has_text="初南").click()
                page.locator("#imp-host-sources button", has_text="按立绘生成").click()
                page.click("#modal-foot .primary")
                page.set_viewport_size(dict(width=390, height=720))
                page.click('#skin-ref [data-mode="pixel"]')
                page.click("#sr-run")
                page.locator("#sr-options button:enabled").first.wait_for()
                assert page.locator("#skin-ref").evaluate("node=>node.scrollWidth<=node.clientWidth+1")
                assert len(model.requests) == 2
                page.click('#skin-ref [data-mode="chibi"]')
                page.click("#sr-run")
                page.locator("#sr-directions canvas").first.wait_for()
                assert page.locator("#skin-ref").evaluate("node=>node.scrollWidth<=node.clientWidth+1")
                shot("chibi-mobile")
                page.click('#skin-ref [data-mode="fast"]')
                page.click("#sr-run")
                page.locator("#sr-directions canvas").first.wait_for()
                page.wait_for_timeout(250)
                assert page.locator("#skin-ref").evaluate("node=>node.scrollWidth<=node.clientWidth+1")
                assert page.locator("#sr-directions").bounding_box()["y"] < page.locator("#skin-ref footer").bounding_box()["y"]
                shot("mobile")
                page.click("#sr-apply")
                page.locator("#skin-ref").wait_for(state="detached")
                page.set_viewport_size(dict(width=1280, height=800))
                page.goto("http://localhost/world.html?view=world")
                page.click("#btn-world-menu")
                page.click("#wm-import-actor")
                page.locator(".world-roster-row", has_text="清筝").get_by_text("换皮肤").click()
                page.click("#ap-reference")
                page.click("#sr-run")
                page.locator("#sr-directions canvas").first.wait_for()
                page.click("#sr-apply")
                assert "24×32" in page.locator("#ap-mode-badge").inner_text()
                page.locator("#modal-foot").get_by_text("取消").click()
                assert stored()["custom_frames"]["w"] == 32
                assert len(model.requests) == 2
                assert not errors, errors
                print("通过立绘选择、取消、四向生成、草稿保存、导入、窄屏和局内换肤检查，聊天会话", chat)
            except Exception:
                shot("failed")
                print(errors)
                raise
            finally:
                page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True, args=["--disable-gpu"])
        try:
            for active in (False, True):
                run(browser, active)
        finally:
            browser.close()
