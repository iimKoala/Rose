# Player stats panel, on the loading screen and Ctrl+X in game (built Nov 14; loading screen look Dec 9, not run in a real game yet)

What the user asked for (their words, Nov 14): "the next feature is like porofessor. a hotkey thatll show
stats of teamates and enemies in order of their position/role. shows their rank, winrate etc... i'd preferr
if it took the stats from deeplol na". Their choices when asked: stats from "Client + deeplol", hotkey
"ctrl + x".

## What it does

The user, Dec 9: "change the ingame stat checker to something like blitz.gg's new loading screen stat
checker". So the panel now shows by itself on the loading screen, in the middle of the screen, as soon as
the stats are saved (a few seconds in), and goes when the game begins. Your team's five cards are the top
row, the enemy's the bottom row, each from top to support, and a column on the right compares the two
players of each lane. For each player: champion, name, solo queue rank and LP, the season's win rate and
games (teal from 55%, red up to 45%), the win rate on the champion, the season's peak, and the ladder
position for the players deeplol has one for (the top of the ladder).

Ctrl+X still works, on the loading screen (a tap puts the panel away, the next brings it back) and in the
game: a tap opens it and the next tap closes it; holding the keys shows it only while they are held.
It hides while another window is in front. Like the strip and the gold board it lets the mouse through and
never takes the keyboard.

## Where the numbers come from

Checked in a real ranked game (Nov 14), field names only:

- **The League client**, the moment the game starts (the loading screen): `/lol-gameflow/v1/session` lists
  both teams with every player's `puuid`, `championId` and `selectedPosition`; `/lol-ranked/v1/ranked-stats/
  {puuid}` gives tier, division, LP, wins and the season's highest tier; `/lol-summoner/v2/summoners/puuid/
  {puuid}` the name and tag. All ten players took 1.8 s.
- **The client hides the other players' losses**: `losses` was 0 for all nine others and right only for the
  user's own account. A win rate from the client alone would read 100% for everybody.
- **deeplol.gg** fills that in. Its pages hold no data; everything comes from the data service the site
  itself asks (`b2c-api-cdn.deeplol.gg`: `summoner/summoner`, then `summoner/summoner-realtime`). That is not
  an official API, so it can change or stop answering. It gave wins and losses, the peak with its LP
  ("PLATINUM I", 34) and, for the top of the ladder only, the ladder position (it answers -1 for a Platinum
  player). Nine players took 3.9 s, five at a time.
- **The user's own account is never sent to deeplol**: its record comes from the client, which has it whole.
- A player deeplol doesn't know shows the rank and "35 wins" (no rate) from the client.
- **The win rate on the champion being played** (the user, Nov 14: "Should also show winrate on current
  playing champ"). deeplol's own Champions tab asks `summoner/champion-stat?puu_id&season&platform_id`
  (the season's number from `common/season-list`, asked once). The answer is large, 2 MB unpacked for a
  player with 1,400 games and 266 KB on the wire, because it also holds the record against every enemy
  champion. Only one entry is used:
  `counter_champion_stats.ranked_solo_5x5.enemy_champion_stats.All[]` with the champion's `champion_id`
  (`wins`, `losses`; the entry with id 0 is all champions). A player with no entry has no solo queue game
  on the champion this season, and the card says "no games". It is a third question per player (about 1.5 s
  each, five at a time).
- **The user's own champion record** is not a season's: the account is never sent to deeplol, so the card
  counts the solo and flex games on the champion among the 20 games the client's match history lists
  (`/lol-match-history/v1/products/lol/current-summoner/matches`) and says "3 recent".

- **A champion's damage** (Dec 20) is the client's own label, from the game data it serves
  (`/lol-game-data/assets/v1/champions/{id}.json`): `tacticalInfo.damageType` is `kPhysical`, `kMagic` or
  `kMixed` (all physical, all magic, half and half), and `playstyleInfo.damage` rates how much damage the
  champion deals, 1 to 3 (Jinx 3, Leona 1). Three steps, so most cards' bars are one colour, and Kayle and
  Kai'Sa read as all magic and all physical. Measured numbers were looked for and not found for every
  player: deeplol's answers have no damage by type, and the client's match history, which has it, held a
  game on the champion being played for 4 players of 10.

- **Streamer mode** (the user, Nov 14: "their slot should be filled still, but blank with streamer mode note
  inside"). The client leaves a player who hides their name off `teamOne`/`teamTwo` and names them only in
  `playerChampionSelections` (a real ranked game listed four players on one team). Their account id is in
  that list, and for a few hours on Nov 14 Rose looked them up with it and showed their name and rank after
  all. Now such a player is marked `hidden`: the slot is theirs (on the shorter team, in its one open role),
  with the champion and the role, and nothing is asked about them, from the client or from deeplol. A listed
  player with no account id and no name is hidden the same way; a bot has a name. The user's own account is
  never hidden from the user.

## The look (Nov 14: "Style same way as account switcher")

The account window's colours, emblems and Beaufort title font (`main/account_web`; the font is read from its
file, nothing is installed). Since Dec 9 a card is tall, as the loading screen's own (236 x 372): the
champion's loading screen art on top, fading into the name, the rank's emblem with the tier in gold and a
thin LP bar (LP out of 100, full from Master up), the peak, and two records side by side: SEASON, and the
champion's name. A rate is teal from 55%, red to 45%, and plain for fewer than five games. The bar along a
card's bottom edge is the champion's damage: physical (AD, orange) and magic (AP, blue). Until Dec 20 it
was the season's wins and losses (the user: "i want it to be the champions ad/ap ratio's. show one for
overall team ratios"). A team's heading has the same bar for the whole team, with both percentages, each
champion counted by how much damage it deals. Role and level are small badges on the
art; a third badge marks FIRST TIME (no solo queue game on the champion this season) or ONE TRICK (20 games
or more on it, and at least half the season's). The user's own card has a gold edge.

The MATCHUPS column: a row a lane, the two champions' icons, each player's win rate on the champion (the
season's, marked "season", while there is none on the champion) with the better one in its team's colour
(only when both are over five games or more), a bar split by the two rates, and both ranks.

The panel is 1598 x 854, drawn as one picture (`render` in `main/stats_panel.py`), and made smaller only
for a screen it doesn't fit.

**The pictures** come from the League client's own game data, never the web: the `loadScreenPath` of the
skin each player wears from `/lol-game-data/assets/v1/champions/{id}.json` and `/lol-game-data/assets/v1/
champion-icons/{id}.png`, saved once in `state/build_guide/champions` and kept for the next games. A
champion without its pictures gets a card without them.

**The skin** on a card (Dec 10: "show the skin being used") is the one Rose itself puts on the champion:
the user's own, a friend's (party), or one picked for another player's champion
(`PhaseHandler._rose_skins`, read when the game starts). For every other champion it is the one the client
lists for the player (`selectedSkinIndex` in the game's `playerChampionSelections`). A chroma or a form
has its skin's art; a custom skin has none of its own and shows the skin it replaces.

## How

- `main/player_stats.py` (in Rose, started in a thread of its own by `game_build.start_overlay`): reads the
  client, saves `state/build_guide/player_stats.json` at once, fetches the pictures it doesn't have yet
  (`save_art`), asks deeplol, saves again.
- `main/deeplol.py`: the three questions per player and what is taken from the answers.
- `main/stats_panel.py` (in the strip's program): the window, the Ctrl+X tap/hold logic (`Hotkey`), the
  texts. It reads the saved file again when it changes, so deeplol's part appears without a key press.
- **The loading screen** is the time the strip's program has asked the game's Live Client Data address and
  never had an answer (`Strip.loading` in `main/build_overlay.py`). `Hotkey.follow_loading` opens the panel
  once when the stats are there, and closes it at the game's first answer. A game already running when Rose
  starts answers at once, so nothing opens by itself.
- Tests (`test/test_stats_panel.py`, no window shown, no network): the picture for a game with every kind
  of missing number, the badges and the better record of a lane, the loading screen opening and closing
  the panel, the pictures fetched once and from the game data only, and the skin of a card. The skins Rose
  puts on: `threads/tests/test_champ_select_reset.py`.
- The panel is fully solid (Nov 14). Its window is "layered" so that clicks pass through it, and Windows
  draws a layered window only after `SetLayeredWindowAttributes`. Tk made that call itself while the panel
  had an `-alpha`; when the `-alpha` was removed the panel stopped appearing, in two games, until the call
  was added by hand. `test/test_stats_panel.py` guards it (the window is made, never shown).

## Not checked, and risks

- The loading screen look has never been seen in a game: the tests draw into a window that is never shown.
  Not checked there: that the game does not answer before the loading screen ends (the panel would go
  early), and that the loading screen is the game's own window (`RiotWindowClass`; the panel shows only
  over that window).
- The skins on the cards have never been seen in a game either. Not checked there: that the client lists
  the skin of all ten players, and that `selectedSkinIndex` is the skin's number among the champion's (a
  number that is no skin of the champion shows the base skin).
- Ctrl+X while the game is in front also reaches the game; League has no default action on it.
- ARAM and other modes without roles list the players in the client's order. Bots have no account and show
  as unranked.
- If deeplol changes its service, the others' win rates and peaks go missing until `main/deeplol.py` is
  updated; ranks keep working.
