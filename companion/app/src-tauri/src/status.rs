//! Un même état pour la fenêtre, l'icône de notification et les alertes système.
use super::{AppHandle, Emitter, Inner, Manager, Shared};
use tauri::image::Image;
use tauri_plugin_notification::NotificationExt;

pub const TRAY: &str = "compagnon";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Indicator {
    Idle,
    Sending,
    Receiving,
    Updating,
    Warning(&'static str),
}

impl Indicator {
    fn from_inner(inner: &Inner) -> Self {
        if inner.updating.is_some() {
            return Self::Updating;
        }
        if let Some(transfer) = inner.transfer {
            return match transfer {
                "prepare" => Self::Idle,
                "pull" => Self::Receiving,
                _ => Self::Sending,
            };
        }
        if inner.storage_error.is_some() {
            return Self::Warning("Le compagnon ne peut pas enregistrer son état.");
        }
        if inner.watch_error.is_some() {
            return Self::Warning("La surveillance du dossier WoW a échoué.");
        }
        if inner.addon_error.is_some() {
            return Self::Warning("L’addon n’a pas pu être installé. Vérifie le dossier WoW.");
        }
        if inner.update_error.is_some() || inner.stuck_version().is_some() {
            return Self::Warning("La mise à jour du compagnon a échoué. Ouvre les réglages.");
        }
        if let Some(issue) = inner.config.activity.issue() {
            return Self::Warning(issue);
        }
        if inner.scanning {
            Self::Sending
        } else {
            Self::Idle
        }
    }
}

fn marked(base: &Image<'_>, color: [u8; 4]) -> Image<'static> {
    let (width, height) = (base.width(), base.height());
    let mut rgba = base.rgba().to_vec();
    let radius = (width.min(height) / 5).max(1) as i32;
    let (cx, cy) = (width as i32 - radius - 1, height as i32 - radius - 1);
    for y in 0..height {
        for x in 0..width {
            let d = (x as i32 - cx).pow(2) + (y as i32 - cy).pow(2);
            if d <= radius.pow(2) {
                let offset = ((y * width + x) * 4) as usize;
                let fill = if d <= (radius * 4 / 5).pow(2) {
                    color
                } else {
                    [10, 25, 40, 255]
                };
                rgba[offset..offset + 4].copy_from_slice(&fill);
            }
        }
    }
    Image::new_owned(rgba, width, height)
}

/// Ne jamais conserver le verrou du compagnon pendant un appel à la fenêtre ou à la barre des tâches.
pub fn publish(app: &AppHandle, shared: &Shared) {
    let (indicator, changed, alert) = {
        let mut inner = shared.lock().unwrap();
        let indicator = Indicator::from_inner(&inner);
        let changed = inner.indicator != indicator;
        inner.indicator = indicator;
        let mut alert = None;
        match indicator {
            Indicator::Warning(message) if inner.warned != Some(message) => {
                inner.warned = Some(message);
                if inner.config.notifications {
                    alert = Some(message);
                }
            }
            Indicator::Idle => inner.warned = None,
            _ => {}
        }
        (indicator, changed, alert)
    };
    let _ = app.emit("state-changed", ());
    if changed {
        if let (Some(tray), Some(base)) = (app.tray_by_id(TRAY), app.default_window_icon()) {
            let (label, color) = match indicator {
                Indicator::Idle => ("Manuel Feralas", None),
                Indicator::Sending => ("Envoi vers le site", Some([90, 199, 247, 255])),
                Indicator::Receiving => ("Récupération depuis le site", Some([90, 199, 247, 255])),
                Indicator::Updating => ("Mise à jour en cours", Some([90, 199, 247, 255])),
                Indicator::Warning(message) => (message, Some([251, 133, 66, 255])),
            };
            let _ = tray.set_icon(Some(
                color.map_or_else(|| base.clone(), |c| marked(base, c)),
            ));
            let _ = tray.set_tooltip(Some(label));
        }
    }
    if let Some(message) = alert {
        if !app
            .get_webview_window("main")
            .and_then(|w| w.is_focused().ok())
            .unwrap_or(false)
        {
            if let Err(e) = app
                .notification()
                .builder()
                .title("Manuel Feralas")
                .body(message)
                .show()
            {
                log::warn!("Notification impossible : {e}");
            }
        }
    }
}
