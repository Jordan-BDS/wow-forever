"""Aller-retour depuis un catalogue Django jusqu'au vrai code produit par Lua 5.1."""

import re
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.characters.models import Character, CharacterProfession, KnownRecipe
from apps.gamedata.models import Profession, Recipe
from apps.gamesync import progress, services
from apps.gamesync.format import decode_export, encode_export
from apps.gamesync.test_addon import boot, login, logout_code
from apps.notifications.models import Notification

from .models import CraftRequest, WorkshopReceipt
from .tests import MAJOR_MANA, world  # noqa: F401
from .workshop import guild_workshop

pytestmark = pytest.mark.django_db


def click(b):
    b.scripts.OnClick(b)


def colored_text(field):
    """WoW affiche le code tel quel si la balise de couleur est mal formée."""
    match = re.fullmatch(r"\|c[0-9a-fA-F]{8}(.*?)\|r", field.text)
    assert match, field.text
    return match[1]


def test_plan_quality_sort_keeps_filters_and_puts_unknowns_last():
    lua = boot()
    g = lua.globals()
    # Ordre du catalogue, deux formules vertes, un sort sans plan et un sort ambigu.
    spells = [999991, 7793, 20034, 435481, 448624, 1231128, 1277781, 9513]
    recipes = [
        {
            "id": spell,
            "name": f"Enchantement {i}",
            "job": 1,
            "makers": [1] if i in (0, 2, 3) else [],
            "reagents": [],
        }
        for i, spell in enumerate(spells)
    ]
    book = {
        "jobs": [{"id": 1, "name": "Enchantement", "slug": "enchanting"}],
        "characters": [
            {
                "id": 1,
                "owner": 2,
                "name": "Jaina",
                "guid": "Player-1-00000JAI",
                "class": "mage",
                "jobs": [{"job": 1, "skill": 300, "read": g._CLOCK.now}],
            }
        ],
        "recipes": recipes,
        "orders": [],
        "account": 1,
        "at": g._CLOCK.now,
        "maxAge": 3600,
    }
    g.WoWForeverGuildeDB = lua.table_from({"workshop": book}, recursive=True)
    login(lua)
    g.SlashCmdList.WOWFOREVERGUILDE("metiers")
    panel = g.WoWForeverGuildeWorkshop
    assert panel.sort.text == "Nom (A-Z)" and panel.info.title.text == "Enchantement 0"
    assert "inconnue" in panel.info.grade.text

    def choose(order):
        click(panel.sort)
        assert panel.sortList.shown and not panel.jobList.shown
        click(panel.sortOptions[order])
        assert not panel.sortList.shown

    click(panel.next)
    click(panel.job)
    choose("rare")
    assert "Légendaire" in panel.info.grade.text and panel.page.text == "1 / 2"
    assert [colored_text(panel.lines[i].title) for i in range(1, 7)] == [
        f"Enchantement {i}" for i in (6, 3, 5, 2, 4, 1)
    ]
    assert panel.lines[7].title.text == "Enchantement 0"
    click(panel.next)
    assert panel.info.title.text == "Enchantement 7" and "inconnue" in panel.info.grade.text
    choose("common")
    assert colored_text(panel.lines[1].title) == "Enchantement 1"
    assert panel.lines[7].title.text == "Enchantement 0"
    click(panel.quick)
    assert panel.count.text == "3 recettes" and panel.info.title.text == "Enchantement 2"
    choose("rare")
    assert panel.count.text == "3 recettes" and "Épique" in panel.info.grade.text
    panel.search.SetText(panel.search, "enchantement 2")
    panel.search.scripts.OnTextChanged(panel.search, True)
    g._ADVANCE(1)
    choose("name")
    assert panel.count.text == "1 recette" and "Inhabituel" in panel.info.grade.text
    click(panel.tabs[3])
    choose("rare")
    assert panel.count.text == "5 recettes" and "Légendaire" in panel.info.grade.text
    click(panel.tabs[2])
    assert not panel.sort.shown and not panel.info.grade.shown
    click(panel.tabs[4])
    assert not panel.sort.shown
    click(panel.tabs[1])
    assert panel.sort.shown and panel.sort.text == "Rareté décroissante"
    assert g.WoWForeverGuildeDB.settings.recipeSort == "rare"
    assert g.WoWForeverGuildeDB.workshop.recipes[1].id == 999991
    assert not list(g.WoWForeverGuildeDB.errors.values())


def test_missing_and_empty_catalogues_have_different_recovery_steps(member):
    lua = boot()
    g = lua.globals()
    login(lua)
    g.SlashCmdList.WOWFOREVERGUILDE("metiers")
    panel = g.WoWForeverGuildeWorkshop
    assert "Quitte complètement WoW" in panel.empty.text
    assert "Récupérer" in panel.empty.text
    assert "Compléter depuis le site" in panel.empty.text
    assert "Catalogue non synchronisé" in panel.scan.text

    book = guild_workshop(member)
    book["recipes"] = []
    g.WoWForeverGuildeDB.workshop = lua.table_from(book, recursive=True)
    g._NS.Workshop.Load()
    click(panel.tabs[1])
    assert "aucune recette" in panel.empty.text
    assert "Catalogue du site" in panel.scan.text
    assert not list(g.WoWForeverGuildeDB.errors.values())


def test_workshop_roundtrip(world, member, other_member, as_user):  # noqa: F811
    lua = boot()
    g = lua.globals()
    login(lua)
    services.import_code(member, logout_code(lua), source="paste")
    db = g.WoWForeverGuildeDB
    book = progress.companion_state(member)["workshop"]
    db.workshop = lua.table_from(book, recursive=True)
    w = g._NS.Workshop
    w.Load()
    lua.execute("""
      _BAGS = { [13463]=22, [13467]=6, [8925]=0 }
      C_Item = { GetItemCount = function(id, bank)
        assert(bank == false)
        return _BAGS[id]
      end }
    """)
    g.SlashCmdList.WOWFOREVERGUILDE("metiers")
    panel = g.WoWForeverGuildeWorkshop
    assert panel.shown and panel.info.shown, list(db.errors.values())
    panel.search.SetText(panel.search, "mana majeure")
    panel.search.scripts.OnTextChanged(panel.search, True)
    g._ADVANCE(1)
    assert "mana majeure" in panel.info.title.text
    assert colored_text(panel.lines[1].value) == "0 / 1"
    click(panel.main)
    form = g.WoWForeverGuildeCraft
    form.qty.SetText(form.qty, "5")
    click(form.presets.bags)
    assert [row.give.text for row in list(form.lines.values())[:3]] == ["15", "6", "0"]
    form.lines[1].give.SetText(form.lines[1].give, "10")
    form.lines[1].give.scripts.OnTextChanged(form.lines[1].give, True)
    form.note.SetText(form.note, "À la banque")
    g._BAGS[13463] = 40
    g._FIRE("BAG_UPDATE_DELAYED")
    g._ADVANCE(1)
    assert "40" in form.lines[1].bags.text and form.lines[1].give.text == "10"
    click(form.next)
    click(form.next)
    assert len(db.craftQueue) == 1
    code = logout_code(lua)
    assert db.craftQueue[1].exported and w.Withdraw(db.craftQueue[1])[0] is None
    request = decode_export(code)["crafts"][0]
    assert request["supplied"] == {"13463": 10, "13467": 6, "8925": 0}
    assert "bags" not in request and "workshop" not in decode_export(code)
    batch = services.import_code(member, code, source="paste")
    batch.refresh_from_db()
    assert batch.summary["craft_actions"] == 1
    craft = CraftRequest.objects.get()
    assert craft.recipient.owner == member and craft.note == "À la banque" and craft.materials == "partial"
    count = Notification.objects.count()
    g._ADVANCE(1)
    services.import_code(member, logout_code(lua), source="paste")
    assert CraftRequest.objects.count() == 1 and Notification.objects.count() == count
    data = as_user(other_member).get("/api/craft-requests/").data[0]
    assert [p["remaining"] for p in data["components"]] == [5, 4, 5]
    db.workshop = lua.table_from(guild_workshop(member), recursive=True)
    w.Load()
    assert len(db.craftQueue) == 0 and w.Export() is None
    click(panel.tabs[4])
    assert "Thrall" in panel.lines[1].title.text
    click(panel.info.note)
    assert "À la banque" in form.review.text
    click(form.back)
    click(panel.other)
    click(form.next)
    assert db.craftQueue[1].action == "cancel" and w.Export()[1].note is None
    click(panel.main)
    click(form.next)
    assert len(db.craftQueue) == 0
    assert not len(db.errors), [e.message for e in db.errors.values()]


def test_site_validation_and_reverse_sync(world, member, other_member, as_user):  # noqa: F811
    client = as_user(member)
    url = "/api/craft-requests/"
    recipe = world["crafter"].known_recipes.get().recipe
    recipe.quantity = 2
    recipe.save()
    body = {"recipe_id": MAJOR_MANA, "quantity": 5}
    for invalid in (
        {"supplied": {"13463": 10}},
        {"supplied": {"9": 1}},
        {"supplied": {"13463": -1}},
        {"recipient_id": world["crafter"].pk},
    ):
        assert client.post(url, body | invalid, format="json").status_code == 400
    response = client.post(url, body | {"supplied": {"13463": 4}}, format="json")
    assert response.status_code == 201
    state = guild_workshop(other_member)
    order = state["orders"][0]
    assert order["components"][0]["count"] == 9
    assert order["components"][0]["remaining"] == 5
    assert order["components"][1]["supplied"] == 0
    crafter = world["crafter"]
    crafter.guid = "Player-Test"
    crafter.save()
    op = {
        "key": "test:1",
        "account": other_member.pk,
        "guid": crafter.guid,
        "action": "take",
        "order": order["id"],
        "version": order["version"],
    }

    def send(command):
        payload = {"characters": [], "crafts": [command]}
        return services.import_code(other_member, encode_export(payload), source="paste")

    assert send(op).summary["craft_actions"] == 1
    assert CraftRequest.objects.get().crafter == crafter
    assert send(op | {"key": "test:2", "action": "deliver"}).summary["craft_errors"] == 1
    assert CraftRequest.objects.get().status == "taken"
    assert WorkshopReceipt.objects.get(key="test:2").error
    current = guild_workshop(other_member)["orders"][0]
    assert (
        send(op | {"key": "test:3", "action": "deliver", "version": current["version"]}).summary[
            "craft_actions"
        ]
        == 1
    )
    assert CraftRequest.objects.get().status == "delivered"


def test_workshop_summary_and_artisan_exclude_inactive_owners(world, member, as_user):  # noqa: F811
    client = as_user(member)
    crafter = world["crafter"]

    def alchemy():
        rows = client.get("/api/recipes/coverage/").json()
        return next(r for r in rows if r["profession"] == "alchemy")

    def recipes():
        return [r["id"] for r in client.get("/api/recipes/", {"artisan": crafter.pk}).data]

    assert recipes() == [MAJOR_MANA]
    assert alchemy()["known"] == 1 and not alchemy()["complete"]
    assert alchemy()["by_character"] == {str(crafter.pk): 1}
    assert alchemy()["preview"][0]["id"] == MAJOR_MANA
    crafter.professions.update(recipes_read_at=timezone.now())
    assert alchemy()["complete"]
    assert alchemy()["total"] == Recipe.objects.filter(profession=world["alchemy"]).count()
    crafter.owner.is_active = False
    crafter.owner.save(update_fields=["is_active"])
    assert recipes() == []
    assert alchemy()["known"] == 0 and not alchemy()["complete"]
    assert not alchemy()["preview"] and not alchemy()["by_character"]


def test_recipe_coverage(world, member, as_user):  # noqa: F811
    client = as_user(member)
    link = world["crafter"].professions.get()

    def ids(coverage):
        return {r["id"] for r in client.get("/api/recipes/", {"coverage": coverage}).data}

    assert 17553 in ids("unknown") and 17553 not in ids("missing")
    link.recipes_read_at = timezone.now()
    link.save()
    assert 17553 in ids("missing") and MAJOR_MANA not in ids("missing")
    link.recipes_read_at = timezone.now() - timedelta(days=15)
    link.save()
    assert 17553 not in ids("missing")
    data = client.get("/api/recipes/", {"recipe": MAJOR_MANA}).data
    assert len(data) == 1 and data[0]["id"] == MAJOR_MANA
    assert not client.get("/api/recipes/", {"recipe": MAJOR_MANA, "offset": 1}).data


def test_enchant_reagents_and_contact_via_alt(world, member, other_member):  # noqa: F811
    profession = Profession.objects.get(slug="enchanting")
    crafter = world["crafter"]
    CharacterProfession.objects.create(character=crafter, profession=profession, skill=300)
    Character.objects.create(
        owner=other_member,
        name="Jaina",
        guid="Player-1-00000JAI",
        player_class=crafter.player_class,
        race=crafter.race,
        level=60,
        main_role="dps",
    )
    enchant = Recipe.objects.create(
        pk=999991,
        profession=profession,
        name="Enchantement d’arme (Croisé)",
        reagents=[{"item_id": 12811, "name": "Orbe de piété", "count": 2}],
    )
    KnownRecipe.objects.create(character=crafter, recipe=enchant)
    lua = boot()
    g = lua.globals()
    g.WoWForeverGuildeDB = lua.table_from({"workshop": guild_workshop(member)}, recursive=True)
    login(lua)
    db = g.WoWForeverGuildeDB
    g.SlashCmdList.WOWFOREVERGUILDE("metiers")
    panel = g.WoWForeverGuildeWorkshop
    assert "Croisé" in panel.info.title.text
    assert panel.job.text == "Enchantement"
    click(panel.job)
    assert panel.jobList.shown
    click(panel.job)
    assert not panel.jobList.shown
    assert colored_text(panel.lines[1].value) == "1 / 1"
    assert "Sur Jaina" in panel.info.lines[1].name.text
    click(panel.info.lines[1].click)
    assert g._OPEN_CHAT.startswith("/w Jaina-Forever ") and "Croisé" in g._OPEN_CHAT
    click(panel.quick)
    assert panel.lines[1].shown
    click(panel.main)
    form = g.WoWForeverGuildeCraft
    assert "enchantement" in form.title.text and form.lines[1].missing.text == "?"
    lua.execute("GetItemCount = function(id,bank) assert(not bank) return 1 end")
    click(form.presets.bags)
    assert form.lines[1].give.text == "1" and form.lines[1].rest.text == "1"
    assert colored_text(form.lines[1].missing) == "1"
    click(form.presets.all)
    assert form.lines[1].give.text == "2"
    click(form.presets.none)
    assert form.lines[1].give.text == "0"
    click(form.target)
    click(form.next)
    click(form.next)
    assert db.craftQueue[1].target == crafter.pk
    services.import_code(member, logout_code(lua), source="paste")
    craft = CraftRequest.objects.get()
    assert craft.target_character == crafter and craft.recipe.product_id is None
    assert craft.supplied == {"12811": 0} and craft.materials == "none"
    assert not len(db.errors), [e.message for e in db.errors.values()]


def test_classic_enchanting_scan_and_empty_state(world, member):  # noqa: F811
    lua = boot()
    g = lua.globals()
    g._CLOCK.now = int(timezone.now().timestamp()) - 60
    lua.execute("""
      _PROFESSIONS[2] = { name = "Enchantement", skill = 300, max = 300, line = 333 }
      function GetCraftDisplaySkillLine() return "Enchantement", 300, 300 end
      function GetNumCrafts() return 1 end
      function GetCraftInfo() return "Croisé", "optimal" end
      function GetCraftRecipeLink() return "|Henchant:999992|h[Croisé]|h" end
    """)
    login(lua)
    g.SlashCmdList.WOWFOREVERGUILDE("metiers")
    assert "Récupérer" in g.WoWForeverGuildeWorkshop.empty.text
    g._FIRE("CRAFT_SHOW")
    g._ADVANCE(2)
    recipe = Recipe.objects.create(
        pk=999992,
        profession=Profession.objects.get(slug="enchanting"),
        name="Croisé",
    )
    services.import_code(member, logout_code(lua), source="paste")
    assert KnownRecipe.objects.filter(recipe=recipe, character__owner=member).exists()
    assert CharacterProfession.objects.get(
        character__owner=member, profession=recipe.profession
    ).recipes_read_at


def test_action_cannot_impersonate_another_member(world, member, other_member):  # noqa: F811
    crafter = world["crafter"]
    crafter.guid = "Player-Other"
    crafter.save()
    raw = {"guid": crafter.guid, "recipe": MAJOR_MANA, "qty": 1, "action": "create"}
    actions = [dict(raw, key="spoof", account=member.pk), dict(raw, key="wrong", account=other_member.pk)]
    batch = services.import_code(member, encode_export({"characters": [], "crafts": actions}), source="paste")
    assert batch.summary["craft_errors"] == 2 and not CraftRequest.objects.exists()
    assert all(r["error"] for r in guild_workshop(member)["results"])
    assert not guild_workshop(other_member)["results"]
