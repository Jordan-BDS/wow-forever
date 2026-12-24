import { describe, expect, it } from "vitest";
import { nextSlot, parisISO, parisInput } from "./paris";

describe("Horaires de guilde", () => {
  it("saisit les soirées en heure de Paris, hiver et été", () => {
    expect(parisISO("2026-01-14T20:00")).toBe("2026-01-14T19:00:00.000Z");
    expect(parisISO("2026-06-14T20:00")).toBe("2026-06-14T18:00:00.000Z");
    expect(parisInput("2026-06-14T23:00:00Z")).toBe("2026-06-15T01:00");
  });
  it("refuse une heure inexistante et choisit la première heure répétée", () => {
    expect(parisISO("2026-03-29T02:30")).toBeNull();
    expect(parisISO("2026-10-25T02:30")).toBe("2026-10-25T00:30:00.000Z");
  });
  it("part du bon lundi et ne prépare jamais une sortie passée", () => {
    const monday = new Date("2026-06-15T17:05:00Z");
    expect(nextSlot(0, 20, monday)).toBe("2026-06-15T20:00");
    expect(nextSlot(0, 19, monday)).toBe("2026-06-22T19:00");
    expect(nextSlot(6, 22, monday)).toBe("2026-06-21T22:00");
  });
});
