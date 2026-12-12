"""七海千秋 · 文字世界（nanami_world）：Shinsekai 像素风自定义文字世界插件。"""

from __future__ import annotations

from .metadata import PLUGIN_AUTHOR, PLUGIN_DESCRIPTION, PLUGIN_ID, PLUGIN_NAME, PLUGIN_VERSION


def plugin_logger(name: str):
    """Attach the plugin identity in Shinsekai and support offline tools."""
    try:
        from sdk.logging import get_logger
    except ImportError:
        import logging
        return logging.getLogger(name)
    return get_logger(name, plugin_id=PLUGIN_ID)
