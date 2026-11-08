#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mod store - opens RuneForge mod store in a WebView2 window."""

import json
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import requests
import webview
import websocket

from utils.core.logging import get_named_logger
from utils.core.paths import get_state_dir, get_user_data_dir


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
        args.Cancel = True
        uri = args.Uri
        origin = args.InitiatingOrigin
        if uri.startswith("ltk://install"):
            if origin == "https://runeforge.dev" or origin.startswith("https://") and origin.endswith(".runeforge.dev"):
                self._handle_install_link(uri, origin)
            else:
                log.info(f"[ModStore] Blocked an external app link: {_redact(uri)} from {_redact(origin)}")
        else:
            log.info(f"[ModStore] LaunchingExternalUriScheme on {_redact(origin)}: Uri={_redact(uri)}")

    def _on_navigation_starting(self, sender, args):
        uri = args.Uri
        if uri.startswith("ltk:"):
            args.Cancel = True
            p = urlparse(self.core.Source)
            origin = f"{p.scheme}://{p.hostname}"
            self._handle_install_link(uri, origin)
        else:
            log.info(f"[ModStore] NavigationStarting on {_redact(self.core.Source)}: Uri={_redact(args.Uri)}")

    def _handle_install_link(self, uri, origin):
        p = urlparse(origin)
        if not (uri.startswith("ltk://install") and p.scheme == "https" and (p.hostname == "runeforge.dev" or p.hostname and p.hostname.endswith(".runeforge.dev"))):
            log.info(f"[ModStore] Blocked install link: {_redact(uri)} from {_redact(origin)}")
            return
        parsed = urlparse(uri)
        qs = parse_qs(parsed.query)
        url = qs.get("url", [""])[0]
        name = qs.get("name", [""])[0]
        author = qs.get("author", [""])[0]
        source = qs.get("source", [""])[0]
        host = urlparse(url).netloc
        if url.startswith("https") and (host == "runeforge.dev" or host.endswith(".runeforge.dev")):
            page_url = self.core.Source
            parts = urlparse(page_url).path.strip("/").split("/")
            slug = parts[1] if len(parts) > 1 and parts[0] == "mods" else ""
            info = {"url": url, "name": name, "author": author, "pageUrl": page_url, "slug": slug}
            threading.Thread(target=self.start_install, args=(info,), daemon=True).start()
        else:
            log.info(f"[ModStore] Install link refused: {_redact(uri)}")

    def start_install(self, info):
        log.info(f"[ModStore] start_install: name={info.get('name', '')}, slug={info.get('slug', '')}")

    def _on_download_starting(self, sender, args):
        p = urlparse(self.core.Source)
        is_runeforge = p.scheme == "https" and p.hostname and (p.hostname == "runeforge.dev" or p.hostname.endswith(".runeforge.dev"))
        if not is_runeforge:
            log.info(f"[ModStore] DownloadStarting on {_redact(self.core.Source)}: Uri={_redact(args.DownloadOperation.Uri)}, ResultFilePath={Path(args.ResultFilePath).name}")
            return

        suffix = Path(args.ResultFilePath).suffix.lower()
        if suffix in (".fantome", ".modpkg", ".zip"):
            from pengu.communication.mod_store_handlers import store_downloads_dir
            args.ResultFilePath = str(store_downloads_dir() / f"{uuid.uuid4().hex}{suffix}")
            log.info(f"[ModStore] DownloadStarting on {_redact(self.core.Source)}: {Path(args.ResultFilePath).name}")
        else:
            log.info(f"[ModStore] DownloadStarting on {_redact(self.core.Source)}: {Path(args.ResultFilePath).name} (suffix {suffix})")
            return

        page_url = self.core.Source
        page_parts = urlparse(page_url).path.strip("/").split("/")
        slug = page_parts[1] if len(page_parts) > 1 and page_parts[0] == "mods" else ""

        def _on_state_changed(sender_state, args_state):
            op = sender_state
            state = str(op.State)
            if state == "Completed":
                threading.Thread(target=self.start_install, args=({"file": str(op.ResultFilePath), "pageUrl": page_url, "slug": slug},), daemon=True).start()
            elif state == "Interrupted":
                log.info("[ModStore] Download interrupted: " + Path(str(op.ResultFilePath)).name + " (" + str(op.InterruptReason) + ")")
                Path(str(op.ResultFilePath)).unlink(missing_ok=True)

        args.DownloadOperation.StateChanged += _on_state_changed

    def _on_new_window_requested(self, sender, args):
        log.info(f"[ModStore] NewWindowRequested on {_redact(self.core.Source)}: Uri={_redact(args.Uri)}")

    def download_signed(self, url: str) -> Path:
        """Download a signed URL to store_downloads_dir(). Returns the saved Path."""
        from config import APP_VERSION
        from pengu.communication.mod_store_handlers import store_downloads_dir

        resp = requests.get(
            url,
            stream=True,
            timeout=60,
            allow_redirects=True,
            headers={"User-Agent": f"Rose/{APP_VERSION}"},
        )

        if resp.status_code == 403:
            raise RuntimeError("The link has expired. Press Install again.")
        if resp.status_code in (404, 410):
            raise RuntimeError("The mod's file is gone.")
        if resp.status_code == 429:
            raise RuntimeError("RuneForge is busy.")
        resp.raise_for_status()

        # Determine file name and suffix
        content_disp = resp.headers.get("Content-Disposition", "")
        filename = ""
        if "filename=" in content_disp:
            filename = content_disp.split("filename=")[1].split(";")[0].strip().strip('"').strip("'")

        if not filename:
            filename = urlparse(url).path.split("/")[-1] or ""

        suffix = Path(filename).suffix.lower()
        first_chunk = b""
        if suffix not in (".fantome", ".modpkg", ".zip"):
            first_chunk = next(resp.iter_content(4))
            if first_chunk[:4] != b"PK\x03\x04":
                raise RuntimeError("That download is not a mod file")
            suffix = ".zip"  # PK header or no name → .zip
            filename = ""

        # Save to store_downloads_dir
        dest = store_downloads_dir() / f"{uuid.uuid4().hex}{suffix}"
        written = 0
        try:
            with dest.open("wb") as f:
                if first_chunk:
                    f.write(first_chunk)
                    written += len(first_chunk)
                for chunk in resp.iter_content(chunk_size=8192):
                    f.write(chunk)
                    written += len(chunk)
                    if written > 1_000_000_000:
                        raise RuntimeError("File too large (over 1 GB)")
        except BaseException:
            dest.unlink(missing_ok=True)
            raise
        finally:
            resp.close()

        log.info("[ModStore] Downloaded " + dest.name)
        return dest

    def request_rose(self, type: str, data: dict, timeout: float = 120) -> dict:
        """Send a request to Rose's bridge and return the response dict."""
        port_file = get_state_dir() / "bridge_port.txt"
        try:
            port = int(port_file.read_text().strip())
        except (FileNotFoundError, ValueError):
            raise RuntimeError("Start Rose first")

        request_id = uuid.uuid4().hex
        message = {**data, "type": type, "requestId": request_id}
        expected_type = type + "-response"

        try:
            ws = websocket.create_connection(f"ws://127.0.0.1:{port}", timeout=timeout)
        except (ConnectionRefusedError, OSError) as e:
            raise RuntimeError("Start Rose first") from e
        try:
            ws.send(json.dumps(message))
            deadline = time.monotonic() + timeout
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"Request {type} timed out after {timeout}s")
                try:
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    raise TimeoutError(f"Request {type} timed out after {timeout}s")
                try:
                    msg = json.loads(raw)
                except (json.JSONDecodeError, TypeError):
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("requestId") == request_id and msg.get("type") == expected_type:
                    return msg
        finally:
            ws.close()

    def run(self):
        webview.start(
            private_mode=False,
            storage_path=str(get_user_data_dir() / "store-webview"),
        )


def main():
    ModStore().run()


if __name__ == "__main__":
    main()
