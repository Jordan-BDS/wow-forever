//! Application Tauri : fine couche au-dessus de `companion-core`. État partagé, commandes pour l'interface,
//! surveillance du fichier SavedVariables, icône de barre des tâches, mise à jour.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

mod status;

use companion_core::activity::{Activity, Event};
use companion_core::api::SiteClient;
use companion_core::auctions;
use companion_core::config::{default_dir, Config, UpdateAttempt};
use companion_core::sync::{pull_once, sync_once, Catalogue, PullOutcome};
use companion_core::{addon, savedvars, wowdir};
use notify::{RecursiveMode, Watcher};
use serde::{Deserialize, Serialize};
use status::{publish, Indicator};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::{AppHandle, Emitter, Manager, State};

struct Inner {
    config_dir: PathBuf,
    config: Config,
    indicator: Indicator,
    warned: Option<&'static str>,
    transfer: Option<&'static str>,
    scanning: bool,
    updating: Option<String>,
    update_error: Option<String>,
    addon_error: Option<String>,
    watch_error: Option<String>,
    storage_error: Option<String>,
    catalogue: Option<Catalogue>,
}

impl Inner {
    fn stuck_version(&self) -> Option<String> {
        self.config
            .update_attempt
            .as_ref()
            .filter(|a| a.version != env!("CARGO_PKG_VERSION"))
            .map(|a| a.version.clone())
    }

    fn record(&mut self, event: Event) {
        self.config.activity.record(now_secs(), event);
        self.storage_error = save(self).err();
    }

    fn reset_activity(&mut self) {
        self.config.clear_activity();
        self.catalogue = None;
        self.storage_error = None;
        *LAST_AUCTION_REPORTS.lock().unwrap() = None;
    }
}

type Shared = Arc<Mutex<Inner>>;

#[derive(Serialize)]
struct AppState {
    version: String,
    addon_version: String,
    site_url: String,
    game_dir: Option<String>,
    device_name: String,
    paired: bool,
    display_name: Option<String>,
    autostart: bool,
    accounts: Vec<String>,
    installed_addon_version: Option<String>,
    notifications: bool,
    activity: Activity,
    transfer: Option<&'static str>,
    scanning: bool,
    updating: Option<String>,
    update_error: Option<String>,
    addon_error: Option<String>,
    watch_error: Option<String>,
    storage_error: Option<String>,
    catalogue: Option<Catalogue>,
    candidates: Vec<String>,
    /// Dossier d'un autre client que Forever (Retail, Classic…) : le site refusera ses exports.
    game_dir_warning: Option<String>,
    /// Version dont l'installation a été lancée sans aboutir (le compagnon tourne encore dans l'ancienne).
    update_stuck: Option<String>,
}

/// Secondes depuis l'epoch : le front en fait une date locale.
fn now_secs() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

fn snapshot(inner: &Inner) -> AppState {
    let config = &inner.config;
    let game_dir = config.game_dir.clone();
    AppState {
        version: env!("CARGO_PKG_VERSION").to_string(),
        addon_version: addon::embedded_version(),
        site_url: config.site_url.clone(),
        game_dir: game_dir.as_ref().map(|p| p.display().to_string()),
        device_name: config.device_name.clone(),
        paired: config.is_paired(),
        display_name: config.display_name.clone(),
        autostart: config.autostart,
        accounts: game_dir
            .as_deref()
            .map(|g| {
                savedvars::find_saved_variables(g)
                    .into_iter()
                    .map(|f| f.account)
                    .collect()
            })
            .unwrap_or_default(),
        installed_addon_version: game_dir
            .as_deref()
            .and_then(|g| addon::installed_version(&wowdir::addons_dir(g))),
        game_dir_warning: game_dir.as_deref().and_then(wowdir::other_client_name).map(|client| {
            format!(
                "Ce dossier est celui du client {client}, pas de WoW Forever : le site refusera les personnages qui en viennent. Choisis le dossier _forever_ pour la guilde."
            )
        }),
        update_stuck: inner.stuck_version(),
        notifications: config.notifications,
        activity: config.activity.clone(),
        transfer: inner.transfer,
        scanning: inner.scanning,
        updating: inner.updating.clone(),
        addon_error: inner.addon_error.clone(),
        update_error: inner.update_error.clone(),
        watch_error: inner.watch_error.clone(),
        storage_error: inner.storage_error.clone(),
        catalogue: inner.catalogue.clone(),
        candidates: if game_dir.is_none() {
            wowdir::candidates()
                .iter()
                .map(|p| p.display().to_string())
                .collect()
        } else {
            vec![]
        },
    }
}

fn client_for(config: &Config) -> SiteClient {
    SiteClient::new(&config.site_url, config.token.clone())
}

fn save(inner: &Inner) -> Result<(), String> {
    inner
        .config
        .save_to(&inner.config_dir)
        .map_err(|e| e.to_string())
}

/// Un seul transfert de personnages à la fois. Un /reload pendant un transfert repasse ensuite.
static TRANSFER: Mutex<()> = Mutex::new(());
static AUCTION_SCAN: Mutex<()> = Mutex::new(());

fn run_transfer(app: &AppHandle, shared: &Shared, pull: bool) {
    let _guard = TRANSFER.lock().unwrap();
    let (game_dir, mut config) = {
        let mut inner = shared.lock().unwrap();
        let Some(dir) = inner.config.game_dir.clone() else {
            return;
        };
        if !inner.config.is_paired() {
            return;
        }
        inner.transfer = Some("sync");
        (dir, inner.config.clone())
    };
    publish(app, shared);
    let client = client_for(&config);
    let outcomes = sync_once(&game_dir, &mut config, &client);
    {
        let mut inner = shared.lock().unwrap();
        inner.config.last_fingerprints = config.last_fingerprints;
        inner.record(Event::Sync(outcomes));
        inner.transfer = pull.then_some("pull");
    }
    publish(app, shared);
    if pull {
        run_pull(app, shared);
    }
    check_update_soon(app);
    let (app, shared) = (app.clone(), shared.clone());
    std::thread::spawn(move || run_auctions(&app, &shared));
}

fn idle() -> Result<std::sync::MutexGuard<'static, ()>, String> {
    TRANSFER
        .try_lock()
        .map_err(|_| "Attends la fin du transfert en cours.".to_string())
}

/// Les derniers constats dits au site : les mêmes ne sont pas redits à chaque passage.
static LAST_AUCTION_REPORTS: Mutex<Option<Vec<auctions::ScanReport>>> = Mutex::new(None);

/// Dit au site ce que ce passage a fait des fichiers de scan, si ça a changé depuis le dernier constat envoyé
/// (ou depuis le lancement). Un échec ici est sans conséquence : on redira au passage suivant.
fn send_auction_reports(client: &SiteClient, reports: Vec<auctions::ScanReport>) {
    if reports.is_empty() {
        return;
    }
    if LAST_AUCTION_REPORTS.lock().unwrap().as_ref() == Some(&reports) {
        return;
    }
    match client.report_auctions(&reports) {
        Ok(()) => *LAST_AUCTION_REPORTS.lock().unwrap() = Some(reports),
        Err(e) => log::warn!("hôtel des ventes : constat non envoyé ({e})"),
    }
}

/// Après l'envoi des personnages : les scans de l'hôtel des ventes, pour qui en a le droit sur le site. À part
/// et en arrière-plan, pour qu'un échec ou une lenteur ici ne touche jamais à la synchronisation des personnages.
fn run_auctions(app: &AppHandle, shared: &Shared) {
    let _guard = AUCTION_SCAN.lock().unwrap();
    let (game_dir, mut config) = {
        let mut inner = shared.lock().unwrap();
        let Some(dir) = inner.config.game_dir.clone() else {
            return;
        };
        if !inner.config.is_paired() {
            return;
        }
        inner.scanning = true;
        (dir, inner.config.clone())
    };
    publish(app, shared);
    let client = client_for(&config);
    let (outcomes, reports) = auctions::upload_with_reports(&game_dir, &mut config, &client);
    send_auction_reports(&client, reports);
    {
        let mut inner = shared.lock().unwrap();
        inner.scanning = false;
        // Un ancien scan peut se terminer après un changement de compte ou de dossier.
        if inner.config.token == config.token
            && inner.config.game_dir == config.game_dir
            && inner.config.site_url == config.site_url
        {
            if !outcomes.is_empty() {
                inner.config.last_auction_scans = config.last_auction_scans;
                inner.record(Event::Auctions(outcomes));
            }
        } else {
            *LAST_AUCTION_REPORTS.lock().unwrap() = None;
        }
    }
    publish(app, shared);
}

fn run_pull(app: &AppHandle, shared: &Shared) {
    let config = shared.lock().unwrap().config.clone();
    let Some(game_dir) = config.game_dir.as_deref() else {
        return;
    };
    let outcome = pull_once(game_dir, &config, &client_for(&config));
    {
        let mut inner = shared.lock().unwrap();
        if let PullOutcome::Completed {
            catalogue: Some(book),
            ..
        } = &outcome
        {
            inner.catalogue = Some(book.clone());
        }
        inner.record(Event::Pull(outcome));
        inner.transfer = None;
    }
    publish(app, shared);
}

// --- commandes -------------------------------------------------------------------------------------

#[tauri::command]
fn get_state(shared: State<Shared>) -> AppState {
    snapshot(&shared.lock().unwrap())
}

#[tauri::command]
fn set_game_dir(app: AppHandle, shared: State<Shared>, path: String) -> Result<AppState, String> {
    let _guard = idle()?;
    let mut inner = shared.lock().unwrap();
    let dir = wowdir::normalize(Path::new(&path)).ok_or_else(|| {
        format!("« {path} » ne ressemble pas à une installation de World of Warcraft. Choisis le dossier _forever_.")
    })?;
    let installed = addon::install(&wowdir::addons_dir(&dir), false)
        .map_err(|e| format!("Installation de l’addon impossible. {e}"))?;
    let changed = inner.config.game_dir.as_ref() != Some(&dir);
    if changed {
        inner.reset_activity();
    }
    inner.addon_error = None;
    inner.config.game_dir = Some(dir);
    if !matches!(installed, addon::InstallOutcome::UpToDate { .. }) {
        inner.record(Event::Addon(addon::embedded_version()));
    }
    let sync = changed && inner.config.is_paired();
    save(&inner)?;
    drop(inner);
    restart_watcher(&app, shared.inner().clone());
    publish(&app, &shared);
    if sync {
        let shared = shared.inner().clone();
        std::thread::spawn(move || run_transfer(&app, &shared, true));
    }
    Ok(snapshot(&shared.lock().unwrap()))
}

#[tauri::command]
async fn pair(
    app: AppHandle,
    shared: State<'_, Shared>,
    code: String,
    device_name: String,
) -> Result<AppState, String> {
    let (site_url, name) = {
        let inner = shared.lock().unwrap();
        (
            inner.config.site_url.clone(),
            if device_name.trim().is_empty() {
                inner.config.device_name.clone()
            } else {
                device_name
            },
        )
    };
    let device_name = name.clone();
    let pairing_site = site_url.clone();
    let response = tauri::async_runtime::spawn_blocking(move || {
        SiteClient::new(&pairing_site, None).pair(&code, &device_name)
    })
    .await
    .map_err(|e| e.to_string())?
    .map_err(|e| e.to_string())?;
    {
        let _guard = idle()?;
        let mut inner = shared.lock().unwrap();
        if inner.config.site_url != site_url || inner.config.is_paired() {
            return Err("La connexion au site a changé. Vérifie le compte lié.".into());
        }
        inner.reset_activity();
        inner.config.token = Some(response.token);
        inner.config.display_name = Some(response.display_name);
        inner.config.device_name = name;
        save(&inner)?;
    }
    let shared_clone = shared.inner().clone();
    std::thread::spawn(move || {
        run_transfer(&app, &shared_clone, true);
    });
    Ok(snapshot(&shared.lock().unwrap()))
}

#[tauri::command]
fn unpair(app: AppHandle, shared: State<Shared>) -> Result<AppState, String> {
    let _guard = idle()?;
    let mut inner = shared.lock().unwrap();
    inner.config.token = None;
    inner.config.display_name = None;
    inner.reset_activity();
    save(&inner)?;
    let state = snapshot(&inner);
    drop(inner);
    publish(&app, &shared);
    Ok(state)
}

#[tauri::command]
async fn game_running(shared: State<'_, Shared>) -> Result<bool, String> {
    let dir = shared.lock().unwrap().config.game_dir.clone();
    tauri::async_runtime::spawn_blocking(move || dir.is_some_and(|d| wowdir::game_running(&d)))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn transfer_now(app: AppHandle, shared: State<'_, Shared>, pull: bool) -> Result<(), String> {
    let shared = shared.inner().clone();
    tauri::async_runtime::spawn_blocking(move || run_transfer(&app, &shared, pull))
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn install_addon(app: AppHandle, shared: State<Shared>) -> Result<String, String> {
    let _guard = idle()?;
    let mut inner = shared.lock().unwrap();
    let game_dir = inner
        .config
        .game_dir
        .clone()
        .ok_or("Choisis d'abord le dossier du jeu.")?;
    let result = addon::install(&wowdir::addons_dir(&game_dir), true)
        .map(|_| {
            format!(
                "Addon {} installé. Relance WoW pour charger tous les fichiers.",
                addon::embedded_version()
            )
        })
        .map_err(|e| e.to_string());
    inner.addon_error = result.as_ref().err().cloned();
    if result.is_ok() {
        inner.record(Event::Addon(addon::embedded_version()));
    }
    drop(inner);
    publish(&app, &shared);
    result
}

#[derive(Deserialize)]
struct Settings {
    autostart: Option<bool>,
    notifications: Option<bool>,
    site_url: Option<String>,
}

#[tauri::command]
fn set_settings(
    app: AppHandle,
    shared: State<Shared>,
    settings: Settings,
) -> Result<AppState, String> {
    let mut inner = shared.lock().unwrap();
    if let Some(on) = settings.notifications {
        inner.config.notifications = on;
    }
    if let Some(on) = settings.autostart {
        apply_autostart(&app, on)?;
        inner.config.autostart = on;
    }
    if let Some(url) = settings.site_url {
        let url = url.trim().trim_end_matches('/').to_string();
        if inner.config.is_paired() {
            return Err("Dissocie ce PC avant de changer de site.".into());
        }
        let parsed = tauri::Url::parse(&url).map_err(|_| "Adresse du site invalide".to_string())?;
        if !matches!(parsed.scheme(), "http" | "https")
            || parsed.host_str().is_none()
            || parsed.password().is_some()
            || !parsed.username().is_empty()
            || parsed.query().is_some()
            || parsed.fragment().is_some()
        {
            return Err("Choisis une adresse de site HTTP ou HTTPS sans identifiants.".into());
        }
        if url != inner.config.site_url {
            inner.reset_activity();
        }
        inner.config.site_url = url;
    }
    save(&inner)?;
    Ok(snapshot(&inner))
}

#[tauri::command]
fn open_site(shared: State<Shared>, path: String) -> Result<(), String> {
    let url = format!("{}{}", shared.lock().unwrap().config.site_url, path);
    tauri_plugin_opener::open_url(url, None::<&str>).map_err(|e| e.to_string())
}

fn apply_autostart(app: &AppHandle, on: bool) -> Result<(), String> {
    use tauri_plugin_autostart::ManagerExt;
    let manager = app.autolaunch();
    if on {
        manager.enable()
    } else {
        manager.disable()
    }
    .map_err(|e| e.to_string())
}

// --- surveillance du fichier et du journal de chat ----------------------------------------------------

struct WatcherSlot(Mutex<Option<notify::RecommendedWatcher>>);

fn restart_watcher(app: &AppHandle, shared: Shared) {
    let game_dir = shared.lock().unwrap().config.game_dir.clone();
    let slot = app.state::<WatcherSlot>();
    let mut guard = slot.0.lock().unwrap();
    *guard = None;
    let Some(game_dir) = game_dir else { return };
    let accounts = wowdir::wtf_accounts_dir(&game_dir);
    let _ = std::fs::create_dir_all(&accounts);
    let app_handle = app.clone();
    let debounce: Arc<Mutex<Option<Instant>>> = Arc::new(Mutex::new(None));
    let events = shared.clone();
    let watcher = notify::recommended_watcher(move |event: notify::Result<notify::Event>| {
        let Ok(event) = event else { return };
        let concerns_addon = event.paths.iter().any(|p| {
            p.file_name()
                .and_then(|n| n.to_str())
                .map(|n| {
                    n.starts_with(savedvars::ADDON_NAME)
                        || n.starts_with(auctions::SCAN_ADDON)
                        || n.starts_with(auctions::AUCTIONATOR)
                })
                .unwrap_or(false)
        });
        if !concerns_addon {
            return;
        }
        // Le client écrit le fichier en plusieurs fois : on attend deux secondes de calme.
        let mut pending = debounce.lock().unwrap();
        let already = pending.is_some();
        *pending = Some(Instant::now());
        if already {
            return;
        }
        let app = app_handle.clone();
        let debounce = debounce.clone();
        let shared = events.clone();
        std::thread::spawn(move || {
            loop {
                std::thread::sleep(Duration::from_secs(2));
                let last = debounce.lock().unwrap().unwrap_or_else(Instant::now);
                if last.elapsed() >= Duration::from_secs(2) {
                    break;
                }
            }
            *debounce.lock().unwrap() = None;
            run_transfer(&app, &shared, false);
        });
    });
    let watcher = watcher.and_then(|mut w| {
        w.watch(&accounts, RecursiveMode::Recursive)?;
        Ok(w)
    });
    shared.lock().unwrap().watch_error = watcher.as_ref().err().map(|e| e.to_string());
    *guard = watcher.ok();
}

// --- mise à jour -------------------------------------------------------------------------------------

/// Entre deux vérifications de fond. Dix minutes et non une heure : en jeu, l'addon propose de recharger dès
/// que des guildiens ont une version plus récente, et ce rechargement ne sert à rien tant que ce compagnon n'a
/// pas copié la nouvelle version.
const UPDATE_CHECK_INTERVAL: Duration = Duration::from_secs(600);
/// Pas plus d'une vérification toutes les deux minutes, quoi qui la demande.
const UPDATE_CHECK_MIN_GAP: u64 = 120;
/// Après une installation restée sans effet : pas de nouvel essai automatique de la même version avant un jour.
const UPDATE_RETRY_AFTER_FAILURE: u64 = 24 * 3600;
/// Où prendre l'installateur à la main quand la mise à jour automatique n'aboutit pas.
const RELEASES_URL: &str = "https://github.com/Jordan-BDS/wow-forever/releases/latest";

#[tauri::command]
fn open_releases() -> Result<(), String> {
    tauri_plugin_opener::open_url(RELEASES_URL, None::<&str>).map_err(|e| e.to_string())
}

static LAST_UPDATE_CHECK: AtomicU64 = AtomicU64::new(0);
static UPDATE_BUSY: AtomicBool = AtomicBool::new(false);

/// Vérifie `latest.json` de la dernière release GitHub ; s'il y a plus récent, télécharge, installe et
/// redémarre (la fonction ne revient alors pas). Renvoie `Ok(None)` si le compagnon est à jour,
/// `Ok(Some(version))` si une mise à jour a été trouvée mais n'a pas pu s'installer (détail dans `Err`).
async fn try_update(app: &AppHandle, forced: bool) -> Result<Option<String>, String> {
    use tauri_plugin_updater::UpdaterExt;
    let shared = app.state::<Shared>().inner().clone();
    let updater = app
        .updater()
        .map_err(|e| format!("mise à jour indisponible : {e}"))?;
    let update = updater
        .check()
        .await
        .map_err(|e| format!("vérification impossible : {e}"))?;
    let Some(update) = update else {
        log::info!("compagnon à jour");
        let mut inner = shared.lock().unwrap();
        if inner.config.update_attempt.take().is_some() {
            let _ = save(&inner);
        }
        return Ok(None);
    };
    log::info!("mise à jour {} disponible", update.version);
    // Sous Windows, l'installateur ferme le compagnon avant de le remplacer ; s'il n'y arrive pas il abandonne,
    // et le compagnon relancé retentait aussitôt : la même erreur en boucle. Une installation déjà lancée pour
    // cette version et restée sans effet n'est donc pas retentée toute seule avant un jour (le bouton, si).
    if !forced {
        let recent = shared
            .lock()
            .unwrap()
            .config
            .update_attempt
            .as_ref()
            .is_some_and(|a| {
                a.version == update.version
                    && now_secs().saturating_sub(a.at) < UPDATE_RETRY_AFTER_FAILURE
            });
        if recent {
            log::warn!(
                "mise à jour {} déjà tentée sans succès, pas de nouvel essai automatique",
                update.version
            );
            publish(app, &shared);
            return Ok(Some(update.version.clone()));
        }
    }
    shared.lock().unwrap().updating = Some(update.version.clone());
    publish(app, &shared);
    let bytes = match update.download(|_, _| {}, || {}).await {
        Ok(bytes) => bytes,
        Err(e) => {
            log::warn!("téléchargement de la mise à jour impossible : {e}");
            return Err(format!("mise à jour {} impossible : {e}", update.version));
        }
    };
    // Noté avant de lancer l'installateur : sous Windows le compagnon s'arrête dans `install`.
    {
        let mut inner = shared.lock().unwrap();
        inner.config.update_attempt = Some(UpdateAttempt {
            version: update.version.clone(),
            at: now_secs(),
        });
        let _ = save(&inner);
    }
    match update.install(bytes) {
        Ok(()) => {
            log::info!("mise à jour installée, redémarrage");
            app.restart();
        }
        Err(e) => {
            log::warn!("mise à jour impossible : {e}");
            Err(format!("mise à jour {} impossible : {e}", update.version))
        }
    }
}

/// Une seule vérification, y compris si le bouton est cliqué pendant une tentative automatique.
async fn update(app: AppHandle, forced: bool) -> Result<Option<String>, String> {
    if UPDATE_BUSY.swap(true, Ordering::SeqCst) {
        return Err("Une vérification est déjà en cours.".into());
    }
    LAST_UPDATE_CHECK.store(now_secs(), Ordering::SeqCst);
    let result = try_update(&app, forced).await;
    let shared = app.state::<Shared>();
    {
        let mut inner = shared.lock().unwrap();
        // Une vérification réseau de fond sans réponse reste silencieuse.
        if forced || inner.updating.is_some() || result.is_ok() {
            inner.update_error = result.as_ref().err().cloned();
        }
        inner.updating = None;
    }
    UPDATE_BUSY.store(false, Ordering::SeqCst);
    publish(&app, &shared);
    result
}

async fn check_for_update(app: AppHandle) {
    if let Err(e) = update(app, false).await {
        log::warn!("{e}");
    }
}

/// Vérification opportuniste, après une synchronisation : le jeu vient d'écrire ses fichiers (déconnexion ou
/// /reload), c'est le moment où une version plus récente de l'addon sert tout de suite.
fn check_update_soon(app: &AppHandle) {
    let last = LAST_UPDATE_CHECK.load(Ordering::SeqCst);
    if now_secs().saturating_sub(last) < UPDATE_CHECK_MIN_GAP {
        return;
    }
    tauri::async_runtime::spawn(check_for_update(app.clone()));
}

async fn update_loop(app: AppHandle) {
    loop {
        tokio::time::sleep(UPDATE_CHECK_INTERVAL).await;
        check_for_update(app.clone()).await;
    }
}

/// Bouton « Vérifier les mises à jour » : réponse lisible, ou erreur si la vérification échoue.
#[tauri::command]
async fn check_update(app: AppHandle) -> Result<String, String> {
    match update(app, true).await? {
        None => Ok(format!("Compagnon {} à jour.", env!("CARGO_PKG_VERSION"))),
        Some(version) => Ok(format!(
            "Mise à jour {version} en cours, le compagnon va redémarrer."
        )),
    }
}

/// L'état déjà présent dans les sauvegardes est lisible même si le jeu est ouvert.
fn prepare_installation(app: &AppHandle, shared: &Shared) {
    let _guard = TRANSFER.lock().unwrap();
    let (dir, paired) = {
        let inner = shared.lock().unwrap();
        (inner.config.game_dir.clone(), inner.config.is_paired())
    };
    let Some(dir) = dir else { return };
    let result = addon::install(&wowdir::addons_dir(&dir), false);
    let catalogue = if paired {
        wowdir::account_files(&dir)
            .into_iter()
            .map(|(_, file)| companion_core::seed::read_catalogue(&file))
            .collect::<Option<Vec<_>>>()
            .and_then(|books| books.into_iter().min_by_key(|b| b.at))
    } else {
        None
    };
    {
        let mut inner = shared.lock().unwrap();
        inner.catalogue = catalogue;
        inner.transfer = None;
        match result {
            Ok(addon::InstallOutcome::UpToDate { .. }) => {}
            Ok(_) => inner.record(Event::Addon(addon::embedded_version())),
            Err(e) => inner.addon_error = Some(e.to_string()),
        }
    }
    publish(app, shared);
}

// --- démarrage ---------------------------------------------------------------------------------------

pub fn run() {
    env_logger::init();
    let config_dir = default_dir().expect("dossier de configuration");
    let config = Config::load_from(&config_dir).unwrap_or_default();
    let preparing = config.game_dir.is_some() && config.is_paired();
    let shared: Shared = Arc::new(Mutex::new(Inner {
        config_dir,
        config,
        indicator: Indicator::Idle,
        warned: None,
        transfer: preparing.then_some("prepare"),
        scanning: false,
        updating: None,
        update_error: None,
        addon_error: None,
        watch_error: None,
        storage_error: None,
        catalogue: None,
    }));

    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_autostart::init(
            tauri_plugin_autostart::MacosLauncher::LaunchAgent,
            None,
        ))
        .manage(shared.clone())
        .manage(WatcherSlot(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![
            get_state,
            set_game_dir,
            pair,
            unpair,
            game_running,
            transfer_now,
            install_addon,
            check_update,
            set_settings,
            open_site,
            open_releases
        ])
        .setup(move |app| {
            let handle = app.handle().clone();
            // Barre des tâches : ouvrir, synchroniser, quitter. Fermer la fenêtre la cache seulement.
            let open = MenuItem::with_id(app, "open", "Ouvrir", true, None::<&str>)?;
            let sync = MenuItem::with_id(app, "sync", "Envoyer au site", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quitter", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open, &sync, &quit])?;
            let shared_tray = shared.clone();
            TrayIconBuilder::with_id(status::TRAY)
                .icon(app.default_window_icon().cloned().expect("icône"))
                .menu(&menu)
                .tooltip("Manuel Feralas")
                .on_menu_event(move |app, event| match event.id.as_ref() {
                    "open" => {
                        if let Some(w) = app.get_webview_window("main") {
                            let _ = w.show();
                            let _ = w.set_focus();
                        }
                    }
                    "sync" => {
                        let app = app.clone();
                        let shared = shared_tray.clone();
                        std::thread::spawn(move || run_transfer(&app, &shared, false));
                    }
                    "quit" => app.exit(0),
                    _ => {}
                })
                .build(app)?;
            if let Some(window) = app.get_webview_window("main") {
                let w = window.clone();
                window.on_window_event(move |event| {
                    if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                        api.prevent_close();
                        let _ = w.hide();
                    }
                });
            }
            let autostart = shared.lock().unwrap().config.autostart;
            if let Err(e) = apply_autostart(&handle, autostart) {
                log::warn!("Démarrage automatique indisponible : {e}");
            }
            restart_watcher(&handle, shared.clone());
            // Mise à jour du compagnon lui-même (et donc de l'addon embarqué) en arrière-plan.
            tauri::async_runtime::spawn(check_for_update(handle.clone()));
            tauri::async_runtime::spawn(update_loop(handle.clone()));
            // Premier passage au démarrage : on rattrape ce qui a été écrit pendant que le compagnon était fermé,
            // puis le site complète l'addon de ce PC (jeu fermé) pour qu'aucune installation ne reparte de zéro.
            let shared_boot = shared.clone();
            let boot = handle.clone();
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_secs(2));
                prepare_installation(&boot, &shared_boot);
                run_transfer(&boot, &shared_boot, true);
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("lancement du compagnon");
}
