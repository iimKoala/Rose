#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mod store - opens RuneForge mod store in a WebView2 window."""

import threading
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import webview

from utils.core.logging import get_named_logger
from utils.core.paths import get_user_data_dir


log = get_named_logger("mod_store", "mod_store")


def _redact(uri: str) -> str:
    try:
        parsed = urlparse(uri)
        host = parsed.hostname or ""
        port = f":{parsed.port}" if parsed.port else ""
        netloc = f"{host}{port}"

        extra = ""
        if parsed.scheme == "ltk" and parsed.query:
            qs = parse_qs(parsed.query)
            url_param = qs.get("url", [""])[0]
            if url_param:
                extra = " (url: " + _redact(url_param) + ")"

        if parsed.query:
            qs = parse_qs(parsed.query)
            query_parts = [f"{key}=…" for key in qs]
            query = "?" + "&".join(query_parts)
        else:
            query = ""

        return f"{parsed.scheme}://{netloc}{parsed.path}{query}{extra}"
    except Exception:
        return "<unparseable>"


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
        self.core.LaunchingExternalUriScheme += self._on_launching_external_uri_scheme
        self.core.NavigationStarting += self._on_navigation_starting
        self.core.DownloadStarting += self._on_download_starting
        self.core.NewWindowRequested += self._on_new_window_requested

    def _on_launching_external_uri_scheme(self, sender, args):
        uri = args.Uri
        if uri.startswith("ltk://install"):
            args.Cancel = True
            parsed = urlparse(uri)
            qs = parse_qs(parsed.query)
            url = qs.get("url", [""])[0]
            name = qs.get("name", [""])[0]
            author = qs.get("author", [""])[0]
            source = qs.get("source", [""])[0]
            host = urlparse(url).netloc
            if url.startswith("https") and (host == "runeforge.dev" or host.endswith(".runeforge.dev")):
                page_url = self.core.Source
                slug = page_url.split("/")[-1] if page_url else ""
                info = {"url": url, "name": name, "author": author, "pageUrl": page_url, "slug": slug}
                threading.Thread(target=self.start_install, args=(info,), daemon=True).start()
            else:
                log.info(f"[ModStore] LaunchingExternalUriScheme refused: {_redact(uri)}")
        else:
            log.info(f"[ModStore] LaunchingExternalUriScheme on {_redact(self.core.Source)}: Uri={_redact(args.Uri)}")

    def _on_navigation_starting(self, sender, args):
        uri = args.Uri
        if uri.startswith("ltk:"):
            args.Cancel = True
            parsed = urlparse(uri)
            qs = parse_qs(parsed.query)
            url = qs.get("url", [""])[0]
            name = qs.get("name", [""])[0]
            author = qs.get("author", [""])[0]
            source = qs.get("source", [""])[0]
            host = urlparse(url).netloc
            if url.startswith("https") and (host == "runeforge.dev" or host.endswith(".runeforge.dev")):
                page_url = self.core.Source
                slug = page_url.split("/")[-1] if page_url else ""
                info = {"url": url, "name": name, "author": author, "pageUrl": page_url, "slug": slug}
                threading.Thread(target=self.start_install, args=(info,), daemon=True).start()
            else:
                log.info(f"[ModStore] NavigationStarting refused: {_redact(uri)}")
        else:
            log.info(f"[ModStore] NavigationStarting on {_redact(self.core.Source)}: Uri={_redact(args.Uri)}")

    def start_install(self, info):
        log.info(f"[ModStore] start_install: name={info['name']}, slug={info['slug']}")

    def _on_download_starting(self, sender, args):
        log.info(f"[ModStore] DownloadStarting on {_redact(self.core.Source)}: Uri={_redact(args.DownloadOperation.Uri)}, ResultFilePath={Path(args.ResultFilePath).name}")

    def _on_new_window_requested(self, sender, args):
        log.info(f"[ModStore] NewWindowRequested on {_redact(self.core.Source)}: Uri={_redact(args.Uri)}")

    def run(self):
        webview.start(
            private_mode=False,
            storage_path=str(get_user_data_dir() / "store-webview"),
        )


def main():
    ModStore().run()


if __name__ == "__main__":
    main()
