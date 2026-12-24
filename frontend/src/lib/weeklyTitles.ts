/** Ordre des neuf récompenses de membres, commun au palmarès et à la course en cours.
 * La clé du titre et celle du compteur de classement peuvent différer. */
export const WEEKLY_TITLES = [
  { key: "kills", category: "kills", label: "Machine à tuer", unit: "créatures tuées" },
  { key: "boss", category: "boss_kills", label: "Fléau des boss", unit: "boss tués" },
  { key: "quests", category: "quests", label: "Larbin de Hurlevent", unit: "quêtes" },
  { key: "gathering", category: "gathering_total", label: "Farmeur chinois", unit: "ressources" },
  { key: "crafting", category: "crafted_total", label: "MacGyver", unit: "objets" },
  { key: "fishing", category: "fishing", label: "Nat Pagle", unit: "poissons" },
  { key: "bg", category: "hk", label: "Calamité de la Horde", unit: "joueurs tués" },
  { key: "bounty", category: "bounty", label: "Chasseur de primes", unit: "points de prime" },
  { key: "shame", category: "deaths", label: "Lord Fragilux", unit: "morts" },
] as const;
