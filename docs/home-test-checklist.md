# When you're home: test list (Nov 8)

About 20 minutes. Tell me what happens at each step (a photo is enough).

## 1. Restart Rose
1. Close the old "Switch Account" warning box (from 15:16) with OK.
2. Tray > Restart (or start Rose as before). Accept the admin (UAC) prompt.

## 2. Account switch (login fixes, not committed until you say it works)
1. Account window > pick an account that isn't signed in (e.g. Ned) > Switch Account.
2. Expected: Riot signs in as Ned, League starts on its own, and it's still Ned after Play.
   No "unknown player" or "unexpected error"; if League shows one, Rose restarts League once by itself.
3. Switch back to another account the same way.
4. Works: tell me and I commit `main/account_login.py`. Doesn't: photo + the time it happened.

## 3. League client panel animations (5B)
Restart the League client once (or Ctrl+Shift+I in the client > Console > `location.reload()`), then open the
account panel: cards should slide in, removed accounts should stay removed.

## 4. Mod store (Phase 7)
1. Tray > **Mod store** (or **MOD STORE** in the account window). RuneForge opens with a bar at the bottom:
   Back, Home, Installed & updates.
2. Open a **skin** mod and press **Install**. A small "Install mod" window asks which champion and skin
   (pre-picked from the page). Choose, press Install. The bar should end with
   "Installed <name> - LTK Manager: healthy" (or say what it fixed or why it refused).
3. Open a **map / font / announcer** mod and press **Download** instead. Same window; pick the category.
4. Press **Installed && updates**: both mods listed. Press **Check for updates**: each says "Up to date".
5. Update test: open the skin mod's page again and press **Install** again (same champion and skin). The bar
   should say "Installed <name> (old copy replaced) - LTK Manager: ...", and Installed && updates should still
   show it once. The old copy is removed only after the new one passes LTK Manager's check.
6. In League, check the skin mod works in champ select as usual. If you had picked the old copy for a skin in
   Rose, pick the new one once.

If anything goes wrong: tray > Open Logs folder > send me the newest `mod_store_*.log` (it never contains the
signed download links). After a good install it also says which site the file came from ("Downloaded … from
<host>"); tell me that host, so I can decide whether Rose should only accept downloads from it. If Install
does nothing, the bar should now say why (e.g. "That install link isn't from RuneForge").
