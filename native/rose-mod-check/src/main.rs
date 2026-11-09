//! rose-mod-check: LTK Manager's own mod check, run without LTK Manager.
//!
//! The rules are LTK Manager's (crates/ltk-manager-problems, tag v1.33.0,
//! https://github.com/LeagueToolkit/ltk-manager), called the way its mod health
//! check calls them (crates/ltk-manager-library/src/mods/health.rs). Rose runs
//! this as a separate program and reads the JSON it prints.
//!
//! Usage: rose-mod-check <mod.fantome|.zip|.modpkg> [--league <League of Legends folder>]
//! Prints one JSON verdict on stdout with the fields of LTK Manager's
//! ModHealthVerdict: health, fixable, counts, rules. Exit code 0: checked;
//! 1: the mod could not be read ({"error": ...}); 2: wrong command line.

use std::path::PathBuf;
use std::process::ExitCode;
use std::sync::Arc;

use ltk_manager_assets::hashtables::WadPathResolver;
use ltk_manager_base::budget::Budget;
use ltk_manager_base::config::Config;
use ltk_manager_problems::{Counts, GameContent, InstalledContent, ProjectFiles};
use serde_json::json;

fn main() -> ExitCode {
    let mut args = std::env::args().skip(1);
    let mut archive: Option<PathBuf> = None;
    let mut league: Option<PathBuf> = None;
    while let Some(arg) = args.next() {
        if arg == "--league" {
            league = args.next().map(PathBuf::from);
        } else if archive.is_none() {
            archive = Some(PathBuf::from(arg));
        } else {
            return usage();
        }
    }
    let Some(archive) = archive else {
        return usage();
    };

    let mut config = Config::default();
    config.league_path = league;
    // None without a League install: a rule that needs the game then says so instead of guessing
    let game = InstalledContent::resolve(&config).map(|content| Arc::new(content) as Arc<dyn GameContent>);
    // LTK Manager's shared hashtable cache (%LOCALAPPDATA%\LeagueToolkit\hashes), opened read-only
    let resolver = WadPathResolver::discover();

    let is_modpkg = archive.extension().is_some_and(|ext| ext.eq_ignore_ascii_case("modpkg"));
    let files = if is_modpkg {
        ProjectFiles::in_modpkg(&archive, &config, Budget::repair(), game)
    } else {
        ProjectFiles::in_archive(&archive, &config, Budget::repair(), &resolver, game)
    };
    let run = match files {
        Ok(files) => files.without_game_copies().checked(),
        Err(error) => {
            println!("{}", json!({ "error": error.to_string() }));
            return ExitCode::from(1);
        }
    };

    // Worded as LTK Manager's ModHealthVerdict::from_run and rule_briefs word it
    let counts = Counts::over(run.live_problems());
    let fixable = run.live_problems().filter(|problem| problem.fix.is_some()).count();
    let wrong = counts.fatals + counts.errors + counts.warnings;
    let health = if wrong == 0 {
        "healthy"
    } else if fixable > 0 {
        "repairable"
    } else {
        "unrepairable"
    };
    let mut rules = Vec::new();
    for rule in &run.rules {
        let found: Vec<_> = run.live_problems().filter(|problem| problem.rule == rule.id).collect();
        // The ladder runs worst-first, so the worst finding is the least
        if let Some(worst) = found.iter().map(|problem| problem.severity).min() {
            rules.push(json!({
                "rule": rule.id.to_string(),
                "title": &rule.title,
                "description": &rule.description,
                "severity": worst,
                "count": found.len(),
                "fixable": found.iter().filter(|problem| problem.fix.is_some()).count(),
            }));
        }
    }
    println!("{}", json!({ "health": health, "fixable": fixable, "counts": counts, "rules": rules }));
    ExitCode::SUCCESS
}

fn usage() -> ExitCode {
    eprintln!("usage: rose-mod-check <mod.fantome|.zip|.modpkg> [--league <League of Legends folder>]");
    ExitCode::from(2)
}
