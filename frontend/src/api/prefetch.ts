// Préchargement des données d'une page au survol de son lien dans le menu : au clic, elles sont déjà là.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { auctionsQuery, DEFAULT_AUCTION_FILTERS } from "./auctions";
import { bountiesQuery } from "./bounties";
import {
  activePollsQuery,
  charactersQuery,
  eventsQuery,
  gameDataQuery,
  guildAvailabilityQuery,
  highlightsQuery,
  membersQuery,
  pollsQuery,
  upcomingEventsQuery,
} from "./hooks";
import { pageLoaders } from "@/pageLoaders";
import { rankingsQuery, wantedQuery } from "./sync";

/** Par destination du menu, les requêtes que la page lance à son ouverture, avec ses réglages de départ. Une
 * page absente d'ici n'est pas préchargée (ses requêtes dépendent de ce que le joueur y saisit). */
const PAGE_QUERIES: Record<string, (client: QueryClient) => void> = {
  "/": (client) => {
    void client.prefetchQuery(upcomingEventsQuery);
    void client.prefetchQuery(activePollsQuery);
    void client.prefetchQuery(highlightsQuery);
  },
  "/personnages": (client) => void client.prefetchQuery(charactersQuery),
  "/agenda": (client) => void client.prefetchQuery(eventsQuery()),
  "/roster": (client) => void client.prefetchQuery(charactersQuery),
  "/membres": (client) => void client.prefetchQuery(membersQuery),
  "/disponibilites": (client) => {
    void client.prefetchQuery(guildAvailabilityQuery);
    void client.prefetchQuery(membersQuery);
  },
  "/sondages": (client) => void client.prefetchQuery(pollsQuery),
  "/classements": (client) => void client.prefetchQuery(rankingsQuery("week", "player")),
  "/wanted": (client) => void client.prefetchQuery(wantedQuery("season")),
  "/primes": (client) => void client.prefetchQuery(bountiesQuery),
  "/primes/comptes": (client) => void client.prefetchQuery(bountiesQuery),
  "/hv": (client) => void client.prefetchQuery(auctionsQuery(DEFAULT_AUCTION_FILTERS)),
  "/metiers": (client) => void client.prefetchQuery(charactersQuery),
};

// Les Roxors contiennent déjà leur couleur de classe. Inutile de charger le catalogue sur l'accueil.
const GAME_DATA_PAGES = new Set([
  "/personnages",
  "/roster",
  "/classements",
  "/wanted",
  "/crafts",
  "/metiers",
  "/objets",
  "/talents",
  "/recettes",
]);

/** Lance les requêtes de la page `to`, si elle en a de connues d'avance. */
export function prefetchPage(client: QueryClient, to: string) {
  if (GAME_DATA_PAGES.has(to) || /^\/(agenda|membres|personnages)\//.test(to)) {
    void client.prefetchQuery(gameDataQuery);
  }
  PAGE_QUERIES[to]?.(client);
}

/** À brancher sur le survol et le focus d'un lien du menu. Des données encore fraîches ne sont pas redemandées. */
export function usePrefetchPage() {
  const client = useQueryClient();
  return useCallback(
    (to: string) => {
      if ((navigator as { connection?: { saveData?: boolean } }).connection?.saveData) return;
      void pageLoaders[to]?.().catch(() => undefined);
      prefetchPage(client, to);
    },
    [client],
  );
}
