# Test list (next session, after Nov 10: Rose 1.5.6)

About 20 minutes. Tell me what happens at each step (a photo is enough). League and the Riot Client are closed.

Already working live: the account window, switching to the right player, filling the sign-in behind other windows,
a wrong password caught in 4 s, Rose's restart of an "unknown player" League (now fast), skin mods read their
champion from the file, the Install mod window for an announcer.

## 1. Start Rose 1.5.6
Tray > **Quit** the old Rose, then double-click **rose.bat** on the Desktop (accept the admin prompt).
Never start Rose from the Start menu or `C:\Program Files\Rose\Rose.exe`: that is the old v1.5.2 build, and if you
accept its "update to 1.5.6" offer it mirrors the release over the install and deletes our source folder
(`_internal\Rose`, with 94 commits that exist nowhere else). The tray must say **Rose v1.5.6** and show Account Switcher.
On this first start 1.5.6 moves your map, font and announcer mods into LTK Manager's own library (LTK Manager may
start hidden for it). It asks once: "Do you want a backup of your mods on your desktop first?" (about 460 MB):
either answer is fine. Rose's copies of those four go; nothing else changes.

## 2. No more "unknown player" (Rose restarts the Riot Client for each switch)
Tray > Account Switcher > **LOG IN** on an account that is not signed in. Don't touch anything.
Rose signs the old account out, then **closes the Riot Client and starts it again** (a few seconds), signs in and
presses Play. That's on purpose: Riot's own logs (Nov 10) show a Riot Client that already held one account starts
League wrong for the next one ("unknown player" in 12 switches of 16), while a freshly started one worked 3 times
in 3. The 20 s wait is gone: it waited 28 s at 20:34 and still failed.
Check two things:
- The **first** League opens with the right player: no "unknown player", no restart by Rose.
- **Start Game / Find Match works** (the ready check is accepted). On Nov 10 it failed 4 times in a row after a
  switch from the EU account to the NA one: do at least one switch between those two.
Send me the Rose log line `[AccountLogin] Closed the Riot Client (...)` and what happened. Do it 4 times
(different accounts, some from the League client's own account panel).
Logging in to the account that is already signed in doesn't restart anything.
After a switch, the client's Troubleshooting panel must NOT show "League runs as administrator": the first
version of this restart (21:22-22:20 on Nov 10) started the Riot Client with Rose's administrator rights, so
no mod could be applied. It now starts through Explorer with normal rights. If the panel still shows it, quit
the Riot Client from the system tray, start it from the Start menu, and tell me.
Rose also closes old Account and Mod store windows when it starts, so a window always runs the current code.

## 3. Mod store: Installed, broken mods and Fix
Open the Mod store from the new **shopping-bag button** in the League client's top bar (next to the new Account
Switcher icon, a person with two arrows), then its **Installed** tab: all 6 store mods are listed once (Talon
Mahoraga, Coven Qiyana ASU, Map Forcer, Rift of the Unbound, Original TF2 Font, The Administrator Announcer).
Under each, after a few seconds: "Works with this patch", "Kept in LTK Manager's library" (the four moved in step 1),
or for Talon and Qiyana "Needs a repair: N problem(s) that can crash the game" with a **Fix** button.
Press Fix on Talon: it should say "Fixed 28 problem(s): works with this patch".

Then click on the League client so the store is behind it, and press the shopping-bag button again: the store
should come to the front (it used to do nothing). It also opens about 0.3 s sooner.

## 4. Mod store: Qiyana by reinstalling, then a game
Install **Coven Qiyana** again from the store instead of pressing Fix: Rose repairs it on the way in (79 fixes; the
log says "Repaired ... problem(s)"), names it after the mod, and the old code-named copy ("b0c9e0a4...") is replaced:
Installed still lists it once.
Then play a game (Practice Tool is enough) with Talon Mahoraga: no crash while loading (on Nov 10 it crashed 4 of 4
with "Missing Game Data"). If a mod ever crashes a game again, Troubleshooting now says "The game crashed while
loading a mod" with the mods' names, instead of "Injection failed".

## 5. Maps (optional)
Rose picks one map mod at a time. Map Forcer is not needed (Nov 10): Rift of the Unbound works without it.
Three more maps were checked against this patch on Nov 10 with Rose's own checker (not played in a game yet):
- **DARK Mode Summoner's Rift** (p1mek, built for patch 16.1): 200 problems that crash the game. Rose repairs all
  200 when you install it from the store; the repaired map then passes the check.
- **Winter Rift 2025 (Season 25 Version)** (TheKillerey) and **Hexed Rift** (Aropatnik): pass as they are.
All of their files replace files the game still has. Install one from the store, pick it as the map, and try it in
the Practice Tool. If a map crashes, send me the newest folder in LTK Manager's incidents (path below).

## 6. Builds in champ select (new, Nov 11; not tried in a real client yet)
Restart Rose (quit from the tray, then Start Rose.bat) so the League client loads the new ROSE-Builds plugin.
Start a Practice Tool or a normal game and **lock a champion**. A panel "Builds · onetricks.gg" appears at the
top of champ select within a few seconds:
- The first of the top 3 players for your lane (name, rank, region), their runes, spells, start items, build
  path and skill order. The **arrows beside the name** step through the 3 players.
- Under it "Usual build" or "vs <champion>". Once enemies lock in, Rose guesses your lane opponent; the
  **arrows beside it** step through the other enemies that make sense in your lane and back to the usual build.
- At the bottom what Rose did: "Runes imported", "Summoner spells set", "Item set added to the shop".
Check in the client: a rune page named "Rose: <player>" is selected (if all your pages were full, the page you
had selected was overwritten, as you chose), your spells changed with Flash still on its key, and in the game's
shop there is an item set "Rose: <player>".
Tell me: where the panel sits and whether it covers anything, whether the icons show (or only numbers), and
anything that was not imported. The "–" button folds the panel away.
In the Practice Tool there are no enemies, so the opponent arrows only show in a real game.

If anything goes wrong: tray > Open Logs folder. The account window's log is `account_window_*.log`;
the store's is `mod_store_*.log` (never contains the signed download links). LTK Manager's crash reports are in
`%APPDATA%\dev.leaguetoolkit.manager\incidents`.
