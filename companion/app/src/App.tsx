import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { open } from "@tauri-apps/plugin-dialog";
import { api, type AppState } from "./api";
import { Icon, type IconName } from "./Icon";
import { describe, overview, stamp } from "./status";
import { Setup } from "./Setup";

const tabard = new URL(
  "../src-tauri/icons/source.svg?no-inline",
  import.meta.url,
).href;
const routes = [
  ["home", "Aperçu", "compass"],
  ["log", "Journal", "history"],
  ["prefs", "Réglages", "settings"],
] as const;
type Page = (typeof routes)[number][0];
type Confirm = {
  title: string;
  body: string;
  ok: string;
  action: () => void;
  danger?: boolean;
};
export type Run = (
  task: () => Promise<unknown>,
  message?: string,
) => Promise<boolean>;

export function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [page, setPage] = useState<Page>("home");
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");
  const [busy, setBusy] = useState(false);
  const [game, setGame] = useState<boolean | null>(null);
  const [dialog, setDialog] = useState<Confirm | null>(null);
  const version = useRef(0);
  const main = useRef<HTMLElement>(null);
  const refresh = useCallback(async () => {
    const id = ++version.current;
    try {
      const next = await api.getState();
      if (id === version.current) setState(next);
    } catch (e) {
      if (id === version.current) setError(String(e));
    }
  }, []);
  useEffect(() => {
    let live = true;
    const listener = api.onChange(() => void refresh());
    void listener
      .then(() => {
        if (live) void refresh();
      })
      .catch((e) => {
        if (live) setError(String(e));
      });
    void refresh();
    return () => {
      live = false;
      void listener.then((stop) => stop()).catch(() => {});
    };
  }, [refresh]);
  useEffect(() => {
    if (!state?.game_dir || !state.paired) return;
    let live = true;
    let pending = false;
    const probe = async () => {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const open = await api.gameRunning();
        if (live) setGame(open);
      } catch {
        if (live) setGame(null);
      } finally {
        pending = false;
      }
    };
    const focus = () => {
      void probe();
      void refresh();
    };
    void probe();
    const timer = window.setInterval(probe, 10000);
    window.addEventListener("focus", focus);
    document.addEventListener("visibilitychange", focus);
    return () => {
      live = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", focus);
      document.removeEventListener("visibilitychange", focus);
    };
  }, [state?.game_dir, state?.paired, refresh]);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 4000);
    return () => window.clearTimeout(timer);
  }, [toast]);
  useEffect(() => {
    main.current?.scrollTo(0, 0);
    setToast("");
  }, [page]);

  const run: Run = async (task, message) => {
    setBusy(true);
    setError("");
    setToast("");
    try {
      const result = await task();
      if (message || typeof result === "string")
        setToast(message || String(result));
      return true;
    } catch (e) {
      setError(String(e));
      return false;
    } finally {
      await refresh();
      setBusy(false);
    }
  };
  if (!state)
    return (
      <div className="loading">
        {error ? (
          <>
            <p role="alert">{error}</p>
            <button className="mf-action" onClick={() => void refresh()}>
              Réessayer
            </button>
          </>
        ) : (
          "Chargement du compagnon…"
        )}
      </div>
    );
  const ready = state.paired && !!state.game_dir;
  const locked = busy || !!state.transfer || !!state.updating;
  const installed = state.installed_addon_version === state.addon_version;
  const openSite = (url: string) => void run(() => api.openSite(url));
  const transfer = (pull: boolean) =>
    void run(async () => {
      if (pull) {
        const open = await api.gameRunning();
        setGame(open);
        if (open)
          throw new Error(
            "WoW est encore ouvert. Quitte complètement le jeu, puis clique sur « Récupérer ».",
          );
      }
      await api.transfer(pull);
      const next = await api.getState();
      const item = next.activity.entries.find(
        (e) => e.data.kind === (pull ? "pull" : "sync"),
      );
      if (item) {
        const { title, subtitle } = describe(item.data);
        setToast(title + " · " + subtitle);
      }
    });
  const askPull = () =>
    setDialog({
      title: "Récupérer les données du site ?",
      body: "Quitte complètement WoW. Le compagnon vérifie les envois en attente, puis complète les personnages, les primes et le catalogue de métiers sur ce PC.",
      ok: "Jeu fermé, continuer",
      action: () => transfer(true),
    });
  const go = (to: Page) => {
    setPage(to);
    setError("");
  };
  return (
    <div className="mf-shell">
      <header className="mf-mast">
        <div className="mf-guild">
          <img src={tabard} className="mf-crest" alt="" />
          <div>
            <h1>Manuel Feralas</h1>
            <div className="owner" title={state.device_name}>
              {ready
                ? [state.display_name, state.device_name]
                    .filter(Boolean)
                    .join(" · ")
                : "Compagnon de guilde"}
            </div>
          </div>
        </div>
        {ready && (
          <nav aria-label="Compagnon">
            {routes.map(([key, title, icon]) => (
              <button
                key={key}
                aria-current={page === key ? "page" : undefined}
                onClick={() => go(key)}
              >
                <Icon name={icon} />
                {title}
              </button>
            ))}
          </nav>
        )}
      </header>
      <main ref={main}>
        {error && (
          <div className="notice" role="alert">
            <span>{error}</span>
            <button onClick={() => setError("")}>Fermer</button>
          </div>
        )}
        {state.updating && (!ready || page !== "home") && (
          <div role="status" className="notice">
            Installation de la version {state.updating} en cours. Le compagnon
            va redémarrer.
          </div>
        )}
        {!ready ? (
          <Setup state={state} busy={locked} run={run} />
        ) : page === "home" ? (
          <Overview
            state={state}
            game={game}
            locked={locked}
            onPush={() => transfer(false)}
            onPull={askPull}
            onPrices={() => openSite("/hv")}
            go={go}
          />
        ) : page === "log" ? (
          <Journal state={state} />
        ) : (
          <Settings
            state={state}
            locked={locked}
            run={run}
            ask={setDialog}
            onUnpair={() => go("home")}
          />
        )}
      </main>
      {ready && (
        <footer>
          <button
            className="addon"
            data-notice={!installed || state.addon_error ? "" : undefined}
            onClick={() => go("prefs")}
          >
            <Icon name="shield-check" />
            {state.addon_error
              ? "Réparer l’addon"
              : installed
                ? "Addon " + state.addon_version + " à jour"
                : "Installer l’addon " + state.addon_version}
          </button>
          <button onClick={() => openSite("/profil")}>
            Mon profil <Icon name="arrow-up-right" />
          </button>
        </footer>
      )}
      <div className="mf-toast" role="status" hidden={!toast}>
        {toast}
      </div>
      {dialog && <Confirmation value={dialog} close={() => setDialog(null)} />}
    </div>
  );
}

function Confirmation({ value, close }: { value: Confirm; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby="question"
      className="mf-box"
      onCancel={close}
    >
      <h3 id="question">{value.title}</h3>
      <p>{value.body}</p>
      <div className="mf-pair">
        <button className="mf-action" autoFocus onClick={close}>
          Annuler
        </button>
        <button
          className={"mf-action " + (value.danger ? "mf-danger" : "mf-promote")}
          onClick={() => {
            close();
            value.action();
          }}
        >
          {value.ok}
        </button>
      </div>
    </dialog>
  );
}

function Heading({ title, extra }: { title: string; extra?: string }) {
  return (
    <div className="mf-section-title">
      <h3>{title}</h3>
      <span className="mf-ornament" />
      {extra && <span className="mf-small">{extra}</span>}
    </div>
  );
}
function Row({
  icon,
  title,
  body,
  children,
  warning = false,
}: {
  icon?: IconName;
  title: ReactNode;
  body: ReactNode;
  children: ReactNode;
  warning?: boolean;
}) {
  return (
    <div className="mf-row">
      {icon && (
        <div className="mf-tile">
          <Icon name={icon} />
        </div>
      )}
      <div className="mf-info">
        <strong>{title}</strong>
        <small className={warning ? "mf-attn" : ""}>{body}</small>
      </div>
      {children}
    </div>
  );
}

function Overview({
  state: s,
  game,
  locked,
  onPush,
  onPull,
  onPrices,
  go,
}: {
  state: AppState;
  game: boolean | null;
  locked: boolean;
  onPush: () => void;
  onPull: () => void;
  onPrices: () => void;
  go: (to: Page) => void;
}) {
  const { hero, sync, pull, failed, upload, download, auction, auctionError } =
    overview(s, game);
  const pullError = pull?.kind === "failed";
  const needsUpdate = !!(
    s.update_stuck ||
    s.update_error ||
    s.addon_error ||
    s.watch_error ||
    s.game_dir_warning ||
    s.installed_addon_version !== s.addon_version
  );
  const restore = s.activity.restored;
  return (
    <section className="overview">
      <div className="mf-hero">
        <div className="mf-veil" role="status">
          <div className="mf-eyebrow">{hero.label}</div>
          <h2>
            <span
              className="mf-seal"
              data-notice={hero.tone === "warn" ? "" : undefined}
            >
              <Icon
                name={
                  hero.tone === "ok"
                    ? "check"
                    : hero.tone === "warn"
                      ? "warning"
                      : "clock"
                }
              />
            </span>
            {hero.title}
          </h2>
          <p>{hero.caption}</p>
        </div>
      </div>
      <div className="mf-main">
        <Heading
          title="Transferts"
          extra={
            sync
              ? "Dernier contrôle · " + stamp(sync.at)
              : "En attente du premier contrôle"
          }
        />
        <Row
          title={
            <>
              Jeu <span>→</span> Site
            </>
          }
          icon="upload"
          body={upload}
          warning={!!failed.length}
        >
          <button
            className={
              "mf-action " + (failed.length || auctionError ? "mf-promote" : "")
            }
            disabled={locked}
            onClick={onPush}
          >
            {s.transfer === "sync"
              ? "Vérification…"
              : failed.length
                ? "Réessayer"
                : "Envoyer au site"}
          </button>
        </Row>
        <Row
          title={
            <>
              Site <span>→</span> Jeu {game && <em>Jeu ouvert</em>}
            </>
          }
          icon="download"
          warning={pullError || s.catalogue?.recipes === 0}
          body={
            <span
              title={
                restore
                  ? "Dernière récupération · " + stamp(restore.at)
                  : undefined
              }
            >
              {pullError ? "Échec · " : ""}
              {download}
            </span>
          }
        >
          <button
            className={
              "mf-action " +
              ((pullError || !s.catalogue) && !locked && !game && !failed.length
                ? "mf-promote"
                : "")
            }
            disabled={locked}
            onClick={onPull}
          >
            {s.transfer === "pull" ? "Récupération…" : "Récupérer"}
          </button>
        </Row>
        {auction && (
          <Row
            title="Hôtel des ventes"
            icon="gavel"
            body={s.scanning ? "Vérification du dernier scan…" : auction}
            warning={auctionError}
          >
            <button className="mf-action" onClick={onPrices}>
              Voir les prix <Icon name="arrow-up-right" />
            </button>
          </Row>
        )}
        {hero.tone === "warn" && (
          <button
            className="link"
            onClick={() => go(needsUpdate || s.storage_error ? "prefs" : "log")}
          >
            {needsUpdate || s.storage_error
              ? "Ouvrir les réglages"
              : "Voir le journal"}{" "}
            <span aria-hidden="true">→</span>
          </button>
        )}
      </div>
    </section>
  );
}

function Journal({ state }: { state: AppState }) {
  const entries = state.activity.entries;
  return (
    <section className="mf-main">
      <Heading title="Journal" extra="Sur cet appareil" />
      {!entries.length && (
        <p className="empty">
          Les prochains envois et récupérations apparaîtront ici.
        </p>
      )}
      {entries.map(({ at, data }, i) => {
        const { title, subtitle, lines, tone } = describe(data);
        return (
          <details
            className="mf-entry"
            key={at + "-" + data.kind + "-" + (entries.length - i)}
          >
            <summary>
              <time dateTime={new Date(at * 1000).toISOString()}>
                {stamp(at)}
              </time>
              <span className="mf-mark" data-tone={tone} />
              <span className="mf-info">
                <strong>{title}</strong>
                <small>{subtitle}</small>
              </span>
            </summary>
            {lines.map((line, j) => (
              <p key={j}>{line}</p>
            ))}
          </details>
        );
      })}
    </section>
  );
}

function Settings({
  state: s,
  locked,
  run,
  ask,
  onUnpair,
}: {
  state: AppState;
  locked: boolean;
  run: Run;
  ask: (value: Confirm) => void;
  onUnpair: () => void;
}) {
  const toggle = (key: "autostart" | "notifications", label: string) => (
    <label className="mf-toggle">
      <input
        type="checkbox"
        aria-label={label}
        checked={s[key]}
        disabled={locked}
        onChange={() => void run(() => api.setSettings({ [key]: !s[key] }))}
      />
      <span />
    </label>
  );
  const installed = !!s.installed_addon_version;
  const updateIssue = s.update_stuck || s.update_error;
  const repair = () => void run(api.installAddon);
  return (
    <section className="mf-main preferences">
      <Heading title="Sur cet appareil" extra={s.device_name} />
      {s.storage_error && (
        <p role="alert" className="notice">
          {s.storage_error}
        </p>
      )}
      <Row
        title="Démarrer avec l’ordinateur"
        body="Fermer la fenêtre laisse le compagnon actif."
      >
        {toggle("autostart", "Démarrer avec l’ordinateur")}
      </Row>
      <Row
        title="Notifications"
        body="Uniquement les problèmes à résoudre en arrière-plan."
      >
        {toggle("notifications", "Notifications")}
      </Row>
      <Row
        title="Dossier World of Warcraft"
        body={
          <>
            {s.game_dir}
            {(s.game_dir_warning || s.watch_error) && (
              <span className="mf-attn">
                {" "}
                · {s.game_dir_warning || s.watch_error}
              </span>
            )}
          </>
        }
      >
        <button
          className="mf-action"
          disabled={locked}
          onClick={() =>
            void run(async () => {
              const path = await open({
                directory: true,
                title: "Choisis le dossier World of Warcraft",
              });
              if (typeof path === "string") await api.setGameDir(path);
            })
          }
        >
          Changer
        </button>
      </Row>
      <Row
        title={"Compagnon " + s.version}
        warning={!!updateIssue}
        body={
          s.update_error ||
          (s.update_stuck
            ? "Installation de la version " + s.update_stuck + " interrompue."
            : "Mises à jour automatiques")
        }
      >
        <button
          className={"mf-action " + (updateIssue ? "mf-promote" : "")}
          disabled={locked}
          onClick={() => void run(api.checkUpdate)}
        >
          {updateIssue ? "Réessayer" : "Vérifier"}
        </button>
      </Row>
      {updateIssue && (
        <div className="help">
          Si le problème persiste, télécharge l’installeur puis choisis «
          Quitter » dans le menu de l’icône près de l’horloge avant de le
          lancer.{" "}
          <button className="link" onClick={() => void run(api.openReleases)}>
            Télécharger l’installeur <Icon name="arrow-up-right" />
          </button>
        </div>
      )}
      <Row
        title={"Addon " + (s.installed_addon_version || s.addon_version)}
        warning={!!s.addon_error}
        body={
          s.addon_error ||
          (!installed
            ? "Aucune installation détectée"
            : s.installed_addon_version === s.addon_version
              ? "Installé et à jour"
              : "Version " + s.addon_version + " disponible")
        }
      >
        <button
          className="mf-action"
          disabled={locked}
          onClick={() =>
            installed
              ? ask({
                  title: "Réinstaller l’addon ?",
                  body: "Les fichiers de l’addon seront remplacés. Tes sons personnels sont conservés.",
                  ok: "Réinstaller",
                  action: repair,
                })
              : repair()
          }
        >
          {installed ? "Réinstaller" : "Installer"}
        </button>
      </Row>
      <Row
        title={
          (s.display_name || "Compte de guilde") +
          " · " +
          s.site_url.replace(/^https?:\/\//, "")
        }
        body={
          s.accounts.length
            ? "Comptes WoW · " + s.accounts.join(", ")
            : "Aucun fichier d’addon détecté"
        }
      >
        <button
          className="mf-action mf-danger"
          disabled={locked}
          onClick={() =>
            ask({
              title: "Dissocier cet appareil ?",
              body: "Le journal local sera effacé. Un nouveau code sera nécessaire pour reprendre les transferts. Ton compte de guilde sera conservé.",
              ok: "Dissocier",
              danger: true,
              action: async () => {
                if (await run(api.unpair)) onUnpair();
              },
            })
          }
        >
          Dissocier
        </button>
      </Row>
    </section>
  );
}
