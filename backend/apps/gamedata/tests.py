import shutil
from pathlib import Path

import pytest

from apps.characters.models import Character, TalentBuild
from apps.gamedata.importer import import_directory
from apps.gamedata.models import (
    Enchantment,
    Instance,
    Item,
    PlayerClass,
    Race,
    Recipe,
    Specialization,
    Talent,
    TalentTree,
)
from apps.gamedata.seed import seed  # noqa: E402

pytestmark = pytest.mark.django_db


def test_seed_is_idempotent():
    seed()
    counts = (PlayerClass.objects.count(), Specialization.objects.count(), Race.objects.count())
    seed()
    assert (PlayerClass.objects.count(), Specialization.objects.count(), Race.objects.count()) == counts
    assert counts == (9, 27, 10)


def test_legacy_skyborn_slug_is_renamed_keeping_rows():
    seed()
    Race.objects.filter(slug="skyborn-alliance").update(slug="skyborn")
    seed()
    assert (
        Race.objects.filter(slug="skyborn-alliance").exists()
        and not Race.objects.filter(slug="skyborn").exists()
    )
    assert Race.objects.count() == 10


def test_class_roles_derive_from_specializations():
    seed()
    assert PlayerClass.objects.get(slug="druid").roles == ["tank", "heal", "dps"]
    assert PlayerClass.objects.get(slug="mage").roles == ["dps"]
    assert PlayerClass.objects.get(slug="priest").roles == ["heal", "dps"]


def test_race_faction_availability():
    seed()
    skyborn = Race.objects.get(slug="skyborn-alliance")
    orc = Race.objects.get(slug="orc")
    assert skyborn.available_for("alliance") and not skyborn.available_for("horde")
    assert set(Race.objects.get(slug="skyborn-horde").classes.values_list("slug", flat=True)) == {
        "warrior", "hunter", "rogue", "shaman", "druid"
    }  # fmt: skip
    assert Race.objects.get(slug="undead").classes.filter(slug="paladin").exists()  # nouveauté Forever
    assert orc.available_for("horde") and not orc.available_for("alliance")
    assert orc.available_for("")  # faction de guilde pas encore choisie


def test_gamedata_endpoint(as_user, member):
    seed()
    response = as_user(member).get("/api/gamedata/")
    assert response.status_code == 200
    druid = next(c for c in response.data["classes"] if c["slug"] == "druid")
    assert druid["color"] == "#FF7C0A"
    assert [s["slug"] for s in druid["specializations"]] == [
        "druid-balance",
        "druid-feral",
        "druid-restoration",
    ]
    tauren = next(r for r in response.data["races"] if r["slug"] == "tauren")
    assert set(tauren["classes"]) == {"warrior", "hunter", "shaman", "druid"}
    assert len(response.data["professions"]) == 12


def test_instances_are_seeded_with_default_needs(as_user, member):
    # Une base mise à jour conserve les anciens raids mais ne les propose plus.
    legacy = Instance.objects.create(slug="molten-core", name="Cœur du Magma", kind="raid", size=40)
    Instance.objects.create(slug="upper-blackrock-spire", name="UBRS", kind="raid", size=10)
    seed()
    assert Instance.objects.filter(pk=legacy.pk).exists()
    response = as_user(member).get("/api/gamedata/")
    instances = response.data["instances"]
    raids = [i for i in instances if i["kind"] == "raid"]
    assert [(i["name"], i["size"]) for i in raids] == [
        ("Profondeurs des Saisons", 10),
        ("Sommet d’Hyjal", 20),
        ("Repaire d’Onyxia", 40),
    ]
    assert all(i["min_level"] == i["recommended_level"] == 60 for i in raids)
    ubrs = next(i for i in instances if i["slug"] == "upper-blackrock-spire")
    assert (ubrs["kind"], ubrs["size"]) == ("dungeon", 10)
    for i in [*raids, ubrs]:
        assert i["default_tanks"] + i["default_heals"] + i["default_dps"] == i["size"]
    wsg = next(i for i in instances if i["slug"] == "warsong-gulch")
    assert wsg["default_tanks"] is None


def test_forever_dungeons_in_agenda(as_user, member):
    seed()
    seed()
    instances = as_user(member).get("/api/gamedata/").data["instances"]
    dungeons = [i for i in instances if i["kind"] == "dungeon" and i["is_forever"]]
    assert [(i["slug"], i["name"], i["min_level"]) for i in dungeons] == [
        ("blackmaw-hold", "Repaire des Noiregueules", 55),
        ("shapers-terrace", "Terrasse du Façonneur", 58),
    ]
    for dungeon in dungeons:
        assert (dungeon["size"], dungeon["recommended_level"]) == (5, 60)
        assert (dungeon["default_tanks"], dungeon["default_heals"], dungeon["default_dps"]) == (1, 1, 3)


SAMPLE = Path(__file__).resolve().parent / "fixtures" / "wago_sample"


@pytest.fixture
def imported(db):
    seed()
    return import_directory(SAMPLE, build="sample", product="wowf")


class TestImporter:
    def test_counts_and_idempotence(self, imported):
        assert {k: v for k, v in imported.counts.items() if k != "items"} == {
            "item_sets": 1, "enchantments": 2, "talent_trees": 3, "talents": 49, "talents_removed": 0,
            "recipes": 2, "talent_builds_pruned": 0,
        }  # fmt: skip
        assert imported.counts["items"] == Item.objects.count() > 10
        again = import_directory(SAMPLE, build="sample", product="wowf")
        assert again.counts == imported.counts

    def test_item_stats_are_decoded_from_budget_percentages(self, imported):
        thunderfury = Item.objects.get(pk=19019)
        assert thunderfury.name_en == "Thunderfury, Blessed Blade of the Windseeker"
        assert thunderfury.quality == 5 and thunderfury.is_unique
        assert thunderfury.stats == {"agility": 5, "stamina": 8, "fire_resistance": 8, "nature_resistance": 9}
        assert thunderfury.icon == "inv_sword_39"
        ring = Item.objects.get(pk=18821)
        assert ring.stats == {"stamina": 8, "strength": 5, "crit_rating": 14, "attack_power": 30}

    def test_item_sets_and_bonuses(self, imported):
        piece = Item.objects.filter(item_set__isnull=False).first()
        assert piece.item_set.name == "Armure volcanique"
        assert piece.item_set.items.count() >= 3
        assert [b["threshold"] for b in piece.item_set.bonuses] == [3]
        assert all(b["spell_id"] for b in piece.item_set.bonuses)

    def test_talents_with_prerequisites(self, imported):
        trees = list(TalentTree.objects.filter(player_class__slug="mage").values_list("name", flat=True))
        assert sorted(trees) == ["Arcanes", "Feu", "Givre"]
        with_prereq = Talent.objects.filter(prerequisite__isnull=False)
        assert with_prereq.exists()
        talent = with_prereq.first()
        assert talent.prerequisite.tree_id == talent.tree_id
        assert talent.max_rank >= 1 and talent.icon

    def test_recipes_with_product_and_reagents(self, imported):
        potion = Recipe.objects.get(pk=17580)
        assert potion.icon == potion.product.icon != ""  # icône du sort = TEMP.BLP → celle de la potion
        assert potion.profession.slug == "alchemy"
        assert potion.product.name_en == "Major Mana Potion" and potion.quantity == 1
        assert (potion.min_skill, potion.skill_yellow, potion.skill_grey) == (295, 310, 350)
        greater = Recipe.objects.get(pk=17553)
        assert greater.min_skill == greater.skill_yellow - 15 and greater.product
        assert all(r["count"] >= 1 and r["name"] for r in potion.reagents)
        assert len(potion.reagents) >= 2

    def test_enchantments_carry_stats_and_slot_mask(self, imported):
        healing = Enchantment.objects.get(pk=2505)
        assert healing.stats == {"spell_healing": 55, "spell_damage": 19}
        assert healing.spell_id == 22750 and healing.equipped_class == 2  # une arme
        crusader = Enchantment.objects.get(pk=1900)
        assert crusader.name and crusader.spell_id

    def test_manual_forever_rows_survive_reimport(self, imported):
        Item.objects.create(id=999999, name="Objet Forever", is_forever=True)
        Item.objects.filter(pk=19019).update(is_forever=True, name="Renommé")
        import_directory(SAMPLE, build="sample", product="wowf")
        assert Item.objects.get(pk=999999).name == "Objet Forever"
        assert Item.objects.get(pk=19019).name == "Renommé"

    def test_items_without_a_sheet_take_the_fallback_one(self, db, tmp_path):
        # La table ItemSparse de Forever n'a pas la fiche de tous les objets de sa table Item : celle de
        # Classic Era la remplace, pour ces objets seulement.
        seed()
        directory = tmp_path / "wago"
        shutil.copytree(SAMPLE, directory)
        with (directory / "Item.csv").open("a", encoding="utf-8", newline="") as handle:
            handle.write("1716,4,1,7,20,0,0,-1,132658,7,0,0,0,0,0,0,0\n")
        header = (
            "ID,Description_lang,Display_lang,OverallQualityID,ItemLevel,RequiredLevel,InventoryType,"
            "AllowableClass,MaxCount,ItemSet,StatModifier_bonusStat_0,StatModifier_bonusAmount_0,"
            "StatModifier_bonusStat_1,StatModifier_bonusAmount_1\n"
        )
        rows = (
            "1716,,{robe},3,40,35,20,-1,0,0,5,6,6,5\n"
            "19019,,{other},1,1,0,0,-1,0,0,-1,0,-1,0\n"
            "424242,,{out},1,1,0,0,-1,0,0,-1,0,-1,0\n"
        )
        (directory / "Fallback.ItemSparse.csv").write_text(
            header + rows.format(robe="Robe du Magus", other="Autre nom", out="Hors client"), encoding="utf-8"
        )
        (directory / "Fallback.ItemSparse.enUS.csv").write_text(
            header + rows.format(robe="Robe of the Magi", other="Other name", out="Not in client"),
            encoding="utf-8",
        )
        run = import_directory(directory, build="sample", product="wowf")
        assert run.counts["items_fallback"] == 1 and run.counts["items"] == Item.objects.count()
        robe = Item.objects.get(pk=1716)
        assert (robe.name, robe.name_en) == ("Robe du Magus", "Robe of the Magi")
        assert (robe.quality, robe.item_level, robe.required_level, robe.inventory_type) == (3, 40, 35, 20)
        assert (robe.class_id, robe.subclass_id) == (4, 1)
        assert robe.stats == {"intellect": 6, "spirit": 5}
        # La fiche de Forever prime, et un objet que le client ne connaît pas n'entre pas.
        assert Item.objects.get(pk=19019).name_en == "Thunderfury, Blessed Blade of the Windseeker"
        assert not Item.objects.filter(pk=424242).exists()


TRAITS = {
    "SkillLineXTraitTree": "ID,SkillLineID,TraitTreeID,Variant\n1,237,1112,0\n",
    # Subtilité des arcanes (talent 74) déplacée en rangée 1 ; un talent nouveau qui en dépend ; un nœud mort
    # parqué hors grille ; Embrasement (talent 26) au début du bloc Feu, posé à 10 près ; un nœud d'un arbre
    # qui n'est pas un arbre de classe.
    "TraitNode": (
        "ID,TraitTreeID,PosX,PosY,Type,Flags,TraitSubTreeID\n"
        "500001,1112,1620,2730,0,0,0\n"
        "500002,1112,2220,3330,0,8,0\n"
        "500003,1112,102800,5740,0,0,0\n"
        "500004,1112,5020,2120,0,0,0\n"
        "500005,1058,1020,2130,0,0,0\n"
    ),
    "TraitNodeXTraitNodeEntry": (
        "ID,TraitNodeID,TraitNodeEntryID,_Index\n"
        "1,500001,600001,0\n2,500002,600002,0\n3,500003,600001,0\n4,500004,600004,0\n5,500005,600002,0\n"
    ),
    "TraitNodeEntry": (
        "ID,TraitDefinitionID,MaxRanks,NodeEntryType,TraitSubTreeID\n"
        "600001,700001,3,1,0\n600002,700002,2,1,0\n600004,700004,2,1,0\n"
    ),
    "TraitDefinition": (
        "OverrideName_lang,OverrideSubtext_lang,OverrideDescription_lang,ID,SpellID,OverrideIcon,"
        "OverridesSpellID,VisibleSpellID\n"
        ",,,700001,11210,0,0,0\nBarrage de projectiles,,,700002,400588,0,0,0\n,,,700004,11069,0,0,0\n"
    ),
    "TraitEdge": (
        "ID,VisualStyle,LeftTraitNodeID,RightTraitNodeID,Type\n1,1,500001,500002,2\n2,1,500004,500002,0\n"
    ),
}


@pytest.fixture
def with_traits(db, tmp_path):
    """Le jeu d'essai, plus un arbre de traits de mage : c'est lui qui fait foi quand il existe."""
    seed()
    import_directory(SAMPLE, build="sample", product="wowf")
    directory = tmp_path / "wago"
    shutil.copytree(SAMPLE, directory)
    for table, content in TRAITS.items():
        (directory / f"{table}.csv").write_text(content, encoding="utf-8")
    return directory


class TestTraitTalents:
    def test_class_trees_are_rebuilt_from_the_trait_tree(self, with_traits):
        run = import_directory(with_traits, build="sample", product="wowf")
        assert (run.counts["talents"], run.counts["talents_removed"]) == (3, 47)  # 74 et 26 restent
        arcane, fire = TalentTree.objects.get(pk=81), TalentTree.objects.get(pk=41)
        subtlety = Talent.objects.get(pk=74)  # même sort qu'en Classic : même identifiant
        assert (subtlety.tree, subtlety.row, subtlety.column) == (arcane, 1, 1)
        assert subtlety.rank_spells == [11210, 12592, 12592]  # trois rangs en jeu, deux sorts connus
        barrage = Talent.objects.get(pk=500002)  # talent nouveau : identifiant du nœud
        assert barrage.name == "Barrage de projectiles"
        assert (barrage.tree, barrage.row, barrage.column) == (arcane, 2, 2)
        assert barrage.rank_spells == [400588, 400588] and barrage.prerequisite == subtlety
        ignite = Talent.objects.get(pk=26)
        assert (ignite.tree, ignite.row, ignite.column, ignite.max_rank) == (fire, 0, 0, 2)
        assert ignite.rank_spells == [11069, 12338] and ignite.prerequisite is None  # arête décorative
        again = import_directory(with_traits, build="sample", product="wowf")
        assert (again.counts["talents"], again.counts["talents_removed"]) == (3, 0)

    def test_saved_builds_lose_the_points_that_no_longer_fit(self, with_traits, member):
        mage = PlayerClass.objects.get(slug="mage")
        character = Character.objects.create(
            owner=member, name="Jaina", player_class=mage, race=Race.objects.get(slug="human"), level=60
        )
        gone = Talent.objects.filter(tree_id=61).first().pk
        # Deux points de Subtilité (rang max 2 avant l'import), un talent qui disparaît, cinq d'Embrasement.
        build = TalentBuild.objects.create(character=character, name="Plan", points=[74, 74, gone] + [26] * 5)
        untouched = TalentBuild.objects.create(character=character, name="Feu", points=[26, 26])
        run = import_directory(with_traits, build="sample", product="wowf")
        build.refresh_from_db()
        untouched.refresh_from_db()
        # Subtilité est passée en rangée 1 : ses points ne tiennent qu'après cinq points en rangée 0, qui
        # n'existent plus dans l'arbre des Arcanes. Embrasement n'a plus que deux rangs.
        assert build.points == [26, 26] and untouched.points == [26, 26]
        assert run.counts["talent_builds_pruned"] == 1


class TestIndexApi:
    def test_item_search_by_french_or_english_name_and_slot(self, imported, as_user, member):
        client = as_user(member)
        assert [i["id"] for i in client.get("/api/items/", {"q": "thunderfury"}).data] == [19019]
        assert [i["id"] for i in client.get("/api/items/", {"q": "lame-tonnerre"}).data] == [19019]
        rings = client.get("/api/items/", {"slot": "finger"}).data
        assert [i["id"] for i in rings] == [18821] and rings[0]["slot"] == "finger"
        assert rings[0]["icon_url"].endswith(".jpg")

    def test_item_detail_includes_set(self, imported, as_user, member):
        piece = Item.objects.filter(item_set__isnull=False).first()
        data = as_user(member).get(f"/api/items/{piece.pk}/").data
        assert data["item_set"]["name"] == "Armure volcanique" and piece.pk in data["item_set"]["item_ids"]

    def test_class_talents(self, imported, as_user, member):
        data = as_user(member).get("/api/talents/mage/").data
        assert len(data["trees"]) == 3 and sum(len(t["talents"]) for t in data["trees"]) == 49
        assert as_user(member).get("/api/talents/nope/").status_code == 404

    def test_recipes_and_enchantments(self, imported, as_user, member):
        client = as_user(member)
        assert len(client.get("/api/recipes/", {"profession": "alchemy"}).data) == 2
        assert client.get("/api/recipes/", {"q": "mana majeure"}).data[0]["source"] == ""
        assert len(client.get("/api/recipes/", {"q": "Major Mana"}).data) == 1
        assert len(client.get("/api/enchantments/").data) == 2
        assert client.get("/api/gamedata/").data["import_run"]["build"] == "sample"


class TestWowheadItems:
    """Objets que le client connaît et qu'aucune table ne décrit : leur fiche vient de Wowhead."""

    TOOLTIP = (
        '<table><tr><td><b class="q2">{name}</b><span class="q"><br>Niveau d\'objet <!--ilvl-->43</span>'
        "<span><!--stat4-->+5 Force</span><br><span><!--stat3-->+5 Agilité</span><br><span><!--stat3-->+2"
        "</span></td></tr></table><table><tr><td>Niveau <!--rlvl-->38 requis</td></tr></table>"
    )

    def transport(self, calls):
        import httpx

        names = {
            (282550, "enUS"): "Combat Tuning Wrench",
            (282550, "frFR"): "[Combat Tuning Wrench]",  # pas encore traduit
            (284041, "enUS"): "Ironback Signet",
            (284041, "frFR"): "Chevalière de Dos-de-fer",
        }

        def handler(request):
            item_id, locale = int(request.url.path.rsplit("/", 1)[1]), request.url.params["locale"]
            calls.append((item_id, locale))
            if item_id == 500500:
                return httpx.Response(500)
            if (item_id, locale) not in names:
                return httpx.Response(404, json={"error": "ID is out of range"})
            name = names[item_id, locale]
            body = {"name": name, "quality": 2, "icon": "INV_Misc_Wrench_01"}
            return httpx.Response(200, json={**body, "tooltip": self.TOOLTIP.format(name=name)})

        return httpx.MockTransport(handler)

    def directory(self, tmp_path):
        directory = tmp_path / "wago"
        shutil.copytree(SAMPLE, directory)
        with (directory / "Item.csv").open("a", encoding="utf-8", newline="") as handle:
            for item_id in (282550, 284041, 999001):
                handle.write(f"{item_id},2,4,7,13,0,0,-1,0,7,0,0,0,0,0,0,0\n")
        return directory

    def test_sheets_are_read_once_and_kept(self, tmp_path):
        from apps.gamedata import wowhead

        calls: list = []
        wanted = [282550, 284041, 999001]
        added = wowhead.download_items(
            tmp_path, wanted, transport=self.transport(calls), sleep=lambda _: None
        )
        assert added == 2  # 999001 : inconnu de Wowhead
        rows = wowhead.read_rows(tmp_path)
        assert (rows[282550]["Name_fr"], rows[282550]["Name_en"]) == (
            "Combat Tuning Wrench",  # le nom anglais tant que le français n'existe pas
            "Combat Tuning Wrench",
        )
        assert rows[284041]["Name_fr"] == "Chevalière de Dos-de-fer"
        assert (rows[284041]["Quality"], rows[284041]["Icon"]) == ("2", "inv_misc_wrench_01")
        assert (rows[284041]["ItemLevel"], rows[284041]["RequiredLevel"]) == ("43", "38")
        assert rows[284041]["Stats"] == '{"3": 7, "4": 5}'
        # L'objet inconnu de Wowhead est noté sans nom.
        assert (rows[999001]["ID"], rows[999001]["Name_fr"]) == ("999001", "")
        # Déjà lus, l'inconnu compris : plus rien n'est redemandé ; --force-download redemande tout.
        calls.clear()
        again = wowhead.download_items(
            tmp_path, wanted, transport=self.transport(calls), sleep=lambda _: None
        )
        assert (again, calls) == (0, [])
        calls.clear()
        wowhead.download_items(tmp_path, [284041, 999001], force=True, transport=self.transport(calls))
        assert calls == [(284041, "enUS"), (284041, "frFR"), (999001, "enUS")]

    def test_a_service_that_keeps_failing_is_given_up_and_what_was_read_stays(self, tmp_path, monkeypatch):
        from apps.gamedata import wowhead

        monkeypatch.setattr(wowhead, "MAX_FAILURES", 2)
        calls: list = []
        # Une erreur isolée (500500) est passée ; deux d'affilée arrêtent tout, 999001 n'est jamais demandé.
        monkeypatch.setattr(wowhead, "fetch", self.failing(wowhead.fetch, {500500, 500501, 500502}))
        ids = [282550, 500500, 284041, 500501, 500502, 999001]
        with pytest.raises(wowhead.WowheadError):
            wowhead.download_items(tmp_path, ids, transport=self.transport(calls), sleep=lambda _: None)
        assert list(wowhead.read_rows(tmp_path)) == [282550, 284041]
        assert (999001, "enUS") not in calls

    @staticmethod
    def failing(fetch, broken):
        import httpx

        def wrapped(client, item_id, locale):
            if item_id in broken:
                raise httpx.ConnectError("panne")
            return fetch(client, item_id, locale)

        return wrapped

    def test_import_gives_them_a_name_without_touching_known_sheets(self, db, tmp_path):
        from apps.gamedata import importer, wowhead

        seed()
        directory = self.directory(tmp_path)
        assert {282550, 284041, 999001} <= importer.sheetless_items(directory)
        assert 19019 not in importer.sheetless_items(directory)  # a sa fiche dans la table de Forever
        wanted = [282550, 284041, 999001, 19019]
        wowhead.download_items(directory, wanted, transport=self.transport([]), sleep=lambda _: None)
        rows = wowhead.read_rows(directory)
        rows[19019] = {**rows[284041], "ID": "19019", "Name_fr": "Autre nom"}
        rows[424242] = {**rows[284041], "ID": "424242", "Name_fr": "Hors client"}
        wowhead.write_rows(directory, rows)

        run = import_directory(directory, build="sample", product="wowf")
        assert run.counts["items_wowhead"] == 2 and run.counts["items"] == Item.objects.count()
        ring = Item.objects.get(pk=284041)
        assert (ring.name, ring.name_en) == ("Chevalière de Dos-de-fer", "Ironback Signet")
        assert (ring.quality, ring.item_level, ring.required_level) == (2, 43, 38)
        # Classe, sous-classe et emplacement viennent de la table Item du client ; l'icône, de Wowhead.
        assert (ring.class_id, ring.subclass_id, ring.inventory_type) == (2, 4, 13)
        assert ring.icon == "inv_misc_wrench_01"
        assert ring.stats == {"strength": 5, "agility": 7}
        assert Item.objects.get(pk=282550).name == "Combat Tuning Wrench"
        # La fiche de Forever prime, et ni l'objet inconnu de Wowhead ni celui hors du client n'entrent.
        assert Item.objects.get(pk=19019).name != "Autre nom"
        assert not Item.objects.filter(pk__in=[999001, 424242]).exists()
