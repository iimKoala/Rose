# -*- coding: utf-8 -*-
"""
Account Login - switch the Riot Client to a saved account.

Riot has no official way for an app to sign in for you, so this signs the Riot
Client out through its local API and types the saved login into its sign-in
window (pywinauto). It breaks if Riot changes that window, and it can't answer
two-factor prompts: the user finishes those in the Riot Client.
"""

import json
import os
import subprocess
import threading
import time
import warnings
from pathlib import Path
from typing import Callable, Optional

import psutil
import requests
import urllib3

from utils.core.logging import get_logger
from main.account_manager import get_account_manager
from main.account_secrets import get_password

log = get_logger()

GAME_PROCESS = "League of Legends.exe"
LEAGUE_CLIENT_PROCESSES = {"LeagueClient.exe", "LeagueClientUx.exe", "LeagueClientUxRender.exe"}
RIOT_CLIENT_LOCKFILE = Path(os.environ.get("LOCALAPPDATA", "")) / "Riot Games" / "Riot Client" / "Config" / "lockfile"
RIOT_CLIENT_INSTALLS = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Riot Games" / "RiotClientInstalls.json"
RIOT_CLIENT_FALLBACK = Path(r"C:\Riot Games\Riot Client\RiotClientServices.exe")
LAUNCH_LEAGUE_ARGS = ["--launch-product=league_of_legends", "--launch-patchline=live"]

_switch_lock = threading.Lock()  # one switch at a time


# ------------------------------------------------------------------ Riot Client local API
def _riot_client_exe() -> Path:
    """RiotClientServices.exe path from RiotClientInstalls.json, else the default install path"""
    try:
        data = json.loads(RIOT_CLIENT_INSTALLS.read_text(encoding="utf-8"))
        path = Path(data.get("rc_default") or "")
        if path.is_file():
            return path
    except Exception as e:
        log.debug(f"[AccountLogin] Could not read RiotClientInstalls.json: {e}")
    return RIOT_CLIENT_FALLBACK


def _rc_request(method: str, path: str, timeout: float = 5.0) -> Optional[requests.Response]:
    """Call the Riot Client's local API (localhost only). None if the client isn't running."""
    try:
        name, pid, port, password, protocol = RIOT_CLIENT_LOCKFILE.read_text(encoding="utf-8").strip().split(":")
    except (OSError, ValueError):
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", urllib3.exceptions.InsecureRequestWarning)
            # Self-signed cert on 127.0.0.1 only, same as Rose's LCU connection (lcu_connection.py)
            return requests.request(method, f"{protocol}://127.0.0.1:{port}{path}",
                                    auth=("riot", password), verify=False, timeout=timeout)
    except requests.RequestException:
        return None


def _riot_client_running() -> bool:
    return _rc_request("GET", "/rso-auth/v1/authorization") is not None


def _signed_in() -> bool:
    response = _rc_request("GET", "/rso-auth/v1/authorization")
    return response is not None and response.status_code == 200


def _sign_out() -> None:
    """Sign the Riot Client out, as its own Sign Out does, and drop the saved login so it can't sign back in"""
    for path in (
        "/player-session-lifecycle/v1/session",  # end the signed-in session
        "/rso-auth/v1/authorization",  # forget the sign-in tokens
        "/rso-auth/v1/session",  # remove "stay signed in"
    ):
        response = _rc_request("DELETE", path)
        log.info(f"[AccountLogin] Sign-out {path}: {response.status_code if response is not None else 'no response'}")


def _wait(condition: Callable[[], bool], timeout: float, interval: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(interval)
    return condition()


# ------------------------------------------------------------------ processes
def game_in_progress() -> bool:
    """True while a game runs or waits for a reconnect: switching then would leave the game"""
    if any(p.info["name"] == GAME_PROCESS for p in psutil.process_iter(["name"])):
        return True
    try:
        from lcu.core.client import LCU
        lcu = LCU()
        return bool(lcu.ok and lcu.phase in ("InProgress", "Reconnect"))
    except Exception:
        return False


def _close_league_client(timeout: float = 20.0) -> None:
    procs = [p for p in psutil.process_iter(["name"]) if p.info["name"] in LEAGUE_CLIENT_PROCESSES]
    for proc in procs:
        try:
            proc.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(procs, timeout=timeout)
    for proc in alive:
        try:
            proc.kill()
        except psutil.Error:
            pass
    _remove_stale_league_lockfile()


def _remove_stale_league_lockfile() -> None:
    """A closed League client leaves its lockfile; Rose would keep retrying that dead port until League restarts"""
    try:
        from lcu.core.lockfile import find_lockfile
        path = find_lockfile()
        if not path:
            return
        pid = int(Path(path).read_text(encoding="utf-8").split(":")[1])
        if not psutil.pid_exists(pid):
            Path(path).unlink()
            log.info("[AccountLogin] Removed the closed League client's lockfile")
    except Exception as e:
        log.debug(f"[AccountLogin] Could not check the League lockfile: {e}")


def _start_riot_client(*args: str) -> None:
    exe = _riot_client_exe()
    subprocess.Popen([str(exe), *args], cwd=str(exe.parent), close_fds=True)


def _league_client_running() -> bool:
    return any(p.info["name"] in LEAGUE_CLIENT_PROCESSES for p in psutil.process_iter(["name"]))


def _launch_league(timeout: float = 90.0) -> bool:
    """Press Play: ask the Riot Client to start League (like the desktop shortcut), retrying until it starts.

    Right after a sign-in the Riot Client ignores the request, so wait a moment and check it took.
    """
    time.sleep(3.0)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _start_riot_client(*LAUNCH_LEAGUE_ARGS)
        if _wait(_league_client_running, 20):
            return True
        log.info("[AccountLogin] League didn't start yet; asking the Riot Client again")
    return False


# ------------------------------------------------------------------ sign-in window
def _escape_keys(text: str) -> str:
    """Escape pywinauto send_keys modifiers so every character is typed literally"""
    return "".join("{%s}" % c if c in "+^%~(){}[]" else c for c in text)


def _is_password_field(ctrl) -> bool:
    try:
        return bool(ctrl.element_info.element.CurrentIsPassword)
    except Exception:
        return False


def fill_riot_login(username: str, password: str, timeout: float = 60.0) -> bool:
    """Type the login into the Riot Client sign-in window and press Enter.

    Returns False if the window or its username/password fields don't show up in time,
    so the user can sign in by hand. Never logs the password.
    """
    import comtypes
    comtypes.CoInitialize()  # UI Automation needs COM on this thread
    try:
        from pywinauto import Desktop
        from pywinauto.keyboard import send_keys

        log.info("[AccountLogin] Looking for the Riot Client sign-in window")
        deadline = time.monotonic() + timeout
        next_status = time.monotonic() + 10
        while time.monotonic() < deadline:
            edits = []
            try:
                window = Desktop(backend="uia").window(title_re=r"^Riot Client", control_type="Window")
                if window.exists(timeout=0):
                    # A minimized Riot Client shows no fields to UI Automation: bring it up first
                    if window.is_minimized():
                        window.restore()
                        time.sleep(1.0)
                    edits = [e for e in window.descendants(control_type="Edit") if e.is_visible() and e.is_enabled()]
                password_fields = [e for e in edits if _is_password_field(e)]
                username_fields = [e for e in edits if not _is_password_field(e)]
                # Only type when both fields are there, so the password can't land anywhere else
                if password_fields and username_fields:
                    for field, text in ((username_fields[0], username), (password_fields[0], password)):
                        field.set_focus()
                        field.click_input()
                        send_keys("^a{BACKSPACE}")
                        send_keys(_escape_keys(text), with_spaces=True, pause=0.01)
                    send_keys("{ENTER}")
                    log.info("[AccountLogin] Filled in the Riot Client sign-in")
                    return True
            except Exception as e:
                # Type name only: a typing error's message could quote the keys, i.e. the password
                log.info(f"[AccountLogin] Sign-in window not ready: {type(e).__name__}")
            if time.monotonic() >= next_status:
                log.info(f"[AccountLogin] Still waiting for the sign-in fields ({len(edits)} found)")
                next_status = time.monotonic() + 10
            time.sleep(1.0)
        log.warning("[AccountLogin] Riot Client sign-in fields not found")
        return False
    finally:
        comtypes.CoUninitialize()


# ------------------------------------------------------------------ switch
def switch_to_account(account_id: str, progress: Callable[[str], None] = lambda msg: None) -> tuple[bool, str]:
    """Sign the Riot Client in to a saved account and start League.

    Returns (success, message for the user). Runs for up to a few minutes: call it off the UI thread.
    """
    if not _switch_lock.acquire(blocking=False):
        return False, "A switch is already in progress"
    show = progress

    def progress(message: str) -> None:  # every stage also goes to the log
        log.info(f"[AccountLogin] {message}")
        show(message)

    try:
        account = get_account_manager().get_account(account_id)
        if not account:
            return False, "Account not found"
        password = get_password(account.id)
        if not password:
            return False, "No saved password for this account. Edit it to add one."
        if game_in_progress():
            return False, "Can't switch accounts during a game"

        progress("Closing League...")
        _close_league_client()

        if not _riot_client_running():
            progress("Starting the Riot Client...")
            _start_riot_client()
            if not _wait(_riot_client_running, 45):
                return False, "The Riot Client didn't start"

        if _signed_in():
            progress("Signing out of the Riot Client...")
            _sign_out()
            if not _wait(lambda: not _signed_in(), 20):
                return False, "Couldn't sign out of the Riot Client"

        progress("Filling in the sign-in...")
        if not fill_riot_login(account.username, password):
            return False, "Couldn't fill in the sign-in. Please type it in the Riot Client."

        progress("Waiting for the sign-in (finish any two-factor prompt in the Riot Client)...")
        if not _wait(_signed_in, 120):
            return False, "Sign-in not finished. Check the Riot Client."

        progress("Starting League...")
        log.info(f"[AccountLogin] Switched to account {account.id}")
        if not _launch_league():
            return True, "Signed in, but League didn't start. Press Play in the Riot Client."
        return True, "Signed in. League is starting."
    except Exception as e:
        log.error(f"[AccountLogin] Switch failed: {e}")
        return False, f"Switch failed: {e}"
    finally:
        _switch_lock.release()


def switch_in_background(account_id: str, progress: Callable[[str], None] = lambda msg: None,
                         done: Callable[[bool, str], None] = lambda ok, msg: None) -> None:
    """Run switch_to_account on its own thread; done(success, message) is called at the end"""
    def run():
        ok, message = switch_to_account(account_id, progress)
        (log.info if ok else log.warning)(f"[AccountLogin] {message}")
        done(ok, message)

    threading.Thread(target=run, name="AccountSwitch", daemon=True).start()
