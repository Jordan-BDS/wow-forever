"""Quantités en objets finis, arrondies à la fabrication entière supérieure."""

from .models import Materials


def ingredients(recipe, quantity=1):
    per_cast = max(1, recipe.quantity)
    casts = (quantity + per_cast - 1) // per_cast
    rows = {}
    for raw in recipe.reagents if isinstance(recipe.reagents, list) else []:
        if not isinstance(raw, dict):
            continue
        item, count = raw.get("item_id"), raw.get("count")
        if type(item) is not int or item <= 0 or type(count) is not int or count <= 0:
            continue
        row = rows.setdefault(item, {"item_id": item, "name": raw.get("name") or f"Objet {item}", "count": 0})
        row["count"] += count * casts
    return list(rows.values())


def requirements(craft):
    for row in ingredients(craft.recipe, craft.quantity):
        if craft.supplied is not None:
            offered = min(row["count"], craft.supplied.get(str(row["item_id"]), 0))
        elif craft.materials == Materials.PARTIAL:
            offered = None
        else:
            offered = row["count"] if craft.materials == Materials.ALL else 0
        yield {**row, "supplied": offered, "remaining": None if offered is None else row["count"] - offered}
