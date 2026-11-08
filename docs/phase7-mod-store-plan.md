# ROSE-AccountSwitcher: Phase 7, the mod store (plan B)

A store inside Rose for RuneForge mods, in the same CustomTkinter style as the account window, built on
RuneForge's own API with a token you create. Written Nov 8; nothing in it is built yet.

## What you get

- **Browse:** mod cards (thumbnail, name, author, category or champion, downloads, last update, RuneForge's
  "Working" status), with RuneForge's filters on the left: category (Skins, Maps, HUD & UI, Sounds, VFX, Fonts,
  Loading screens), champion, sort (recently updated, trending, new, most downloaded), Gilded picks, plus a search
  box. Two extra filters of Rose's own: **Installed** and **Updates available**.
- **Mod page:** description, author, licence, versions with their notes, and an "Open on RuneForge" link.
- **Install:** one button. Skins ask which of the champion's skins the mod is for (same targets as Rose's own
  import), other mods go straight into their category. Then LTK Manager checks it and repairs what it can, as
  Rose 1.5.5 already does for mods you add by hand.
- **Needs fixing:** two signals. Before you install, RuneForge's own check of the file (ok / warnings / errors).
  After, LTK Manager's verdict on your machine (healthy / repaired / can't be fixed), shown on the card, and again
  after a game patch.
- **Updates:** Rose remembers which RuneForge mod and version each install came from. "Check for updates" (store
  button and tray) lists the ones with a newer release; Update installs it over the old one, keeping your skin
  choices.

## The blocker: RuneForge's catalog API

What is known (Nov 8):
- RuneForge has API tokens (runeforge.dev → settings → API tokens) with a `catalog:read` scope, described as
  "Reading the public mod catalog". The API lives under `https://runeforge.dev/api/v1` and takes
  `Authorization: Bearer <token>` (that's how LTK Manager calls it to publish).
- The routes for reading the catalog are documented in a RuneForge repo that isn't public. LTK Manager only uses
  the publishing routes. No public repo or doc lists the catalog routes.
- Downloads come through links the site signs for 15 minutes; RuneForge's robots.txt refuses automated
  downloads of release files. So the store must get its download links from the API (or a signed link), not by
  fetching file URLs itself.

Not used, on purpose: the website's internal page data (that's scraping, which RuneForge's rules and the mod
authors' wishes are against), and other tools' unofficial endpoints.

**To unblock:** ask RuneForge for the public catalog API. A message you can post in their Discord
(discord.gg/Hmc3n2cewt, linked on runeforge.dev):

> Hi! I'm adding a small mod browser to my own copy of Rose (personal use) and want to do it the official way with
> a `catalog:read` token. Is there documentation for the catalog routes (list/search with category, champion and
> sort filters, mod details, releases, and getting a download link for a release)? Also: what rate limit and
> User-Agent should a client like this use, and is a personal third-party client OK under your terms?

Their answer decides the details below marked **(API)**.

## How it fits into Rose

New files (all in Rose source):

- `main/runeforge_client.py`: the API client. Token from Windows Credential Manager (service
  `Rose-RuneForge`, like account passwords), `User-Agent: Rose/<version>`, at most one request per second,
  cached listings (10 min) and thumbnails, clear errors (bad token → "check your RuneForge token", rate limit →
  waits as told).
- `main/mod_store_gui.py`: the store window (CustomTkinter, same THEME and fonts as the account window): sidebar
  filters, search, scrollable card grid, mod detail view, token setup dialog.
- `main/mod_store_install.py`: install and update: get the download link **(API)**, download to a temp file
  (.fantome / .modpkg / .zip only, 1 GB cap, compare the file's SHA-256 with RuneForge's if the API gives one),
  then `ModStorageService.import_mod_file` (skins, with the targets you pick) or `import_category_mod_file`
  (everything else), then LTK Manager's check and repair (`OverlayManager.check_mod`).
- An origin note next to each stored mod (RuneForge mod id, slug, release id, version, file hash, install date),
  like LTK Manager's `ModOrigin`, so updates and the Installed filter know what came from RuneForge.

Entry points: a **Mod store** button in the account window's sidebar and in the tray.

Category mapping: Skins → champion mods; Maps, HUD & UI, VFX, Fonts, Loading screens → the same Rose categories;
RuneForge "Sounds" → Rose's SFX, Announcer or Voice-over by the mod's own category.

Skin choice for skin mods: the champion comes from RuneForge; the skin list comes from the League client, the same
way Rose's own import works, so League needs to be open when installing a skin mod. Without it the store says so
and keeps the download until League is open.

## Build order (Continue prompts, written after RuneForge answers)

| Part | What | Needs the API? |
|---|---|---|
| 7A | Token setup dialog and Credential Manager storage; client with rate limit, cache and errors | partly (test call) |
| 7B | Store window: sidebar filters, search, card grid, detail view, using sample data first | no, then switch to API |
| 7C | Install pipeline from a local file: skin picker, import, LTK check, origin note, verdict on the card | no |
| 7D | Install from RuneForge: download link, download, hash check, then 7C | yes |
| 7E | Updates: compare installed origins with the latest releases, Update button, tray check | yes |
| 7F | Mod store buttons in the account window and tray; installed and update filters | no |

7B (with sample data), 7C and 7F can be built before RuneForge answers; 7A's test call, 7D and 7E wait for the API.
Roughly 20–25 small prompts in total, the same size as Phase 5.

## Risks

- RuneForge may not offer catalog access to third-party clients, or may change the API. Then the store falls back
  to "Open on RuneForge" plus installing the downloaded file through 7C.
- Rate limits: browsing is cached and throttled; update checks ask for one mod at a time.
- Skin targeting needs League open (as Rose's own import does).
- Mods with several files in one release: the store lists them and you pick one.

## Decide before building

1. Will you ask RuneForge in Discord (message above), or should I look for another official contact?
2. Store as its own window (opened from the account window and tray), or as a second tab inside the account window?
3. Check for mod updates automatically when Rose starts, or only when you press the button?
4. Build the parts that don't need the API (7B with sample data, 7C, 7F) while waiting for RuneForge?
