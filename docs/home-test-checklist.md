# Test list (next session, after Nov 9 afternoon)

About 15 minutes. Tell me what happens at each step (a photo is enough). League and the Riot Client are closed.

Already working live on Nov 9: the new account window, switching to the right player (yuumi/Ned fix), filling the
sign-in with the Riot Client behind other windows, a wrong password caught in 4 s, Rose's automatic restart of an
"unknown player" League, skin mods read their champion from the file, the Install mod window for an announcer.

## 1. Restart Rose
Tray > Restart (accept the admin prompt). Needed for the mod names (step 3), which run inside Rose itself.

## 2. No more "unknown player" (Rose picks League first)
Tray > Account Switcher > **LOG IN** on an account that is not signed in. Don't touch anything.
After the sign-in, the Riot Client should come to the front by itself (most likely on the League page), as if you had
clicked the League tab, and then the **first** League should open with the right player: no "unknown player", no restart.
If "unknown player" still shows, Rose's safety net should close it and press Play again about 15-20 s after it opens.
Either way, send me the Rose log line that starts with `[AccountLogin] League is picked` or `[AccountLogin] Riot Client: League picked=`.
Do it twice in a row (two different accounts), and once from the League client's own account panel.

## 3. Mod store: names
Install any mod from the store. In Rose's mod list it must be named after the mod (for example "Talon Mahoraga"),
not a code like "ad8083eb...". Talon and Qiyana keep their old code names until you install them again from the store,
which replaces the old copy.

## 4. Mod store: announcer / UI / font
Download one: the Install mod window must show the mod's name with "Other mod" picked, then the category.

If anything goes wrong: tray > Open Logs folder. The account window's log is `account_window_*.log`;
the store's is `mod_store_*.log` (never contains the signed download links).

## 5. Mod store: the built-in check and repair
Install any mod from the store. LTK Manager must NOT open at any point (before, it started twice per install),
and the install should be noticeably faster. The status bar ends with the verdict, e.g. "LTK Manager: healthy".
Then install **Talon Mahoraga** and **Coven Qiyana** again from the store: Rose repairs them on the way in
(28 and 79 fixes; the log says "Repaired ... problem(s)"), they get their real names, and the old copies are replaced.
In game, check both skins look right (before the repair, parts of them used types the game no longer reads).
