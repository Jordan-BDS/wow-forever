//! Dossier du jeu : détection des installations habituelles, validation, normalisation.

use std::path::{Path, PathBuf};

/// Nom du sous-dossier de version de WoW Forever (comme `_classic_era_` ou `_retail_`).
pub const FOREVER_DIR: &str = "_forever_";

/// Nom lisible du client si le dossier de version n'est pas celui de WoW Forever (`_retail_` → « Retail »).
/// Sert à prévenir le joueur : le site refuse les exports venant d'un autre client.
pub fn other_client_name(game_dir: &Path) -> Option<String> {
    let name = game_dir.file_name()?.to_str()?;
    if !(name.len() > 2 && name.starts_with('_') && name.ends_with('_')) || name == FOREVER_DIR {
        return None;
    }
    Some(match name {
        "_retail_" => "Retail".to_string(),
        "_classic_era_" => "Classic Era".to_string(),
        "_classic_" => "Classic (extension)".to_string(),
        "_ptr_" | "_xptr_" => "PTR".to_string(),
        "_beta_" => "Bêta".to_string(),
        other => other.trim_matches('_').replace('_', " "),
    })
}

/// Le dossier passé est-il un dossier de version WoW (celui qui contient `Interface/` et `WTF/`) ?
pub fn is_game_dir(path: &Path) -> bool {
    if !path.is_dir() {
        return false;
    }
    let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
    let versioned = name.len() > 2 && name.starts_with('_') && name.ends_with('_');
    let has_client = [
        "Wow.exe",
        "WowClassic.exe",
        "World of Warcraft.app",
        "World of Warcraft Classic.app",
    ]
    .iter()
    .any(|exe| path.join(exe).exists());
    versioned || has_client || (path.join("Interface").is_dir() && path.join("WTF").is_dir())
}

/// Accepte le dossier choisi par le joueur : `World of Warcraft/` (on descend dans `_forever_/`), le dossier de
/// version lui-même, ou un sous-dossier comme `Interface/AddOns` ou `WTF` (on remonte).
pub fn normalize(chosen: &Path) -> Option<PathBuf> {
    let chosen = chosen
        .to_string_lossy()
        .trim_start_matches("file://")
        .to_string();
    let chosen = Path::new(&chosen);
    if is_game_dir(chosen) {
        return Some(chosen.to_path_buf());
    }
    let forever = chosen.join(FOREVER_DIR);
    if is_game_dir(&forever) {
        return Some(forever);
    }
    let mut ancestor = chosen.parent();
    for _ in 0..3 {
        match ancestor {
            Some(dir) if is_game_dir(dir) => return Some(dir.to_path_buf()),
            Some(dir) => ancestor = dir.parent(),
            None => break,
        }
    }
    None
}

/// Emplacements habituels, filtrés sur ceux qui existent.
pub fn candidates() -> Vec<PathBuf> {
    let mut roots: Vec<PathBuf> = Vec::new();
    for var in ["PROGRAMFILES(X86)", "PROGRAMFILES", "ProgramW6432"] {
        if let Ok(v) = std::env::var(var) {
            roots.push(PathBuf::from(v).join("World of Warcraft"));
        }
    }
    for drive in ["C", "D", "E"] {
        roots.push(PathBuf::from(format!(
            "{drive}:\\Program Files (x86)\\World of Warcraft"
        )));
        roots.push(PathBuf::from(format!(
            "{drive}:\\Program Files\\World of Warcraft"
        )));
        roots.push(PathBuf::from(format!("{drive}:\\World of Warcraft")));
        roots.push(PathBuf::from(format!("{drive}:\\Games\\World of Warcraft")));
    }
    roots.push(PathBuf::from("/Applications/World of Warcraft"));
    if let Some(home) = dirs::home_dir() {
        roots.push(
            home.join("Games/world-of-warcraft/drive_c/Program Files (x86)/World of Warcraft"),
        );
        roots.push(home.join(".wine/drive_c/Program Files (x86)/World of Warcraft"));
    }
    let mut found: Vec<PathBuf> = roots
        .into_iter()
        .filter_map(|root| normalize(&root))
        .collect();
    found.dedup();
    found
}

pub fn addons_dir(game_dir: &Path) -> PathBuf {
    game_dir.join("Interface").join("AddOns")
}

pub fn wtf_accounts_dir(game_dir: &Path) -> PathBuf {
    game_dir.join("WTF").join("Account")
}

/// Les comptes WoW connus de cette installation (dossiers de `WTF/Account/`, hors `SavedVariables` du compte
/// Battle.net), avec le chemin du fichier de l'addon, qu'il existe ou non.
pub fn account_files(game_dir: &Path) -> Vec<(String, PathBuf)> {
    let mut found = Vec::new();
    let Ok(entries) = std::fs::read_dir(wtf_accounts_dir(game_dir)) else {
        return found;
    };
    for entry in entries.flatten() {
        let account = entry.file_name().to_string_lossy().to_string();
        if account.eq_ignore_ascii_case("SavedVariables") || !entry.path().is_dir() {
            continue;
        }
        let path = entry
            .path()
            .join("SavedVariables")
            .join(format!("{}.lua", crate::savedvars::ADDON_NAME));
        found.push((account, path));
    }
    found.sort();
    found
}

/// Le jeu tourne-t-il depuis ce dossier ? Un processus dont l'exécutable est dans le dossier du jeu (le client,
/// quel que soit son nom). Tant qu'il tourne, écrire `SavedVariables` ne sert à rien : il l'écraserait.
pub fn game_running(game_dir: &Path) -> bool {
    use sysinfo::{ProcessRefreshKind, ProcessesToUpdate, System, UpdateKind};
    let prefix = game_dir.to_string_lossy().to_lowercase();
    let mut system = System::new();
    // L’aperçu n’a besoin que du chemin, sans rafraîchir les statistiques de chaque processus.
    system.refresh_processes_specifics(
        ProcessesToUpdate::All,
        true,
        ProcessRefreshKind::nothing().with_exe(UpdateKind::OnlyIfNotSet),
    );
    system.processes().values().any(|process| {
        process
            .exe()
            .map(|exe| exe.to_string_lossy().to_lowercase().starts_with(&prefix))
            .unwrap_or(false)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn normalize_descends_into_forever() {
        let tmp = tempfile::tempdir().unwrap();
        let wow = tmp.path().join("World of Warcraft");
        fs::create_dir_all(wow.join(FOREVER_DIR).join("Interface")).unwrap();
        assert_eq!(normalize(&wow).unwrap(), wow.join(FOREVER_DIR));
        assert_eq!(
            normalize(&wow.join(FOREVER_DIR)).unwrap(),
            wow.join(FOREVER_DIR)
        );
        assert!(normalize(tmp.path()).is_none());
    }

    #[test]
    fn game_dir_detected_by_client_or_folders() {
        let tmp = tempfile::tempdir().unwrap();
        let plain = tmp.path().join("plain");
        fs::create_dir_all(plain.join("Interface")).unwrap();
        fs::create_dir_all(plain.join("WTF")).unwrap();
        assert!(is_game_dir(&plain));
        let exe = tmp.path().join("exe");
        fs::create_dir_all(&exe).unwrap();
        fs::write(exe.join("Wow.exe"), b"").unwrap();
        assert!(is_game_dir(&exe));
        assert!(!is_game_dir(&tmp.path().join("nope")));
    }
}

#[cfg(test)]
mod other_client_tests {
    use super::*;

    #[test]
    fn warns_for_other_clients_only() {
        assert_eq!(
            other_client_name(Path::new("/wow/_retail_")).as_deref(),
            Some("Retail")
        );
        assert_eq!(
            other_client_name(Path::new("/wow/_classic_era_")).as_deref(),
            Some("Classic Era")
        );
        assert_eq!(
            other_client_name(Path::new("/wow/_xyz_")).as_deref(),
            Some("xyz")
        );
        assert!(other_client_name(Path::new("/wow/_forever_")).is_none());
        assert!(other_client_name(Path::new("/wow")).is_none());
    }
}
