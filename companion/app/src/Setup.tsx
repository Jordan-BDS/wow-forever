import { useState } from "react";
import { open } from "@tauri-apps/plugin-dialog";
import type { Run } from "./App";
import { api, type AppState } from "./api";
import { Icon } from "./Icon";

export function Setup({
  state: s,
  busy,
  run,
}: {
  state: AppState;
  busy: boolean;
  run: Run;
}) {
  const [choose, setChoose] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState(s.device_name);
  const [url, setUrl] = useState(s.site_url);
  const [editing, setEditing] = useState(false);
  const folder = choose || !s.game_dir;
  function pick(path?: string) {
    void run(async () => {
      const selected =
        path ??
        (await open({
          directory: true,
          title: "Choisis le dossier World of Warcraft",
        }));
      if (typeof selected === "string") {
        await api.setGameDir(selected);
        setChoose(false);
      }
    });
  }
  return (
    <section className="mf-main setup">
      <div className="mf-section-title">
        <h3>Bienvenue dans la guilde</h3>
        <span className="mf-ornament" />
      </div>
      {folder ? (
        <div className="mf-install">
          <b>Étape 1 sur 2</b>
          <h2>Où est installé WoW ?</h2>
          <p>
            Choisis le dossier World of Warcraft ou son dossier _forever_. Le
            compagnon y installera l’addon et surveillera les sauvegardes.
          </p>
          {s.candidates.map((path) => (
            <div className="mf-path" key={path}>
              <Icon name="folder-open" />
              <span>{path}</span>
              <button
                disabled={busy}
                className="mf-action mf-promote"
                onClick={() => pick(path)}
              >
                Utiliser ce dossier
              </button>
            </div>
          ))}
          <div className="mf-pair">
            <button
              className={
                "mf-action " + (!s.candidates.length ? "mf-promote" : "")
              }
              disabled={busy}
              onClick={() => pick()}
            >
              Parcourir…
            </button>
            {s.game_dir && (
              <button className="mf-action" onClick={() => setChoose(false)}>
                Annuler
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="mf-install">
          <b>Étape 2 sur 2</b>
          <h2>Lie ton compte de guilde</h2>
          {s.game_dir_warning && <p className="notice">{s.game_dir_warning}</p>}
          <p>
            Sur le site, ouvre{" "}
            <button
              className="link"
              onClick={() => void run(() => api.openSite("/profil"))}
            >
              Profil › Compagnon <Icon name="arrow-up-right" />
            </button>{" "}
            puis « Lier un compagnon ». Le code est valable dix minutes.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!busy && code.length === 6 && !editing)
                void run(() => api.pair(code, name.trim()));
            }}
          >
            <div className="pair-fields">
              <label>
                Code à six caractères
                <input
                  required
                  value={code}
                  autoFocus
                  placeholder="ABC234"
                  autoComplete="off"
                  spellCheck={false}
                  className="code"
                  onChange={(e) =>
                    setCode(
                      e.target.value
                        .toUpperCase()
                        .replace(/[^A-Z0-9]/g, "")
                        .slice(0, 6),
                    )
                  }
                />
              </label>
              <label>
                Nom de cet appareil
                <input
                  value={name}
                  maxLength={64}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
            </div>
            <div className="mf-pair">
              <button
                className="mf-action mf-promote"
                disabled={busy || code.length !== 6 || editing}
              >
                {busy ? "Connexion…" : "Lier cet appareil"}
              </button>
              <button
                type="button"
                className="mf-action"
                disabled={busy}
                onClick={() => setChoose(true)}
              >
                Changer de dossier
              </button>
            </div>
          </form>
          {editing ? (
            <form
              className="mf-path"
              onSubmit={async (e) => {
                e.preventDefault();
                if (await run(() => api.setSettings({ site_url: url }))) {
                  setEditing(false);
                  setCode("");
                }
              }}
            >
              <label>
                Adresse du site
                <input
                  required
                  type="url"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                />
              </label>
              <button className="mf-action" disabled={busy}>
                Enregistrer
              </button>
              <button
                type="button"
                className="link"
                disabled={busy}
                onClick={() => {
                  setUrl(s.site_url);
                  setEditing(false);
                }}
              >
                Annuler
              </button>
            </form>
          ) : (
            <div className="help">
              {s.site_url} ·{" "}
              <button
                className="link"
                disabled={busy}
                onClick={() => setEditing(true)}
              >
                Modifier l’adresse
              </button>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
