"""ModelScope downloads through the registered plugin actions, without a network dependency."""

import base64
import hashlib
import io
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image
from _shinsekai import WORLD_CODE

from plugins.nanami_world import PLUGIN_ID, danganronpa_catalog, sprite_pack
from plugins.nanami_world.plugin import NanamiWorldPlugin
from plugins.nanami_world.settings import SETTINGS_FILENAME, SettingsStore
from plugins.nanami_world.world_page import CANVAS_PAGE_ID
from sdk.register import PluginRegister


def png(color):
    buf = io.BytesIO()
    Image.new("RGB", (16, 24), color).save(buf, "PNG")
    return buf.getvalue()


class PixelPackTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "plugins" / PLUGIN_ID

    def test_download_merges_with_local_sprites_and_shares_one_job(self):
        plugin = NanamiWorldPlugin()
        SettingsStore(self.data / SETTINGS_FILENAME).update({"heartbeat_enabled": False})
        registry = PluginRegister()
        registry.set_settings_ui_plugin_context(plugin.plugin_id, plugin.plugin_version)
        plugin.initialize(registry, WORLD_CODE, SimpleNamespace(project_data_dir=self.root))
        self.addCleanup(plugin.shutdown)
        page = next(p for p in registry.frontend_config_contributions if p.page_id == CANVAS_PAGE_ID)
        actions = {a.id: a.run for a in page.actions}

        local, remote = png("red"), png("blue")
        sprite_pack.save_cached_sprite(self.data, "七海千秋", local, source="manual")
        dropin = sprite_pack.dropin_dir(self.data)
        dropin.mkdir()
        (dropin / "日向创.png").write_bytes(local)
        buf = io.BytesIO()
        catalog = danganronpa_catalog.list_catalog()
        with zipfile.ZipFile(buf, "w") as archive:
            for item in catalog:
                archive.writestr(f"pixel_sprite_cache/{item['key']}.png", remote)
        raw = buf.getvalue()
        release = threading.Event()

        def read_pack(url, timeout):
            self.assertEqual(url, sprite_pack._MODELSCOPE_URL)
            self.assertGreater(timeout, 0)
            self.assertTrue(release.wait(5))
            return io.BytesIO(raw)

        with patch.object(sprite_pack, "_MODELSCOPE_SIZE", len(raw)), \
                patch.object(sprite_pack, "_MODELSCOPE_SHA256", hashlib.sha256(raw).hexdigest()), \
                patch.object(sprite_pack.urllib.request, "urlopen", side_effect=read_pack) as request:
            first = actions["download_pixel_pack"]({"url": "https://example.invalid/"})
            second = actions["download_pixel_pack"]({})
            release.set()
            self.assertEqual(first["job_id"], second["job_id"])
            deadline = time.monotonic() + 10
            result = first
            while result["pending"] and time.monotonic() < deadline:
                time.sleep(0.02)
                result = actions["get_regen_job"]({"job_id": first["job_id"]})
            self.assertTrue(result["done"] and result["ok"], result.get("error"))
            self.assertEqual(result["imported_count"], len(catalog) - 2)
            self.assertEqual(result["skipped_existing"], 2)
            self.assertEqual(result["status"]["cached_count"], len(catalog))
            self.assertEqual(sprite_pack.download_modelscope_pack(self.data)["imported_count"], 0)
            request.assert_called_once()

        for name in ("七海千秋", "日向创"):
            data = actions["get_cached_pixel_sprite"]({"name": name})["sprite"]["image_data_url"]
            self.assertEqual(base64.b64decode(data.split(",")[1]), local)
        # Explicit local ZIP imports still replace matching entries.
        manual = actions["import_pixel_pack_zip"]({"zip_b64": base64.b64encode(raw).decode("ascii")})
        self.assertEqual(manual["imported_count"], len(catalog))
        self.assertEqual((sprite_pack.cache_dir(self.data) / "chiaki_nanami.png").read_bytes(), remote)

    def test_invalid_download_and_timeout_leave_cache_untouched(self):
        for size in (5, sprite_pack._MODELSCOPE_SIZE, sprite_pack._MODELSCOPE_SIZE + 1):
            with patch.object(sprite_pack.urllib.request, "urlopen", return_value=io.BytesIO(bytes(size))):
                with self.assertRaisesRegex(ValueError, "校验失败"):
                    sprite_pack.download_modelscope_pack(self.data)
        with patch.object(sprite_pack.urllib.request, "urlopen", side_effect=TimeoutError):
            with self.assertRaisesRegex(ValueError, "检查网络"):
                sprite_pack.download_modelscope_pack(self.data)
        self.assertFalse(sprite_pack.cache_dir(self.data).exists())

    def test_direct_links_point_to_the_verified_revision(self):
        for name in ("web/world.html", "README.md"):
            self.assertIn(sprite_pack._MODELSCOPE_URL, (WORLD_CODE / name).read_text(encoding="utf-8"))
