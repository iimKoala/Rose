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

## 2. No more "unknown player" (Rose waits 20 s after the sign-in before Play)
Tray > Account Switcher > **LOG IN** on an account that is not signed in. Don't touch anything.
After the Riot Client signs in, Rose now waits about 20 s before it presses Play (your idea, Nov 10): the Riot Client
just sits there meanwhile, that's expected. Logging in to the account that is already signed in doesn't wait.
The **first** League should open with the right player: no "unknown player", no restart.
If "unknown player" still shows, Rose's safety net closes it and presses Play again (no second 20 s wait).
Either way, send me the Rose log lines that start with `[AccountLogin] Waiting` and `[AccountLogin] Made League's
sign-in:` (it should end in "(authorized)"), and say whether the first League had the right player.
Do it 4 times (different accounts, some from the League client's own account panel): on Nov 10, without the wait,
2 of 2 failed.

## 3. Mod store: Installed, broken mods and Fix
Open the Mod store from the new **shopping-bag button** in the League client's top bar (next to the new Account
Switcher icon, a person with two arrows), then its **Installed** tab: all 6 store mods are listed once (Talon
Mahoraga, Coven Qiyana ASU, Map Forcer, Rift of the Unbound, Original TF2 Font, The Administrator Announcer).
Under each, after a few seconds: "Works with this patch", "Kept in LTK Manager's library" (the four moved in step 1),
or for Talon and Qiyana "Needs a repair: N problem(s) that can crash the game" with a **Fix** button.
Press Fix on Talon: it should say "Fixed 28 problem(s): works with this patch".

## 4. Mod store: Qiyana by reinstalling, then a game
Install **Coven Qiyana** again from the store instead of pressing Fix: Rose repairs it on the way in (79 fixes; the
log says "Repaired ... problem(s)"), names it after the mod, and the old code-named copy ("b0c9e0a4...") is replaced:
Installed still lists it once.
Then play a game (Practice Tool is enough) with Talon Mahoraga: no crash while loading (on Nov 10 it crashed 4 of 4
with "Missing Game Data"). If a mod ever crashes a game again, Troubleshooting now says "The game crashed while
loading a mod" with the mods' names, instead of "Injection failed".

## 5. Maps (optional)
Rose picks one map mod at a time. To use Map Forcer with Rift of the Unbound, delete Map Forcer and install it again
from the store as **Other mod**, then pick Rift of the Unbound as the map. Try it in the Practice Tool first.

If anything goes wrong: tray > Open Logs folder. The account window's log is `account_window_*.log`;
the store's is `mod_store_*.log` (never contains the signed download links). LTK Manager's crash reports are in
`%APPDATA%\dev.leaguetoolkit.manager\incidents`.
