"""Met à jour les raretés des plans de l'addon. Depuis backend, python -m scripts.build_recipe_quality."""

import csv
from collections import defaultdict
from itertools import batched
from pathlib import Path

import httpx

from apps.gamedata.stats import SKILL_LINE_PROFESSIONS

FOREVER = "1.60.1.71619"
ERA = "1.15.9.71313"
BACKEND = Path(__file__).resolve().parents[1]
TARGET = BACKEND.parent / "addon" / "WoWForeverGuilde" / "Data.lua"
START = "-- BEGIN PLAN_QUALITY"
END = "-- END PLAN_QUALITY"


def rows(table, *, era=False):
    product, build = ("wow_classic_era", ERA) if era else ("wowf", FOREVER)
    path = BACKEND / "data" / "wago" / product / build / f"{table}.csv"
    if not path.exists():
        response = httpx.get(
            f"https://wago.tools/db2/{table}/csv",
            params={"build": build, "locale": "frFR"},
            follow_redirects=True,
            timeout=120,
        )
        response.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def plan_qualities():
    # Un même sort peut être lancé par un objet ou appris grâce à un plan. Seul l'apprentissage compte.
    spells = {
        int(r["Spell"]) for r in rows("SkillLineAbility") if int(r["SkillLine"]) in SKILL_LINE_PROFESSIONS
    }
    taught = {
        r["ID"]: int(r["SpellID"])
        for r in rows("ItemEffect")
        if r["TriggerType"] == "6" and int(r["SpellID"]) in spells
    }
    plans = {r["ID"] for r in rows("Item") if r["ClassID"] == "9"}
    by_spell = defaultdict(set)
    for link in rows("ItemXItemEffect"):
        spell = taught.get(link["ItemEffectID"])
        if spell and link["ItemID"] in plans:
            by_spell[spell].add(link["ItemID"])

    # Les fiches de Forever priment. En cas de qualités contradictoires, laisser la rareté inconnue.
    result = {}
    for era in (False, True):
        grades = {
            r["ID"]: int(r["OverallQualityID"]) for r in rows("ItemSparse", era=era) if r["ID"] in plans
        }
        for spell, items in by_spell.items():
            if spell in result:
                continue
            values = {grades[item] for item in items if item in grades}
            if values:
                result[spell] = values.pop() if len(values) == 1 else None
    return {spell: grade for spell, grade in result.items() if grade is not None}


def main():
    qualities = plan_qualities()
    if not qualities:
        raise ValueError("Aucune qualité de plan trouvée")
    source = TARGET.read_text(encoding="utf-8")
    start = source.index(START) + len(START)
    end = source.index(END, start)
    lines = [
        f"-- Sort de fabrication → qualité du plan. Wago.tools, Forever {FOREVER}, secours Era {ERA}.",
        "-- Généré avec backend/scripts/build_recipe_quality.py.",
        "ns.Data.PLAN_QUALITY = {",
    ]
    for group in batched(sorted(qualities.items()), 10):
        lines.append("  " + " ".join(f"[{spell}]={grade}," for spell, grade in group))
    lines.append("}")
    TARGET.write_text(source[:start] + "\n" + "\n".join(lines) + "\n" + source[end:], encoding="utf-8")
    print(f"{len(qualities)} sorts associés à une qualité de plan.")


if __name__ == "__main__":
    main()
