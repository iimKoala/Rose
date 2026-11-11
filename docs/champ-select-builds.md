# Champ select builds from onetricks.gg (design, Nov 10)

What the user asked for (their words, Nov 10): "in champ select auto build/rune import", builds from
`https://www.onetricks.gg/champions/ranking/<Champion>`, "switch through the top 3. Every time you switch it
shows their build, name, runes. After the enemy locks in it looks for which champion you're likely to vs and a
build/runes against that champion". Import all three: rune page, summoner spells, item set.

## What onetricks.gg publishes (checked in a browser, Nov 10)

Both pages are ordinary public pages with their data embedded as JSON in `<script id="__NEXT_DATA__">`
(`props.pageProps`). `robots.txt` allows `/champions/` and `/players/` and disallows `/api/`: Rose reads only the
two page kinds below, never `/api/`.

**Ranking page** `/champions/ranking/<Champion>` → `rankings.S2026_1.mainsData`: a list already in rank order
(374 players for Talon). Per player: `player` (name #tag), `region`, `tier`, `lp`, `puuid`, `mainGames`,
`winrate`, `mainPositions` (`{top, jungle, mid, bot, supp}` game counts), `rune` (keystone id), `runeStyle`
("secondary tree id,keystone id"), `sumSpell` ("11,4"), `boots`, `startItem`, `firstItem`, `path` (three core
item ids), `skill` ("W-Q").
Lookup tables on the same page: `runes`, `itemData`, `summonerSpells`, `championKeys` (id → name).

**Player page** `/players/<puuid>` → `games.<championId>`:
- `matchHistory` (40 games): `p` (patch), `gameRoles` (`playerRole`, `enemyChampion` id),
  `details.playerData.stats` (`item0..item6`, `perk0` keystone, `perkSubStyle`, `win`),
  `details.playerData.spell1Id/spell2Id`, `timeline.orderedItems`.
- `firstItemStats.<patch or "all">.<first item id or "top">`: `popularItems`, `boots`, `startingItems`,
  `skillPaths`, and `popRunes`: `{keystone id: [[[six rune ids], share of games, [primary tree, secondary tree,
  keystone]], ...]}`. This is where the full rune set comes from. The page also shows three stat shards; their
  field is still to be found.
- The page has filters `season`, `role`, `matchup` (how they go in the address is still to be found).

## Design

1. **Who.** Top 3 of the ranking list. When League gives an assigned lane, only players who mostly play that
   lane count (Talon's #1 is a jungler: his runes and Smite are wrong for mid).
2. **What is shown.** A small panel in champ select: player name, rank and region, keystone and runes, spells,
   start items, core items, skill order, and arrows to switch between the 3. Switching imports that player's
   setup at once.
3. **What is imported**, through the League client's own local API, as other build tools do:
   rune page (one page Rose owns and overwrites, named after the player), summoner spells (Flash stays on the
   key it is on now), an item set for the in-game shop.
4. **Matchup.** When the enemy has locked a champion in the user's lane (or, with no lanes, the enemy champion
   the chosen player has faced most), Rose looks in that player's 40 games for games against it and imports the
   runes and items from those; with no such game it keeps the general setup and says so in the panel.
5. **Polite reading.** One ranking page per champion and at most 3 player pages, only when the user locks a
   champion; kept for the Rose session; no personal details are sent; on any failure the panel says so and
   nothing is changed.

## Still to find before coding

- The stat shards' field, and the matchup filter's address form.
- The League client's rules for rune pages (how many pages, which one may be overwritten) and item sets.
