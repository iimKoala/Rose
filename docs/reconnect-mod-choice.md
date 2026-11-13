# Choosing which mods to disable on reconnect (design, Nov 13; not built yet)

What the user asked for (their words, Nov 13): "if the game crashes, the user can choose which mods to
disable on reconnect, instead of disable rose, its a drop down of mods to disable on reconnect".

## What Rose does today (upstream)

- `Pengu Loader/plugins/ROSE-SettingsPanel/index.js` (`addStopInjectionButton`): on the client's reconnect
  screen (`.reconnect-button-container`) it adds one button, "Disable Rose mods". It sends `stop-injection`.
- `pengu/communication/message_handler.py` `_handle_stop_injection` → `injection_manager.stop_injection_by_user()`
  → the LTK patcher is stopped for the rest of the match. The user then presses the client's Reconnect and
  plays with no mods at all.

## How a game's mods are applied (what the feature has to work with)

- The mods of a game are chosen in the shared state: the Riot skin (the name the loadout ticker passes to
  `InjectionTrigger.trigger_injection`), `selected_custom_mod`, `selected_map_mod`, `selected_font_mod`,
  `selected_announcer_mod`, `selected_other_mods`. With nothing picked, the last used map / font / announcer is
  picked again (the "historic" mod).
- Every path ends in `OverlayManager.mk_run_overlay(mod_names)` (`injection/overlay/overlay_manager.py`): it
  installs the mods into LTK Manager, starts LTK Manager's patcher and stays in the session until the game is
  over. The names are readable: the map's, font's, announcer's and other mods' names, `Skin Carrier (...)` for
  the Riot skin, `Loading screen name`, and a 32-character id for a custom skin.
- After the install the extracted mods are wiped, so a second run has to go through the normal path again
  (`trigger_injection`), not through a kept list of folders.
- The session loop ends the session when the patcher stops, so the patcher can't simply be stopped and started
  again from another thread.
- A game that starts before the patcher is ready is held (suspended) by Rose until it is, so an early press on
  Reconnect is safe.

## Design

1. **The list.** On the reconnect screen, in place of the one button: a drop-down "Disable mods" that lists
   this game's mods by name, each with a tick box: the Riot skin, the custom skin, the map, the font, the
   announcer, each other mod; and "All Rose mods" (what the button does today).
2. **Apply.** "Disable selected" tells Rose which names to leave out. Rose remembers them for this match, ends
   the running session (as the button does today) and runs the game's injection again through the normal path;
   `mk_run_overlay` drops the left-out names before anything is installed. The drop-down shows "Applying..."
   and then "Ready: press Reconnect".
3. **Scope.** The left-out mods are forgotten when the match is over (next lobby or champ select). Nothing is
   deleted or unselected; the drop-down points to Mod store > Installed for a mod that keeps crashing.
4. **Reconnect** stays the user's press, as today.

## Risks

- This changes how Rose applies mods in the middle of a match, in upstream's most delicate code
  (`overlay_manager.py`, `injection_trigger.py`: both too long for the local model, so those edits are by hand).
- It can only be proven by a real crash and reconnect; tests can cover the list, the leaving-out and the
  messages, not LTK Manager's behaviour on a second run in the same match.
