#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mod store - opens RuneForge mod store in a WebView2 window."""

import webview

from utils.core.logging import get_named_logger
from utils.core.paths import get_user_data_dir


log = get_named_logger("mod_store", "mod_store")


class ModStore:
    """Lifelong manager for the mod-store WebView2 window."""

    def __init__(self):
        self.core = None
        self.window = webview.create_window(
            "Rose - Mod store",
            "https://runeforge.dev/mods",
            width=1200,
            height=820,
        )
        self.window.events.before_show += self._before_show

    def _before_show(self, window):
        window.native.webview.CoreWebView2InitializationCompleted += self._on_initialization_completed

    def _on_initialization_completed(self, sender, args):
        self.core = sender.CoreWebView2
        log.info("[ModStore] WebView2 ready")

    def run(self):
        webview.start(
            private_mode=False,
            storage_path=str(get_user_data_dir() / "store-webview"),
        )


def main():
    ModStore().run()


if __name__ == "__main__":
    main()
