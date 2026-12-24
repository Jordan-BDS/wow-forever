import { describe, expect, it } from "vitest";
import { requiredComponents } from "./craft";

describe("requiredComponents", () => {
  it("arrondit au lot supérieur et regroupe les lignes d’un même composant", () => {
    const dust = { item_id: 16204, name: "Poudre d’illusion", count: 2 };
    const recipe = { quantity: 2, reagents: [dust, { ...dust, count: 1 }] };
    expect(requiredComponents(recipe, 5)).toEqual([{ ...dust, count: 9 }]);
    expect(requiredComponents(recipe, 4)).toEqual([{ ...dust, count: 6 }]);
    expect(dust.count).toBe(2);
  });

  it("compte une fabrication par enchantement et ignore les données absentes", () => {
    const orb = { item_id: 12811, name: "Orbe de piété", count: 2 };
    expect(requiredComponents({ quantity: 0, reagents: [orb] }, 3)).toEqual([{ ...orb, count: 6 }]);
    expect(requiredComponents(null, 1)).toEqual([]);
    expect(requiredComponents({ quantity: 1, reagents: [] }, 1)).toEqual([]);
  });
});
