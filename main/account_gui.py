#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Account Switching GUI - Window for managing and switching between accounts
"""

import ctypes
import importlib.util
import subprocess
import sys
import threading
import tkinter as tk
import customtkinter as ctk
from pathlib import Path
from tkinter import ttk, messagebox, filedialog, simpledialog
from typing import Optional

ctk.set_appearance_mode("dark")

from utils.core.logging import get_logger
from utils.core.paths import get_app_dir, get_asset_path
from main.account_manager import get_account_manager, Account
from main.account_secrets import set_password, get_password

# Module-level reference to the account switcher window
_account_gui: Optional["AccountSwitchingGUI"] = None


log = get_logger()

THEME = {
    "bg": "#010a13", "panel": "#0a1428", "card": "#0b1621", "border": "#1e2d3d",
    "gold": "#c8aa6e", "gold_dark": "#785a28", "text": "#f0e6d2", "muted": "#a09b8c",
    "teal": "#0ac8b9", "teal_dark": "#005a82", "danger": "#e84057",
}
TIER_COLORS = {
    "Challenger": "#f4c874", "Grandmaster": "#cd4545", "Master": "#9d48e0", "Diamond": "#576bce",
    "Emerald": "#2c9a6b", "Platinum": "#4e9996", "Gold": "#cd8837", "Silver": "#8a9ba8",
    "Bronze": "#8c5a3c", "Iron": "#6b6461", "Unranked": "#5b5a56",
}


def load_league_font() -> str:
    """Load Rose's Beaufort font for this process only; fall back to Georgia"""
    try:
        import ctypes
        for name in ("BeaufortforLOL-Bold.ttf", "BeaufortforLOL-Regular.ttf"):
            ctypes.windll.gdi32.AddFontResourceExW(str(get_asset_path(name)), 0x10, 0)  # 0x10 = FR_PRIVATE
        return "Beaufort for LOL"
    except Exception as e:
        log.debug(f"[AccountGUI] League font not loaded: {e}")
        return "Georgia"


def account_label(account: Account) -> str:
    """Riot ID once Rose has seen the account signed in, otherwise the login username"""
    return account.riot_id or account.username


class AccountSwitchingGUI:
    """GUI window for account switching"""

    def __init__(self, parent: Optional[tk.Tk] = None):
        self.parent = parent
        self.account_manager = get_account_manager()
        self.window: Optional[tk.Toplevel] = None
        self._lock = threading.Lock()
        self._shown_accounts: list[Account] = []  # accounts in list order, after search/filter/sort
        self._selected_id: Optional[str] = None

        # Create the window
        self._create_window()

        # Load accounts
        self._load_accounts()

    def _create_window(self) -> None:
        """Create the account switching window"""
        self.title_font = load_league_font()
        self.window = ctk.CTkToplevel(self.parent) if self.parent else ctk.CTk()
        self.window.title("Rose - Account Switcher")
        self.window.geometry("1000x650")
        self.window.minsize(820, 520)
        self.window.configure(fg_color=THEME["bg"])
        self.window.resizable(True, True)

        # Center the window
        self.window.update_idletasks()
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        x = (screen_width - 1000) // 2
        y = (screen_height - 650) // 2
        self.window.geometry(f"1000x650+{x}+{y}")

        # Configure styles
        style = ttk.Style()
        style.theme_use('clam')

        # Configure custom styles
        style.configure('Title.TLabel', font=(self.title_font, 22, 'bold'), foreground=THEME['text'])
        style.configure('Subtitle.TLabel', foreground=THEME['muted'])
        style.configure('Kicker.TLabel', font=('Segoe UI', 9, 'bold'), foreground=THEME['gold'])
        style.configure('Gold.TButton', background=THEME['panel'], foreground=THEME['gold'])
        style.configure('Teal.TButton', background=THEME['panel'], foreground=THEME['teal'])
        style.configure('Action.TButton', font=('Helvetica', 10))
        style.configure('Account.TListView', font=('Helvetica', 10))
        style.configure('Account.TLabel', font=('Helvetica', 10))

        # Configure frame styles
        # Default ttk frames and labels (every frame and label without its own style)
        style.configure('TFrame', background=THEME['bg'])
        style.configure('TLabel', background=THEME['bg'], foreground=THEME['text'])
        style.configure('TButton', background=THEME['panel'], foreground=THEME['text'],
                        bordercolor=THEME['border'], lightcolor=THEME['panel'], darkcolor=THEME['panel'])
        style.map('TButton', background=[('disabled', THEME['bg']), ('active', THEME['border'])],
                  foreground=[('disabled', THEME['muted'])])

        # Style TEntry and TCombobox fields (the region box is read-only, which clam styles separately)
        style.configure('TEntry', fieldbackground=THEME['panel'], foreground=THEME['text'], insertcolor=THEME['text'])
        style.configure('TCombobox', fieldbackground=THEME['panel'], foreground=THEME['text'])
        style.map('TCombobox', fieldbackground=[('readonly', THEME['panel'])], foreground=[('readonly', THEME['text'])],
                  selectbackground=[('readonly', THEME['panel'])], selectforeground=[('readonly', THEME['text'])])

        # Create UI
        self._create_menu()
        self.sidebar = ctk.CTkFrame(self.window, fg_color=THEME["panel"], corner_radius=0, width=220)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        # Add Account button in sidebar
        add_btn = ctk.CTkButton(
            self.sidebar,
            text="+  ADD ACCOUNT",
            fg_color="transparent",
            border_width=1,
            border_color=THEME["gold"],
            text_color=THEME["gold"],
            hover_color=THEME["border"],
            height=36,
            command=self._on_add_account,
        )
        add_btn.pack(fill=tk.X, padx=12, pady=(16, 12))

        store_btn = ctk.CTkButton(
            self.sidebar,
            text="MOD STORE",
            fg_color="transparent",
            border_width=1,
            border_color=THEME["gold"],
            text_color=THEME["gold"],
            hover_color=THEME["border"],
            height=36,
            command=open_mod_store,
        )
        store_btn.pack(fill=tk.X, padx=12, pady=(0, 12))

        # Rank distribution label
        ttk.Label(
            self.sidebar,
            text="RANK DISTRIBUTION",
            style='Kicker.TLabel',
            background=THEME["panel"],
        ).pack(fill=tk.X, padx=12)

        # Flat export/import buttons at the bottom of the sidebar (side=BOTTOM: packed first sits lowest)
        for text, command, pady in (("⇩  Export", self._on_export, (0, 12)), ("⇧  Import", self._on_import, (0, 2))):
            ctk.CTkButton(
                self.sidebar,
                text=text,
                fg_color="transparent",
                text_color=THEME["text"],
                hover_color=THEME["border"],
                anchor="w",
                command=command,
            ).pack(side=tk.BOTTOM, fill=tk.X, padx=12, pady=pady)

        self.main_area = ttk.Frame(self.window)
        self.main_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.accounts_view = ttk.Frame(self.main_area)
        self.accounts_view.pack(fill=tk.BOTH, expand=True)
        self._create_header()
        self._create_search_bar()
        self._create_account_list()
        self._create_buttons()
        self._create_status_bar()

        # Bind close event
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

        # Fade-in on first open: start invisible, then 8 steps over ~150 ms
        self.window.attributes("-alpha", 0)

        def _fade(step: int) -> None:
            if step >= 8:
                return
            self.window.attributes("-alpha", (step + 1) / 8)
            self.window.after(19, _fade, step + 1)

        self.window.after(0, _fade, 0)

    def _create_menu(self) -> None:
        """File menu: import and export account lists"""
        menubar = tk.Menu(self.window)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Import accounts from a text file...", command=self._on_import)
        file_menu.add_command(label="Export accounts...", command=self._on_export)
        menubar.add_cascade(label="File", menu=file_menu)
        self.window.config(menu=menubar)

    def _on_import(self) -> None:
        """Import username:password lines; invalid ones go to <file>_skipped.txt"""
        from main.account_import import REGIONS, import_accounts

        path = filedialog.askopenfilename(
            parent=self.window,
            title="Import accounts (one username:password per line)",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        region = simpledialog.askstring(
            "Import accounts", "Region for lines that don't name one (e.g. NA, EUW):",
            initialvalue="NA", parent=self.window,
        )
        if region is None:
            return
        region = region.strip().upper() or "NA"
        if region not in REGIONS:
            messagebox.showwarning("Import accounts", f"Unknown region: {region}", parent=self.window)
            return

        try:
            result = import_accounts(Path(path), self.account_manager, set_password, region)
        except Exception as e:
            log.error(f"[AccountGUI] Import failed: {e}")
            messagebox.showerror("Import accounts", f"Could not import the file:\n{e}", parent=self.window)
            return

        self._load_accounts()
        log.info(f"[AccountGUI] Imported {result.added} accounts, skipped {len(result.skipped)} lines")
        message = f"Imported {result.added} account{'s' if result.added != 1 else ''}."
        if result.skipped:
            message += f"\n\nSkipped {len(result.skipped)} line{'s' if len(result.skipped) != 1 else ''}. The list is in:\n{result.skipped_file}"
        messagebox.showinfo("Import accounts", message, parent=self.window)

    def _on_export(self) -> None:
        """Export accounts, with passwords, to a text file that Import can read back"""
        from main.account_import import export_accounts

        accounts = self.account_manager.get_all_accounts()
        if not accounts:
            messagebox.showinfo("Export accounts", "No accounts to export.", parent=self.window)
            return
        include_passwords = True
        path = filedialog.asksaveasfilename(
            parent=self.window, title="Export accounts", defaultextension=".txt",
            initialfile="rose_accounts.txt", filetypes=[("Text files", "*.txt")],
        )
        if not path:
            return
        try:
            count = export_accounts(Path(path), accounts, get_password, include_passwords)
        except Exception as e:
            log.error(f"[AccountGUI] Export failed: {e}")
            messagebox.showerror("Export accounts", f"Could not export:\n{e}", parent=self.window)
            return
        log.info(f"[AccountGUI] Exported {count} accounts ({'with' if include_passwords else 'without'} passwords)")
        messagebox.showinfo("Export accounts", f"Exported {count} account{'s' if count != 1 else ''} to:\n{path}", parent=self.window)

    def _create_header(self) -> None:
        """Create the header section"""
        header_frame = ttk.Frame(self.accounts_view)
        header_frame.pack(fill=tk.X, padx=10, pady=(10, 5))

        # Kicker, on its own line above the title (title and count share the line below)
        ttk.Label(
            header_frame,
            text="RANKED SOLO / DUO",
            style='Kicker.TLabel',
        ).pack(side=tk.TOP, anchor=tk.W)

        # Title
        self.title_label = ctk.CTkLabel(
            header_frame,
            text="ACCOUNTS",
            font=ctk.CTkFont(family=self.title_font, size=30, weight="bold"),  # CTk sizes are pixels: 30 px = the old 22 pt title
            text_color=THEME["text"],
        )
        self.title_label.pack(side=tk.LEFT)

        # Account count
        self.account_count_label = ctk.CTkLabel(
            header_frame,
            text=f"({self.account_manager.get_account_count()} accounts)",
            text_color=THEME["muted"],
        )
        self.account_count_label.pack(side=tk.RIGHT)

    def _create_search_bar(self) -> None:
        """Create search box and region dropdown above the account list"""
        search_frame = ttk.Frame(self.accounts_view)
        search_frame.pack(fill=tk.X, padx=10, pady=(0, 5))

        self.search_entry = ctk.CTkEntry(
            search_frame,
            placeholder_text="Search Riot ID or note",
            fg_color=THEME["panel"],
            text_color=THEME["text"],
            border_color=THEME["border"],
            height=32,
        )
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        self.search_entry.bind('<KeyRelease>', lambda _: self._load_accounts())

        # Regions are filled in by _load_accounts, so new ones show up
        self.region_combo = ctk.CTkOptionMenu(
            search_frame,
            values=["All regions"],
            command=lambda _: self._load_accounts(),
            fg_color=THEME["panel"],
            text_color=THEME["text"],
            button_color=THEME["border"],  # CTkOptionMenu has no border_color
            button_hover_color=THEME["gold_dark"],
            dropdown_fg_color=THEME["panel"],
            dropdown_text_color=THEME["text"],
            dropdown_hover_color=THEME["border"],
        )
        self.region_combo.set("All regions")
        self.region_combo.pack(side=tk.LEFT, padx=(0, 5))

    def _create_account_list(self) -> None:
        """Create the account list section with a tier sidebar"""
        list_frame = ttk.Frame(self.accounts_view)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Main container with sidebar + account list
        main_container = ttk.Frame(list_frame)
        main_container.pack(fill=tk.BOTH, expand=True)

        self.tier_sidebar = tk.Frame(self.sidebar, bg=THEME["panel"])
        self.tier_sidebar.pack(fill=tk.BOTH, expand=True, padx=12, pady=(8, 12))

        # Account list with scrollbar
        list_container = ttk.Frame(main_container)
        list_container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.account_list = ctk.CTkScrollableFrame(
            list_container,
            fg_color="transparent",
        )
        self.account_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Initial sidebar
        self._update_tier_sidebar()

    def _update_tier_sidebar(self) -> None:
        """Update the sidebar showing account counts per tier"""
        for widget in self.tier_sidebar.winfo_children():
            widget.destroy()

        tier_order = list(self._TIER_ORDER)

        accounts = self.account_manager.get_all_accounts()
        counts: dict[str, int] = {}
        for acc in accounts:
            # The client reports tiers in capitals (SILVER); empty or NONE means unranked
            tier = (acc.tier or "").strip().capitalize()
            if tier not in tier_order:
                tier = "Unranked"
            counts[tier] = counts.get(tier, 0) + 1

        for tier in tier_order:
            count = counts.get(tier, 0)
            row = tk.Frame(self.tier_sidebar, bg=THEME["panel"])
            row.pack(fill=tk.X, padx=12, pady=2)
            canvas = tk.Canvas(row, width=12, height=12, bg=THEME["panel"], highlightthickness=0)
            canvas.pack(side=tk.LEFT)
            canvas.create_polygon(6, 0, 12, 6, 6, 12, 0, 6, fill=TIER_COLORS[tier])
            # tk.Label, not ttk: it takes the sidebar colour instead of the page background
            tk.Label(row, text=tier, font=('Segoe UI', 9), bg=THEME["panel"], fg=THEME["text"],
                     anchor=tk.W).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))
            count_label = tk.Label(row, text=str(count), font=('Segoe UI', 9), bg=THEME["panel"],
                                   fg=THEME["gold"] if count else THEME["muted"])
            count_label.pack(side=tk.RIGHT)

    def _create_buttons(self) -> None:
        """Create the action buttons"""
        button_frame = ttk.Frame(self.accounts_view)
        button_frame.pack(fill=tk.X, padx=10, pady=5)

        # Button container
        btn_container = ttk.Frame(button_frame)
        btn_container.pack(side=tk.BOTTOM, fill=tk.X)

        # Switch button
        self.switch_btn = ctk.CTkButton(
            btn_container,
            text="🔄 Switch Account",
            fg_color=THEME["gold"],
            text_color=THEME["bg"],
            hover_color=THEME["gold_dark"],
            command=self._on_switch_account
        )
        self.switch_btn.pack(side=tk.LEFT, expand=True, padx=(0, 5))
        self.switch_btn.configure(state=tk.DISABLED)

        # Add Account button
        add_btn = ctk.CTkButton(
            btn_container,
            text="➕ Add Account",
            fg_color=THEME["panel"],
            hover_color=THEME["border"],
            command=self._on_add_account
        )
        add_btn.pack(side=tk.LEFT, expand=True, padx=(5, 5))

        # Remove button
        self.remove_btn = ctk.CTkButton(
            btn_container,
            text="❌ Remove",
            fg_color="transparent",
            border_width=1,
            border_color=THEME["danger"],
            text_color=THEME["danger"],
            hover_color=THEME["border"],
            command=self._on_remove_account
        )
        self.remove_btn.pack(side=tk.LEFT, expand=True, padx=(5, 0))
        self.remove_btn.configure(state=tk.DISABLED)

        # Edit button
        self.edit_btn = ctk.CTkButton(
            btn_container,
            text="✏️ Edit",
            fg_color=THEME["panel"],
            hover_color=THEME["border"],
            command=self._on_edit_account
        )
        self.edit_btn.pack(side=tk.LEFT, expand=True, padx=(5, 0))
        self.edit_btn.configure(state=tk.DISABLED)

        # Refresh button
        refresh_btn = ctk.CTkButton(
            btn_container,
            text="🔁 Refresh",
            fg_color=THEME["panel"],
            hover_color=THEME["border"],
            command=self._load_accounts
        )
        refresh_btn.pack(side=tk.RIGHT, expand=True, padx=(5, 0))

    def _create_status_bar(self) -> None:
        """Create the status bar"""
        status_frame = ttk.Frame(self.main_area)
        status_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=10, pady=(0, 10))

        # Status label
        self.status_label = ctk.CTkLabel(
            status_frame,
            text="Select an account to switch",
            text_color=THEME["muted"],
            anchor="w"
        )
        self.status_label.pack(fill=tk.X)

    _TIER_ORDER = {
        "Challenger": 0, "Grandmaster": 1, "Master": 2, "Diamond": 3,
        "Emerald": 4, "Platinum": 5, "Gold": 6, "Silver": 7,
        "Bronze": 8, "Iron": 9, "Unranked": 10,
    }
    _DIVISION_ORDER = {"I": 0, "II": 1, "III": 2, "IV": 3}

    def _rank_key(self, account: Account) -> tuple:
        """Sort key, highest rank first: tier, then division, then LP"""
        tier = self._TIER_ORDER.get((account.tier or "").strip().capitalize(), self._TIER_ORDER["Unranked"])
        return tier, self._DIVISION_ORDER.get(account.division or "", 4), -(account.lp or 0)

    def _select_account_by_id(self, account_id: str) -> None:
        """Select an account: highlight its card gold, unhighlight others, update buttons."""
        self._selected_id = account_id
        for acc_id, card in self._cards.items():
            card.configure(border_color=THEME["gold"] if acc_id == account_id else THEME["border"])
        self._on_account_select()

    def _bind_clicks(self, widget, account_id):
        """Bind single and double click on a widget and all its descendants."""
        def click_handler(event=None):
            self._select_account_by_id(account_id)
        def dblclick_handler(event=None):
            self._select_account_by_id(account_id)
            self._on_switch_account()
        widget.bind('<Button-1>', click_handler)
        widget.bind('<Double-Button-1>', dblclick_handler)
        for child in widget.winfo_children():
            self._bind_clicks(child, account_id)

    def _create_account_card(self, account: Account) -> None:
        """Add one card to the account list"""
        card = ctk.CTkFrame(
            self.account_list,
            fg_color=THEME["card"],
            corner_radius=8,
            border_width=1,
            border_color=THEME["border"],
        )
        card.pack(fill=tk.X, padx=5, pady=4)
        self._cards[account.id] = card

        def _on_card_enter(event):
            card.configure(border_color=THEME["gold_dark"])

        def _on_card_leave(event):
            current = self.window.winfo_containing(event.x_root, event.y_root)
            while current is not None:
                try:
                    if current == card:
                        return
                    current = current.master
                except tk.TclError:
                    break
            card.configure(border_color=THEME["gold"] if account.id == self._selected_id else THEME["border"])

        card.bind("<Enter>", _on_card_enter)
        card.bind("<Leave>", _on_card_leave)

        tier = (account.tier or "").strip().capitalize()
        if tier not in TIER_COLORS:
            tier = "Unranked"
        tier_colour = TIER_COLORS[tier]
        apex = tier in ("Master", "Grandmaster", "Challenger")
        ranked = bool(account.riot_id) and tier != "Unranked"

        def label(parent, text, colour=THEME["text"], size=12, bold=False, family=None, **kwargs):
            font = ctk.CTkFont(family=family, size=size, weight="bold" if bold else "normal") if family \
                else ctk.CTkFont(size=size, weight="bold" if bold else "normal")
            return ctk.CTkLabel(parent, text=text, text_color=colour, font=font, height=size + 8, anchor="w", **kwargs)

        # Big tier crest on the left (a tk.Canvas: CTk has no drawing widget)
        crest = tk.Canvas(card, width=56, height=56, bg=THEME["card"], highlightthickness=0)
        crest.pack(side=tk.LEFT, padx=(14, 12), pady=12)
        self._draw_crest(crest, tier, 56)

        # ACTIVE badge on the right (packed before the info column so it keeps its space)
        if account.is_active:
            ctk.CTkLabel(
                card,
                text="ACTIVE",
                text_color=THEME["gold"],
                fg_color=THEME["panel"],
                corner_radius=4,
                font=ctk.CTkFont(weight="bold", size=10),
            ).pack(side=tk.RIGHT, padx=(0, 12), pady=6)

        info = ctk.CTkFrame(card, fg_color="transparent")
        info.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=8, padx=(0, 8))

        # Name #tag, region badge, level
        top = ctk.CTkFrame(info, fg_color="transparent")
        top.pack(fill=tk.X)
        name, _, tag = (account.riot_id or "").partition("#")
        label(top, name or account.username, THEME["text"] if account.riot_id else THEME["muted"],
              size=17, bold=True, family=self.title_font).pack(side=tk.LEFT)
        if tag:
            label(top, f"#{tag}", THEME["muted"], size=13, family=self.title_font).pack(side=tk.LEFT, padx=(4, 0))
        if account.region:
            ctk.CTkLabel(top, text=account.region, text_color=THEME["text"], fg_color=THEME["panel"], corner_radius=4,
                         font=ctk.CTkFont(size=10), height=18, width=34).pack(side=tk.LEFT, padx=(10, 0))
        if account.level > 0:
            label(top, f"Level {account.level}", THEME["muted"], size=11).pack(side=tk.LEFT, padx=(8, 0))

        # Rank: tier and division, LP, LP bar
        if not account.riot_id:
            label(info, "Sign in once to see rank", THEME["muted"], size=12).pack(fill=tk.X, pady=(2, 0))
        else:
            rank_row = ctk.CTkFrame(info, fg_color="transparent")
            rank_row.pack(fill=tk.X, pady=(2, 0))
            tier_text = tier.upper() + (f" {account.division}" if account.division and not apex and ranked else "")
            label(rank_row, tier_text, THEME["text"], size=16, bold=True, family=self.title_font).pack(side=tk.LEFT)
            if ranked:
                label(rank_row, f"{account.lp or 0} LP", THEME["gold"], size=12).pack(side=tk.LEFT, padx=(10, 0))
            bar = tk.Canvas(info, width=180, height=4, bg=THEME["border"], highlightthickness=0)
            bar.pack(anchor=tk.W, pady=(2, 0))
            if ranked:
                share = 1.0 if apex else min(account.lp or 0, 100) / 100
                if share > 0:
                    bar.create_rectangle(0, 0, int(180 * share), 4, fill=tier_colour, width=0)

        # Last season and note
        extra = []
        if getattr(account, "last_season", ""):
            extra.append(f"Last season {account.last_season}")
        if account.note:
            extra.append(account.note)
        if extra:
            label(info, "   ·   ".join(extra), THEME["muted"], size=11).pack(fill=tk.X, pady=(4, 0))

        self._bind_clicks(card, account.id)

    def _draw_crest(self, canvas, tier: str, size: int) -> None:
        """A tier crest: diamond in the tier colour, a card-coloured inset, and a small tier diamond in the middle"""
        colour = TIER_COLORS.get(tier, TIER_COLORS["Unranked"])
        c = size / 2
        for half, fill in ((c, colour), (c * 0.62, THEME["card"]), (c * 0.3, colour)):
            canvas.create_polygon(c, c - half, c + half, c, c, c + half, c - half, c, fill=fill, outline="")

    def _load_accounts(self) -> None:
        """Load and display accounts, filtered and sorted"""
        for child in self.account_list.winfo_children():
            child.destroy()
        self._cards = {}
        all_accounts = self.account_manager.get_all_accounts()
        accounts = all_accounts

        # Keep the region list current, so a newly added region can be picked
        regions = sorted({acc.region for acc in all_accounts if acc.region})
        self.region_combo.configure(values=["All regions"] + regions)

        # Filter by search text: the name shown in the list (Riot ID, or username before first sign-in) or note
        search_text = self.search_entry.get().strip().lower()
        if search_text:
            accounts = [
                acc for acc in accounts
                if search_text in account_label(acc).lower()
                or search_text in (acc.note or "").lower()
            ]

        # Filter by region
        selected = self.region_combo.get()
        if selected != "All regions":
            accounts = [acc for acc in accounts if acc.region == selected]

        # Sort by rank, highest first
        accounts = sorted(accounts, key=self._rank_key)

        # Rows map to this list
        self._shown_accounts = accounts
        for account in accounts:
            self._create_account_card(account)

        # Keep gold border on selected account if still shown; otherwise clear selection
        if self._selected_id and any(acc.id == self._selected_id for acc in self._shown_accounts):
            for acc_id, card in self._cards.items():
                card.configure(border_color=THEME["gold"] if acc_id == self._selected_id else THEME["border"])
        else:
            self._selected_id = None
            for card in self._cards.values():
                card.configure(border_color=THEME["border"])

        # Update account count (all saved accounts, not just the ones the filter shows)
        count = len(all_accounts)
        self.account_count_label.configure(text=f"{len(accounts)} of {len(all_accounts)} accounts")
        self._update_tier_sidebar()
        self._on_account_select()

        # Update status
        if count == 0:
            self.status_label.configure(text="No accounts saved. Click 'Add Account' to add one.")
        elif not accounts:
            self.status_label.configure(text="No accounts match the search or region filter")
        else:
            active = self.account_manager.get_active_account()
            if active:
                self.status_label.configure(text=f"Active: {account_label(active)}")
            else:
                self.status_label.configure(text="No active account selected")

    def _selected_account(self) -> Optional[Account]:
        """The account selected in the list, if any"""
        for account in self._shown_accounts:
            if account.id == self._selected_id:
                return account
        return None

    def _on_account_select(self, event=None) -> None:
        """Enable the buttons for the selected account (self._selected_id), or disable them if none is shown"""
        account = self._selected_account()
        state = tk.NORMAL if account else tk.DISABLED
        self.switch_btn.configure(state=state)
        self.remove_btn.configure(state=state)
        self.edit_btn.configure(state=state)
        if account:
            self.status_label.configure(text=f"Selected: {account_label(account)}")

    def _on_switch_account(self) -> None:
        """Sign the Riot Client in to the selected account and start League"""
        from main.account_login import switch_in_background

        account = self._selected_account()
        if not account:
            return

        if not messagebox.askyesno(
            "Switch Account",
            f"Switch to {account_label(account)}?\n\n"
            "Rose will close League, sign out of the Riot Client, sign in to this account "
            "and start League again.",
            parent=self.window,
        ):
            return

        def on_ui_thread(func):
            # The switch runs on another thread; Tk calls must run on the window's own thread
            window = self.window
            if window is not None:
                try:
                    window.after(0, func)
                except (tk.TclError, RuntimeError):
                    pass  # window was closed meanwhile

        def progress(message: str) -> None:
            on_ui_thread(lambda: self.status_label.configure(text=message))

        def done(ok: bool, message: str) -> None:
            def finish():
                self.switch_btn.configure(state=tk.NORMAL)
                self.status_label.configure(text=message)
                if not ok:
                    messagebox.showwarning("Switch Account", message, parent=self.window)
            on_ui_thread(finish)

        self.switch_btn.configure(state=tk.DISABLED)
        self.status_label.configure(text=f"Switching to {account_label(account)}...")
        switch_in_background(account.id, progress, done)

    def _open_account_form(self, account: Optional[Account] = None) -> None:
        """Add (account=None) or edit an account: login username, password, region, note"""
        from main.account_import import REGIONS

        editing = account is not None
        dialog = ctk.CTkToplevel(self.window, fg_color=THEME["bg"])
        dialog.title("Edit Account" if editing else "Add Account")
        dialog.resizable(False, False)
        dialog.transient(self.window)
        dialog.after(150, dialog.grab_set)  # a CTkToplevel can only grab once it's visible

        # CTk widths and font sizes are pixels (not characters / points)
        field_style = dict(width=300, height=32, fg_color=THEME["panel"], border_color=THEME["border"],
                           text_color=THEME["text"])

        def field_label(text: str) -> None:
            ctk.CTkLabel(dialog, text=text, text_color=THEME["text"], font=ctk.CTkFont(size=13),
                         height=20).pack(pady=(10, 2), padx=20, anchor=tk.W)

        def labeled_entry(label: str, value: str = "", **kwargs) -> ctk.CTkEntry:
            field_label(label)
            entry = ctk.CTkEntry(dialog, **field_style, **kwargs)
            entry.pack(padx=20)
            entry.insert(0, value)
            return entry

        username_entry = labeled_entry("Riot login username:", account.username if editing else "")
        password_entry = labeled_entry("Password (leave blank to keep):" if editing else "Password:", show="*")
        field_label("Region:")
        region_combo = ctk.CTkComboBox(dialog, values=sorted(REGIONS), **field_style, button_color=THEME["border"],
                                       button_hover_color=THEME["gold_dark"], dropdown_fg_color=THEME["panel"],
                                       dropdown_text_color=THEME["text"], dropdown_hover_color=THEME["border"])
        region_combo.pack(padx=20)
        region_combo.set(account.region if editing else "NA")
        note_entry = labeled_entry("Note (optional):", account.note if editing else "")
        ctk.CTkLabel(
            dialog,
            text="Riot ID, rank and level fill in automatically\nthe first time you sign in with this account.",
            text_color=THEME["muted"],
            font=ctk.CTkFont(size=12),
        ).pack(pady=(12, 0), padx=20)
        username_entry.focus_set()

        def on_save():
            from main.account_import import password_problem, username_problem
            username = username_entry.get().strip()
            password = password_entry.get()
            region = region_combo.get().strip() or "NA"
            note = note_entry.get().strip()

            problem = username_problem(username) or (password and password_problem(password))
            if problem:
                messagebox.showwarning("Warning", problem, parent=dialog)
                return
            if not editing and not password:
                messagebox.showwarning("Warning", "Password is required", parent=dialog)
                return
            other = self.account_manager.find_by_username(username)
            if other and (not editing or other.id != account.id):
                messagebox.showwarning("Warning", "An account with that login username is already saved", parent=dialog)
                return

            renamed = account is not None and account.username.lower() != username.lower()
            if editing:
                self.account_manager.update_account(account.id, username, region, note)
                saved = account
            else:
                saved = self.account_manager.add_account(username, region=region, note=note)
            if password:  # never written to accounts.json, only to Windows Credential Manager
                set_password(saved.id, password)
            if password or renamed:
                self.account_manager.set_login_error(saved.id, "")

            dialog.destroy()
            self._load_accounts()
            self.status_label.configure(text=f"Account {'updated' if editing else 'added'}: {account_label(saved)}")

        # Buttons
        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack(fill=tk.X, padx=20, pady=12)
        ctk.CTkButton(btn_frame, text="Save" if editing else "Add", fg_color=THEME["gold"], text_color=THEME["bg"], hover_color=THEME["gold_dark"], command=on_save).pack(side=tk.LEFT, expand=True, padx=(0, 5))
        ctk.CTkButton(btn_frame, text="Cancel", fg_color=THEME["panel"], hover_color=THEME["border"], command=dialog.destroy).pack(side=tk.LEFT, expand=True, padx=(5, 0))

        dialog.bind('<Return>', lambda event: on_save())
        dialog.bind('<Escape>', lambda event: dialog.destroy())

        # Center dialog on screen once its size is known
        dialog.update_idletasks()
        x = (dialog.winfo_screenwidth() - dialog.winfo_width()) // 2
        y = (dialog.winfo_screenheight() - dialog.winfo_height()) // 2
        dialog.geometry(f"+{x}+{y}")

    def _on_add_account(self) -> None:
        """Handle add account action"""
        self._open_account_form()

    def _on_edit_account(self) -> None:
        """Handle edit account action"""
        account = self._selected_account()
        if account:
            self._open_account_form(account)

    def _on_remove_account(self) -> None:
        """Handle remove account action"""
        account = self._selected_account()
        if not account:
            return

        if messagebox.askyesno(
            "Remove Account",
            f"Remove account:\n\n{account_label(account)}\n\nIts saved password is deleted too.",
            parent=self.window,
        ):
            if self.account_manager.remove_account(account.id):
                self._load_accounts()
                log.info(f"[AccountGUI] Removed account {account.id}")

    def _on_close(self) -> None:
        """Handle window close: also end the hidden root so its thread exits"""
        self.destroy()

    def show(self) -> None:
        """Show the account switching window"""
        if self.window:
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()

    def destroy(self) -> None:
        """Destroy the window (and the hidden root it was opened with)"""
        global _account_gui
        if self.window:
            self.window.destroy()
            self.window = None
        if self.parent:
            self.parent.destroy()  # ends that thread's mainloop
            self.parent = None
        _account_gui = None


def show_account_switcher(parent: Optional[tk.Tk] = None) -> AccountSwitchingGUI:
    """Show the account switching GUI"""
    global _account_gui
    if _account_gui is not None and _account_gui.window and _account_gui.window.winfo_exists():
        _account_gui.show()
        return _account_gui

    _account_gui = AccountSwitchingGUI(parent)
    _account_gui.show()
    return _account_gui


_store_proc = None
STORE_TITLE = "Rose - Mod store"  # main/mod_store.py's window title; a status may follow it
ACCOUNTS_TITLE = "Rose - Accounts"  # main/account_window.py's window title
ROSE_WINDOW_TITLES = (ACCOUNTS_TITLE, STORE_TITLE, "Rose - Installed mods", "Rose - Install mod")


def _rose_windows(*titles: str) -> list:
    """Handles of Rose's own visible windows whose title starts with one of *titles*"""
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def visit(handle, _):
        title, kind = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(handle, title, 64)
        user32.GetClassNameW(handle, kind, 64)
        # The window class too (pywebview's windows): a browser tab could carry the same title
        if title.value.startswith(titles) and kind.value.startswith("WindowsForms") and user32.IsWindowVisible(handle):
            found.append(handle)
        return True

    user32.EnumWindows(visit, 0)
    return found


def close_leftover_windows() -> int:
    """Close the Account and store windows an earlier Rose left open; called once when Rose starts.

    They are separate programs that outlive Rose and keep running the code they started with
    (Nov 10: a window from before a fix switched accounts the old way). Returns how many it closed.
    """
    handles = _rose_windows(*ROSE_WINDOW_TITLES)
    for handle in handles:
        ctypes.windll.user32.PostMessageW(handle, 0x0010, 0, 0)  # WM_CLOSE, as the window's own X does
    if handles:
        log.info(f"Closed {len(handles)} Rose window(s) left open by an earlier Rose")
    return len(handles)


def _show_open_store() -> bool:
    """Bring the mod store's window to the front if one is open, whichever Rose process opened it"""
    return _show_window(STORE_TITLE)


def _show_window(title: str) -> bool:
    """Bring Rose's window with this title to the front; False if none is open"""
    user32 = ctypes.windll.user32
    found = _rose_windows(title)
    if not found:
        return False
    if not user32.IsIconic(found[0]):
        user32.ShowWindow(found[0], 6)  # SW_MINIMIZE: from a background program a plain SetForegroundWindow only flashes the taskbar
    user32.ShowWindow(found[0], 9)  # SW_RESTORE
    user32.SetForegroundWindow(found[0])
    return True


def open_mod_store() -> None:
    """Start the mod store window, or bring it to the front if it is already open."""
    global _store_proc
    if _show_open_store():
        log.info("Mod store is already open: brought it to the front")
        return
    if _store_proc is not None and _store_proc.poll() is None:
        log.info("Mod store is still starting")
        return
    rose_dir = Path(__file__).resolve().parent.parent
    # The file itself, not "-m main.mod_store": importing the main package loads all of Rose first (0.8 s, against 0.5 s)
    _store_proc = subprocess.Popen(
        [sys.executable, "-c", "import runpy; runpy.run_path('main/mod_store.py', run_name='__main__')"],
        cwd=str(rose_dir),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    log.info("Mod store started")


_window_proc = None  # the new account window (main/account_window.py as its own program), one at a time
# Runs main/account_window.py with an empty stand-in for the main package, so main/__init__.py, which loads
# all of Rose, is not run first (0.85 s against 0.6 s, Nov 11). The window only imports files of the main folder.
ACCOUNT_WINDOW_START = (
    "import sys, types; package = types.ModuleType('main'); package.__path__ = ['main']; "
    "sys.modules['main'] = package; import runpy; runpy.run_module('main.account_window', run_name='__main__')"
)


def open_account_switcher_thread(parent: Optional[tk.Tk] = None) -> None:
    """Open the account window: the new web window as its own program, or the old tkinter window as a fallback."""
    global _window_proc
    if importlib.util.find_spec("webview") is not None and not getattr(sys, "frozen", False):
        if _window_proc is not None and _window_proc.poll() is None:
            _show_window(ACCOUNTS_TITLE)
            log.info("Account window is already open: brought it to the front")
            return
        _window_proc = subprocess.Popen(
            [sys.executable, "-c", ACCOUNT_WINDOW_START],
            cwd=str(get_app_dir()),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        log.info("Account window started")
        return

    gui = _account_gui
    if gui is not None and gui.window is not None:
        try:
            gui.window.after(0, gui.show)  # runs on the window's own thread
            return
        except (tk.TclError, RuntimeError):
            pass  # window is gone; open a new one

    def _open():
        root = ctk.CTk()
        root.withdraw()
        show_account_switcher(root)
        root.mainloop()

    thread = threading.Thread(target=_open, daemon=True)
    thread.start()


if __name__ == "__main__":
    # Manual test: python -m main.account_gui
    root = ctk.CTk()
    root.withdraw()
    show_account_switcher(root)
    root.mainloop()
