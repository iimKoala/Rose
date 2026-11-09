# rose-mod-check

LTK Manager's own mod check as a separate program. Rose's Mod store runs it on a download, so LTK Manager never has to open.

- Rules: [LeagueToolkit/ltk-manager](https://github.com/LeagueToolkit/ltk-manager), `crates/ltk-manager-problems`, tag `v1.33.0`, called the way LTK Manager's mod health check calls them (`crates/ltk-manager-library/src/mods/health.rs`).
- License: GPL-3.0-or-later, like the code it calls (see `LICENSE`). Rose itself stays MIT: it only runs this program and reads what it prints.
- Name tables: LTK Manager's cache in `%LOCALAPPDATA%\LeagueToolkit\hashes`, opened read-only. Nothing is downloaded.
- `Cargo.lock` is LTK Manager's from v1.33.0, so every library is the version LTK Manager was built with.

Build (from Rose's folder):

    cargo build --release --manifest-path native/rose-mod-check/Cargo.toml

then copy `native/rose-mod-check/target/release/rose-mod-check.exe` to `injection/tools/rose-mod-check.exe`.

Run:

    rose-mod-check "Talon Mahoraga.fantome" --league "C:/Riot Games/League of Legends"

prints `{"health": "healthy"|"repairable"|"unrepairable", "fixable": n, "counts": {...}, "rules": [...]}`.
To move to a newer LTK Manager, change the three `tag = "v1.33.0"` in `Cargo.toml` and copy that release's `Cargo.lock`.
