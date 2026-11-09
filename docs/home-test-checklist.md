# Test list (Nov 9, after the overnight work)

About 25 minutes. Tell me what happens at each step (a photo is enough). League and the Riot Client are closed.

## 1. Restart Rose
Tray > Restart (accept the admin prompt). Rose has run older code since 02:32, so this loads everything below.

## 2. The new account window
Tray > **Account Switcher** now opens the new League Accounts window with your 3 accounts.
- Drag it by the top bar, minimize, maximize, close. Search, region and sort move the cards.
- The **Mod store** link at the bottom left opens the store. Import/Export work like before (Export includes passwords).

## 3. Account switch (the yuumi/Ned fix; not committed until it works)
1. Press **LOG IN** on yuumi. The logging-in screen follows the steps; League must open as **yuumi**, not Ned.
2. Press LOG IN on Ned. League must open as Ned.
3. Once more from the League client's account panel.
If League ever shows the wrong player, Rose now notices it and restarts League once by itself.
Works: tell me and I commit `main/account_login.py`. Doesn't: photo + the time.

## 4. Wrong password is caught (one live check)
**ADD ACCOUNT** with a made-up login such as `rose_test_xyz` and any password of 8+ characters, then **LOG IN** on it.
Expected within seconds (not 2 minutes): "Wrong username or password for this account", and the card says
"Wrong username or password: edit this account". Then remove that account. Tell me the time, so I can read
what the Riot Client answered (the exact value `auth_failure` is the one thing not seen live yet).
Also try typing a Riot ID (Name#TAG) as the login in the form: it should refuse it with a hint.

## 5. Mod store
1. Open a **skin** mod, press **Download**. The bar says "Checking ... with LTK Manager", then the Install mod window opens
   with the champion **read from the mod file** and locked: pick the skin to replace (Default is first). Install.
2. A UI / map / font / announcer mod: same check, then pick the category.
3. Installed & updates > Check for updates.
A mod LTK Manager rejects is deleted right away with the reason, and nothing is asked.

## 6. Rose's own window
During a switch there should be far fewer "retrying" / "LCU CONNECTED" lines.

## 7. League client panel animations
Restart the League client (or Ctrl+Shift+I > Console > `location.reload()`), open the account panel: cards slide in.

If anything goes wrong: tray > Open Logs folder. The new window's sign-in log is `account_window_*.log`;
the store's is `mod_store_*.log` (never contains the signed download links).
