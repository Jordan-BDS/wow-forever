import type { ComponentType } from "react";

export type PageLoader = () => Promise<ComponentType>;

// La navigation et le préchargement utilisent les mêmes imports. Les routes paramétrées
// sont résolues par le routeur au clic, les destinations du menu sont connues dès le survol.
export const pageLoaders: Record<string, PageLoader> = {
  "/personnages": () => import("./pages/CharactersPage").then((m) => m.CharactersPage),
  "/personnages/nouveau": () => import("./pages/CharacterFormPage").then((m) => m.CharacterFormPage),
  "/personnages/:id": () => import("./pages/CharacterPage").then((m) => m.CharacterPage),
  "/personnages/:id/modifier": () => import("./pages/CharacterFormPage").then((m) => m.CharacterFormPage),
  "/agenda": () => import("./pages/AgendaPage").then((m) => m.AgendaPage),
  "/agenda/nouveau": () => import("./pages/EventFormPage").then((m) => m.EventFormPage),
  "/agenda/:id": () => import("./pages/EventPage").then((m) => m.EventPage),
  "/agenda/:id/modifier": () => import("./pages/EventFormPage").then((m) => m.EventFormPage),
  "/profil": () => import("./pages/ProfilePage").then((m) => m.ProfilePage),
  "/plus": () => import("./pages/MorePage").then((m) => m.MorePage),
  "/roster": () => import("./pages/RosterPage").then((m) => m.RosterPage),
  "/membres": () => import("./pages/MembersPage").then((m) => m.MembersPage),
  "/membres/:id": () => import("./pages/MemberPage").then((m) => m.MemberPage),
  "/disponibilites": () => import("./pages/AvailabilityPage").then((m) => m.AvailabilityPage),
  "/sondages/:id": () => import("./pages/PollPage").then((m) => m.PollPage),
  "/classements": () => import("./pages/RankingsPage").then((m) => m.RankingsPage),
  "/wanted": () => import("./pages/WantedPage").then((m) => m.WantedPage),
  "/primes": () => import("./pages/BountiesPage").then((m) => m.BountiesPage),
  "/primes/nouvelle": () => import("./pages/BountiesPage").then((m) => m.BountiesPage),
  "/primes/comptes": () => import("./pages/BountiesPage").then((m) => m.BountiesPage),
  "/guilde": () => import("./pages/GuildPage").then((m) => m.GuildPage),
  "/tests": () => import("./pages/TestsPage").then((m) => m.TestsPage),
  "/hv": () => import("./pages/AuctionsPage").then((m) => m.AuctionsPage),
  "/crafts": () => import("./pages/CraftsPage").then((m) => m.CraftsPage),
  "/metiers": () => import("./pages/ProfessionsPage").then((m) => m.ProfessionsPage),
  "/objets": () => import("./pages/ItemsPage").then((m) => m.ItemsPage),
  "/talents": () => import("./pages/TalentsPage").then((m) => m.TalentsPage),
  "/recettes": () => import("./pages/RecipesPage").then((m) => m.RecipesPage),
  "/sondages": () => import("./pages/PollsPage").then((m) => m.PollsPage),
};
