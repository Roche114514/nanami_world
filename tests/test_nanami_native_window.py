"""Standalone launch actions through the initialized plugin and SDK registry."""

import json
import secrets
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from _shinsekai import WORLD_CODE

from plugins.nanami_world import native_window
from plugins.nanami_world.plugin import NanamiWorldPlugin
from plugins.nanami_world.settings import SETTINGS_FILENAME, SettingsStore, WorldSettings
from plugins.nanami_world.world_page import CANVAS_PAGE_ID
from sdk.register import PluginRegister


PAGE_URL = "http://127.0.0.1:8765/api/plugins/community.nanami.world/frontend/world_canvas/"


class NativeWindowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        plugin = NanamiWorldPlugin()
        self.data_root = self.root / "plugins" / plugin.plugin_id
        self.settings_path = self.data_root / SETTINGS_FILENAME
        SettingsStore(self.settings_path).update({"heartbeat_enabled": False})
        register = PluginRegister()
        register.set_settings_ui_plugin_context(plugin.plugin_id, plugin.plugin_version)
        plugin.initialize(register, WORLD_CODE, SimpleNamespace(project_data_dir=self.root))
        self.addCleanup(plugin.shutdown)
        register.clear_settings_ui_plugin_context()
        self.page = next(p for p in register.frontend_page_contributions if p.page_id == CANVAS_PAGE_ID)
        config = next(p for p in register.frontend_config_contributions if p.page_id == CANVAS_PAGE_ID)
        self.actions = {action.id: action.run for action in config.actions}

    def launch(self, **kwargs):
        return self.actions["open_native_window"]({"url": PAGE_URL, **kwargs})

    def test_registered_tool_page_and_actions(self):
        self.assertTrue(self.page.show_in_sidebar)
        self.assertEqual(self.page.nav_icon, "sparkles")
        self.assertEqual(self.page.nav_label, "文字世界")
        self.assertIn("open_native_window", self.actions)
        settings = self.actions["get_plugin_settings"]({})["settings"]
        self.assertEqual(settings["window_mode"], "window")
        self.assertTrue(settings["sidebar_open_launcher"])

    @patch.object(native_window, "_schedule_windows_geometry")
    @patch.object(native_window.subprocess, "Popen")
    @patch.object(native_window, "find_chromium")
    def test_app_modes(self, find_browser, popen, schedule_geom):
        for launcher, executable, mode, flag in (
            ("edge", "msedge.exe", "window", "--window-size=1600,960"),
            ("chrome", "chrome.exe", "maximized", "--start-maximized"),
            ("edge", "msedge.exe", "fullscreen", "--start-fullscreen"),
        ):
            with self.subTest(launcher=launcher, mode=mode):
                find_browser.return_value = (launcher, executable)
                result = self.launch(width=1600, height=960, mode=mode)
                self.assertTrue(result["ok"] and result["launched"])
                self.assertEqual((result["launcher"], result["mode"]), (launcher, mode))
                command = popen.call_args.args[0]
                self.assertEqual(command[0], executable)
                self.assertIn(f"--app={PAGE_URL}", command)
                self.assertIn("--new-window", command)
                self.assertIn("--disable-background-mode", command)
                self.assertIn(f"--user-data-dir={self.data_root / 'window_profile' / 'active'}", command)
                self.assertIn(flag, command)
                self.assertEqual(sum(arg.startswith(("--window-size=", "--start-")) for arg in command), 1)
                self.assertFalse(popen.call_args.kwargs["shell"])
                self.assertEqual(popen.call_args.kwargs["stdout"], native_window.subprocess.DEVNULL)
                self.assertEqual(popen.call_args.kwargs["stderr"], native_window.subprocess.DEVNULL)
                self.assertEqual(schedule_geom.call_args.args[1:], (1600, 960, mode))

    @patch.object(native_window, "_schedule_windows_geometry")
    @patch.object(native_window.subprocess, "Popen")
    @patch.object(native_window, "find_chromium", return_value=("edge", "msedge.exe"))
    def test_clamps_persists_and_loads_preferences(self, _find_browser, popen, _schedule_geom):
        result = self.launch(width=25, height="9000", mode="invalid")
        self.assertEqual((result["width"], result["height"], result["mode"]), (800, 4320, "window"))
        self.assertIn("--window-size=800,4320", popen.call_args.args[0])
        saved = SettingsStore(self.settings_path).get()
        self.assertEqual((saved.window_width, saved.window_height, saved.window_mode), (800, 4320, "window"))
        result = self.launch(width=9000, height=-1, mode="maximized", save_prefs=False)
        self.assertEqual((result["width"], result["height"], result["mode"]), (7680, 600, "maximized"))
        result = self.launch()
        self.assertEqual((result["width"], result["height"], result["mode"]), (800, 4320, "window"))
        self.assertEqual(SettingsStore(self.settings_path).get(), saved)
        self.assertFalse(saved.heartbeat_enabled)

    @patch.object(native_window.subprocess, "Popen")
    @patch.object(native_window, "find_chromium", return_value=None)
    @patch.object(native_window.webbrowser, "open_new", return_value=True)
    def test_system_browser_fallback(self, open_browser, _find_browser, popen):
        url = "https://[::1]:9000/api/plugins/nanami_world/frontend/world_canvas/world.html?space_id=room_default"
        result = self.launch(url=url)
        self.assertEqual(result["launcher"], "browser_fallback")
        self.assertTrue(result["launched"])
        open_browser.assert_called_once_with(url)
        popen.assert_not_called()
        open_browser.return_value = False
        self.assertFalse(self.launch()["ok"])

    @patch.object(native_window.subprocess, "Popen", side_effect=OSError("launch failed"))
    @patch.object(native_window, "find_chromium", return_value=("edge", "msedge.exe"))
    def test_launch_failure_does_not_save_preferences(self, _find_browser, _popen):
        result = self.launch(width=2222)
        self.assertFalse(result["ok"] or result["launched"])
        self.assertEqual(SettingsStore(self.settings_path).get().window_width, 1440)

    @patch.object(native_window, "find_chromium")
    @patch.object(native_window.webbrowser, "open_new")
    def test_rejects_untrusted_urls_before_launch(self, open_browser, find_browser):
        page = urlsplit(PAGE_URL).path
        for url in (
            f"http://example.com{page}", f"http://127.0.0.2{page}", f"ftp://localhost{page}",
            f"file://localhost{page}", f"http://localhost@outside.test{page}",
            f"http://user:pass@localhost{page}", f"http://[::1]outside.test{page}",
            f"http://localhost:99999{page}", f"http://localhost{page}../world_canvas/",
            f"http://localhost{page}%2e%2e/world_canvas/", f"http://localhost{page}%252E%252E/",
            f"http://localhost{page}..\\world_canvas/", f"http://localhost{page}%2e%2e%2fworld_canvas/",
            PAGE_URL.rstrip("/") + "_other/", PAGE_URL + "js/menu_boxes.js",
            PAGE_URL.replace("community.nanami.world", "some.other.plugin"),
            PAGE_URL.replace("world_canvas", "world_settings"),
        ):
            with self.subTest(url=url):
                self.assertFalse(self.launch(url=url)["ok"])
        find_browser.assert_not_called()
        open_browser.assert_not_called()

    @patch.object(native_window, "_schedule_windows_geometry")
    @patch.object(native_window.subprocess, "Popen")
    @patch.object(native_window, "find_chromium", return_value=("chrome", "chrome.exe"))
    def test_bridge_credential_only_redeemed_once_and_never_written(self, _find_browser, popen, _schedule_geom):
        marker = secrets.token_urlsafe(24)
        SettingsStore(self.settings_path).update({"pixellab_api_key": secrets.token_urlsafe(24)})
        url = PAGE_URL + "?" + urlencode({"shinsekai_bridge_token": marker, "space_id": "room_default"})
        result = self.launch(url=url)
        self.assertTrue(result["ok"])
        self.assertEqual(set(result["settings"]), {"window_width", "window_height", "window_mode"})
        self.assertNotIn(marker, json.dumps(result))
        command = popen.call_args.args[0]
        self.assertNotIn(marker, " ".join(command))
        app_url = next(arg.removeprefix("--app=") for arg in command if arg.startswith("--app="))
        self.assertEqual(urlsplit(app_url).query, "space_id=room_default")
        origin = "http://127.0.0.1:8765"
        port, ticket = urlsplit(app_url).fragment.removeprefix("native_auth=").split(".")
        endpoint = f"http://127.0.0.1:{port}/{ticket}"
        with self.assertRaises(HTTPError) as err:
            urlopen(Request(endpoint, method="POST", headers={"Origin": "http://example.com"}), timeout=3)
        self.assertEqual(err.exception.code, 404)
        request = Request(endpoint, method="POST", headers={"Origin": origin})
        with urlopen(request, timeout=3) as response:
            self.assertEqual(response.read().decode(), marker)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.headers["Access-Control-Allow-Origin"], origin)
            self.assertIsNone(response.headers["Set-Cookie"])
        with self.assertRaises((URLError, ConnectionError)):
            urlopen(request, timeout=3)
        self.assertTrue((self.data_root / "window_profile" / "active").is_dir())
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(marker.encode(), path.read_bytes(), str(path.relative_to(self.root)))

    def test_legacy_settings_get_window_defaults(self):
        legacy = WorldSettings.from_mapping({"heartbeat_enabled": False})
        self.assertEqual((legacy.window_width, legacy.window_height, legacy.window_mode), (1440, 900, "window"))
        self.assertTrue(legacy.sidebar_open_launcher)
        self.assertEqual(WorldSettings.from_mapping(legacy.to_dict()), legacy)

    def test_clears_saved_chromium_window_placement_and_background_mode(self):
        profile = self.data_root / "window_profile" / "active"
        prefs_file = profile / "Default" / "Preferences"
        prefs_file.parent.mkdir(parents=True, exist_ok=True)
        prefs_file.write_text(json.dumps({
            "browser": {
                "window_placement": {"left": 0, "top": 0, "right": 800, "bottom": 600},
                "app_window_placement": {"_app": {"right": 900}},
                "custom_keep": True,
            },
            "background_mode": {"enabled": True},
        }), encoding="utf-8")
        native_window._clear_saved_window_placement(profile)
        cleaned = json.loads(prefs_file.read_text(encoding="utf-8"))
        self.assertNotIn("window_placement", cleaned["browser"])
        self.assertNotIn("app_window_placement", cleaned["browser"])
        self.assertTrue(cleaned["browser"]["custom_keep"])
        self.assertFalse(cleaned["background_mode"]["enabled"])

    def test_profile_isolation_when_primary_is_locked_and_stale_cleanup(self):
        base = self.data_root / "window_profile"
        stale = base / "session_old123"
        stale.mkdir(parents=True, exist_ok=True)
        (stale / "marker.txt").write_text("old", encoding="utf-8")
        primary = base / "active"
        primary.mkdir(parents=True, exist_ok=True)

        with patch.object(native_window, "_is_profile_locked", side_effect=lambda p: p == primary):
            picked = native_window._select_launch_profile(self.data_root)
        self.assertTrue(picked.name.startswith("session_"))
        self.assertEqual(picked.parent, base)
        self.assertFalse(stale.exists())

        with patch.object(native_window, "_is_profile_locked", return_value=False):
            picked_again = native_window._select_launch_profile(self.data_root)
        self.assertEqual(picked_again, primary)
        self.assertFalse(picked.exists())


if __name__ == "__main__":
    unittest.main()
