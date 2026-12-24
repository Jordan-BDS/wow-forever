import type { SiteRole } from "@/api/client";
import type { IconName } from "@/components/Icon";

export interface NavTab {
  to: string;
  label: string;
  icon: IconName;
  gmOnly?: boolean;
}

export interface NavSection extends NavTab {
  tabs?: NavTab[];
}

const personal: NavTab = { to: "/personnages", label: "Personnages", icon: "group" };
const profile: NavTab = { to: "/profil", label: "Mon profil", icon: "guild" };
const tools: NavTab[] = [
  { to: "/hv", label: "Hôtel des ventes", icon: "coin" },
  { to: "/crafts", label: "Crafts", icon: "forge" },
  { to: "/metiers", label: "Métiers", icon: "group" },
  { to: "/objets", label: "Objets", icon: "book" },
  { to: "/talents", label: "Talents", icon: "star" },
  { to: "/recettes", label: "Recettes", icon: "book" },
];

export const SHORTCUTS = [
  [personal, "Personnage principal, rerolls et synchronisation"],
  [tools[2], "Trouver un artisan"],
  [tools[5], "Catalogue, composants et recettes manquantes"],
  [tools[1], "Demandes de craft à prendre ou à suivre"],
  [tools[0], "Marché, alertes, favoris et coûts"],
  [tools[3], "Comparer mon équipement"],
  [tools[4], "Simuler une spécialisation"],
  [profile, "Compagnon, disponibilités et préférences Discord"],
] as const;

export const SECTIONS: NavSection[] = [
  { label: "Accueil", to: "/", icon: "guild" },
  { label: "Agenda", to: "/agenda", icon: "calendar" },
  personal,
  {
    label: "Guilde",
    to: "/roster",
    icon: "guild",
    tabs: [
      { to: "/roster", label: "Roster", icon: "group" },
      { to: "/membres", label: "Membres", icon: "group" },
      { to: "/disponibilites", label: "Disponibilités", icon: "calendar" },
      { to: "/sondages", label: "Sondages", icon: "vote" },
      { to: "/classements", label: "Classements", icon: "cup" },
      { to: "/guilde", label: "Paramètres", icon: "guild", gmOnly: true },
      { to: "/tests", label: "Tests en jeu", icon: "guild", gmOnly: true },
    ],
  },
  {
    label: "Primes",
    to: "/primes",
    icon: "hunt",
    tabs: [
      { to: "/primes", label: "Contrats", icon: "hunt" },
      { to: "/wanted", label: "Wanted · points", icon: "swords" },
      { to: "/primes/comptes", label: "Comptes", icon: "coin" },
    ],
  },
  { label: "Plus", to: "/plus", icon: "book", tabs: tools },
];

export function matchesPage(to: string, pathname: string) {
  return to === pathname || (to !== "/" && pathname.startsWith(to + "/"));
}
export function isSectionActive(section: NavSection, pathname: string) {
  return matchesPage(section.to, pathname) || !!section.tabs?.some((t) => matchesPage(t.to, pathname));
}
export function currentTab(pathname: string) {
  return [...SECTIONS.flatMap((s) => s.tabs ?? []), profile, ...SECTIONS]
    .filter((t) => matchesPage(t.to, pathname))
    .sort((a, b) => b.to.length - a.to.length)[0];
}
export function visibleTabs(section: NavSection, role: SiteRole) {
  return (section.tabs ?? []).filter((t) => !t.gmOnly || role === "gm");
}
