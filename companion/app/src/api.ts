// Pont vers le noyau Rust (commandes Tauri) et événements de fond.
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

export type AppState = {
  version: string;
  addon_version: string;
  site_url: string;
  game_dir: string | null;
  device_name: string;
  paired: boolean;
  display_name: string | null;
  autostart: boolean;
  accounts: string[];
  installed_addon_version: string | null;
  notifications: boolean;
  activity: Activity;
  transfer: "prepare" | "sync" | "pull" | null;
  scanning: boolean;
  catalogue: Catalogue | null;
  updating: string | null;
  update_error: string | null;
  addon_error: string | null;
  watch_error: string | null;
  storage_error: string | null;
  candidates: string[];
  game_dir_warning: string | null;
  update_stuck: string | null; // version dont l'installation n'a pas abouti
};

export type SyncOutcome =
  | { kind: "unchanged"; account: string }
  | {
      kind: "sent";
      account: string;
      summary: string;
      attention: boolean;
      characters: string[];
    }
  | { kind: "duplicate"; account: string }
  | { kind: "failed"; account: string; error: string };

// Sens site → addon : le site complète le fichier de l'addon de ce PC, jeu fermé.
export type PullOutcome =
  | { kind: "game_running" }
  | { kind: "nothing"; reason: string }
  | {
      kind: "completed";
      accounts: string[];
      characters: number;
      catalogue: Catalogue | null;
      created: string[];
    }
  | { kind: "failed"; error: string };

// Scans de l'hôtel des ventes lus dans les fichiers des addons NaowhForever et Auctionator, envoyés par le compagnon de chaque membre.
export type AuctionOutcome =
  | { kind: "not_allowed" }
  | { kind: "unchanged"; house: string }
  | { kind: "sent"; house: string; scanned_at: number; items: number }
  | { kind: "duplicate"; house: string }
  | { kind: "failed"; error: string };

export type Catalogue = { at: number; recipes: number };
export type Timed<T> = { at: number; data: T };
export type JournalEvent =
  | { kind: "sync"; results: SyncOutcome[] }
  | { kind: "pull"; results: PullOutcome }
  | { kind: "auctions"; results: AuctionOutcome[] }
  | { kind: "addon"; results: string };
export type Activity = {
  entries: Timed<JournalEvent>[];
  sent: Timed<Extract<SyncOutcome, { kind: "sent" }>[]> | null;
  restored: Timed<Extract<PullOutcome, { kind: "completed" }>> | null;
  scan: Timed<Extract<AuctionOutcome, { kind: "sent" }>[]> | null;
};

export const api = {
  getState: () => invoke<AppState>("get_state"),
  setGameDir: (path: string) => invoke<AppState>("set_game_dir", { path }),
  pair: (code: string, deviceName: string) =>
    invoke<AppState>("pair", { code, deviceName }),
  unpair: () => invoke<AppState>("unpair"),
  transfer: (pull: boolean) => invoke<void>("transfer_now", { pull }),
  gameRunning: () => invoke<boolean>("game_running"),
  installAddon: () => invoke<string>("install_addon"),
  checkUpdate: () => invoke<string>("check_update"),
  setSettings: (settings: {
    autostart?: boolean;
    notifications?: boolean;
    site_url?: string;
  }) => invoke<AppState>("set_settings", { settings }),
  openSite: (path: string) => invoke<void>("open_site", { path }),
  openReleases: () => invoke<void>("open_releases"),
  onChange: (handler: () => void) => listen("state-changed", handler),
};
