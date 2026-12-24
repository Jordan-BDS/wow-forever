import type {
  AppState,
  AuctionOutcome,
  JournalEvent,
  PullOutcome,
  SyncOutcome,
} from "./api";

const day = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "short",
});
const time = new Intl.DateTimeFormat("fr-FR", {
  hour: "2-digit",
  minute: "2-digit",
});
export function stamp(at: number) {
  const date = new Date(at * 1000);
  const clock = time.format(date).replace(":", " h ");
  return date.toDateString() === new Date().toDateString()
    ? clock
    : day.format(date) + " · " + clock;
}
export function count(n: number, word: string) {
  return n.toLocaleString("fr-FR") + " " + word + (n > 1 ? "s" : "");
}

function accountLine(o: SyncOutcome) {
  switch (o.kind) {
    case "sent":
      return [o.account, o.summary, ...o.characters].join(" · ");
    case "failed":
      return o.account + " · " + o.error;
    case "duplicate":
      return o.account + " · Déjà reçu par le site";
    case "unchanged":
      return o.account + " · Aucun nouvel export";
  }
}
function auctionLine(o: AuctionOutcome) {
  switch (o.kind) {
    case "sent":
      return [
        o.house,
        count(o.items, "objet"),
        "scan · " + stamp(o.scanned_at),
      ].join(" · ");
    case "duplicate":
      return o.house + " · Scan déjà reçu";
    case "unchanged":
      return o.house + " · Aucun nouveau scan";
    case "failed":
      return o.error;
    case "not_allowed":
      return "Accès aux scans indisponible";
  }
}
function restoreInfo(o: PullOutcome) {
  switch (o.kind) {
    case "completed":
      return [
        count(o.characters, "personnage"),
        o.catalogue
          ? count(o.catalogue.recipes, "recette")
          : "Catalogue non transmis",
      ].join(" · ");
    case "game_running":
      return "Jeu ouvert au dernier essai";
    case "nothing":
      return o.reason;
    case "failed":
      return o.error;
  }
}
function summary(
  title: string,
  subtitle: string,
  lines: string[],
  tone: "ok" | "warn" | "info" = "ok",
) {
  return { title, subtitle, lines, tone };
}

export function describe(event: JournalEvent) {
  switch (event.kind) {
    case "addon":
      return summary("Addon installé", "Version " + event.results, [
        "Redémarre WoW pour charger les nouveaux fichiers.",
      ]);
    case "sync": {
      const rows = event.results;
      const failed = rows.filter((o) => o.kind === "failed");
      const sent = rows.filter((o) => o.kind === "sent");
      const details = rows.map(accountLine);
      if (failed.length)
        return summary(
          sent.length ? "Envoi incomplet" : "Échec de l’envoi",
          failed.map((o) => o.account).join(", "),
          details,
          "warn",
        );
      if (sent.length) {
        const warning = sent.some((o) => o.attention);
        return summary(
          warning ? "Envoi à vérifier" : "Envoi reçu par le site",
          sent.map((o) => o.summary).join(" · "),
          details,
          warning ? "warn" : "ok",
        );
      }
      if (!rows.length)
        return summary(
          "Premier export en attente",
          "Aucun fichier trouvé",
          ["Connecte un personnage puis tape /reload en jeu."],
          "info",
        );
      return summary(
        "Fichiers vérifiés",
        rows.some((o) => o.kind === "duplicate")
          ? "Déjà reçu par le site"
          : "Aucune nouveauté",
        details,
        "info",
      );
    }
    case "pull": {
      const o = event.results;
      if (o.kind === "completed")
        return summary(
          "Données du site récupérées",
          restoreInfo(o),
          [
            "Comptes WoW · " + o.accounts.join(", "),
            ...(o.catalogue
              ? ["Catalogue · " + stamp(o.catalogue.at)]
              : ["Le site n’a pas transmis de catalogue."]),
            ...(o.created.length
              ? ["Nouveaux fichiers · " + o.created.join(", ")]
              : []),
          ],
          o.catalogue?.recipes ? "ok" : "warn",
        );
      if (o.kind === "failed")
        return summary(
          "Récupération impossible",
          o.error,
          [
            "Vérifie le dossier WoW et la connexion au site avant de réessayer.",
          ],
          "warn",
        );
      return summary(
        o.kind === "game_running"
          ? "Récupération reportée"
          : "Aucune donnée récupérée",
        restoreInfo(o),
        [
          o.kind === "game_running"
            ? "Ferme WoW puis choisis Récupérer dans l’aperçu."
            : "Aucun fichier modifié.",
        ],
        "info",
      );
    }
    case "auctions": {
      const failed = event.results.some((o) => o.kind === "failed");
      const sent = event.results.filter((o) => o.kind === "sent");
      return summary(
        failed
          ? "Échec du transfert HDV"
          : sent.length
            ? "Scan de l’hôtel des ventes envoyé"
            : "Hôtel des ventes vérifié",
        failed
          ? "Vérifie la connexion au site"
          : sent.length
            ? sent.map(auctionLine).join(" · ")
            : "Aucun nouveau scan",
        event.results.map(auctionLine),
        failed ? "warn" : sent.length ? "ok" : "info",
      );
    }
  }
}

function latest<K extends JournalEvent["kind"]>(s: AppState, kind: K) {
  return s.activity.entries.find(
    (e): e is { at: number; data: Extract<JournalEvent, { kind: K }> } =>
      e.data.kind === kind,
  );
}

export function overview(s: AppState, running: boolean | null) {
  const sync = latest(s, "sync");
  const pull = latest(s, "pull")?.data.results;
  const auctions = latest(s, "auctions")?.data.results;
  const { sent, restored, scan } = s.activity;
  const failed = sync?.data.results.filter((o) => o.kind === "failed") ?? [];
  const received = sync?.data.results.some(
    (o) => o.kind === "sent" || o.kind === "duplicate",
  );
  const check = sent?.data.some((o) => o.attention);
  const auctionError = auctions?.some((o) => o.kind === "failed");
  const sentSummary = sent?.data.map((o) => o.summary).join(" · ");
  const upload = failed.length
    ? failed.map((o) => o.account).join(", ") + " · Envoi à réessayer"
    : sentSummary ||
      (sync?.data.results.some((o) => o.kind === "duplicate")
        ? "Déjà reçu par le site"
        : s.accounts.length
          ? "Aucun nouvel export détecté"
          : "Connecte un personnage puis tape /reload");
  const catalogue = s.catalogue;
  const download =
    s.transfer === "prepare"
      ? "Lecture du catalogue installé…"
      : catalogue
        ? "Catalogue · " +
          count(catalogue.recipes, "recette") +
          " · " +
          stamp(catalogue.at)
        : restored?.data.catalogue === null
          ? "Catalogue non transmis par le site"
          : "Catalogue à récupérer, jeu fermé";
  const auction = auctionError
    ? "Dernier envoi en échec"
    : scan?.data.map(auctionLine).join(" · ") ||
      auctions?.map(auctionLine).join(" · ");
  const kicker = sent
    ? "Dernier envoi reçu · " + stamp(sent.at)
    : "Synchronisation automatique";
  const action = (
    title: string,
    caption: string,
    tone: "ok" | "warn" | "info" | "busy" = "ok",
    label = kicker,
  ) => ({ title, caption, tone, label });
  function headline() {
    if (s.updating)
      return action(
        "Mise à jour en cours",
        "Le compagnon va redémarrer.",
        "busy",
        "Version " + s.updating,
      );
    if (s.transfer === "prepare")
      return action(
        "Vérification en cours",
        "Lecture de l’addon et du catalogue sur ce PC.",
        "busy",
      );
    if (s.transfer)
      return action(
        s.transfer === "pull" ? "Récupération en cours" : "Envoi en cours",
        s.transfer === "pull"
          ? "Garde WoW fermé pendant la copie."
          : "Vérification des fichiers de tes personnages.",
        "busy",
      );
    if (s.storage_error)
      return action(
        "Enregistrement impossible",
        "Vérifie l’accès au dossier de configuration du compagnon.",
        "warn",
        "Données locales",
      );
    if (s.game_dir_warning || s.watch_error)
      return action(
        "Dossier à vérifier",
        "Choisis le dossier _forever_ dans les réglages.",
        "warn",
        "Surveillance du jeu",
      );
    if (s.addon_error || s.installed_addon_version !== s.addon_version)
      return action(
        "Addon à installer",
        "Ouvre les réglages pour installer la version " + s.addon_version + ".",
        "warn",
        "Installation du jeu",
      );
    if (s.update_stuck || s.update_error)
      return action(
        "Mise à jour bloquée",
        "Ouvre les réglages pour réessayer ou télécharger l’installeur.",
        "warn",
        "Installation du compagnon",
      );
    if (failed.length)
      return action(
        received ? "Envoi incomplet" : "Envoi impossible",
        "Consulte le journal et réessaie pour " +
          failed.map((o) => o.account).join(", ") +
          ".",
        "warn",
        "Jeu → Site",
      );
    if (check)
      return action(
        "Envoi à vérifier",
        "Consulte le journal pour les éléments à rattacher ou refusés.",
        "warn",
      );
    if (pull?.kind === "failed")
      return action(
        "Récupération impossible",
        "Vérifie le détail dans le journal puis réessaie, jeu fermé.",
        "warn",
        "Site → Jeu",
      );
    if (auctionError)
      return action(
        "Scan à renvoyer",
        "Utilise « Envoyer au site » pour réessayer.",
        "warn",
        "Hôtel des ventes",
      );
    if (
      !s.accounts.length ||
      (!sent && !received && !sync?.data.results.length)
    )
      return action(
        "Premier envoi en attente",
        "Connecte un personnage puis tape /reload dans WoW.",
        "info",
        "Addon installé",
      );
    if (catalogue?.recipes === 0)
      return action(
        "Catalogue vide",
        "Demande au responsable de guilde de vérifier les recettes sur le site.",
        "warn",
      );
    if (!catalogue || (pull?.kind === "completed" && !pull.catalogue))
      return action(
        "Catalogue à récupérer",
        running
          ? "Ferme complètement WoW puis clique sur « Récupérer »."
          : "Clique sur « Récupérer » pour importer les recettes de guilde.",
        "info",
      );
    if (pull?.kind === "nothing")
      return action("Récupération en attente", pull.reason, "info");
    if (!sent && !received)
      return action(
        "En attente d’un export",
        "Tape /reload en jeu pour enregistrer tes personnages.",
        "info",
      );
    if (running)
      return action(
        "Envoi confirmé",
        "WoW est ouvert. Les envois restent automatiques.",
      );
    if (pull?.kind === "game_running")
      return action(
        "Récupération reportée",
        "WoW était ouvert. Clique sur « Récupérer » une fois le jeu fermé.",
        "info",
      );
    return action(
      "Tout est à jour",
      "Envoi automatique après un /reload ou une déconnexion.",
    );
  }
  return {
    sync,
    pull,
    failed,
    upload,
    download,
    auction,
    auctionError,
    hero: headline(),
  };
}
