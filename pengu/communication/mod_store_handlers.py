#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mod Store message handlers
Mixed into MessageHandler; kept separate so the mod store code stays in a small file.
"""

import json
import logging
from pathlib import Path

from utils.core.paths import get_user_data_dir

log = logging.getLogger(__name__)


def store_downloads_dir() -> Path:
    """Return the store-downloads directory under Rose's user data, creating it if missing."""
    d = get_user_data_dir() / "store-downloads"
    d.mkdir(parents=True, exist_ok=True)
    return d


class ModStoreHandlersMixin:
    """Mod Store handlers. Needs self._send_response(message: str) from MessageHandler."""

    def _route_mod_store_message(self, payload_type: str, payload: dict) -> bool:
        """Handle a mod-store-* message. Returns False if the type isn't a mod store message."""
        routes = {
            "mod-store-install": self._handle_mod_store_install,
            "mod-store-skins": self._handle_mod_store_skins,
            "mod-store-champions": self._handle_mod_store_champions,
            "mod-store-installed": self._handle_mod_store_installed,
        }
        handler = routes.get(payload_type)
        if handler is None:
            return False
        handler(payload)
        return True

    def _send_mod_store_response(self, request: dict, payload: dict) -> None:
        """Send a response back to the plugin via WebSocket."""
        payload['requestId'] = request.get('requestId')
        self._send_response(json.dumps(payload))

    def _store_download_path(self, raw) -> Path | None:
        """Return a Path only if raw names an existing .fantome/.modpkg/.zip file inside store_downloads_dir()."""
        p = Path(raw)
        if not p.is_file():
            log.warning("Store download path refused: %s (not a file)", raw)
            return None
        try:
            if not p.resolve().is_relative_to(store_downloads_dir().resolve()):
                log.warning("Store download path refused: %s (outside store-downloads)", raw)
                return None
        except (OSError, ValueError):
            log.warning("Store download path refused: %s", raw)
            return None
        if p.suffix not in (".fantome", ".modpkg", ".zip"):
            log.warning("Store download path refused: %s (bad suffix)", raw)
            return None
        return p

    def _handle_mod_store_install(self, payload: dict) -> None:
        """Install a mod."""
        self._send_mod_store_response(payload, {"type": "mod-store-install-response", "success": False, "error": "Not built yet"})

    def _handle_mod_store_skins(self, payload: dict) -> None:
        """List available skins from the mod store."""
        self._send_mod_store_response(payload, {"type": "mod-store-skins-response", "success": False, "error": "Not built yet"})

    def _handle_mod_store_champions(self, payload: dict) -> None:
        """List available champions from the mod store."""
        self._send_mod_store_response(payload, {"type": "mod-store-champions-response", "success": False, "error": "Not built yet"})

    def _handle_mod_store_installed(self, payload: dict) -> None:
        """List installed mods from the mod store."""
        self._send_mod_store_response(payload, {"type": "mod-store-installed-response", "success": False, "error": "Not built yet"})
