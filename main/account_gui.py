#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Account Switching GUI - Window for managing and switching between accounts
"""

import threading
import tkinter as tk
from tkinter import ttk, messagebox
from typing import Optional

from utils.core.logging import get_logger
from main.account_manager import get_account_manager, Account
from main.account_secrets import set_password

# Module-level reference to the account switcher window
_account_gui: Optional["AccountSwitchingGUI"] = None


log = get_logger()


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

        # Create the window
        self._create_window()

        # Load accounts
        self._load_accounts()

    def _create_window(self) -> None:
        """Create the account switching window"""
        self.window = tk.Toplevel(self.parent) if self.parent else tk.Tk()
        self.window.title("Rose - Account Switcher")
        self.window.geometry("500x400")
        self.window.minsize(400, 350)
        self.window.resizable(True, True)

        # Center the window
        self.window.update_idletasks()
        screen_width = self.window.winfo_screenwidth()
        screen_height = self.window.winfo_screenheight()
        x = (screen_width - 500) // 2
        y = (screen_height - 400) // 2
        self.window.geometry(f"500x400+{x}+{y}")

        # Configure styles
        style = ttk.Style()
        style.theme_use('clam')

        # Configure custom styles
        style.configure('Title.TLabel', font=('Helvetica', 16, 'bold'))
        style.configure('Subtitle.TLabel', font=('Helvetica', 10))
        style.configure('Action.TButton', font=('Helvetica', 10))
        style.configure('Account.TListView', font=('Helvetica', 10))
        style.configure('Account.TLabel', font=('Helvetica', 10))

        # Configure frame styles
        style.configure('Frame.TFrame', background='#f0f0f0')

        # Create UI
        self._create_header()
        self._create_account_list()
        self._create_buttons()
        self._create_status_bar()

        # Bind close event
        self.window.protocol("WM_DELETE_WINDOW", self._on_close)

    def _create_header(self) -> None:
        """Create the header section"""
        header_frame = ttk.Frame(self.window)
        header_frame.pack(fill=tk.X, padx=10, pady=(10, 5))

        # Title
        title_label = ttk.Label(
            header_frame,
            text="🌹 Rose Account Switcher",
            style='Title.TLabel'
        )
        title_label.pack(side=tk.LEFT)

        # Account count
        self.account_count_label = ttk.Label(
            header_frame,
            text=f"({self.account_manager.get_account_count()} accounts)",
            style='Subtitle.TLabel'
        )
        self.account_count_label.pack(side=tk.LEFT, padx=(5, 0))

    def _create_account_list(self) -> None:
        """Create the account list section"""
        list_frame = ttk.Frame(self.window)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # Listbox with scrollbar
        list_container = ttk.Frame(list_frame)
        list_container.pack(fill=tk.BOTH, expand=True)

        # Account list
        self.account_listbox = tk.Listbox(
            list_container,
            font=('Helvetica', 10),
            selectmode=tk.SINGLE,
            relief=tk.FLAT,
            bg='#ffffff',
            fg='#333333',
            selectbackground='#4a90d9',
            selectforeground='#ffffff',
            borderwidth=1,
            highlightthickness=1,
            highlightbackground='#cccccc'
        )
        self.account_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Scrollbar
        scrollbar = ttk.Scrollbar(list_container, orient=tk.VERTICAL, command=self.account_listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.account_listbox.config(yscrollcommand=scrollbar.set)

        # Bind selection event
        self.account_listbox.bind('<<ListboxSelect>>', self._on_account_select)
        self.account_listbox.bind('<Double-Button-1>', self._on_account_double_click)

    def _create_buttons(self) -> None:
        """Create the action buttons"""
        button_frame = ttk.Frame(self.window)
        button_frame.pack(fill=tk.X, padx=10, pady=5)

        # Button container
        btn_container = ttk.Frame(button_frame)
        btn_container.pack(side=tk.BOTTOM, fill=tk.X)

        # Switch button
        self.switch_btn = ttk.Button(
            btn_container,
            text="🔄 Switch Account",
            style='Action.TButton',
            command=self._on_switch_account
        )
        self.switch_btn.pack(side=tk.LEFT, expand=True, padx=(0, 5))
        self.switch_btn.config(state=tk.DISABLED)

        # Add Account button
        add_btn = ttk.Button(
            btn_container,
            text="➕ Add Account",
            style='Action.TButton',
            command=self._on_add_account
        )
        add_btn.pack(side=tk.LEFT, expand=True, padx=(5, 5))

        # Remove button
        self.remove_btn = ttk.Button(
            btn_container,
            text="❌ Remove",
            style='Action.TButton',
            command=self._on_remove_account
        )
        self.remove_btn.pack(side=tk.LEFT, expand=True, padx=(5, 0))
        self.remove_btn.config(state=tk.DISABLED)

        # Edit button
        self.edit_btn = ttk.Button(
            btn_container,
            text="✏️ Edit",
            style='Action.TButton',
            command=self._on_edit_account
        )
        self.edit_btn.pack(side=tk.LEFT, expand=True, padx=(5, 0))
        self.edit_btn.config(state=tk.DISABLED)

        # Refresh button
        refresh_btn = ttk.Button(
            btn_container,
            text="🔁 Refresh",
            style='Action.TButton',
            command=self._load_accounts
        )
        refresh_btn.pack(side=tk.RIGHT, expand=True, padx=(5, 0))

    def _create_status_bar(self) -> None:
        """Create the status bar"""
        status_frame = ttk.Frame(self.window)
        status_frame.pack(fill=tk.X, padx=10, pady=(0, 10))

        # Status label
        self.status_label = ttk.Label(
            status_frame,
            text="Select an account to switch",
            style='Subtitle.TLabel',
            anchor=tk.W
        )
        self.status_label.pack(fill=tk.X)

    def _load_accounts(self) -> None:
        """Load and display accounts"""
        self.account_listbox.delete(0, tk.END)
        accounts = self.account_manager.get_all_accounts()

        for account in accounts:
            self.account_listbox.insert(tk.END, self._format_account_display(account))

        # Update account count
        count = len(accounts)
        self.account_count_label.config(text=f"({count} account{'s' if count != 1 else ''})")
        self._on_account_select()

        # Update status
        if count == 0:
            self.status_label.config(text="No accounts saved. Click 'Add Account' to add one.")
        else:
            active = self.account_manager.get_active_account()
            if active:
                self.status_label.config(text=f"Active: {account_label(active)}")
            else:
                self.status_label.config(text="No active account selected")

    def _format_account_display(self, account: Account) -> str:
        """Format account for display in listbox"""
        parts = [account_label(account)]

        # Region
        if account.region:
            parts.append(f"({account.region})")

        if not account.riot_id:
            parts.append("- sign in once to fill in Riot ID and rank")
        elif account.tier:
            parts.append(f"{account.tier} {account.division} {account.lp} LP".replace("  ", " "))
        else:
            parts.append("Unranked")

        # Level
        if account.level > 0:
            parts.append(f"Lvl {account.level}")

        # Note
        if account.note:
            parts.append(f"[{account.note}]")

        # Active indicator
        if account.is_active:
            parts.append(" ⭐")

        return " ".join(parts)

    def _selected_account(self) -> Optional[Account]:
        """The account selected in the list, if any"""
        selection = self.account_listbox.curselection()
        if not selection:
            return None
        accounts = self.account_manager.get_all_accounts()
        idx = selection[0]
        return accounts[idx] if idx < len(accounts) else None

    def _on_account_select(self, event=None) -> None:
        """Handle account selection"""
        account = self._selected_account()
        state = tk.NORMAL if account else tk.DISABLED
        self.switch_btn.config(state=state)
        self.remove_btn.config(state=state)
        self.edit_btn.config(state=state)
        if account:
            self.status_label.config(text=f"Selected: {account_label(account)}")

    def _on_account_double_click(self, event=None) -> None:
        """Handle double-click on account"""
        self._on_switch_account()

    def _on_switch_account(self) -> None:
        """Mark the selected account as active (signing in for you is the Log In step)"""
        account = self._selected_account()
        if not account:
            return

        if not messagebox.askyesno(
            "Switch Account",
            f"Switch to account:\n\n{account_label(account)}\nRegion: {account.region}",
            parent=self.window,
        ):
            return

        if self.account_manager.switch_account(account.id):
            self._load_accounts()
            self.status_label.config(text=f"Account switched to: {account_label(account)}")
            log.info(f"[AccountGUI] Switched to account {account.id}")
        else:
            messagebox.showerror("Error", "Failed to switch account", parent=self.window)

    def _open_account_form(self, account: Optional[Account] = None) -> None:
        """Add (account=None) or edit an account: login username, password, region, note"""
        editing = account is not None
        dialog = tk.Toplevel(self.window)
        dialog.title("Edit Account" if editing else "Add Account")
        dialog.resizable(False, False)
        dialog.transient(self.window)
        dialog.grab_set()

        def labeled_entry(label: str, value: str = "", **kwargs) -> ttk.Entry:
            ttk.Label(dialog, text=label, font=('Helvetica', 10)).pack(pady=(8, 2), padx=20, anchor=tk.W)
            entry = ttk.Entry(dialog, width=40, **kwargs)
            entry.pack(padx=20)
            entry.insert(0, value)
            return entry

        username_entry = labeled_entry("Riot login username:", account.username if editing else "")
        password_entry = labeled_entry("Password (leave blank to keep):" if editing else "Password:", show="*")
        region_entry = labeled_entry("Region:", account.region if editing else "NA")
        note_entry = labeled_entry("Note (optional):", account.note if editing else "")
        ttk.Label(
            dialog,
            text="Riot ID, rank and level fill in automatically\nthe first time you sign in with this account.",
            font=('Helvetica', 9),
            foreground='#666666',
        ).pack(pady=(10, 0), padx=20)
        username_entry.focus_set()

        def on_save():
            username = username_entry.get().strip()
            password = password_entry.get()
            region = region_entry.get().strip() or "NA"
            note = note_entry.get().strip()

            if not username:
                messagebox.showwarning("Warning", "Login username is required", parent=dialog)
                return
            if not editing and not password:
                messagebox.showwarning("Warning", "Password is required", parent=dialog)
                return
            other = self.account_manager.find_by_username(username)
            if other and (not editing or other.id != account.id):
                messagebox.showwarning("Warning", "An account with that login username is already saved", parent=dialog)
                return

            if editing:
                self.account_manager.update_account(account.id, username, region, note)
                saved = account
            else:
                saved = self.account_manager.add_account(username, region=region, note=note)
            if password:  # never written to accounts.json, only to Windows Credential Manager
                set_password(saved.id, password)

            dialog.destroy()
            self._load_accounts()
            self.status_label.config(text=f"Account {'updated' if editing else 'added'}: {account_label(saved)}")

        # Buttons
        btn_frame = ttk.Frame(dialog)
        btn_frame.pack(fill=tk.X, padx=20, pady=12)
        ttk.Button(btn_frame, text="Save" if editing else "Add", command=on_save).pack(side=tk.LEFT, expand=True, padx=(0, 5))
        ttk.Button(btn_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, expand=True, padx=(5, 0))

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


def open_account_switcher_thread(parent: Optional[tk.Tk] = None) -> None:
    """Open the account switcher in its own thread with its own Tk root and mainloop.

    If it's already open, bring it to the front instead of opening a second one.
    """
    gui = _account_gui
    if gui is not None and gui.window is not None:
        try:
            gui.window.after(0, gui.show)  # runs on the window's own thread
            return
        except (tk.TclError, RuntimeError):
            pass  # window is gone; open a new one

    def _open():
        root = tk.Tk()
        root.withdraw()
        show_account_switcher(root)
        root.mainloop()

    thread = threading.Thread(target=_open, daemon=True)
    thread.start()


if __name__ == "__main__":
    # Manual test: python -m main.account_gui
    root = tk.Tk()
    root.withdraw()
    show_account_switcher(root)
    root.mainloop()
