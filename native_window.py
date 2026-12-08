"""Launch the world canvas in a standalone browser window."""

from __future__ import annotations

import ctypes
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlsplit, urlunsplit

from .settings import SettingsStore, WorldSettings, _as_bool

_PAGE_PATHS = (
    "/api/plugins/community.nanami.world/frontend/world_canvas",
    "/api/plugins/nanami_world/frontend/world_canvas",
)
_TICKET_TTL = 90
_WINDOW_KEYS = ("window_width", "window_height", "window_mode")
_WIN_SW_MAXIMIZE = 3
_WIN_SW_RESTORE = 9
_WIN_SWP_NOZORDER = 0x0004
_WIN_SWP_SHOWWINDOW = 0x0040
_WIN_MONITOR_DEFAULTTONEAREST = 2
_WIN_VK_F11 = 0x7A
_WIN_KEYEVENTF_KEYUP = 0x0002
_WIN_TITLE_MARKERS = ("七海千秋", "文字世界", "nanami_world", "127.0.0.1", "localhost")


def _clear_saved_window_placement(profile: Path) -> None:
    """Clear Chromium's remembered app window bounds and disable background residency."""
    prefs_path = profile / "Default" / "Preferences"
    if not prefs_path.is_file():
        return
    try:
        data = json.loads(prefs_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    changed = False
    browser = data.get("browser")
    if isinstance(browser, dict):
        for key in ("window_placement", "app_window_placement", "app_window_placement_v2"):
            if key in browser:
                browser.pop(key, None)
                changed = True
    bg = data.get("background_mode")
    if not isinstance(bg, dict) or bg.get("enabled") is not False:
        data["background_mode"] = {"enabled": False}
        changed = True
    if not changed:
        return
    try:
        tmp = prefs_path.with_name(f"{prefs_path.name}.nanami.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, prefs_path)
    except OSError:
        return


def _is_profile_locked(profile: Path) -> bool:
    """Return True if a Chromium instance currently holds a lock on this profile directory."""
    if sys.platform == "win32":
        lockfile = profile / "lockfile"
        if not lockfile.exists():
            return False
        try:
            lockfile.unlink()
            return False
        except OSError:
            return True
    singleton = profile / "SingletonLock"
    return singleton.exists() or singleton.is_symlink()


def _cleanup_stale_session_profiles(base_dir: Path) -> None:
    """Remove previously spawned overflow session profiles that are no longer locked."""
    if not base_dir.is_dir():
        return
    try:
        entries = list(base_dir.iterdir())
    except OSError:
        return
    for entry in entries:
        if not entry.is_dir() or not entry.name.startswith("session_"):
            continue
        if _is_profile_locked(entry):
            continue
        shutil.rmtree(entry, ignore_errors=True)


def _select_launch_profile(data_root: Path) -> Path:
    """Pick an unlocked profile directory so Chromium never merges into a stale background process."""
    base_dir = data_root / "window_profile"
    base_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_stale_session_profiles(base_dir)
    primary = base_dir / "active"
    if not _is_profile_locked(primary):
        primary.mkdir(parents=True, exist_ok=True)
        _clear_saved_window_placement(primary)
        return primary
    overflow = base_dir / f"session_{secrets.token_hex(6)}"
    overflow.mkdir(parents=True, exist_ok=True)
    return overflow


def _get_win32_user32():
    """Return user32 WinDLL with explicit 64-bit-safe argtypes and restypes."""
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    user32.EnumWindows.argtypes = [enum_proc, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.IsZoomed.restype = wintypes.BOOL
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetClientRect.restype = wintypes.BOOL
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
    user32.keybd_event.restype = None
    return user32, enum_proc, _MONITORINFO


def _snapshot_windows_chromium_hwnds() -> set[int]:
    """Return currently visible top-level Chromium window handles on Windows."""
    if sys.platform != "win32":
        return set()
    try:
        user32, enum_proc, _monitor_info_cls = _get_win32_user32()
        hwnds: set[int] = set()
        cls_buf = ctypes.create_unicode_buffer(64)

        @enum_proc
        def _enum_cb(hwnd: int, _lparam: int) -> int:
            if user32.IsWindowVisible(hwnd) and user32.GetClassNameW(hwnd, cls_buf, 64):
                if cls_buf.value.startswith("Chrome_WidgetWin_"):
                    hwnds.add(int(hwnd))
            return 1

        user32.EnumWindows(_enum_cb, 0)
        return hwnds
    except Exception:  # noqa: BLE001
        return set()


def _apply_windows_window_geometry(
    before_hwnds: set[int],
    width: int,
    height: int,
    mode: str,
    *,
    launched_pid: int = 0,
    timeout: float = 12.0,
) -> bool:
    """Locate the newly opened Chromium app window and enforce exact size/maximize/fullscreen."""
    if sys.platform != "win32":
        return False
    try:
        from ctypes import wintypes

        user32, _enum_proc, _MONITORINFO = _get_win32_user32()

        def _window_title(hwnd: int) -> str:
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            return buf.value

        def _window_pid(hwnd: int) -> int:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            return int(pid.value)

        def _window_rect(hwnd: int) -> wintypes.RECT:
            rect = wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            return rect

        def _client_rect(hwnd: int) -> wintypes.RECT:
            rect = wintypes.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(rect))
            return rect

        def _monitor_info(hwnd: int):
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(_MONITORINFO)
            mon = user32.MonitorFromWindow(hwnd, _WIN_MONITOR_DEFAULTTONEAREST)
            if mon and user32.GetMonitorInfoW(mon, ctypes.byref(info)):
                return info
            sw = int(user32.GetSystemMetrics(0) or 1920)
            sh = int(user32.GetSystemMetrics(1) or 1080)
            info.rcMonitor = wintypes.RECT(0, 0, sw, sh)
            info.rcWork = wintypes.RECT(0, 0, sw, sh)
            return info

        def _is_fullscreen(hwnd: int) -> bool:
            info = _monitor_info(hwnd)
            mon_w = info.rcMonitor.right - info.rcMonitor.left
            mon_h = info.rcMonitor.bottom - info.rcMonitor.top
            if mon_w <= 0 or mon_h <= 0:
                return False
            crect = _client_rect(hwnd)
            cw = crect.right - crect.left
            ch = crect.bottom - crect.top
            return cw >= mon_w - 4 and ch >= mon_h - 4

        def _is_candidate(hwnd: int) -> bool:
            if not user32.IsWindowVisible(hwnd):
                return False
            # Exclude owned helper popups / tool windows.
            if user32.GetWindow(hwnd, 4):  # GW_OWNER
                return False
            rect = _window_rect(hwnd)
            return (rect.right - rect.left) >= 160 and (rect.bottom - rect.top) >= 120

        deadline = time.monotonic() + timeout
        target_hwnd: int | None = None
        fallback_hwnd: int | None = None
        fallback_seen_at = 0.0

        while time.monotonic() < deadline:
            current = _snapshot_windows_chromium_hwnds()
            added = [h for h in current - before_hwnds if _is_candidate(h)]
            for h in added:
                if launched_pid and _window_pid(h) == launched_pid:
                    target_hwnd = h
                    break
                title = _window_title(h)
                if any(marker in title for marker in _WIN_TITLE_MARKERS):
                    target_hwnd = h
                    break
            if target_hwnd is not None:
                break
            if added:
                if fallback_hwnd not in added:
                    fallback_hwnd = added[0]
                    fallback_seen_at = time.monotonic()
                elif time.monotonic() - fallback_seen_at >= 0.45:
                    target_hwnd = fallback_hwnd
                    break
            time.sleep(0.05)

        if target_hwnd is None:
            return False

        # Give Chromium a brief moment to finish initial frame placement.
        time.sleep(0.15)
        if not user32.IsWindow(target_hwnd):
            return False

        if mode == "maximized":
            for _ in range(3):
                user32.ShowWindow(target_hwnd, _WIN_SW_MAXIMIZE)
                time.sleep(0.18)
                if user32.IsZoomed(target_hwnd):
                    break
            return True

        if mode == "fullscreen":
            for _ in range(2):
                if _is_fullscreen(target_hwnd):
                    return True
                if user32.IsZoomed(target_hwnd):
                    user32.ShowWindow(target_hwnd, _WIN_SW_RESTORE)
                    time.sleep(0.08)
                user32.SetForegroundWindow(target_hwnd)
                time.sleep(0.08)
                if user32.GetForegroundWindow() == target_hwnd:
                    user32.keybd_event(_WIN_VK_F11, 0x57, 0, 0)
                    time.sleep(0.03)
                    user32.keybd_event(_WIN_VK_F11, 0x57, _WIN_KEYEVENTF_KEYUP, 0)
                time.sleep(0.35)
            return _is_fullscreen(target_hwnd)

        # mode == "window": enforce exact requested dimensions centered inside monitor work area.
        info = _monitor_info(target_hwnd)
        work = info.rcWork
        work_w = max(320, work.right - work.left)
        work_h = max(240, work.bottom - work.top)
        target_w = min(width, work_w)
        target_h = min(height, work_h)
        pos_x = work.left + max(0, (work_w - target_w) // 2)
        pos_y = work.top + max(0, (work_h - target_h) // 2)

        for _ in range(3):
            if user32.IsZoomed(target_hwnd):
                user32.ShowWindow(target_hwnd, _WIN_SW_RESTORE)
                time.sleep(0.06)
            user32.SetWindowPos(
                target_hwnd,
                0,
                int(pos_x),
                int(pos_y),
                int(target_w),
                int(target_h),
                _WIN_SWP_NOZORDER | _WIN_SWP_SHOWWINDOW,
            )
            time.sleep(0.18)
            rect = _window_rect(target_hwnd)
            if (
                not user32.IsZoomed(target_hwnd)
                and abs((rect.right - rect.left) - target_w) <= 16
                and abs((rect.bottom - rect.top) - target_h) <= 16
            ):
                break
        return True
    except Exception:  # noqa: BLE001
        return False


def _schedule_windows_geometry(
    before_hwnds: set[int],
    width: int,
    height: int,
    mode: str,
    *,
    launched_pid: int = 0,
) -> None:
    if sys.platform != "win32":
        return
    threading.Thread(
        target=_apply_windows_window_geometry,
        args=(before_hwnds, width, height, mode),
        kwargs={"launched_pid": launched_pid},
        name="nanami-window-geometry",
        daemon=True,
    ).start()


def _validate_url(value: object) -> tuple[str, str, str]:
    error = "独立窗口只允许打开本机 Bridge 的文字世界页面。"
    if not isinstance(value, str) or len(value) > 8192:
        raise ValueError(error)
    if any(ord(char) <= 32 or ord(char) == 127 or char == "\\" for char in value):
        raise ValueError(error)
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError:
        raise ValueError(error) from None
    host = url.hostname
    if url.scheme not in {"http", "https"} or host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError(error)
    authority = "[::1]" if host == "::1" else host
    if port is not None:
        authority += f":{port}"
    if url.netloc.lower() != authority or port == 0:
        raise ValueError(error)

    path = unquote(url.path)
    if path not in {page + suffix for page in _PAGE_PATHS for suffix in ("", "/", "/world.html")}:
        raise ValueError(error)
    if path in _PAGE_PATHS:
        path += "/"
    query = parse_qs(url.query)
    # Only game routing parameters belong in browser history or the app command line.
    routing = {key: query[key][0] for key in ("space_id", "view", "mode") if key in query}
    credential = next((query[key][0] for key in ("shinsekai_bridge_token", "token", "bridge_token") if key in query), "")
    if credential and (not credential.isascii() or not all(33 <= ord(char) <= 126 for char in credential)):
        raise ValueError(error)
    origin = urlunsplit((url.scheme, authority, "", "", ""))
    clean_url = urlunsplit((url.scheme, authority, path, urlencode(routing), ""))
    return clean_url, origin, credential


def standalone_link(value: object) -> str:
    clean_url, origin, credential = _validate_url(value)
    if not credential:
        return clean_url

    # Startup URLs and cookies can be persisted by browsers. Redeem the credential
    # once through a no-store response, then use it only in the page's request headers.
    ticket = secrets.token_urlsafe(24)
    redeemed = False

    class HandoffHandler(BaseHTTPRequestHandler):
        timeout = 2

        def log_message(self, _format: str, *_args: object) -> None:
            pass

        def do_POST(self) -> None:
            nonlocal redeemed
            if self.headers.get("Origin") != origin or self.path != f"/{ticket}":
                self.send_error(404)
                return
            body = credential.encode("ascii")
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            redeemed = True

    try:
        server = HTTPServer(("127.0.0.1", 0), HandoffHandler)
    except OSError:
        raise ValueError("无法建立独立窗口的本地连接。") from None
    server.timeout = 1
    port = server.server_port

    def serve_ticket() -> None:
        deadline = time.monotonic() + _TICKET_TTL
        with server:
            while not redeemed and time.monotonic() < deadline:
                server.handle_request()

    threading.Thread(target=serve_ticket, name="nanami-window-handoff", daemon=True).start()
    return f"{clean_url}#native_auth={port}.{ticket}"


def find_chromium() -> tuple[str, str] | None:
    if sys.platform == "win32":
        browsers = (
            ("edge", ("msedge.exe",), "Microsoft/Edge/Application"),
            ("chrome", ("chrome.exe",), "Google/Chrome/Application"),
            ("brave", ("brave.exe",), "BraveSoftware/Brave-Browser/Application"),
        )
    else:
        browsers = (
            ("edge", ("microsoft-edge", "microsoft-edge-stable"), "Microsoft Edge"),
            ("chrome", ("google-chrome", "google-chrome-stable"), "Google Chrome"),
            ("brave", ("brave-browser", "brave"), "Brave Browser"),
            ("chromium", ("chromium", "chromium-browser"), "Chromium"),
        )
    for launcher, names, install_dir in browsers:
        for name in names:
            executable = shutil.which(name)
            if executable:
                return launcher, executable
        if sys.platform == "win32":
            for env_key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
                if root := os.environ.get(env_key):
                    candidate = Path(root) / install_dir / names[0]
                    if candidate.is_file():
                        return launcher, str(candidate)
        elif sys.platform == "darwin":
            for root in (Path("/Applications"), Path.home() / "Applications"):
                candidate = root / f"{install_dir}.app" / "Contents" / "MacOS" / install_dir
                if candidate.is_file():
                    return launcher, str(candidate)
    return None


def open_native_window(values: Mapping, settings_store: SettingsStore, data_root: Path) -> dict:
    url = standalone_link(values.get("url"))
    current = settings_store.reload()
    prefs = WorldSettings.from_mapping({
        "window_width": values.get("width", current.window_width),
        "window_height": values.get("height", current.window_height),
        "window_mode": values.get("mode", current.window_mode),
    })
    browser = find_chromium()
    if browser is None:
        launcher = "browser_fallback"
        try:
            opened = webbrowser.open_new(url)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            return {"ok": False, "launched": False, "error": "系统浏览器启动失败，请使用备用链接。"}
        message = "已在系统浏览器中打开文字世界，可用 F11 切换全屏。"
    else:
        launcher, executable = browser
        mode_flag = {
            "window": f"--window-size={prefs.window_width},{prefs.window_height}",
            "maximized": "--start-maximized",
            "fullscreen": "--start-fullscreen",
        }[prefs.window_mode]
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS if sys.platform == "win32" else 0
        before_hwnds = _snapshot_windows_chromium_hwnds()
        try:
            profile = _select_launch_profile(data_root)
            command = [
                executable,
                f"--app={url}",
                "--new-window",
                f"--user-data-dir={profile}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
                "--disable-extensions",
                "--disable-sync",
                "--disable-component-update",
                "--disable-background-networking",
                mode_flag,
            ]
            proc = subprocess.Popen(
                command,
                shell=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=creationflags,
            )
        except OSError:
            return {"ok": False, "launched": False, "error": "独立桌面窗口启动失败，请使用备用链接。"}
        _schedule_windows_geometry(
            before_hwnds,
            prefs.window_width,
            prefs.window_height,
            prefs.window_mode,
            launched_pid=int(getattr(proc, "pid", 0) or 0),
        )
        browser_name = {"edge": "Edge", "chrome": "Chrome", "brave": "Brave", "chromium": "Chromium"}[launcher]
        message = f"已通过 {browser_name} 打开独立游戏窗口。窗口模式可自由缩放，支持 F11 和游戏内全屏按钮。"

    if _as_bool(values.get("save_prefs"), True):
        current = settings_store.update({key: getattr(prefs, key) for key in _WINDOW_KEYS})
    return {
        "ok": True, "launched": True, "launcher": launcher,
        "width": prefs.window_width, "height": prefs.window_height, "mode": prefs.window_mode,
        "settings": {key: getattr(current, key) for key in _WINDOW_KEYS},
        "message": message,
    }
