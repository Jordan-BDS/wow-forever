import { currentTab, isSectionActive, SECTIONS, visibleTabs } from "./navigation";

describe("navigation du site de guilde", () => {
  it.each([
    ["/", "Accueil", "Accueil"],
    ["/agenda/52/modifier", "Agenda", "Agenda"],
    ["/membres/27", "Guilde", "Membres"],
    ["/sondages/22", "Guilde", "Sondages"],
    ["/primes/comptes", "Primes", "Comptes"],
    ["/primes/nouvelle", "Primes", "Contrats"],
    ["/wanted", "Primes", "Wanted · points"],
    ["/hv", "Plus", "Hôtel des ventes"],
    ["/crafts", "Plus", "Crafts"],
    ["/recettes", "Plus", "Recettes"],
  ])("active une seule rubrique pour %s", (path, section, tab) => {
    expect(SECTIONS.filter((s) => isSectionActive(s, path)).map((s) => s.label)).toEqual([section]);
    expect(currentTab(path)?.label).toBe(tab);
  });
  it("réserve les paramètres et tests au GM", () => {
    const guild = SECTIONS.find((s) => s.to === "/roster")!;
    for (const role of ["member", "officer"] as const) {
      expect(visibleTabs(guild, role).some((t) => t.gmOnly)).toBe(false);
    }
    expect(
      visibleTabs(guild, "gm")
        .filter((t) => t.gmOnly)
        .map((t) => t.to),
    ).toEqual(["/guilde", "/tests"]);
  });
});
