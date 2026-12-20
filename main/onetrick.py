#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The OneTricks window: onetricks.gg in a window of Rose's own, opened from the tray menu or with Ctrl+X in
the League client (the ROSE-OneTrick plugin). A program of its own, like the Mod store; main/account_gui.py
starts it and finds its window again by the title."""

import webview

from utils.core.paths import get_user_data_dir

TITLE = "Rose - OneTricks"  # main/account_gui.py's ONETRICK_TITLE
URL = "https://www.onetricks.gg/"


def main():
    webview.create_window(TITLE, URL, width=1280, height=820)
    # Kept on disk, so the site's own choices (language, region) last between openings
    webview.start(private_mode=False, storage_path=str(get_user_data_dir() / "onetrick-webview"))


if __name__ == "__main__":
    main()
