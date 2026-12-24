# ruff: noqa: E501 — les chaînes Lua des scénarios sont longues par nature
"""
L'addon Lua tourne hors du jeu grâce à lupa (Lua 5.1, comme le client) et un environnement WoW simulé.
On vérifie que tous les fichiers chargent, qu'une session produit un code d'export que le site décode et importe,
et que les briques pures (JSON, base64, journal) sont justes.
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime

from apps.gamedata.models import Profession, Recipe
from apps.gamedata.seed import seed

from . import services
from .format import decode_export

ADDON_DIR = Path(__file__).resolve().parents[3] / "addon" / "WoWForeverGuilde"
STUB = Path(__file__).with_name("wow_stub.lua")


def toc_files() -> list[str]:
    lines = (ADDON_DIR / "WoWForeverGuilde.toc").read_text(encoding="utf-8").splitlines()
    return [line.strip().replace("\\", "/") for line in lines if line.strip() and not line.startswith("#")]


def toc_version() -> str:
    text = (ADDON_DIR / "WoWForeverGuilde.toc").read_text(encoding="utf-8")
    return re.search(r"^## Version: (.+)$", text, re.M).group(1).strip()


def boot(files: list[str] | None = None) -> LuaRuntime:
    lua = LuaRuntime(unpack_returned_tuples=True, encoding="utf-8")
    lua.execute(STUB.read_text(encoding="utf-8"))
    lua.globals()._ADDON_VERSION = toc_version()
    load = lua.globals()._LOAD
    for rel in files or toc_files():
        if rel.startswith("Libs/HereBeDragons/"):
            continue  # exige la carte du client (C_Map, WorldMapFrame) ; MapUI reçoit un faux module de pins
        load(rel, (ADDON_DIR / rel).read_text(encoding="utf-8"))
    return lua


def login(lua: LuaRuntime) -> None:
    g = lua.globals()
    g._FIRE("ADDON_LOADED", "WoWForeverGuilde")
    g._FIRE("PLAYER_LOGIN")
    g._ADVANCE(5)  # FullScan (3 s) et canal des morts (5 s)
    g._ADVANCE(2)  # lectures regroupées (1 s)


def logout_code(lua: LuaRuntime) -> str:
    g = lua.globals()
    g._FIRE("PLAYER_LOGOUT")
    return g.WoWForeverGuildeDB.export


def addon_sent(g) -> list:
    """Messages addon envoyés, sans les demandes du tableau Wanted (« W », 8 s après la connexion) et des primes (« B », 12 s)."""
    return [s for s in g._ADDON_SENT.values() if not s.text.startswith(("W\t", "B\t"))]


def wanted_sent(g, kind: str) -> list[str]:
    """Textes des messages Wanted envoyés d'un type donné (« K » kill, « W » poignée de main)."""
    return [s.text for s in g._ADDON_SENT.values() if s.text.startswith(kind + "\t")]


def popup(g):
    """Le dialogue de l'addon à l'écran (`which`, `message`), None s'il n'y en a pas."""
    frame = g.WoWForeverGuildeDialog
    return frame if frame is not None and frame.shown else None


def dismiss(g) -> None:
    """Ferme le dialogue de l'addon sans répondre."""
    frame = g.WoWForeverGuildeDialog
    if frame is not None:
        frame.Hide(frame)


class TestLoading:
    def test_every_lua_file_is_listed_in_the_toc_and_loads(self):
        listed = set(toc_files())
        on_disk = {p.relative_to(ADDON_DIR).as_posix() for p in ADDON_DIR.rglob("*.lua")}
        assert on_disk == listed
        lua = boot()
        ns = lua.globals()._NS
        names = sorted(ns.collectors[i].name for i in range(1, len(ns.collectors) + 1))
        assert names == sorted(
            ["identity", "gear", "talents", "professions", "reputation", "attunements", "lockouts", "pvp", "pve", "kills", "gathering", "quests", "deaths", "levels", "trades", "positions", "wanted", "bounties", "mapui", "nameplates", "workshop"]
        )  # fmt: skip
        assert lua.globals().SlashCmdList.WOWFOREVERGUILDE is not None
        # Le même tabard transparent sur la minicarte, les fenêtres et la liste des addons.
        tabard = (ADDON_DIR / "Tabard.tga").read_bytes()
        assert tabard[2] == 2 and tabard[12:18] == bytes((64, 0, 64, 0, 32, 8))
        assert len(tabard) == 18 + 64 * 64 * 4
        assert {0, 255}.issubset(tabard[21::4])
        assert "## IconTexture: Interface\\AddOns\\WoWForeverGuilde\\Tabard" in (
            ADDON_DIR / "WoWForeverGuilde.toc"
        ).read_text(encoding="utf-8")
        login(lua)
        lua.globals().SlashCmdList.WOWFOREVERGUILDE("")
        window = lua.globals().WoWForeverGuildeFrame
        assert (window.width, window.height) == (700, 512)
        assert window.banner.texture == "Interface\\AddOns\\WoWForeverGuilde\\Feralas"
        assert window.crest.texture == "Interface\\AddOns\\WoWForeverGuilde\\Tabard"
        atlas = (ADDON_DIR / "Feralas.tga").read_bytes()
        assert atlas[12:18] == bytes((0, 4, 64, 0, 32, 8)) and len(atlas) == 18 + 1024 * 64 * 4

    def test_login_registers_events_and_welcomes(self):
        lua = boot()
        login(lua)
        g = lua.globals()
        db = g.WoWForeverGuildeDB
        char = db.characters["Player-1-000ABC01"]
        assert (char.name, char.surname, char.realm, char["class"], char.level) == (
            "Thrall",
            "Fils-de-Durotan",
            "Forever",
            "SHAMAN",
            60,
        )
        assert any("Bienvenue" in m for m in list(g._CHAT.values()))
        # Autre forme vue sur Forever : « Prénom Nom » d'un seul tenant, suivi du royaume.
        joined = boot()
        joined.execute("_NAME_SHAPE = 'joined'")
        login(joined)
        other = joined.globals().WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert (other.name, other.surname) == ("Thrall", "Fils-de-Durotan")
        assert char.gear.head.id == 16842 and char.gear.head.ench == 2583 and char.gear.mainhand.ench is None
        # Chaque pièce est décrite pour le site : nom de base, qualité, niveaux, type ; à défaut le nom du lien.
        head, mainhand = char.gear.head, char.gear.mainhand
        assert (head.name, head.q, head.ilvl, head.req, head.cls, head.sub, head.inv) == (
            "Couronne de rage du ciel",
            4,
            66,
            60,
            4,
            3,
            1,
        )
        assert (mainhand.name, mainhand.q, mainhand.inv) == ("Sulfuras", None, None)
        assert char.spec_tab == 2 and char.talents.points["2-1"] == 5
        assert char.professions["186"].skill == 300 and char.professions["186"].recipes is None
        assert char.reputations["609"].v == 9800
        assert char.attunements["molten-core"] is True and char.attunements["onyxia"] is False
        assert char.lockouts[1].killed == 7
        assert char.pvp.hk_lifetime == 2340
        assert char.played == 123456
        assert len(list(db.errors.values())) == 0, list(db.errors.values())


class TestSession:
    def test_full_session_round_trips_into_the_site(self, db, member):
        seed()
        alchemy = Profession.objects.get(slug="alchemy")
        Recipe.objects.create(id=17580, profession=alchemy, name="Potion de mana majeure", min_skill=295)
        Recipe.objects.create(id=11448, profession=alchemy, name="Potion de mana supérieure", min_skill=205)
        lua = boot()
        g = lua.globals()
        login(lua)
        # Fenêtre d'alchimie ouverte : recettes lues.
        lua.execute(
            "_OPEN_TRADESKILL = { professionID = 171, professionName = 'Alchimie', skillLevel = 290, maxSkillLevel = 300, recipes = { 17580, 11448, 99999 } }"
        )
        g._FIRE("TRADE_SKILL_SHOW")
        g._ADVANCE(2)
        # Un boss, un minerai, une mort, une quête, un BG gagné.
        lua.execute("_INSTANCE = 'raid'; _INSTANCE_NAME = 'Cœur du Magma'; _INSTANCE_ID = 409")
        g._FIRE("PLAYER_ENTERING_WORLD")
        g._FIRE("ENCOUNTER_END", 672, "Ragnaros", 9, 40, 1)
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-1", 2575)
        g._FIRE(
            "CHAT_MSG_LOOT",
            "Vous recevez un butin : |cffffffff|Hitem:2770:0:0|h[Minerai de cuivre]|h|rx3.",
            "",
            "",
            "",
            "",
        )
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-2", 17580)  # recette connue → fabrication
        lua.execute("_TARGET = { name = 'Sanglier des Tarides', hostile = true }")
        g._DIE()
        lua.execute("_TARGET = nil")
        g._ADVANCE(1)  # le tueur est résolu et annoncé une seconde après la mort
        # Un loup tué : message d'expérience (le journal de combat est interdit aux addons sur Forever).
        g._FIRE("CHAT_MSG_COMBAT_XP_GAIN", "Loup des Tarides meurt, vous gagnez 45 points d'expérience.")
        g._FIRE("QUEST_TURNED_IN", 1234)
        g._FIRE("PVP_MATCH_COMPLETE", 0, 900)
        g._FIRE("PLAYER_LEVEL_UP", 60)

        code = logout_code(lua)
        assert code.startswith("WFG1:")
        payload = decode_export(code)
        (character,) = payload["characters"]
        assert (
            character["name"] == "Thrall"
            and character["surname"] == "Fils-de-Durotan"
            and character["class"] == "SHAMAN"
        )
        assert character["spec_tab"] == 2
        professions = {p["id"]: p for p in character["professions"]}
        assert professions[171]["recipes"] == [11448, 17580] and professions[186].get("recipes") is None
        counters = character["counters"]
        assert counters["boss_kills"] == 1 and counters["raids_done"] == 1 and counters["raids_entered"] == 1
        assert counters["bosses"]["672"]["n"] == 1 and counters["gathering"]["mining"] == 3
        assert counters["gathered_items"]["2770"] == 3 and counters["crafted"]["17580"] == 1
        assert counters["kills"] == 1 and character["mobs"] == {
            "Loup des Tarides": {"n": 1, "name": "Loup des Tarides", "first": g.time(), "last": g.time()}
        }
        assert (
            counters["deaths"] == 1
            and counters["quests"] == 1
            and counters["bg_played"] == 1
            and counters["bg_won"] == 1
        )
        kinds = [e["k"] for e in character["events"]]
        assert kinds == ["enter", "boss", "clear", "death", "bg", "level"]
        death = next(e for e in character["events"] if e["k"] == "death")
        assert death["killer"] == "Sanglier des Tarides" and death["zone"] == "Forêt d'Elwynn"
        assert "played" not in character  # temps de jeu opt-in
        assert list(character["journal"].keys()) == [g.date("%Y-%m-%d")]
        assert character["journal"][g.date("%Y-%m-%d")]["deaths"] == 1
        assert character["journal"][g.date("%Y-%m-%d")]["kills"] == 1
        assert character["journal"][g.date("%Y-%m-%d")]["mobs"] == {"Loup des Tarides": 1} == counters["mobs"]

        # Et le site l'importe tel quel.
        batch = services.import_code(member, code, source="paste")
        assert batch.summary["created"] == 1 and batch.summary["new_recipes"] == 2
        created = member.characters.get()
        assert (created.name, created.surname, created.level, created.main_role) == (
            "Thrall",
            "Fils-de-Durotan",
            60,
            "dps",
        )
        assert sorted(created.professions.values_list("profession__slug", "skill")) == [
            ("alchemy", 290),
            ("mining", 300),
        ]
        assert set(created.known_recipes.values_list("recipe_id", flat=True)) == {17580, 11448}
        assert created.snapshots.get().data["mobs"]["Loup des Tarides"]["n"] == 1

    def test_dungeons_and_raids_count_as_done_on_their_final_boss(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        lua.execute("_INSTANCE = 'party'; _INSTANCE_NAME = 'Les Mortemines'; _INSTANCE_ID = 36")
        g._FIRE("PLAYER_ENTERING_WORLD")
        g._FIRE("ENCOUNTER_END", 2741, "Rhahk'Zor", 1, 5, 1)  # premier boss : rien de terminé
        assert char.counters.boss_kills == 1 and char.counters.dungeons_done is None
        g._FIRE("ENCOUNTER_END", 2747, "Edwin Van Cleef", 1, 5, 1)
        assert char.counters.dungeons_done == 1 and char.counters.dungeons_entered == 1
        # Le Monastère compte une fois par aile ; un boss raté ne compte pas.
        g._FIRE("ENCOUNTER_END", 448, "Herod", 1, 5, 1)
        g._FIRE("ENCOUNTER_END", 450, "Grande Inquisitrice Blanchetête", 1, 5, 0)
        g._FIRE("ENCOUNTER_END", 450, "Grande Inquisitrice Blanchetête", 1, 5, 1)
        assert char.counters.dungeons_done == 3
        # Raids : Hakkar (793) et Kel'Thuzad (1114) selon le client Forever.
        g._FIRE("ENCOUNTER_END", 793, "Hakkar", 9, 20, 1)
        g._FIRE("ENCOUNTER_END", 1114, "Kel'Thuzad", 9, 40, 1)
        assert char.counters.raids_done == 2 and char.counters.boss_kills == 6
        clears = [e.instance for e in dict(char.events).values() if e.k == "clear"]
        assert sorted(clears) == [
            "deadmines",
            "naxxramas",
            "scarlet-monastery",
            "scarlet-monastery",
            "zul-gurub",
        ]

    def test_creature_kills_come_from_experience_messages(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        for text in (
            "Loup meurt, vous gagnez 45 points d'expérience.",
            "Loup meurt, vous gagnez 45 points d'expérience. (+9 bonus de groupe)",
            "Kobold mineur meurt, vous gagnez 30 points d'expérience.",
            "Vous gagnez 120 points d'expérience.",  # quête rendue : pas une créature
        ):
            g._FIRE("CHAT_MSG_COMBAT_XP_GAIN", text)
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert char.counters.kills == 3 and dict(char.counters.mobs) == {"Loup": 2, "Kobold mineur": 1}
        assert {k: (m.n, m.name) for k, m in dict(char.mobs).items()} == {
            "Loup": (2, "Loup"),
            "Kobold mineur": (1, "Kobold mineur"),
        }
        status = next(d for d in dict(g._NS.collectors).values() if d.name == "kills").status(char)
        assert status == "3 créatures tuées · 2 espèces"
        # Le motif est construit depuis la chaîne du jeu : « %s » devient le nom, le reste est protégé.
        assert g._NS.XpPattern() == "^(.-) meurt, vous gagnez "

    def test_death_is_announced_by_guild_addon_message_and_shown_as_toast(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        # Sans guilde : rien ne part (le client moderne interdit les canaux de chat aux addons).
        g._DIE()
        g._ADVANCE(1)
        assert addon_sent(g) == []
        lua.execute("_GUILD = true")
        # Le tueur est la cible hostile au moment de mourir (pas de journal de combat sur Forever).
        lua.execute("_TARGET = { name = 'Sanglier des Tarides', hostile = true }")
        g._DIE()
        lua.execute("_TARGET = nil")
        g._ADVANCE(1)
        (sent,) = addon_sent(g)
        assert (sent.prefix, sent.kind) == ("WFG", "GUILD")
        assert sent.text.startswith(
            "D\t1\tPlayer-1-000ABC01\tThrall\tFils-de-Durotan\tSHAMAN\t60\tSanglier des Tarides\tForêt d'Elwynn\t"
        )
        # Réception par un autre addon, sur le canal de guilde : popup + son, nom coloré par classe, classe traduite.
        g._FIRE("CHAT_MSG_ADDON", "WFG", sent.text, "GUILD", "Thrall-Forever")
        toast = g.WoWForeverGuildeDeath
        assert (
            toast.shown is True
            and "|cff0070ddThrall Fils-de-Durotan|r" in toast.text.text
            and "Sanglier des Tarides" in toast.text.text
        )
        assert toast.footer.text == "Niveau 60 · Chaman · Forêt d'Elwynn"
        assert len(list(g._SOUNDS.values())) == 1
        # Ancienne version en face : nom de classe affiché au lieu du jeton, accepté tel quel (une autre mort,
        # plus d'une minute après : dans la minute, une seconde annonce du même personnage est un doublon).
        g._ADVANCE(60)
        g._FIRE(
            "CHAT_MSG_ADDON", "WFG", sent.text.replace("\tSHAMAN\t", "\tChaman\t"), "GUILD", "Thrall-Forever"
        )
        assert (
            toast.footer.text == "Niveau 60 · Chaman · Forêt d'Elwynn" and len(list(g._SOUNDS.values())) == 2
        )
        # Chuchoté par n'importe qui : ignoré.
        toast.shown = False
        g._FIRE("CHAT_MSG_ADDON", "WFG", sent.text, "WHISPER", "Inconnu-Forever")
        assert toast.shown is False
        # Son coupé → le popup reste, sans son.
        lua.execute("WoWForeverGuildeDB.settings.soundDeaths = false")
        g._ADVANCE(60)
        g._FIRE("CHAT_MSG_ADDON", "WFG", sent.text, "GUILD", "Thrall-Forever")
        assert toast.shown is True and len(list(g._SOUNDS.values())) == 2
        # Désactivé → rien n'est envoyé.
        lua.execute("WoWForeverGuildeDB.settings.announceDeaths = false")
        g._DIE()
        g._ADVANCE(1)
        assert len([s for s in addon_sent(g) if s.text.startswith("D\t")]) == 1

    def test_death_is_still_announced_when_the_game_hides_values_in_combat(self):
        # Valeurs « secrètes » (zone, nom de la cible) au moment de mourir : rien ne doit faire sauter l'annonce.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _ZONE = _SECRET; _TARGET = { name = _SECRET, hostile = true }")
        g._DIE()
        lua.execute("_ZONE = nil; _TARGET = nil")
        g._ADVANCE(1)
        (sent,) = addon_sent(g)
        assert sent.text.startswith(
            "D\t1\tPlayer-1-000ABC01\tThrall\tFils-de-Durotan\tSHAMAN\t60\tquelque chose\t\t\t"
        )
        assert list(g.WoWForeverGuildeDB.errors.values()) == []
        assert g._NS.char.counters.deaths == 1
        payload = decode_export(logout_code(lua))  # l'export n'embarque aucune valeur secrète
        death = next(e for e in payload["characters"][0]["events"] if e["k"] == "death")
        assert death["zone"] == "" and "killer" not in death

    def test_killer_is_remembered_from_the_last_readable_hostile_target(self):
        # À la mort le client vide la cible et, en combat, les noms sont secrets : on retient la dernière cible
        # hostile lisible, ciblée pendant le combat ou dans la minute qui le précède.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _TARGET = { name = 'Loup des Tarides', hostile = true }")
        g._FIRE("PLAYER_TARGET_CHANGED")
        # Reciblé en combat : nom illisible, on garde le loup.
        lua.execute("_TARGET = { name = _SECRET, hostile = true }")
        g._FIRE("PLAYER_REGEN_DISABLED")
        g._ADVANCE(90)  # long combat
        lua.execute("_TARGET = nil")  # le client vide la cible à la mort
        g._DIE()
        g._ADVANCE(1)
        deaths = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        assert len(deaths) == 1 and "\tLoup des Tarides\t" in deaths[0]
        assert g._NS.DeathSource() == "tueur d'après mémoire (récap absent), joueur non d'après mémoire"
        # Un souvenir trop vieux, sans combat entre-temps, ne compte pas ; une cible amicale n'est jamais retenue.
        lua.execute("_ADDON_SENT = {}; _TARGET = { name = 'Kobold', hostile = true }")
        g._FIRE("PLAYER_TARGET_CHANGED")
        lua.execute("_TARGET = nil")
        g._ADVANCE(61)
        lua.execute("_TARGET = { name = 'Jaina', hostile = false }")
        g._FIRE("PLAYER_TARGET_CHANGED")
        lua.execute("_TARGET = nil")
        g._DIE()
        g._ADVANCE(1)
        deaths = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        assert len(deaths) == 1 and "\tquelque chose\t" in deaths[0]
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_death_recap_names_the_killing_blow_or_the_environment(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("""
          _GUILD = true
          _RECAPS = {
            [1] = { { sourceName = 'Ragnaros', amount = 3000 }, { sourceName = 'Majordome Executus', amount = 9000 } },
            [2] = { { sourceName = 'Ragnaros' }, { environmentalDamageType = 'Falling', amount = 500 } },
          }
          C_DeathInfo = { GetDeathRecapEvents = function(id) return _RECAPS[id] end }
          _TARGET = { name = 'Sanglier des Tarides', hostile = true }
        """)
        g._DIE()  # première mort de la session : récap n° 1, qui prime sur la cible
        g._ADVANCE(1)
        g._DIE()  # deuxième : une chute
        g._ADVANCE(1)
        deaths = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        assert "\tMajordome Executus\t" in deaths[0] and "\tune chute\t" in deaths[1]
        events = g._NS.char.events
        assert events[1].killer == "Majordome Executus" and events[1].env is None
        assert events[2].env == "Falling" and events[2].killer is None
        assert g._NS.DeathSource() == "tueur d'après récap (récap présent), joueur sans objet"  # une chute
        assert g._NS.char.counters.deaths == 2

    def test_collector_errors_are_listed_by_slash_command_and_recalled_at_login(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        g.SlashCmdList.WOWFOREVERGUILDE("erreurs")
        assert any("Aucune erreur" in m for m in list(g._CHAT.values()))
        # Un collecteur qui plante : l'erreur est gardée, listée, et rappelée à la prochaine connexion.
        g._NS.Safe("pve.onEvent", lua.eval("function() error('PvE.lua:63: attempt to index nil') end"))
        g.SlashCmdList.WOWFOREVERGUILDE("erreurs")
        chat = list(g._CHAT.values())
        assert any("1 erreur(s) enregistrée(s)" in m for m in chat)
        assert any("pve.onEvent" in m and "attempt to index nil" in m for m in chat)
        lua.execute("_CHAT = {}")
        g._FIRE("PLAYER_LOGIN")
        assert any("1 erreur(s)" in m and "/mf erreurs" in m for m in list(g._CHAT.values()))

    def test_protected_call_refused_by_the_game_is_recorded_and_exported(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_NS.Risky('RequestRaidInfo', function() end)")
        g._FIRE("ADDON_ACTION_FORBIDDEN", "WoWForeverGuilde", "JoinChannelByName()")
        g._FIRE("ADDON_ACTION_BLOCKED", "AutreAddon", "CastSpellByName()")  # pas le nôtre : ignoré
        assert any("Appel refusé" in m and "JoinChannelByName()" in m for m in list(g._CHAT.values()))
        errors = list(g.WoWForeverGuildeDB.errors.values())
        assert len(errors) == 1 and errors[0].where == "protected"
        expected = "ADDON_ACTION_FORBIDDEN : JoinChannelByName() (dernier appel sensible : RequestRaidInfo, il y a 0 s)"
        assert errors[0].error == expected
        payload = decode_export(logout_code(lua))
        assert payload["errors"][0]["error"] == expected

    def test_midnight_rollover_splits_days_in_memory(self):
        lua = boot()
        g = lua.globals()
        lua.execute("_CLOCK.now = os.time({year=2026, month=12, day=21, hour=22, min=0})")
        login(lua)
        g._DIE()
        day1 = g.date("%Y-%m-%d")
        g._ADVANCE(3 * 3600)  # 01:00 le lendemain : le ticker a tourné
        day2 = g.date("%Y-%m-%d")
        assert day1 != day2
        g._DIE()
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert char.journal[day1].deaths == 1 and char.counters.deaths == 2
        g._FIRE("PLAYER_LOGOUT")
        assert char.journal[day2].deaths == 2

    def test_one_window_with_a_tab_per_screen(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        mf = g.SlashCmdList.WOWFOREVERGUILDE
        settings = g.WoWForeverGuildeDB.settings

        def tab(label):
            (button,) = [
                f
                for f in list(g._FRAMES.values())
                if f.kind == "Button" and f.scripts.OnClick and getattr(f.text, "text", None) == label
            ]
            return button

        # /mf : la fenêtre, sur son premier onglet, l'historique ; un panneau n'existe qu'une fois ouvert.
        mf("")
        window = g.WoWForeverGuildeFrame
        assert window.shown is True and g.WoWForeverGuildeHistory.shown is True
        assert g.WoWForeverGuildeWanted is None and g.WoWForeverGuildeRoster is None
        assert window.version.text == "v" + toc_version()
        # /mf wanted change d'onglet dans la même fenêtre ; redit, il la ferme ; /mf la rouvre sur l'historique.
        mf("wanted")
        assert window.shown is True and g.WoWForeverGuildeWanted.shown is True
        assert g.WoWForeverGuildeHistory.shown is False
        assert g._NS.UI.Shown("wanted") is True and g._NS.UI.Shown("history") is False
        mf("wanted")
        assert window.shown is False and g._NS.UI.Shown("wanted") is False
        mf("")
        assert window.shown is True and g.WoWForeverGuildeHistory.shown is True
        assert g.WoWForeverGuildeWanted.shown is False
        mf("qui")
        assert g.WoWForeverGuildeRoster.shown is True and g.WoWForeverGuildeHistory.shown is False
        # Les onglets se cliquent. Collecte : personnages du compte et état de la collecte.
        collect = tab("Collecte")
        collect.scripts.OnClick(collect)
        panel = g.WoWForeverGuildeCollect
        assert panel.shown is True and g.WoWForeverGuildeWanted.shown is False
        assert panel.status.shown is True and "Thrall" in panel.status.charLines[1].text
        # L'export est une vue de cet onglet : /mf export (ou le bouton) montre le code, régénéré à chaque fois ;
        # « Retour » ou rouvrir l'onglet revient à l'état.
        assert g.WoWForeverGuildeExport is None
        mf("export")
        export = g.WoWForeverGuildeExport
        assert panel.shown is True and export.shown is True and panel.status.shown is False
        assert decode_export(export.box.text)["characters"][0]["name"] == "Thrall"
        mf("collecte")
        assert window.shown is False  # redite sur son onglet, la commande ferme
        mf("collecte")
        assert panel.status.shown is True and export.shown is False
        panel.status.exportButton.scripts.OnClick(panel.status.exportButton)
        assert export.shown is True and panel.status.shown is False
        # Sept onglets et les deux outils déplacés dans Réglages.
        labels = ("Historique", "Guilde", "Métiers", "Wanted", "Primes", "Collecte", "Réglages")
        assert len(list(window.tabs.keys())) == len(labels) and all(tab(label) for label in labels)
        assert not window.sections.shown
        tab("Réglages").scripts.OnClick()
        assert window.sections.shown and window.tabs.settings.fresh
        window.sections.buttons.diag.scripts.OnClick()
        assert g._NS.UI.Shown("diag") and window.sections.shown
        window.sections.buttons.news.scripts.OnClick()
        assert g._NS.UI.Shown("news") and not window.tabs.settings.fresh
        tab("Historique").scripts.OnClick()
        assert not window.sections.shown
        g._ADVANCE(121)
        window.scripts.OnUpdate(window, 1)
        assert "2 min" in window.session.text
        assert "sans sauvegarde" in window.session.text
        # « Sauvegarder » : le jeu refuse ReloadUI() à un addon. La souris sur le bouton pose dessus le bouton
        # sécurisé qui lance /reload ; en combat il ne peut pas se poser, et le clic dit de taper /reload.
        window.save.scripts.OnEnter(window.save)
        cover = g.WoWForeverGuildeReload
        assert cover.shown and cover.attributes.type == "macro" and cover.attributes.macrotext == "/reload"
        cover.scripts.OnLeave(cover)
        assert not cover.shown
        g._COMBAT = True
        window.save.scripts.OnEnter(window.save)
        assert not cover.shown
        window.save.scripts.OnClick(window.save)
        assert "/reload" in g._CHAT[len(g._CHAT)] and g._RELOADED is None
        g._COMBAT = None
        # La fenêtre lâchée ailleurs retient sa place.
        lua.execute('WoWForeverGuildeFrame.point = { "TOPLEFT", UIParent, "TOPLEFT", 40, -60 }')
        window.scripts.OnDragStop(window)
        assert list(settings.windowPoint.values()) == ["TOPLEFT", "TOPLEFT", 40, -60]
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_level_up_is_announced_by_guild_addon_message_and_shown_as_toast_to_the_others(self):
        lua = boot()
        g = lua.globals()
        lua.execute("_PLAYER.level = 23")
        login(lua)
        # Sans guilde : rien ne part, mais mon popup s'affiche chez moi, sans son (le jeu joue déjà le sien)
        # et sans ligne d'historique (c'est l'écho qui la note).
        g._FIRE("PLAYER_LEVEL_UP", 24)
        assert addon_sent(g) == []
        toast = g.WoWForeverGuildeDeath
        assert toast.shown is True and "Montée de niveau" in toast.header.text
        assert "Thrall Fils-de-Durotan|r" in toast.text.text and "24" in toast.text.text
        assert toast.footer.text == "Chaman · Forêt d'Elwynn"
        assert list(g._SOUNDS.values()) == [] and list(g._SOUND_FILES.values()) == []
        assert list(g._NS.UI.HistoryLines().values()) == []
        g._ADVANCE(60)
        lua.execute("_GUILD = true")
        # Le niveau annoncé est celui de l'événement (le client répond encore 24 à UnitLevel).
        g._FIRE("PLAYER_LEVEL_UP", 25)
        (sent,) = addon_sent(g)
        assert (sent.prefix, sent.kind) == ("WFG", "GUILD")
        assert sent.text.startswith(
            "N\t1\tPlayer-1-000ABC01\tThrall\tFils-de-Durotan\tSHAMAN\t25\tForêt d'Elwynn\t"
        )
        # Mon popup est déjà là, avec la phrase que les autres verront ; mon propre écho n'en ajoute pas, il
        # note une ligne d'historique.
        assert toast.shown is True and toast.text.text == g._NS.Levels.Phrase(g._NS.Levels.Parse(sent.text))
        g._ADVANCE(60)
        toast.shown = False
        g._FIRE("CHAT_MSG_ADDON", "WFG", sent.text, "GUILD", "Thrall-Forever")
        assert toast.shown is False and list(g._SOUNDS.values()) == []
        (mine,) = g._NS.UI.HistoryLines().values()
        assert (
            mine.kind == "level" and "|cff0070ddThrall Fils-de-Durotan|r" in mine.text and "25" in mine.text
        )
        assert mine.sub.endswith("Montée de niveau · Chaman · Forêt d'Elwynn")
        # Un autre membre : popup bleu, sans son, nom à la couleur de sa classe, la même phrase chez tous.
        line = "N\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t42\tStrangleronce\t1700000000"
        receive(lua, line)
        toast = g.WoWForeverGuildeDeath
        assert toast.shown is True and "Montée de niveau" in toast.header.text
        assert "Jaina Portvaillant|r" in toast.text.text and "42" in toast.text.text
        assert toast.footer.text == "Mage · Strangleronce"
        assert list(g._SOUNDS.values()) == [888] and list(g._SOUND_FILES.values()) == []
        assert toast.text.text == g._NS.Levels.Phrase(g._NS.Levels.Parse(line))
        assert len(list(g._NS.UI.HistoryLines().values())) == 2
        # Chuchoté par n'importe qui, ou illisible : ignoré.
        toast.shown = False
        g._FIRE("CHAT_MSG_ADDON", "WFG", line.replace("\t42\t", "\t43\t"), "WHISPER", "Inconnu-Forever")
        receive(
            lua, "N\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\tbeaucoup\tStrangleronce\t1700000000"
        )
        assert toast.shown is False and len(list(g._NS.UI.HistoryLines().values())) == 2
        # Popup décoché : la montée est quand même notée dans l'historique.
        lua.execute("WoWForeverGuildeDB.settings.showLevels = false")
        g._ADVANCE(60)
        receive(lua, line.replace("\t42\t", "\t43\t"))
        assert toast.shown is False and len(list(g._NS.UI.HistoryLines().values())) == 3
        # /mf niveau : le popup chez soi, rien d'envoyé ni de noté.
        g.SlashCmdList.WOWFOREVERGUILDE("niveau 30")
        assert (
            toast.shown is True and "Thrall Fils-de-Durotan|r" in toast.text.text and "30" in toast.text.text
        )
        assert len(wanted_sent(g, "N")) == 1 and len(list(g._NS.UI.HistoryLines().values())) == 3
        assert list(g._SOUNDS.values()) == [888, 888]
        # Niveau 60 : la voix du dossier Sounds à la place du son de niveau ; fichier absent, le son de niveau.
        lua.execute("WoWForeverGuildeDB.settings.showLevels = true")
        receive(lua, line.replace("\t42\t", "\t60\t"))
        assert list(g._SOUND_FILES.values())[-1].endswith("Sounds\\niveau-60.mp3")
        newest = list(g._NS.UI.HistoryLines().values())[0]  # le popup attend son tour derrière /mf niveau
        assert newest.text.endswith("Jaina Portvaillant|r te rickroll en passant level 60, GG !")
        assert list(g._SOUNDS.values()) == [888, 888]
        lua.execute("_SOUND_FILES_PRESENT = false")
        receive(lua, line.replace("\t42\t", "\t60\t").replace("JAI", "UTH"))
        assert list(g._SOUNDS.values()) == [888, 888, 888]
        # Mon propre niveau 60 : la voix chez moi aussi ; son décoché, plus rien.
        files = len(list(g._SOUND_FILES.values()))
        g._FIRE("PLAYER_LEVEL_UP", 60)
        assert len(list(g._SOUND_FILES.values())) == files + 1
        lua.execute("WoWForeverGuildeDB.settings.soundLevels = false")
        g._FIRE("PLAYER_LEVEL_UP", 60)
        receive(lua, line.replace("\t42\t", "\t44\t"))
        assert len(list(g._SOUND_FILES.values())) == files + 1 and len(list(g._SOUNDS.values())) == 3
        # Annonce coupée → rien n'est envoyé.
        lua.execute("WoWForeverGuildeDB.settings.announceLevels = false")
        g._FIRE("PLAYER_LEVEL_UP", 26)
        assert len(wanted_sent(g, "N")) == 3
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_level_60_plays_an_animation_and_a_bigger_phrase(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        line = "N\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t59\tStrangleronce\t1700000000"
        receive(lua, line)
        toast = g.WoWForeverGuildeDeath
        assert toast.shown is True and toast.text.font[2] == 19 and g.WoWForeverGuildeLevelMax is None
        # Niveau 60 : la phrase en plus gros, l'animation au centre, en fondu, qui se cache après 10 s.
        g._ADVANCE(60)
        receive(lua, line.replace("\t59\t", "\t60\t"))
        anim = g.WoWForeverGuildeLevelMax
        assert toast.mode == "feat" and toast.text.font[2] == pytest.approx(24)
        assert anim.shown is True and anim.alpha == 0 and anim.tex.texture.endswith("\\Rickroll")
        anim.scripts.OnUpdate(anim, 1)
        assert anim.alpha == pytest.approx(0.275)
        anim.scripts.OnUpdate(anim, 4)
        assert anim.alpha == pytest.approx(0.55)
        anim.scripts.OnUpdate(anim, 4.25)
        assert anim.shown is True and anim.alpha == pytest.approx(0.275)
        anim.scripts.OnUpdate(anim, 1)
        assert anim.shown is False
        # Le popup suivant retrouve sa taille ; mon propre niveau 60 rejoue l'animation chez moi.
        g._ADVANCE(60)
        receive(lua, line.replace("\t59\t", "\t44\t"))
        assert toast.text.font[2] == 19 and anim.shown is False
        g._FIRE("PLAYER_LEVEL_UP", 60)
        assert anim.shown is True
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_collect_scrolls_all_characters_and_opens_the_individual_export_setting(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("""
            for i = 1, 14 do
              local entry = _NS.Store.Character("Alt" .. i)
              entry.name, entry.class, entry.level = "Personnage supplémentaire " .. i, "MAGE", 50
            end
        """)
        g.SlashCmdList.WOWFOREVERGUILDE("collecte")
        status = g.WoWForeverGuildeCollect.status
        assert len(status.charLines) == 15 and status.characters.height == 15 * 38
        assert "Ouvre" in status.action.text
        assert "Inclus" in status.included.text
        status.included.scripts.OnClick()
        panel = g.WoWForeverGuildeSettings
        assert panel.groups.data.shown
        panel.checks.send.checked = False
        panel.checks.send.scripts.OnClick(panel.checks.send)
        g.SlashCmdList.WOWFOREVERGUILDE("collecte")
        assert "Exclu" in status.included.text
        assert not list(g.WoWForeverGuildeDB.errors.values())

    def test_settings_tab_groups_every_checkbox(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        settings = g.WoWForeverGuildeDB.settings
        g.SlashCmdList.WOWFOREVERGUILDE("reglages")
        panel = g.WoWForeverGuildeSettings
        assert panel.shown is True
        checks = dict(panel.checks)
        assert sorted(checks) == sorted(
            [
                "sharePosition", "minimapDots", "minimapButton", "gankAlerts",
                "showDeaths", "showKills", "soundDeaths", "announceDeaths", "wantedAlerts",
                "bountyPlates", "bountyAlerts", "showLevels", "soundLevels", "announceLevels", "showStreaks", "soundStreaks",
                "send", "sharePlaytime", "shareTrades", "reloadReminder", "scanReload",
            ]
        )  # fmt: skip

        def click(key, on):
            checks[key].checked = on
            checks[key].scripts.OnClick(checks[key])

        # Une case écrit son réglage ; celles qui ont un effet immédiat passent par leur fonction.
        click("soundDeaths", False)
        click("sharePlaytime", True)
        assert (settings.soundDeaths, settings.sharePlaytime) == (False, True)
        click("sharePosition", False)
        assert settings.sharePosition is False
        click("wantedAlerts", False)
        assert settings.wantedAlerts is False
        # Le rappel de sauvegarde se recoche ici (le dialogue ne savait que le couper).
        g._NS.UI.Dialogs.WFG_RELOAD.OnAlt()
        assert settings.reloadReminder is False
        click("reloadReminder", True)
        assert settings.reloadReminder is True
        # « Envoyer ce personnage » vaut pour le personnage connecté seulement.
        guid = g._NS.char.guid
        click("send", False)
        assert settings.excluded[guid] is True and checks["send"].get() is False
        click("send", True)
        assert settings.excluded[guid] is None and checks["send"].get() is True
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_settings_preserve_old_popup_preference_and_split_display_sound_and_sending(self):
        lua = boot()
        g = lua.globals()
        g.WoWForeverGuildeDB = lua.table(settings=lua.table(showDeaths=False))
        login(lua)
        g.SlashCmdList.WOWFOREVERGUILDE("reglages")
        choices = g.WoWForeverGuildeFrame.sections.buttons
        panel = g.WoWForeverGuildeSettings
        choices.alerts.scripts.OnClick()
        assert panel.groups.display.shown and not panel.groups.data.shown
        assert panel.checks.showKills.checked is False
        panel.checks.showKills.checked = True
        panel.checks.showKills.scripts.OnClick(panel.checks.showKills)
        assert g.WoWForeverGuildeDB.settings.showDeaths is False
        assert g.WoWForeverGuildeDB.settings.showKills is True
        panel.modes.sounds.scripts.OnClick()
        assert panel.groups.sounds.shown and not panel.groups.display.shown
        panel.modes.announce.scripts.OnClick()
        assert panel.groups.announce.shown and not panel.groups.sounds.shown
        choices.data.scripts.OnClick()
        assert panel.groups.data.shown and not panel.modes.announce.shown
        g._NS.Store.Init()
        assert g.WoWForeverGuildeDB.settings.showKills is True
        assert not list(g.WoWForeverGuildeDB.errors.values())

    def test_news_tab_shows_release_notes_and_flags_the_unread_ones(self):
        def news_button(g):
            return g.WoWForeverGuildeFrame.sections.buttons.news

        # Chaque version du code a ses notes : sans elles, rien ne serait annoncé à la mise à jour.
        lua = boot()
        g = lua.globals()
        login(lua)
        assert g._NS.UI.NewsUnseen() == toc_version()
        notes = [dict(entry) for entry in g._NS.CHANGELOG.values()]
        assert all(entry["version"] and len(list(entry["notes"].values())) >= 1 for entry in notes)
        versions = [entry["version"] for entry in notes]
        assert all(
            g._NS.VersionNewer(a, b) for a, b in zip(versions, versions[1:], strict=False)
        )  # la plus récente d'abord

        # En 0.6.13, jamais rien lu : une ligne à la connexion, l'onglet en vert, les notes de la 0.6.13 et d'avant.
        lua = boot()
        g = lua.globals()
        g._NS.VERSION = "0.6.13"
        login(lua)
        assert any("Version 0.6.13 : ce qui change" in m for m in list(g._CHAT.values()))
        mf = g.SlashCmdList.WOWFOREVERGUILDE
        mf("qui")
        assert news_button(g).fresh is True
        mf("nouveautes")
        text = g.WoWForeverGuildeNews.text.text
        assert "0.6.13|r  |cff5ad15anouveau|r" in text and "Popups relus" in text and "0.6.12" in text
        assert (
            "0.7.0" not in text and text.count("nouveau|r") == 1
        )  # ni une version à venir, ni tout l'historique
        # Lues : plus rien à signaler, ni sur l'onglet ni au prochain passage.
        assert g.WoWForeverGuildeDB.settings.changelogSeen == "0.6.13" and g._NS.UI.NewsUnseen() is None
        mf("qui")
        assert news_button(g).fresh is False
        mf("nouveautes")
        assert "nouveau|r" not in g.WoWForeverGuildeNews.text.text

        # Après la mise à jour en 0.7.0 : ses notes apparaissent, seules marquées nouvelles.
        lua = boot()
        g = lua.globals()
        g._NS.VERSION = "0.7.0"
        g.WoWForeverGuildeDB = lua.table(settings=lua.table(changelogSeen="0.6.13"))
        login(lua)
        assert any("Version 0.7.0 : ce qui change" in m for m in list(g._CHAT.values()))
        g.SlashCmdList.WOWFOREVERGUILDE("nouveautes")
        text = g.WoWForeverGuildeNews.text.text
        assert text.startswith("|cffffd1000.7.0|r  |cff5ad15anouveau|r") and text.count("nouveau|r") == 1
        assert "Une seule fenêtre /mf" in text and "0.6.13|r\n" in text
        # Relancé sans rien de neuf : silence.
        lua2 = boot()
        g2 = lua2.globals()
        g2._NS.VERSION = "0.7.0"
        g2.WoWForeverGuildeDB = lua2.table(settings=lua2.table(changelogSeen="0.7.0"))
        login(lua2)
        assert not any("ce qui change" in m for m in list(g2._CHAT.values()))
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_diagnostic_tab_gives_a_report_to_copy(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        chat_before = len(list(g._CHAT.values()))
        g.SlashCmdList.WOWFOREVERGUILDE("diag")
        panel = g.WoWForeverGuildeDiag
        report = panel.box.text
        # Le rapport : version du code et .toc lu par le jeu, les lignes de /mf api, puis les erreurs.
        assert panel.shown is True and report.startswith(
            f"Manuel Feralas {toc_version()} · .toc chargé par le jeu : "
        )
        assert "lecture · talents" in report and "popups · " in report and "Aucune erreur" in report
        # Ouvrir l'onglet n'écrit rien dans le chat et ne note rien : c'est le bouton qui envoie au site.
        assert len(list(g._CHAT.values())) == chat_before and list(g.WoWForeverGuildeDB.errors.values()) == []
        panel.send.scripts.OnClick(panel.send)
        assert any("Diagnostic noté" in m for m in list(g._CHAT.values()))
        # Le diagnostic est un relevé, pas une erreur : il ne compte pas dans « N erreur(s) ».
        (noted,) = [dict(e) for e in g.WoWForeverGuildeDB.reports.values()]
        assert noted["where"] == "diagnostic" and "lecture · talents" in noted["error"]
        assert list(g.WoWForeverGuildeDB.errors.values()) == []
        panel.refresh.scripts.OnClick(panel.refresh)
        assert "Aucune erreur" in panel.box.text
        # « Relire » reprend l'état du moment : une erreur notée y figure ; la zone est en lecture seule.
        g._NS.Store.LogError("essai", "boum")
        panel.refresh.scripts.OnClick(panel.refresh)
        assert "1 erreur(s) enregistrée(s)" in panel.box.text and "essai · boum" in panel.box.text
        report = panel.box.text
        panel.box.text = "effacé par mégarde"
        panel.box.scripts.OnTextChanged(panel.box, True)
        assert panel.box.text == report
        # La trace se lance d'ici aussi.
        panel.trace.scripts.OnClick(panel.trace)
        assert g._NS.traceUntil > g._CLOCK.now and any(
            "Trace des messages" in m for m in list(g._CHAT.values())
        )

    def test_minimap_button_opens_the_window_and_can_be_moved_or_hidden(self):
        # Sans minimap sur ce client : pas de bouton, pas d'erreur.
        lua = boot()
        g = lua.globals()
        login(lua)
        assert g.WoWForeverGuildeMinimapButton is None and list(g.WoWForeverGuildeDB.errors.values()) == []

        lua = boot()
        g = lua.globals()
        lua.execute("""
          Minimap = CreateFrame("Frame", "Minimap")
          function Minimap:GetWidth() return 140 end
          function Minimap:GetCenter() return 500, 400 end
          function Minimap:GetEffectiveScale() return 1 end
          function GetCursorPosition() return 500, 500 end  -- juste au-dessus du centre de la minimap
        """)
        login(lua)
        button = g.WoWForeverGuildeMinimapButton
        settings = g.WoWForeverGuildeDB.settings
        assert button.shown is True and settings.minimapButton is True
        assert button.icon.texture == "Interface\\AddOns\\WoWForeverGuilde\\Tabard"
        # Posé à 215° par défaut, au bord de la minimap (rayon 76).
        x, y = button.point[4], button.point[5]
        assert (button.point[1], round(x), round(y)) == ("CENTER", -62, -44)
        # Clic : la fenêtre ; clic droit : les réglages.
        button.scripts.OnClick(button, "LeftButton")
        assert g.WoWForeverGuildeFrame.shown is True
        button.scripts.OnClick(button, "LeftButton")
        assert g.WoWForeverGuildeFrame.shown is False
        button.scripts.OnClick(button, "RightButton")
        assert g.WoWForeverGuildeFrame.shown is True and g.WoWForeverGuildeSettings.shown is True
        # Survol : le nom, le mode d'emploi, et les nouveautés tant qu'elles ne sont pas lues.
        button.scripts.OnEnter(button)
        lines = list(g.GameTooltip.lines.values())
        assert "Manuel Feralas" in lines[0] and "glisser" in lines[1] and "ce qui change" in lines[2]
        # Glissé : il suit le curseur autour de la minimap, l'angle est retenu.
        button.scripts.OnDragStart(button)
        button.scripts.OnUpdate(button)
        button.scripts.OnDragStop(button)
        assert round(settings.minimapButtonAngle) == 90 and button.scripts.OnUpdate is None
        assert (round(button.point[4]), round(button.point[5])) == (0, 76)
        # La case des réglages le retire et le remet, à la même place.
        check = g.WoWForeverGuildeSettings.checks.minimapButton
        check.checked = False
        check.scripts.OnClick(check)
        assert button.shown is False and settings.minimapButton is False
        check.checked = True
        check.scripts.OnClick(check)
        assert button.shown is True and round(button.point[5]) == 76
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_window_keeps_its_place_and_opens_on_the_history(self):
        lua = boot()
        g = lua.globals()
        # Un onglet retenu par une version d'avant (la fenêtre rouvrait sur le dernier) ne compte plus.
        lua.execute(
            'WoWForeverGuildeDB = { settings = { windowTab = "wanted", windowPoint = { "TOPLEFT", "TOPLEFT", 40, -60 } } }'
        )
        login(lua)
        g.SlashCmdList.WOWFOREVERGUILDE("")
        window = g.WoWForeverGuildeFrame
        assert window.shown is True and g.WoWForeverGuildeHistory.shown is True
        assert g.WoWForeverGuildeWanted is None
        assert (window.point[1], window.point[3], window.point[4], window.point[5]) == (
            "TOPLEFT",
            "TOPLEFT",
            40,
            -60,
        )
        # Un onglet inconnu : le premier, sans erreur.
        window.shown = False
        g._NS.UI.Open("disparu")
        assert g.WoWForeverGuildeHistory.shown is True
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_history_tab_lists_the_latest_deaths_and_kills_newest_first(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        mf = g.SlashCmdList.WOWFOREVERGUILDE
        mf("")
        panel = g.WoWForeverGuildeHistory
        assert panel.empty.shown is True and list(g._NS.UI.HistoryLines().values()) == []

        def lines():
            return [(e.kind, e.text, e.sub) for e in g._NS.UI.HistoryLines().values()]

        def line(*fields):
            return "\t".join(str(field) for field in fields)

        # Une mort, puis deux minutes après une victoire honorable, puis une prime : la plus récente en haut.
        now = g._CLOCK.now
        receive(
            lua,
            line(
                "D",
                1,
                "Player-1-00000JAI",
                "Jaina",
                "Portvaillant",
                "MAGE",
                60,
                "Sanglier",
                "Durotar",
                "",
                now,
            )
            + "\t0\t\t1411\t0.4000\t0.6000",
        )
        g._ADVANCE(120)
        receive(
            lua,
            line(
                "H",
                1,
                "Player-1-00000UTH",
                "Uther Lumière",
                "PALADIN",
                "Sylvanas",
                g._CLOCK.now,
                "Marais",
                "",
                "",
            ),
            "Uther-Forever",
        )
        g._ADVANCE(60)
        receive(
            lua,
            line(
                "K",
                1,
                "Player-1-00000UTH",
                "Uther Lumière",
                "PALADIN",
                "Vol'jin",
                3,
                1,
                g._CLOCK.now,
                1411,
                "0.1000",
                "0.2000",
                "Durotar",
                "Orgrimmar",
                "SHAMAN",
            ),
            "Uther-Forever",
        )
        history = lines()
        assert [kind for kind, _, _ in history] == ["bounty", "kill", "death"]
        assert (
            "Vol'jin" in history[0][1]
            and history[0][2] == "à l'instant · Prime encaissée · Prime de 3 points · Durotar"
        )
        assert "Sylvanas" in history[1][1] and "Uther Lumière" in history[1][1]
        assert history[1][2] == "il y a 1 min · Victoire honorable · Marais"
        assert (
            "|cff69ccf0Jaina Portvaillant|r" in history[2][1]
            and history[2][2] == "il y a 3 min · Avis de décès · Niveau 60 · Mage · Durotar"
        )
        # L'onglet ouvert suit : trois lignes, celle du haut est la prime, le vide a disparu.
        rows = [
            f for f in g._FRAMES.values() if f.kind == "Button" and f.line is not None and f.sub is not None
        ]
        assert len(rows) == 3 and panel.empty.shown is False
        top = next(r for r in rows if r.line.kind == "bounty")
        assert top.text.text == history[0][1] and top.sub.text == "Wanted · Prime de 3 points · Durotar"
        assert top.age.text == "à l'instant"
        panel.filters.kill.scripts.OnClick()
        assert [r.line.kind for r in rows if r.shown] == ["kill"]
        panel.filters.level.scripts.OnClick()
        assert panel.empty.shown and not any(r.shown for r in rows)
        panel.filters.all.scripts.OnClick()
        assert all(r.shown for r in rows) and not panel.empty.shown

        # Un coéquipier s'ajoute au kill : l'entrée est corrigée, pas doublée.
        g._ADVANCE(60)
        t = g._CLOCK.now
        receive(
            lua,
            line("H", 1, "Player-1-00000UTH", "Uther Lumière", "PALADIN", "Rexxar", t, "Durotar", "", ""),
            "Uther-Forever",
        )
        receive(
            lua,
            line(
                "H", 1, "Player-1-00000JAI", "Jaina Portvaillant", "MAGE", "Rexxar", t + 1, "Durotar", "", ""
            ),
        )
        history = lines()
        assert len(history) == 4 and history[0][0] == "kill"
        assert "Jaina Portvaillant|r et |cffffffffUther Lumière|r" in history[0][1]

        # Popups coupés : les morts et les kills sont notés quand même.
        g.WoWForeverGuildeDeath.shown = False
        g.WoWForeverGuildeDB.settings.showDeaths = False
        g.WoWForeverGuildeDB.settings.showKills = False
        g._ADVANCE(120)
        receive(
            lua,
            line(
                "D",
                1,
                "Player-1-00000UTH",
                "Uther",
                "Lumière",
                "PALADIN",
                58,
                "une chute",
                "Marais",
                "",
                g._CLOCK.now,
            )
            + "\t0\t\t1411\t0.4000\t0.6000",
            "Uther-Forever",
        )
        receive(
            lua,
            line(
                "H",
                1,
                "Player-1-00000JAI",
                "Jaina Portvaillant",
                "MAGE",
                "Nazgrel",
                g._CLOCK.now,
                "Durotar",
                "",
                "SHAMAN",
            ),
        )
        history = lines()
        assert g.WoWForeverGuildeDeath.shown is False and len(history) == 6
        assert [kind for kind, _, _ in history[:2]] == ["kill", "death"] and "une chute" in history[1][
            1
        ].lower()

        # L'historique survit à la session (il est dans la base) et ne garde que les cent derniers.
        stored = g.WoWForeverGuildeDB.history
        assert len(list(stored.values())) == 6 and stored[1].kind == "death" and stored[6].kind == "kill"
        for i in range(120):
            g._NS.UI.Remember("death", None, f"mort {i}", "")
        stored = list(g.WoWForeverGuildeDB.history.values())
        assert len(stored) == 100 and stored[-1].text == "mort 119" and stored[0].text == "mort 20"
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_reload_reminder_after_three_hours_in_calm(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        g._ADVANCE(2 * 3600)
        assert popup(g) is None
        g._ADVANCE(3600 + 60)
        assert popup(g).which == "WFG_RELOAD" and "3 h" in popup(g).message
        dismiss(g)
        g._ADVANCE(3600)
        assert popup(g) is None  # une seule fois par session

    def test_reload_is_offered_when_a_full_auction_house_scan_ends(self):
        lua = boot()
        g = lua.globals()
        # Auctionator : son bus d'événements tel que sa version 309 l'expose ; NaowhForever : sa table de prix.
        lua.execute("""
          Auctionator = {
            FullScan = { Events = { ScanComplete = "get_all_scan_complete" } },
            IncrementalScan = { Events = { ScanComplete = "full_incremental_scan_complete" } },
            EventBus = { listeners = {} },
          }
          function Auctionator.EventBus:Register(listener, events)
            for _, event in ipairs(events) do self.listeners[event] = listener end
            return self
          end
          function Auctionator.EventBus:Fire(event, ...)
            if self.listeners[event] then self.listeners[event]:ReceiveEvent(event, ...) end
          end
          NaowhForeverDB = {
            profiles = { Default = { ahPrices = true } },
            account = { ahPrices = { ["Forever-Alliance"] = { time = 1000, prices = {} } } },
          }
        """)
        login(lua)
        house = g.NaowhForeverDB.account.ahPrices["Forever-Alliance"]
        scan_ends = lambda: g.Auctionator.EventBus.Fire(g.Auctionator.EventBus, "get_all_scan_complete")  # noqa: E731

        # Hôtel des ventes ouvert, rien de neuf : pas de question. Le scan déjà dans la table ne compte pas.
        g._FIRE("AUCTION_HOUSE_SHOW")
        g._ADVANCE(6)
        assert popup(g) is None
        # NaowhForever finit un scan : l'heure de sa table avance.
        house.time = 2000
        g._ADVANCE(2)
        assert popup(g).which == "WFG_SCAN_RELOAD" and "NaowhForever" in popup(g).message
        assert "site" in popup(g).message
        dismiss(g)
        g._ADVANCE(10)
        assert popup(g) is None  # une fois par scan
        # Auctionator finit un scan complet.
        scan_ends()
        assert popup(g).which == "WFG_SCAN_RELOAD" and "Auctionator" in popup(g).message
        dismiss(g)
        # Son scan page par page (le bouton de scan d'un client à hôtel des ventes moderne) aussi.
        g.Auctionator.EventBus.Fire(g.Auctionator.EventBus, "full_incremental_scan_complete")
        assert popup(g).which == "WFG_SCAN_RELOAD" and "Auctionator" in popup(g).message
        dismiss(g)
        # En combat, la question attend la fin du combat.
        g._COMBAT = True
        scan_ends()
        assert popup(g) is None
        g._COMBAT = None
        g._FIRE("PLAYER_REGEN_ENABLED")
        assert popup(g).which == "WFG_SCAN_RELOAD"
        dismiss(g)
        # Hôtel des ventes fermé : la table n'est plus lue ; à la réouverture, ce scan est déjà connu.
        g._FIRE("AUCTION_HOUSE_CLOSED")
        house.time = 3000
        g._ADVANCE(6)
        g._FIRE("AUCTION_HOUSE_SHOW")
        g._ADVANCE(6)
        assert popup(g) is None
        # « Ne plus demander » coupe le réglage.
        g._NS.UI.Dialogs.WFG_SCAN_RELOAD.OnAlt()
        assert g.WoWForeverGuildeDB.settings.scanReload is False
        scan_ends()
        house.time = 4000
        g._ADVANCE(2)
        assert popup(g) is None
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_dialogs_are_the_addon_own_window_never_the_game_static_popups(self):
        # Vu en jeu : ADDON_ACTION_BLOCKED sur CancelLogout(). Un addon qui affiche un StaticPopup du jeu le
        # contamine ; l'addon a donc sa propre fenêtre, et ne touche plus à celles du jeu.
        lua = boot()
        g = lua.globals()
        lua.execute("StaticPopup_Show = function() _STATIC_POPUP_USED = true end")
        login(lua)
        ui = g._NS.UI
        assert len(list(g.StaticPopupDialogs.keys())) == 0
        ui.SuggestReload(3 * 3600)
        frame = popup(g)
        assert frame.which == "WFG_RELOAD" and "3 h" in frame.message
        labels = [b.text for b in frame.buttons.values() if b.shown]
        assert len(labels) == 3
        # Une seconde question attend son tour ; la même question n'est pas empilée deux fois.
        ui.SuggestUpgrade("9.9.9")
        ui.SuggestUpgrade("9.9.9")
        ui.SuggestReload(3 * 3600)
        assert popup(g).which == "WFG_RELOAD"
        # Troisième bouton : « ne plus demander ». Le dialogue se ferme, le suivant arrive, avec ses deux boutons.
        frame.buttons[3].scripts.OnClick(frame.buttons[3])
        assert g.WoWForeverGuildeDB.settings.reloadReminder is False
        assert popup(g).which == "WFG_UPGRADE" and "9.9.9" in popup(g).message
        assert len([b for b in frame.buttons.values() if b.shown]) == 2
        # Deuxième bouton : plus tard. Rien ne se passe, plus rien n'attend.
        frame.buttons[2].scripts.OnClick(frame.buttons[2])
        assert popup(g) is None and g._RELOADED is None
        # Premier bouton d'un dialogue de rechargement : le bouton sécurisé le recouvre, et note la tentative
        # juste avant que le jeu recharge, une seule fois (le clic passe à l'appui et au relâchement).
        ui.SuggestUpgrade("9.9.9")
        frame.buttons[1].scripts.OnEnter(frame.buttons[1])
        cover = g.WoWForeverGuildeReload
        assert cover.shown and cover.attributes.macrotext == "/reload"
        cover.scripts.PreClick(cover)
        cover.scripts.PreClick(cover)
        tried = g.WoWForeverGuildeDB.upgradeTried
        assert tried.version == "9.9.9" and tried.n == 1 and g._RELOADED is None
        # Le combat commence : le bouton sécurisé se retire, et le clic sur le bouton nu laisse le dialogue.
        cover.scripts.OnEvent(cover, "PLAYER_REGEN_DISABLED")
        assert not cover.shown
        frame.buttons[1].scripts.OnClick(frame.buttons[1])
        assert popup(g).which == "WFG_UPGRADE" and "/reload" in g._CHAT[len(g._CHAT)]
        dismiss(g)
        # Sur une autre question, le premier bouton ne recharge pas.
        ui.ShowDialog("WFG_TRANSFER", "?", lua.table())
        frame.buttons[1].scripts.OnEnter(frame.buttons[1])
        assert not cover.shown
        dismiss(g)
        assert g._STATIC_POPUP_USED is None
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_transfer_detection_merges_counters(self):
        lua = boot()
        g = lua.globals()
        lua.execute("""
          WoWForeverGuildeDB = { version = 1, characters = { ["Player-1-OLD"] = { guid = "Player-1-OLD", name = "Thrall", class = "SHAMAN", race = "Orc", level = 58,
            counters = { deaths = 9, kills = 4 }, mobs = { ["299"] = { n = 4, name = "Loup", first = 1, last = 2 } }, journal = {}, events = {}, previous_guids = {}, created_at = 1, updated_at = 2, counting_since = 1 } } }
        """)
        login(lua)
        assert popup(g).which == "WFG_TRANSFER" and "Thrall (Chaman, niveau 58)" in popup(g).message
        ns = g._NS
        ns.char.mobs["299"] = lua.table(n=1, name="Loup", first=5, last=6)
        ns.Store.Merge(ns.char, g.WoWForeverGuildeDB.characters["Player-1-OLD"])
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert char.counters.deaths == 9 and char.previous_guids[1] == "Player-1-OLD"
        assert (char.mobs["299"].n, char.mobs["299"].first, char.mobs["299"].last) == (5, 1, 6)
        assert g.WoWForeverGuildeDB.characters["Player-1-OLD"] is None
        assert char.counting_since == 1

    def test_professions_with_gaps_are_all_collected(self):
        # Sans deuxième métier principal ni archéologie : pêche et cuisine restent lues malgré les nil.
        lua = boot()
        lua.execute("""
          _PROFESSIONS[4] = { name = "Pêche", skill = 150, max = 225, line = 356 }
          _PROFESSIONS[5] = { name = "Cuisine", skill = 75, max = 150, line = 185 }
          _PROFESSION_SLOTS = { 1, nil, nil, 4, 5, nil }
        """)
        login(lua)
        payload = decode_export(logout_code(lua))
        (character,) = payload["characters"]
        assert sorted(p["id"] for p in character["professions"]) == [185, 186, 356]
        assert {p["id"]: p["skill"] for p in character["professions"]} == {185: 75, 186: 300, 356: 150}

    def test_talents_are_keyed_by_tree_row_and_column_with_the_classic_api(self):
        lua = boot()
        login(lua)
        payload = decode_export(logout_code(lua))
        (character,) = payload["characters"]
        talents = character["talents"]
        # L'index 1 d'un arbre est en (rangée 1, colonne 1), l'index 2 en (1, 2) dans le simulateur.
        assert talents["api"] == "classic" and talents["tabs"] == [0, 8, 1]
        assert talents["grid"] == {"2-1-1": 5, "2-1-2": 3, "3-1-1": 1}
        assert talents["points"] == {"2-1": 5, "2-2": 3, "3-1": 1}
        assert character["spec_tab"] == 2
        assert lua.globals()._NS.TalentSummary() == "Amélioration 0/8/1"

    def test_talents_fall_back_on_modern_traits_as_ranks_per_spell(self):
        lua = boot()
        lua.execute("GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo = nil, nil, nil, nil")
        lua.execute("_TRAITS = { [16035] = 5, [17364] = 1 }")  # Convection 5/5, Frappe-tempête 1/1
        login(lua)
        payload = decode_export(logout_code(lua))
        (character,) = payload["characters"]
        assert character["talents"] == {"api": "traits", "spells": {"16035": 5, "17364": 1}}
        assert "spec_tab" not in character
        assert lua.globals()._NS.TalentSummary() == ""  # pas d'arbres : pas de résumé dans la position

    def test_no_talent_api_is_reported_once_and_shown_as_unavailable(self):
        lua = boot()
        lua.execute("GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo = nil, nil, nil, nil")
        lua.execute("C_ClassTalents, C_Traits = nil, nil")
        login(lua)
        g = lua.globals()
        g._FIRE("CHARACTER_POINTS_CHANGED")
        g._ADVANCE(2)
        errors = list(g.WoWForeverGuildeDB.errors.values())
        assert [e.where for e in errors] == ["talents.scan"]
        assert "aucune API de talents" in errors[0].error and "/mf api" in errors[0].error
        statuses = {d.name: d.status(g._NS.char) for d in g._NS.collectors.values() if d.name == "talents"}
        assert "Indisponible" in statuses["talents"]
        assert decode_export(logout_code(lua))["characters"][0].get("talents") in (None, {})

    def test_traits_without_a_talent_config_are_not_an_error(self):
        # L'API des traits existe mais le personnage n'a pas (encore) de configuration : rien à lire, rien à noter.
        lua = boot()
        lua.execute("GetNumTalentTabs, GetNumTalents, GetTalentInfo, GetTalentTabInfo = nil, nil, nil, nil")
        login(lua)
        g = lua.globals()
        g._FIRE("CHARACTER_POINTS_CHANGED")
        g._ADVANCE(2)
        assert list(g.WoWForeverGuildeDB.errors.values()) == []
        statuses = {d.name: d.status(g._NS.char) for d in g._NS.collectors.values() if d.name == "talents"}
        assert "Indisponible" not in statuses["talents"]

    def test_empty_fishing_window_is_not_an_error(self):
        lua = boot()
        lua.execute(
            "_PROFESSIONS[4] = { name = 'Pêche', skill = 150, max = 225, line = 356 }; _PROFESSION_SLOTS[4] = 4"
        )
        login(lua)
        g = lua.globals()
        lua.execute(
            "_OPEN_TRADESKILL = { professionID = 356, professionName = 'Pêche', skillLevel = 150,"
            " maxSkillLevel = 225, recipes = {} }"
        )
        g._FIRE("TRADE_SKILL_SHOW")
        g._ADVANCE(2)
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_professions_are_reported_under_their_parent_skill_line(self):
        lua = boot()
        # Base moderne : l'alchimie est lue comme « Alchimie Classic » (2485), fille de 171 ; la mère dit 0, la
        # compétence est celle de la ligne lue.
        lua.execute(
            "_PROFESSIONS[2] = { name = 'Alchimie', skill = 0, max = 0, line = 2485 };"
            "_SKILL_PARENTS[2485] = 171; _SKILL_INFO[2485] = { skillLevel = 292, maxSkillLevel = 300 }"
        )
        login(lua)
        before = decode_export(logout_code(lua))["characters"][0]
        assert {p["id"]: p["skill"] for p in before["professions"]} == {171: 292, 186: 300}
        g = lua.globals()
        g._FIRE("PLAYER_LOGIN")
        g._ADVANCE(5)
        lua.execute(
            "_OPEN_TRADESKILL = { professionID = 171, professionName = 'Alchimie', skillLevel = 0, maxSkillLevel = 0, parentProfessionID = 0, recipes = { 17580 } };"
            "_OPEN_CHILD = { professionID = 2485, professionName = 'Alchimie Classic', skillLevel = 295, maxSkillLevel = 300, parentProfessionID = 171 }"
        )
        g._FIRE("TRADE_SKILL_SHOW")
        g._ADVANCE(2)
        lua.execute("_SKILL_INFO[2485] = { skillLevel = 295, maxSkillLevel = 300 }")  # la fenêtre a dit 295
        payload = decode_export(logout_code(lua))
        (character,) = payload["characters"]
        professions = {p["id"]: p for p in character["professions"]}
        assert set(professions) == {171, 186}
        assert professions[171]["line"] == 2485 and professions[171]["skill"] == 295
        assert professions[171]["max"] == 300 and professions[171]["recipes"] == [17580]
        assert professions[186]["line"] == 186 and professions[186]["skill"] == 300

    def test_crafts_count_from_the_recipe_sheet_even_before_the_window_was_read(self):
        # Recette apprise mais fenêtre jamais lue par l'addon (autre PC, macro) : la fiche de recette du client
        # suffit. Un sort quelconque n'est pas une fabrication ; en combat on ne cherche pas.
        lua = boot()
        login(lua)
        g = lua.globals()
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-1", 17580)
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-2", 4321)
        lua.execute("_COMBAT = true")
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-3", 11448)
        lua.execute("_COMBAT = nil")
        counters = decode_export(logout_code(lua))["characters"][0]["counters"]
        assert counters["crafted_total"] == 1 and counters["crafted"] == {"17580": 1}

    def test_crafted_result_event_counts_once_with_the_spell_cast(self):
        # Base moderne : le sort réussi puis le résultat de fabrication arrivent pour la même recette ; une seule
        # fabrication. Le résultat seul (recette inconnue de l'addon) compte aussi.
        lua = boot()
        login(lua)
        g = lua.globals()
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-1", 17580)
        g._FIRE("TRADE_SKILL_ITEM_CRAFTED_RESULT", lua.eval("{ recipeID = 17580, quantity = 1 }"))
        g._FIRE("TRADE_SKILL_ITEM_CRAFTED_RESULT", lua.eval("{ recipeID = 2538, quantity = 1 }"))
        g._ADVANCE(2)
        g._FIRE("TRADE_SKILL_ITEM_CRAFTED_RESULT", lua.eval("{ recipeID = 2538, quantity = 1 }"))
        counters = decode_export(logout_code(lua))["characters"][0]["counters"]
        assert counters["crafted_total"] == 3 and counters["crafted"] == {"17580": 1, "2538": 2}

    def test_classic_trade_skill_window_lists_recipes_and_their_crafts_count(self):
        # Client sans C_TradeSkillUI.GetAllRecipeIDs : la cuisine se lit par GetTradeSkillInfo / RecipeLink, en
        # sautant les en-têtes ; la ligne se retrouve par son nom parmi les métiers connus.
        lua = boot()
        lua.execute(
            "_PROFESSIONS[5] = { name = 'Cuisine', skill = 150, max = 225, line = 185 }; _PROFESSION_SLOTS[5] = 5;"
            "C_TradeSkillUI.GetAllRecipeIDs = nil; C_TradeSkillUI.GetRecipeInfo = nil;"
            "C_TradeSkillUI.GetBaseProfessionInfo = nil; C_TradeSkillUI.GetChildProfessionInfo = nil;"
            "C_TradeSkillUI.GetTradeSkillLine = nil"
        )
        login(lua)
        g = lua.globals()
        lua.execute(
            "_CLASSIC_TRADESKILL = { name = 'Cuisine', skill = 150, max = 225,"
            " { name = 'Plats', type = 'header' },"
            " { name = 'Pain', type = 'trivial', link = '|cffffd000|Henchant:2538|h[Pain]|h|r' },"
            " { name = 'Ragoût', type = 'optimal', link = '|cffffd000|Henchant:3370|h[Ragoût]|h|r' } }"
        )
        g._FIRE("TRADE_SKILL_SHOW")
        g._FIRE("TRADE_SKILL_UPDATE")
        g._ADVANCE(2)
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-1", 3370)
        character = decode_export(logout_code(lua))["characters"][0]
        professions = {p["id"]: p for p in character["professions"]}
        assert professions[185]["recipes"] == [2538, 3370] and professions[185]["skill"] == 150
        assert character["counters"]["crafted"] == {"3370": 1}
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_empty_recipe_read_keeps_known_recipes_and_is_reported_once(self):
        lua = boot()
        login(lua)
        g = lua.globals()
        lua.execute(
            "_OPEN_TRADESKILL = { professionID = 171, professionName = 'Alchimie', skillLevel = 290, maxSkillLevel = 300, recipes = { 17580 } }"
        )
        g._FIRE("TRADE_SKILL_SHOW")
        g._ADVANCE(2)
        lua.execute("_OPEN_TRADESKILL.recipes = {}")
        g._FIRE("TRADE_SKILL_SHOW")
        g._ADVANCE(2)
        g._FIRE("TRADE_SKILL_SHOW")
        g._ADVANCE(2)
        character = decode_export(logout_code(lua))["characters"][0]
        assert {p["id"]: p.get("recipes") for p in character["professions"]}[171] == [17580]
        errors = [dict(e) for e in g.WoWForeverGuildeDB.errors.values()]
        assert len(errors) == 1 and "0 recette lue par C_TradeSkillUI" in errors[0]["error"]
        g.SlashCmdList.WOWFOREVERGUILDE("collecte")
        # La ligne de statut dit combien de recettes sont connues.
        assert "Alchimie 290 · 1 recettes" in g.WoWForeverGuildeCollect.status.statusLines.professions.text

    def test_api_diagnostic_is_printed_and_travels_with_the_errors(self):
        lua = boot()
        login(lua)
        g = lua.globals()
        lua.execute("_GUILD = true")
        g.SlashCmdList.WOWFOREVERGUILDE("api")
        chat = list(g._CHAT.values())
        assert any(
            "talents · présent : GetNumTalentTabs" in m and "absent : C_SpecializationInfo" in m for m in chat
        )
        assert any(
            "métiers · présent : GetProfessions" in m and "absent : GetNumSkillLines" in m for m in chat
        )
        assert any(
            "lecture · talents : classic (arbres)" in m
            and "guilde : oui" in m
            and "carte 1429 (0.50, 0.50)" in m
            for m in chat
        )
        assert any(
            "Alchimie (171→171) 290" in m and "Minage (186→186) 300" in m for m in chat
        )  # ligne lue → mère
        assert any("Diagnostic noté" in m for m in chat)
        errors = decode_export(logout_code(lua))["errors"]
        assert len(errors) == 1 and errors[0]["where"] == "diagnostic"
        assert (
            errors[0]["error"].startswith("talents · présent")
            and "client 1.60.1 (12345, 16001)" in errors[0]["error"]
        )

    @pytest.mark.parametrize("modern", [False, True], ids=["battlefield_winner", "pvp_match_complete"])
    def test_two_consecutive_battlegrounds_on_the_same_map_are_both_counted(self, modern):
        lua = boot()
        g = lua.globals()
        login(lua)

        def play_one(winner: int) -> None:
            lua.execute("_INSTANCE = 'pvp'; _INSTANCE_NAME = 'Goulet des Chanteguerres'")
            lua.execute("_BG = { status = 'active', map = 'Goulet des Chanteguerres' }")
            g._FIRE("PLAYER_ENTERING_WORLD")
            g._FIRE("UPDATE_BATTLEFIELD_STATUS", 1)
            if modern:
                g._FIRE("PVP_MATCH_COMPLETE", winner, 900)
            else:
                lua.execute(f"_BG.winner = {winner}")
                g._FIRE("UPDATE_BATTLEFIELD_STATUS", 1)
                g._FIRE("UPDATE_BATTLEFIELD_STATUS", 1)  # l'écran des scores rafraîchit plusieurs fois
            # Sortie du BG.
            lua.execute("_INSTANCE = nil; _INSTANCE_NAME = nil; _BG = { status = 'none' }")
            g._FIRE("UPDATE_BATTLEFIELD_STATUS", 1)
            g._FIRE("PLAYER_ENTERING_WORLD")

        play_one(0)  # Horde gagne
        play_one(1)  # Alliance gagne
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert char.counters.bg_played == 2 and char.counters.bg_won == 1
        bucket = char.pvp.bg["Goulet des Chanteguerres"]
        assert bucket.played == 2 and bucket.won == 1
        assert [e.k for e in char.events.values()] == ["bg", "bg"]

    def test_excluded_character_is_not_exported(self):
        lua = boot()
        login(lua)
        lua.execute("WoWForeverGuildeDB.settings.excluded['Player-1-000ABC01'] = true")
        payload = decode_export(logout_code(lua))
        assert payload["characters"] == [] and payload["addon"] == toc_version()

    def test_export_embeds_game_client_identity(self):
        # Le site refuse les exports venant de Retail ou Classic : seul Forever (interface 16001) passe.
        lua = boot()
        login(lua)
        payload = decode_export(logout_code(lua))
        assert payload["client"] == {"version": "1.60.1", "build": "12345", "toc": 16001, "project": 1}
        assert set(payload) == {
            "v",
            "addon",
            "install",
            "exported_at",
            "client",
            "characters",
            "bounties",
            "errors",
        }

    def test_export_omits_client_when_build_info_is_unavailable(self):
        lua = boot()
        login(lua)
        lua.execute("GetBuildInfo = nil")
        assert "client" not in decode_export(logout_code(lua))


class TestDurability:
    """Les lectures en bloc (connexion, déconnexion, API pas prête) ne détruisent jamais ce que l'addon savait :
    le site n'a pas de mémoire au-delà du dernier instantané, un export creux l'effacerait."""

    def test_empty_reads_at_logout_keep_everything_known(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert char.counters.hk == 2340 and char.pvp.hk_lifetime == 2340
        # À la déconnexion le client ne répond plus : zéro victoire honorable, aucun objet porté, aucun métier,
        # aucun point de talent, aucune quête terminée, aucun verrou.
        lua.execute("""
          GetPVPLifetimeStats = function() return 0, 0 end
          _GEAR = {}
          _PROFESSION_SLOTS = {}
          _TALENTS.ranks = {}
          _QUESTS_DONE = {}
          GetNumSavedInstances = function() return 0 end
        """)
        payload = decode_export(logout_code(lua))
        (character,) = payload["characters"]
        assert character["counters"]["hk"] == 2340 and character["pvp"]["hk_lifetime"] == 2340
        assert character["journal"][g.date("%Y-%m-%d")]["hk"] == 2340
        assert character["gear"]["head"]["id"] == 16842
        assert {p["id"] for p in character["professions"]} == {171, 186}
        assert character["talents"]["grid"]["2-1-1"] == 5 and character["spec_tab"] == 2
        assert character["attunements"]["molten-core"] is True
        assert character["lockouts"][0]["killed"] == 7
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_level_up_counts_even_when_the_client_still_reports_the_old_level(self):
        """Vu sur Forever le 8 novembre : montée au 24 annoncée à 9h54, UnitLevel répondait encore 23 à la sortie
        du jeu à 10h18, et le site est resté au 23. L'événement de montée fait foi, la relecture ne redescend pas."""
        lua = boot()
        g = lua.globals()
        lua.execute("_PLAYER.level = 23")
        login(lua)
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert char.level == 23
        g._FIRE("PLAYER_LEVEL_UP", 24)  # le client, lui, continue de répondre 23
        g._ADVANCE(2)  # relecture différée de l'identité
        assert char.level == 24
        (character,) = decode_export(logout_code(lua))["characters"]
        assert character["level"] == 24
        assert [e["level"] for e in character["events"] if e["k"] == "level"] == [24]

    def test_gathering_window_fits_fishing_and_slow_looting_but_not_the_next_kill(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        fish = "Vous recevez un butin : |cffffffff|Hitem:6291:0:0|h[Poisson cru]|h|rx2."
        ore = "Vous recevez un butin : |cffffffff|Hitem:2770:0:0|h[Minerai de cuivre]|h|r."
        # Pêche : le bouchon mord 20 s après le lancer, le butin compte quand même.
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-f", 7620)
        g._ADVANCE(20)
        g._FIRE("CHAT_MSG_LOOT", fish, "", "", "", "")
        assert char.counters.gathering.fishing == 2
        # Filon ramassé à la main 8 s après le sort : compte ; 11 s : trop tard.
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-m1", 2575)
        g._ADVANCE(8)
        g._FIRE("CHAT_MSG_LOOT", ore, "", "", "", "")
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-m2", 2575)
        g._ADVANCE(11)
        g._FIRE("CHAT_MSG_LOOT", ore, "", "", "", "")
        assert char.counters.gathering.mining == 1
        # Fenêtre de butin refermée : le message qui suit d'un instant compte, celui d'un monstre 5 s après non.
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-m3", 2575)
        g._FIRE("LOOT_CLOSED")
        g._FIRE("CHAT_MSG_LOOT", ore, "", "", "", "")
        g._ADVANCE(5)
        g._FIRE("CHAT_MSG_LOOT", ore, "", "", "", "")
        assert char.counters.gathering.mining == 2

    def test_my_own_gathering_loot_is_recognised_whatever_the_name_looks_like(self):
        ore = "Vous recevez un butin : |cffffffff|Hitem:2770:0:0|h[Minerai de cuivre]|h|rx2."
        mine, other = "Player-1-000ABC01", "Player-1-00000JAI"

        def mined(player, loot_name, guid=None, shape=""):
            """Un filon miné par `player`, le butin annoncé au nom de `loot_name` : combien de minerais comptés ?"""
            lua = boot()
            g = lua.globals()
            g._PLAYER.name = player
            g._NAME_SHAPE = shape
            login(lua)
            g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "cast", 2575)
            # texte, joueur, langue, canal, joueur (bis), drapeaux, zone, index, base, langue, ligne, GUID
            g._FIRE("CHAT_MSG_LOOT", ore, loot_name, "", "", loot_name, "", 0, 0, "", 0, 1, guid)
            assert list(g.WoWForeverGuildeDB.errors.values()) == []
            gathering = g.WoWForeverGuildeDB.characters[mine].counters.gathering
            return (gathering and gathering.mining) or 0, g._NS.GatherSource()

        # Sans GUID dans le message, le nom décide, sous toutes les formes que le jeu peut lui donner ; un prénom
        # à tiret n'est pas un motif de recherche.
        for player in ("Thrall Fils-de-Durotan", "Jean-Luc Picard"):
            first, surname = player.split(" ", 1)
            for name in (
                "",
                first,
                f"{first}-Forever",
                f"{first}-{surname}",
                player,
                f"{player}-Forever",
            ):
                for shape in ("", "joined"):
                    assert mined(player, name, shape=shape)[0] == 2, (player, name, shape)
        # Un autre joueur du groupe, même s'il porte mon prénom : pas mon butin.
        count, source = mined("Thrall Fils-de-Durotan", "Jaina-Forever")
        assert (
            count == 0
            and "dernier butin au nom de « Jaina-Forever » → écarté : butin d'un autre joueur" in source
        )
        assert mined("Thrall Fils-de-Durotan", "Thrall-Autre")[0] == 0
        assert mined("Thrall Fils-de-Durotan", "Thrall Autre")[0] == 0
        # Avec le GUID, c'est lui qui fait foi, quel que soit le nom affiché.
        assert mined("Thrall Fils-de-Durotan", "Un nom inattendu", guid=mine)[0] == 2
        assert mined("Thrall Fils-de-Durotan", "Thrall-Forever", guid=other)[0] == 0
        # Le diagnostic dit ce qu'est devenu le dernier butin.
        count, source = mined("Jean-Luc Picard", "Jean-Luc-Forever", guid=mine)
        assert count == 2 and "→ mining" in source
        assert "dernier butin au nom de « Jean-Luc-Forever » → compté : objet 2770 ×2 en mining" in source

    def test_fishing_is_read_from_the_channel_and_the_spell_name(self):
        # La pêche est canalisée : le client peut n'émettre que CHANNEL_START, avec un identifiant inconnu de la table
        # et un nom lu par l'API Classic ; le bouchon cliqué (CHANNEL_STOP) rouvre 10 s pour le butin tardif.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(
            "C_Spell = nil; function GetSpellInfo(id) if id == 99001 then return 'Pêche (Apprenti)' end return 'Sort' end"
        )
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        fish = "Vous recevez un butin : |cffffffff|Hitem:6291:0:0|h[Poisson cru]|h|rx2."
        g._FIRE("UNIT_SPELLCAST_CHANNEL_START", "player", "c1", 99001)
        assert g._NS.GatherSource().startswith(
            "dernier sort 99001 « Pêche (Apprenti) » (UNIT_SPELLCAST_CHANNEL_START) → fishing"
        )
        g._ADVANCE(28)  # le bouchon mord tard
        g._FIRE("UNIT_SPELLCAST_CHANNEL_STOP", "player", "c1", 99001)
        g._ADVANCE(6)  # 34 s après le lancer : au-delà des 30 s, mais dans les 10 s de la fin de canalisation
        g._FIRE("CHAT_MSG_LOOT", fish, "", "", "", "")
        assert char.counters.gathering.fishing == 2
        # SUCCEEDED puis CHANNEL_START pour le même lancer : une seule fenêtre, pas raccourcie.
        g._FIRE("UNIT_SPELLCAST_SUCCEEDED", "player", "c2", 7620)
        g._ADVANCE(5)
        g._FIRE("UNIT_SPELLCAST_CHANNEL_START", "player", "c2", 7620)
        g._ADVANCE(20)
        g._FIRE("CHAT_MSG_LOOT", fish, "", "", "", "")
        assert char.counters.gathering.fishing == 4
        # Fenêtre passée, un sort qui n'est pas une récolte n'arme rien : le butin qui suit n'est pas compté.
        g._ADVANCE(15)
        g._FIRE("UNIT_SPELLCAST_CHANNEL_START", "player", "c3", 12345)
        g._ADVANCE(2)
        g._FIRE("CHAT_MSG_LOOT", fish, "", "", "", "")
        assert char.counters.gathering.fishing == 4 and "pas une récolte" in g._NS.GatherSource()
        # /mf api montre la lecture de la récolte.
        g.SlashCmdList.WOWFOREVERGUILDE("api")
        assert any(
            m.startswith("|cffffd100[MF]|r récolte · dernier sort 12345") for m in list(g._CHAT.values())
        )
        assert list(g.WoWForeverGuildeDB.reports.values())[-1].where == "diagnostic"

    def test_reports_are_kept_apart_from_the_errors_and_still_exported(self):
        # Un fichier d'avant la 0.7.21 : 50 lignes, des journaux des kills et un diagnostic mêlés à deux erreurs.
        lua = boot()
        g = lua.globals()
        lua.execute("""
          WoWForeverGuildeDB = { errors = {} }
          local e = WoWForeverGuildeDB.errors
          e[1] = { t = 1, where = 'pve.onEvent', error = 'boum 1' }
          e[2] = { t = 2, where = 'diagnostic', error = 'relevé' }
          for i = 3, 49 do e[i] = { t = i, where = 'vh', error = 'journal ' .. i } end
          e[50] = { t = 50, where = 'plaques', error = 'boum 2' }
        """)
        login(lua)
        db = g.WoWForeverGuildeDB
        assert [e.where for e in db.errors.values()] == ["pve.onEvent", "plaques"]
        # Trois relevés au plus de chaque sorte, les plus récents.
        assert [(r.where, r.error) for r in db.reports.values()] == [
            ("diagnostic", "relevé"),
            ("vh", "journal 47"),
            ("vh", "journal 48"),
            ("vh", "journal 49"),
        ]
        chat = list(g._CHAT.values())
        g.SlashCmdList.WOWFOREVERGUILDE("erreurs")
        printed = list(g._CHAT.values())[len(chat) :]
        assert any("2 erreur(s) enregistrée(s)" in m for m in printed) and not any(
            "journal" in m for m in printed
        )
        # Un nouveau relevé chasse le plus ancien de sa sorte, pas une erreur.
        g._NS.Store.LogReport("vh", "journal 51")
        assert [r.error for r in db.reports.values() if r.where == "vh"] == [
            "journal 48",
            "journal 49",
            "journal 51",
        ]
        assert len(list(db.errors.values())) == 2
        # Le site reçoit tout dans `errors`, les relevés en fin de liste ; liste pleine, les relevés passent quand même.
        for i in range(60):
            g._NS.Store.LogError("essai", f"erreur {i}")
        exported = decode_export(logout_code(lua))["errors"]
        assert len(exported) == 50 and [e["where"] for e in exported[-4:]] == ["diagnostic", "vh", "vh", "vh"]
        assert exported[0]["error"] == "erreur 14" and exported[45]["error"] == "erreur 59"

    def test_companion_seed_mark_is_kept_and_exported(self):
        # Le compagnon a complété le fichier depuis le site et y a posé sa marque : l'addon la ressort telle quelle.
        lua = boot()
        g = lua.globals()
        g._FIRE("ADDON_LOADED", "WoWForeverGuilde")
        lua.execute("""
          WoWForeverGuildeDB.characters['Player-1-000ABC01'] = {
            guid = 'Player-1-000ABC01', name = 'Thrall', counting_since = 1700000000,
            counters = { deaths = 14, kills = 120 }, journal = { ['2026-09-20'] = { deaths = 10 } },
            seed = { at = 1764000100, bases = { ['pc-fixe'] = 1763999000 } },
          }
        """)
        g._FIRE("PLAYER_LOGIN")
        g._ADVANCE(7)
        g._DIE()
        g._ADVANCE(1)
        (character,) = decode_export(logout_code(lua))["characters"]
        assert character["seed"] == {"at": 1764000100, "bases": {"pc-fixe": 1763999000}}
        assert character["counters"]["deaths"] == 15 and character["counting_since"] == 1700000000

    def test_expired_lockouts_still_disappear_when_the_read_is_empty(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("GetNumSavedInstances = function() return 0 end")
        g._ADVANCE(300001)  # le verrou connu (réinitialisation dans 300 000 s) est passé
        payload = decode_export(logout_code(lua))
        assert payload["characters"][0]["lockouts"] == []

    def test_honorable_kills_never_decrease_and_are_counted_without_the_game_total(self):
        lua = boot()
        g = lua.globals()
        # Total du jeu pas encore chargé à la connexion.
        lua.execute("GetPVPLifetimeStats = function() return 0, 0 end")
        g._FIRE("ADDON_LOADED", "WoWForeverGuilde")
        g._FIRE("PLAYER_LOGIN")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")  # bruit de la connexion, avant la première lecture : ignoré
        g._ADVANCE(7)
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        assert char.counters.hk is None and char.pvp.hk_lifetime is None
        # Sans total du jeu, l'addon compte lui-même.
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(2)
        assert char.counters.hk == 1
        # Le total du jeu répond : il fait foi.
        lua.execute("GetPVPLifetimeStats = function() return 2341, 0 end")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(2)
        assert char.counters.hk == 2341 and char.pvp.hk_lifetime == 2341
        # Il retombe à zéro (déconnexion) : rien ne bouge, et on ne recompte pas par-dessus un total connu.
        lua.execute("GetPVPLifetimeStats = function() return 0, 0 end")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(2)
        assert char.counters.hk == 2341
        assert decode_export(logout_code(lua))["characters"][0]["counters"]["hk"] == 2341

    def test_an_abandoned_profession_or_a_respec_still_updates(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        char = g.WoWForeverGuildeDB.characters["Player-1-000ABC01"]
        # Un métier sur deux abandonné : la lecture dit encore quelque chose, le métier disparaît bien.
        lua.execute("_PROFESSION_SLOTS = { 1 }")
        g._FIRE("SKILL_LINES_CHANGED")
        g._ADVANCE(2)
        assert list(dict(char.professions).keys()) == ["186"]
        # Points déplacés : la nouvelle répartition remplace l'ancienne.
        lua.execute("_TALENTS.ranks = { ['1-1'] = 4 }")
        g._FIRE("PLAYER_TALENT_UPDATE")
        g._ADVANCE(2)
        assert char.spec_tab == 1 and char.talents.grid["1-1-1"] == 4 and char.talents.grid["2-1-1"] is None
        # Nouvelle pièce : l'équipement suit.
        lua.execute("_GEAR = { [1] = '|Hitem:16843:0:0|h[Épaulières]|h' }")
        g._FIRE("PLAYER_EQUIPMENT_CHANGED")
        g._ADVANCE(2)
        assert char.gear.head.id == 16843 and char.gear.mainhand is None


FAKE_PINS = """
_PINS = { added = {}, removed = {} }
_NS.MapUI.UsePins({
  AddWorldMapIconMap = function(self, ref, icon, map, x, y, flag) _PINS.added[icon] = { map = map, x = x, y = y, flag = flag, icon = icon } return true end,
  RemoveWorldMapIcon = function(self, ref, icon) _PINS.added[icon] = nil table.insert(_PINS.removed, icon) end,
})
"""

JAINA = "P\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\t60\t1429\t0.6100\t0.4200\tForêt d'Elwynn\tHurlevent\tGivre 0/31/20"


def receive(lua: LuaRuntime, line: str, sender: str = "Jaina-Forever") -> None:
    lua.globals()._FIRE("CHAT_MSG_ADDON", "WFG", line, "GUILD", sender)


def garrosh_strikes_again(lua: LuaRuntime) -> None:
    """Garrosh tue Uther maintenant : une prime encaissée retombe à zéro, il lui faut une nouvelle victime."""
    now = lua.globals()._CLOCK.now
    receive(
        lua,
        f"D\t1\tPlayer-1-00000UTH\tUther\tLumière\tPALADIN\t60\tGarrosh Hurlenfer\tDurotar\t\t{now}"
        "\t1\tWARRIOR\t1411\t0.4000\t0.6000",
        "Uther-Forever",
    )


class TestPositions:
    """Partage de position : émission, réception sur la carte, infobulle, menu, règle symétrique."""

    def test_position_is_broadcast_at_login_then_on_move_zone_change_and_heartbeat(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        assert g._PREFIXES["WFG"] is True
        # Sans guilde : rien ne part, le client moderne interdit les canaux de chat aux addons.
        assert addon_sent(g) == []
        lua.execute("_GUILD = true")
        g._ADVANCE(10)
        (first,) = addon_sent(g)
        # Nom complet, classe, niveau, carte, coordonnées, zone, talents, sur le canal de guilde.
        assert (first.prefix, first.kind) == ("WFG", "GUILD")
        assert (
            first.text
            == f"P\t1\tPlayer-1-000ABC01\tThrall Fils-de-Durotan\tSHAMAN\t60\t1429\t0.5000\t0.5000\tForêt d'Elwynn\t\tAmélioration 0/8/1\t\t{toc_version()}"
        )
        # Immobile : rien de plus à la lecture suivante.
        g._ADVANCE(10)
        assert len(addon_sent(g)) == 1
        # Déplacé : nouvel envoi.
        lua.execute("_MAP.x = 0.52")
        g._ADVANCE(10)
        second = addon_sent(g)[-1]
        assert second.kind == "GUILD" and "\t0.5200\t" in second.text
        # Changement de zone : envoi 2 s plus tard, même en combat.
        lua.execute("_COMBAT = true; _ZONE = 'Marais des Chagrins'")
        g._FIRE("ZONE_CHANGED_NEW_AREA")
        g._FIRE("ZONE_CHANGED")
        g._ADVANCE(2)
        assert len(addon_sent(g)) == 3 and "Marais des Chagrins" in addon_sent(g)[-1].text
        lua.execute("_COMBAT = false")
        # Immobile : battement de cœur au bout de 60 s.
        g._ADVANCE(50)
        assert len(addon_sent(g)) == 3
        g._ADVANCE(10)
        assert len(addon_sent(g)) == 4
        # En instance (pas de coordonnées) : carte seule.
        lua.execute("_MAP.x = nil; _INSTANCE = 'party'")
        g._ADVANCE(10)
        assert addon_sent(g)[-1].text.split("\t")[6:9] == ["1429", "", ""]
        assert len(list(g.WoWForeverGuildeDB.errors.values())) == 0, list(
            g.WoWForeverGuildeDB.errors.values()
        )

    def test_received_position_becomes_a_class_colored_pin_with_tooltip_and_menu(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        receive(lua, JAINA)
        peer = g._NS.Positions.peers["Player-1-00000JAI"]
        assert (peer.name, peer["class"], peer.level, peer.sender, peer.spec) == (
            "Jaina Portvaillant",
            "MAGE",
            60,
            "Jaina-Forever",
            "Givre 0/31/20",
        )
        ((icon, pin),) = list(g._PINS.added.items())
        assert (pin.map, pin.x, pin.y, pin.flag) == (1429, 0.61, 0.42, 3)
        assert list(icon.dot.color.values()) == [0.41, 0.8, 0.94]
        # Survol : nom coloré, niveau, zone · sous-zone, talents, âge.
        g._NS.MapUI.ShowTooltip(peer, icon)
        lines = list(g.GameTooltip.lines.values())
        assert lines[0] == "|cff69ccf0Jaina Portvaillant|r  niveau 60"
        assert lines[1:4] == ["Forêt d'Elwynn · Hurlevent", "Givre 0/31/20", "à l'instant"]
        # Clic : menu Inviter / Chuchoter.
        g._NS.MapUI.OpenMenu(peer)
        menu = g.WoWForeverGuildeMenu
        row = menu.rows[1]
        assert menu.shown is True and row.invite.text == "Inviter" and row.whisper.text == "Chuchoter"
        row.invite.scripts.OnClick(row.invite)
        assert list(g._INVITED.values()) == ["Jaina-Forever"] and menu.shown is False
        g._NS.MapUI.OpenMenu(peer)
        row.whisper.scripts.OnClick(row.whisper)
        assert g._OPEN_CHAT == "/w Jaina-Forever "
        # Membre d'un groupe sans en être le chef : on suggère ; chef : on invite ; déjà ensemble : grisé.
        lua.execute("_IN_GROUP = true")
        g._NS.MapUI.OpenMenu(peer)
        assert row.invite.text == "Suggérer l'invitation" and row.invite.enabled is True
        lua.execute("_LEADER = true")
        g._NS.MapUI.OpenMenu(peer)
        assert row.invite.text == "Inviter"
        lua.execute("_PARTY['Jaina-Forever'] = true")
        g._NS.MapUI.OpenMenu(peer)
        assert row.invite.text == "Déjà dans le groupe" and row.invite.enabled is False

    def test_a_pin_created_in_combat_waits_for_the_end_of_combat_to_pass_right_clicks(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        # Une position arrive en plein combat : le point est posé, l'appel réservé attend (rien de refusé par le jeu).
        lua.execute("_COMBAT = true")
        receive(lua, JAINA)
        ((icon, _pin),) = list(g._PINS.added.items())
        assert g._BLOCKED is None and icon.passThrough is None
        lua.execute("_COMBAT = false")
        g._FIRE("PLAYER_REGEN_ENABLED")
        assert g._BLOCKED is None and icon.passThrough == "RightButton"
        # Hors combat : tout de suite. La tête de mort d'un recherché suit la même règle.
        receive(
            lua,
            f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\t\t{g._CLOCK.now}\t1\tWARRIOR\t1411\t0.4000\t0.6000",
        )
        skull = g._NS.MapUI.WantedIcons()["garrosh hurlenfer"].map
        assert skull.passThrough == "RightButton" and g._BLOCKED is None
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_group_members_have_no_pin_because_the_game_already_shows_them(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        receive(lua, JAINA)
        assert len(list(g._PINS.added.items())) == 1
        # Jaina rejoint mon groupe : son point disparaît, sa position reste connue (liste « Guilde en jeu »).
        lua.execute("_PARTY['Jaina-Forever'] = true")
        g._FIRE("GROUP_ROSTER_UPDATE")
        g._FIRE("GROUP_ROSTER_UPDATE")  # en rafale : un seul rafraîchissement
        g._ADVANCE(1)
        assert list(g._PINS.added.items()) == []
        assert g._NS.Positions.peers["Player-1-00000JAI"].name == "Jaina Portvaillant"
        # Une position reçue pendant qu'on est ensemble ne repose pas de point.
        receive(lua, JAINA.replace("0.6100", "0.6200"))
        assert list(g._PINS.added.items()) == []
        # Elle quitte le groupe : le point revient, à sa dernière position.
        lua.execute("_PARTY = {}")
        g._FIRE("GROUP_ROSTER_UPDATE")
        g._ADVANCE(1)
        ((_, pin),) = list(g._PINS.added.items())
        assert pin.x == 0.62

    def test_stacked_members_share_tooltip_and_menu_rows(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        receive(lua, JAINA)
        receive(
            lua,
            JAINA.replace("Player-1-00000JAI", "Player-1-00000ART")
            .replace("Jaina Portvaillant", "Arthas Menethil")
            .replace("MAGE", "PALADIN")
            .replace("0.6100", "0.6150"),
            "Arthas-Forever",
        )
        receive(
            lua,
            JAINA.replace("Player-1-00000JAI", "Player-1-00000FAR")
            .replace("Jaina Portvaillant", "Loin Ailleurs")
            .replace("0.6100", "0.9000"),
            "Loin-Forever",
        )
        jaina = g._NS.Positions.peers["Player-1-00000JAI"]
        stacked = list(g._NS.MapUI.Stacked(jaina).values())
        assert [p.name for p in stacked] == ["Arthas Menethil", "Jaina Portvaillant"]
        g._NS.MapUI.OpenMenu(jaina)
        menu = g.WoWForeverGuildeMenu
        assert (menu.rows[1].invite.peer.name, menu.rows[2].invite.peer.name) == (
            "Arthas Menethil",
            "Jaina Portvaillant",
        )
        assert menu.rows[3].invite.shown is False

    def test_leave_message_and_silence_remove_the_pin(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        receive(lua, JAINA)
        receive(lua, "L\t1\tPlayer-1-00000JAI")
        assert g._NS.Positions.peers["Player-1-00000JAI"] is None and list(g._PINS.added.items()) == []
        receive(lua, JAINA)
        g._ADVANCE(170)
        assert g._NS.Positions.peers["Player-1-00000JAI"] is not None
        g._ADVANCE(20)
        assert g._NS.Positions.peers["Player-1-00000JAI"] is None and list(g._PINS.added.items()) == []
        # Message d'un autre préfixe ou mal formé : ignoré sans erreur.
        g._FIRE("CHAT_MSG_ADDON", "AUTRE", JAINA, "GUILD", "Jaina-Forever")
        receive(lua, "P\t2\tnope")
        receive(lua, "P\t1\t\t")
        assert list(g._NS.Positions.peers.items()) == []
        assert len(list(g.WoWForeverGuildeDB.errors.values())) == 0, list(
            g.WoWForeverGuildeDB.errors.values()
        )

    def test_not_sharing_means_not_seeing(self):
        lua = boot()
        g = lua.globals()
        lua.execute("_GUILD = true")  # les messages addon passent par le canal de guilde
        login(lua)
        lua.execute(FAKE_PINS)
        receive(lua, JAINA)
        g._NS.Positions.SetSharing(False)
        assert g.WoWForeverGuildeDB.settings.sharePosition is False
        assert addon_sent(g)[-1].text == "L\t1\tPlayer-1-000ABC01"
        assert list(g._NS.Positions.peers.items()) == [] and list(g._PINS.added.items()) == []
        assert any("Position masquée" in m for m in list(g._CHAT.values()))
        receive(lua, JAINA)
        g._ADVANCE(60)
        assert list(g._NS.Positions.peers.items()) == [] and len(addon_sent(g)) == 2
        g._NS.Positions.SetSharing(True)
        assert addon_sent(g)[-1].text.startswith("P\t1\tPlayer-1-000ABC01\t")
        # Déconnexion : on prévient les autres.
        g._FIRE("PLAYER_LOGOUT")
        assert addon_sent(g)[-1].text == "L\t1\tPlayer-1-000ABC01"

    def test_lfg_flag_travels_with_the_position_and_shows_in_tooltip_and_list(self):
        lua = boot()
        g = lua.globals()
        lua.execute("_GUILD = true")  # les messages addon passent par le canal de guilde
        login(lua)
        lua.execute(FAKE_PINS)
        g.SlashCmdList.WOWFOREVERGUILDE("lfg Gnomeregan ce soir")
        assert addon_sent(g)[-1].text.endswith("\tAmélioration 0/8/1\tGnomeregan ce soir\t" + toc_version())
        assert any("Gnomeregan ce soir" in m for m in list(g._CHAT.values()))
        receive(lua, JAINA + "\tStratholme")
        peer = g._NS.Positions.peers["Player-1-00000JAI"]
        assert peer.lfg == "Stratholme"
        g._NS.MapUI.ShowTooltip(peer, None)
        assert "cherche groupe : Stratholme" in list(g.GameTooltip.lines.values())
        g.SlashCmdList.WOWFOREVERGUILDE("lfg")
        assert g._NS.Positions.lfg is None and addon_sent(g)[-1].text.endswith(
            "\tAmélioration 0/8/1\t\t" + toc_version()
        )
        # Une ligne par membre connecté autre que moi. Activité prioritaire et détails au survol.
        g.SlashCmdList.WOWFOREVERGUILDE("qui")
        frame = g.WoWForeverGuildeRoster
        assert frame.shown is True and g._ROSTER_REQUESTED == 1
        entries, total, looking = g._NS.RosterUI.Lines()
        assert (len(entries), total, looking) == (2, 2, 1)
        name, level, place, info = list(entries[1].cells.values())
        assert "Jaina Portvaillant" in name and "60" in level and "Forêt d'Elwynn" in place
        assert "Stratholme" in info and entries[1].member.peer.spec == "Givre 0/31/20"
        assert entries[2].member.name == "Uther"
        assert [h.text for h in frame.columnHeaders.values()] == ["Nom", "Niv.", "Zone", "Activité"]
        frame.myZone.scripts.OnClick()
        entries, total, looking = g._NS.RosterUI.Lines()
        assert len(entries) == 1 and entries[1].member.name == "Jaina Portvaillant"
        # Clic sur Uther (sans addon) : menu avec son nom de roster pour inviter.
        lua.execute("WoWForeverGuildeDB.settings.rosterMyZone = false")
        g._NS.RosterUI.Render()
        rows = [
            r for r in list(g._FRAMES.values()) if getattr(r, "member", None) and r.member.name == "Uther"
        ]
        assert "Uther" in rows[0].cells[1].text
        rows[0].scripts.OnClick(rows[0])
        menu = g.WoWForeverGuildeMenu
        assert (
            menu.shown is True
            and menu.rows[1].invite.peer.sender == "Uther-Forever"
            and menu.rows[2].invite.shown is False
        )

    def test_search_keeps_unsent_draft_private_and_checks_the_game_response(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        mf = g.SlashCmdList.WOWFOREVERGUILDE
        pos = g._NS.Positions
        mf("qui")
        panel = g.WoWForeverGuildeRoster
        mf("lfg Maraudon")
        assert pos.lfg is None and "Aucune guilde" in panel.lfgHint.text
        g._GUILD = True
        pos.SetSharing(False)
        panel.lfg.text = "Stratholme"
        panel.lfg.scripts.OnTextChanged(panel.lfg, True)
        panel.lfg.scripts.OnEnterPressed(panel.lfg)
        assert "privé" in panel.lfgHint.text and not panel.publish.enabled
        pos.SetSharing(True)
        assert "Stratholme" not in addon_sent(g)[-1].text and pos.lfg is None
        lua.execute(
            "_SEND = C_ChatInfo.SendAddonMessage; C_ChatInfo.SendAddonMessage = function() return 7 end"
        )
        mf("lfg Stratholme")
        assert "refusé" in panel.lfgHint.text and pos.lfg is None
        lua.execute("C_ChatInfo.SendAddonMessage = _SEND")
        pos.Broadcast(True)
        assert "Stratholme" not in addon_sent(g)[-1].text
        panel.publish.scripts.OnClick()
        assert pos.lfg == "Stratholme" and panel.publish.text == "Retirer"
        assert "Stratholme" in addon_sent(g)[-1].text
        lua.execute("C_ChatInfo.SendAddonMessage = function() return 7 end")
        panel.publish.scripts.OnClick()
        assert pos.lfg is None and "Retrait non transmis" in panel.lfgHint.text
        assert "Stratholme" not in pos.Encode(g._NS.char, 1429, 0.5, 0.5)
        assert not list(g.WoWForeverGuildeDB.errors.values())

    def test_zone_and_search_filters_intersect_without_duplicates(self):
        lua = boot()
        g = lua.globals()
        g._GUILD = True
        login(lua)
        lua.execute(FAKE_PINS)
        receive(lua, JAINA + "\tMaraudon")
        other = JAINA.replace("00JAI", "00UTH").replace("Jaina", "Uther").replace("1429", "1431")
        receive(lua, other.replace("Forêt d'Elwynn", "Marais des Chagrins") + "\tZul’Farrak", "Uther-Forever")
        g.SlashCmdList.WOWFOREVERGUILDE("qui")
        panel = g.WoWForeverGuildeRoster
        panel.searching.scripts.OnClick()
        lines, total, count = g._NS.RosterUI.Lines()
        assert (len(lines), total, count) == (2, 2, 2)
        panel.myZone.scripts.OnClick()
        lines, total, count = g._NS.RosterUI.Lines()
        assert (len(lines), total, count) == (1, 2, 1)
        assert lines[1].member.name == "Jaina Portvaillant"
        receive(lua, JAINA)
        g._ADVANCE(3)
        assert panel.empty.shown and "filtres" in panel.empty.text
        assert not list(g.WoWForeverGuildeDB.errors.values())

    def test_five_concurrent_kills_keep_the_three_latest_visible_without_delaying_a_local_call(self):
        lua = boot()
        g = lua.globals()
        g._GUILD = True
        login(lua)
        lua.execute(FAKE_PINS)
        g.SlashCmdList.WOWFOREVERGUILDE("qui")
        panel = g.WoWForeverGuildeRoster
        panel.sos.scripts.OnClick()
        assert not panel.sos.enabled and "60 s" in panel.sos.text
        for i in range(5):
            hunters = lua.table_from([lua.table(name="Melo")])
            g._NS.UI.ShowKill(f"Rival{i}", hunters, f"Victoire {i}", "Féralas", str(i), False, False)
        normal = g.WoWForeverGuildeFeed1
        sounds = len(g._SOUNDS)
        message = JAINA.replace("\tGivre 0/31/20", "\tRival\tWARRIOR").replace("P\t1", "G\t1")
        receive(lua, message)
        alert = g.WoWForeverGuildeAlert
        assert alert.shown and "Jaina" in alert.text.text and len(g._SOUNDS) == sounds + 1
        assert panel.alert.shown and "Rival4" in normal.text.text
        assert "Rival3" in g.WoWForeverGuildeFeed2.text.text
        assert "Rival2" in g.WoWForeverGuildeFeed3.text.text
        assert g.WoWForeverGuildeFeed4 is None
        panel.alert.whisper.scripts.OnClick()
        assert g._OPEN_CHAT == "/w Jaina-Forever "
        receive(lua, message.replace("00JAI", "00UTH").replace("Jaina", "Uther"), "Uther-Forever")
        assert "+1" in alert.header.text and "Uther" in alert.text.text
        g._ADVANCE(4)
        assert alert.shown and not normal.shown
        assert not g.WoWForeverGuildeFeed2.shown and not g.WoWForeverGuildeFeed3.shown
        g._ADVANCE(3)
        assert not alert.shown
        g._ADVANCE(53)
        g._NS.RosterUI.Tick()
        assert panel.sos.enabled
        g._ADVANCE(61)
        g._NS.RosterUI.Tick()
        assert not panel.alert.shown and not any(
            "Rival" in r.cells[4].text for r in g._FRAMES.values() if r.member
        )
        assert not list(g.WoWForeverGuildeDB.errors.values())

    def test_sos_is_manual_only_and_alerts_members_nearby(self):
        lua = boot()
        g = lua.globals()
        lua.execute("_GUILD = true")  # les messages addon passent par le canal de guilde
        login(lua)
        lua.execute(FAKE_PINS)
        sent_before = len(addon_sent(g))
        # Un joueur hostile me frappe hors instance : rien ne part tout seul (ça spammerait en zone contestée).
        lua.execute(
            "_CLEU = { 0, 'SWING_DAMAGE', false, 'Player-1-00000EVIL', 'Garrosh', 0x548, 0, 'Player-1-000ABC01', 'Thrall', 0x511, 0, 120 }"
        )
        g._FIRE("COMBAT_LOG_EVENT_UNFILTERED")
        assert len(addon_sent(g)) == sent_before
        # /mf sos avec un joueur ciblé : appel avec son nom et sa classe.
        lua.execute("_TARGET = { name = 'Garrosh', class = 'WARRIOR', player = true }")
        g.SlashCmdList.WOWFOREVERGUILDE("sos")
        sent = addon_sent(g)
        assert len(sent) == sent_before + 1
        assert (
            sent[-1].text
            == "G\t1\tPlayer-1-000ABC01\tThrall Fils-de-Durotan\tSHAMAN\t60\t1429\t0.5000\t0.5000\tForêt d'Elwynn\t\tGarrosh\tWARRIOR"
        )
        assert any("Appel à l'aide envoyé" in m for m in list(g._CHAT.values()))
        # Un seul appel par minute : le second est refusé avec le délai restant.
        g._ADVANCE(10)
        g.SlashCmdList.WOWFOREVERGUILDE("sos")
        assert len(addon_sent(g)) == len(sent)
        assert any("réessaie dans 50 s" in m for m in list(g._CHAT.values()))
        # Cible monstre ou pas de cible : appel sans agresseur. Le bouton fait la même chose que la commande.
        g._ADVANCE(51)
        lua.execute("_TARGET = { name = 'Sanglier', class = nil, player = false }")
        g._NS.Positions.SOS()
        assert addon_sent(g)[-1].text.endswith("\tForêt d'Elwynn\t\t\t")
        # Refusé sans partage de position.
        g._ADVANCE(61)
        g._NS.Positions.SetSharing(False)
        g.SlashCmdList.WOWFOREVERGUILDE("sos")
        assert any("Partager ma position" in m for m in list(g._CHAT.values()))
        g._NS.Positions.SetSharing(True)
        # Réception : même zone → toast + son + anneau rouge ; autre zone → ligne de chat seulement.
        sounds = len(list(g._SOUNDS.values()))
        receive(lua, JAINA.replace("\tGivre 0/31/20", "\tGarrosh\tWARRIOR").replace("P\t1", "G\t1"))
        peer = g._NS.Positions.peers["Player-1-00000JAI"]
        assert peer.alert.attacker == "Garrosh" and peer.alert["class"] == "WARRIOR"
        toast = g.WoWForeverGuildeAlert
        assert toast.shown is True and "Jaina" in toast.text.text and "Garrosh" in toast.text.text
        assert toast.header.text == "Appel à l’aide"
        assert len(list(g._SOUNDS.values())) == sounds + 1
        ((icon, _),) = list(g._PINS.added.items())
        assert list(icon.ring.color.values()) == [1, 0.15, 0.15]
        g._NS.MapUI.ShowTooltip(peer, None)
        assert any("attaqué par" in line and "Garrosh" in line for line in list(g.GameTooltip.lines.values()))
        toast.shown = False
        receive(
            lua,
            JAINA.replace("Player-1-00000JAI", "Player-1-00000UTH")
            .replace("1429", "1431")
            .replace("\tGivre 0/31/20", "\t\t")
            .replace("P\t1", "G\t1"),
            "Uther-Forever",
        )
        assert toast.shown is False and any("Jaina" in m and "Garrosh" in m for m in list(g._CHAT.values()))
        assert any("un joueur" in m for m in list(g._CHAT.values()))
        # Alertes désactivées : silence.
        lua.execute("WoWForeverGuildeDB.settings.gankAlerts = false")
        chat = len(list(g._CHAT.values()))
        receive(lua, JAINA.replace("\tGivre 0/31/20", "\tGarrosh\tWARRIOR").replace("P\t1", "G\t1"))
        assert len(list(g._CHAT.values())) == chat
        # L'anneau redevient noir au bout de 2 min.
        g._ADVANCE(130)
        assert list(icon.ring.color.values()) == [0, 0, 0]
        assert len(list(g.WoWForeverGuildeDB.errors.values())) == 0, list(
            g.WoWForeverGuildeDB.errors.values()
        )

    def test_trace_explains_sends_receptions_and_rejections(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        g.SlashCmdList.WOWFOREVERGUILDE("trace")
        g.SlashCmdList.WOWFOREVERGUILDE("sos")
        chat = list(g._CHAT.values())
        assert any("Trace des messages addon pendant 120 s" in m for m in chat)
        assert any("trace ·" in m and "envoi G → accepté" in m for m in chat)
        # Réception d'un appel, puis d'un appel ignoré (réglage), puis d'un message chuchoté.
        alert = (
            "G\t1\tPlayer-1-0099\tJaina\tMAGE\t12\t1429\t0.5000\t0.5000\tForêt d'Elwynn\t\tGarrosh\tWARRIOR"
        )
        g._FIRE("CHAT_MSG_ADDON", "WFG", alert, "GUILD", "Jaina-Forever")
        lua.execute("WoWForeverGuildeDB.settings.gankAlerts = false")
        g._FIRE("CHAT_MSG_ADDON", "WFG", alert, "GUILD", "Jaina-Forever")
        g._FIRE("CHAT_MSG_ADDON", "WFG", alert, "WHISPER", "Jaina-Forever")
        chat = list(g._CHAT.values())
        assert any("reçu G de Jaina-Forever (Jaina, carte 1429)" in m for m in chat)
        assert any("appel de Jaina ignoré" in m and "décoché" in m for m in chat)
        assert any("reçu G de Jaina-Forever : ignoré, canal WHISPER" in m for m in chat)
        # Le jeu refuse l'envoi : l'appelant le sait, avec le code.
        lua.execute(
            "C_ChatInfo.SendAddonMessage = function() return 3 end; WoWForeverGuildeDB.settings.gankAlerts = true"
        )
        g._ADVANCE(61)
        g.SlashCmdList.WOWFOREVERGUILDE("sos")
        chat = list(g._CHAT.values())
        assert any("Appel non envoyé" in m and "« 3 »" in m for m in chat)
        assert any("envoi G → 3" in m for m in chat)
        # Après le délai, silence.
        g._ADVANCE(120)
        lua.execute("_CHAT = {}")
        g._FIRE("CHAT_MSG_ADDON", "WFG", alert, "GUILD", "Jaina-Forever")
        assert not any("trace" in m for m in list(g._CHAT.values()))

    def test_minimap_dots_follow_their_setting(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        lua.execute("""
_PINS.mini = {}
local lib = _NS.MapUI
_NS.MapUI.UsePins({
  AddWorldMapIconMap = function(self, ref, icon, map, x, y, flag) _PINS.added[icon] = { map = map, x = x, y = y, flag = flag } return true end,
  RemoveWorldMapIcon = function(self, ref, icon) _PINS.added[icon] = nil end,
  AddMinimapIconMap = function(self, ref, icon, map, x, y, parent, edge) _PINS.mini[icon] = { map = map, x = x, y = y, edge = edge } end,
  RemoveMinimapIcon = function(self, ref, icon) _PINS.mini[icon] = nil end,
})
""")
        receive(lua, JAINA)
        assert len(list(g._PINS.added.items())) == 1 and len(list(g._PINS.mini.items())) == 1
        ((mini, pin),) = list(g._PINS.mini.items())
        assert (pin.map, pin.x, pin.y, pin.edge) == (1429, 0.61, 0.42, True) and list(
            mini.dot.color.values()
        ) == [0.41, 0.8, 0.94]
        g._NS.MapUI.SetMinimap(False)
        assert list(g._PINS.mini.items()) == [] and len(list(g._PINS.added.items())) == 1
        g._NS.MapUI.SetMinimap(True)
        assert len(list(g._PINS.mini.items())) == 1
        g._NS.Positions.SetSharing(False)
        assert list(g._PINS.mini.items()) == [] and list(g._PINS.added.items()) == []

    def test_review_fixes_empty_fields_untrusted_channels_and_library_refusals(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        # Un message chuchoté ou passé par un canal avec le bon préfixe est ignoré ; seule la guilde fait foi.
        g._FIRE("CHAT_MSG_ADDON", "WFG", JAINA, "WHISPER", "Jaina-Forever")
        assert list(g._NS.Positions.peers.items()) == []
        g._FIRE("CHAT_MSG_ADDON", "WFG", JAINA, "CHANNEL", "Jaina-Forever", "", 0, 5, "wfgdeaths")
        assert list(g._NS.Positions.peers.items()) == []
        receive(lua, JAINA)
        assert (
            g._NS.Positions.peers["Player-1-00000JAI"] is not None and len(list(g._PINS.added.items())) == 1
        )
        g._FIRE(
            "CHAT_MSG_ADDON",
            "WFG",
            "L\t1\tPlayer-1-00000JAI",
            "CHANNEL",
            "Jaina-Forever",
            "",
            0,
            7,
            "autrecanal",
        )
        assert g._NS.Positions.peers["Player-1-00000JAI"] is not None
        # Carte sans coordonnées après une position complète : le point disparaît, la zone reste.
        receive(
            lua,
            JAINA.replace("\t0.6100\t0.4200\t", "\t\t\t").replace(
                "Forêt d'Elwynn\tHurlevent", "Gnomeregan\t"
            ),
        )
        peer = g._NS.Positions.peers["Player-1-00000JAI"]
        assert peer.x is None and peer.zone == "Gnomeregan" and list(g._PINS.added.items()) == []
        # La bibliothèque refuse la carte : l'ancien point est retiré.
        receive(lua, JAINA)
        assert len(list(g._PINS.added.items())) == 1
        lua.execute("""
local lib = { AddWorldMapIconMap = function() return false end, RemoveWorldMapIcon = function(self, ref, icon) _PINS.added[icon] = nil end }
_NS.MapUI.UsePins(lib)
""")
        receive(lua, JAINA.replace("1429", "9999"))
        assert list(g._PINS.added.items()) == []
        # Recherche de groupe accentuée : coupée sur une frontière UTF-8, ligne valide et ≤ 255 octets.
        g._GUILD = True
        g._NS.Positions.SetLFG("é" * 70)
        assert g._NS.Positions.lfg == "é" * 40
        line = g._NS.Positions.Encode(g._NS.char, 1429, 0.5, 0.5)
        assert len(line.encode("utf-8")) <= 255
        assert g._NS.Positions.Cut("ab" + "é" * 3, 5) == "abé" and g._NS.Positions.Cut("abc", 5) == "abc"
        # Roster sans GUID : rapprochement par prénom seulement si la classe concorde.
        lua.execute("_ROSTER[2].guid = nil")
        receive(
            lua,
            JAINA.replace("Player-1-00000JAI", "Player-1-00000JA2").replace("MAGE", "WARRIOR"),
            "Jaina-Forever",
        )
        members = list(g._NS.Positions.Members().values())
        jainas = [m for m in members if m.name.startswith("Jaina")]
        assert len(jainas) == 2 and sorted(m["class"] for m in jainas) == ["MAGE", "WARRIOR"]
        receive(lua, "L\t1\tPlayer-1-00000JA2")
        members = list(g._NS.Positions.Members().values())
        jainas = [m for m in members if m.name.startswith("Jaina")]
        assert len(jainas) == 1 and jainas[0].peer is not None and jainas[0].sender == "Jaina-Forever"
        assert len(list(g.WoWForeverGuildeDB.errors.values())) == 0, list(
            g.WoWForeverGuildeDB.errors.values()
        )

    def test_newer_addon_version_seen_from_two_guildmates_suggests_a_reload(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        uther = JAINA.replace("00000JAI", "00000UTH").replace("Jaina Portvaillant", "Uther Lumière")
        # Version égale, plus ancienne ou absente (ancien addon) : rien.
        receive(lua, JAINA + "\t\t" + toc_version())  # 13e champ : recherche de groupe vide ; 14e : version
        receive(lua, JAINA + "\t\t0.1.0")
        receive(lua, JAINA)
        assert popup(g) is None and not any("disponible" in m for m in list(g._CHAT.values()))
        # Plus récente chez un seul guildien, même répétée : rien (une version de développement ne dérange personne).
        receive(lua, JAINA + "\t\t9.9.9")
        receive(lua, JAINA + "\t\t9.9.9")
        g._ADVANCE(60)
        assert popup(g) is None and not any("disponible" in m for m in list(g._CHAT.values()))
        # Un second l'a aussi, mais en combat : ligne de chat tout de suite, popup remis à la sortie du combat.
        lua.execute("_COMBAT = true")
        receive(lua, uther + "\t\t9.9.9", "Uther-Forever")
        assert any("Addon 9.9.9 disponible" in m and toc_version() in m for m in list(g._CHAT.values()))
        assert popup(g) is None
        lua.execute("_COMBAT = false")
        g._ADVANCE(60)
        assert (
            popup(g).which == "WFG_UPGRADE"
            and "9.9.9" in popup(g).message
            and toc_version() in popup(g).message
        )
        # Une seule fois par version et par session ; accepter retient la tentative puis recharge l'interface.
        dismiss(g)
        receive(lua, JAINA + "\t\t9.9.9")
        g._ADVANCE(60)
        assert popup(g) is None and g.WoWForeverGuildeDB.upgradeTried is None
        g._NS.UI.Dialogs.WFG_UPGRADE.OnReload()
        tried = g.WoWForeverGuildeDB.upgradeTried
        assert (tried.version, tried.n, tried.t) == ("9.9.9", 1, g._CLOCK.now)
        assert g._NS.VersionNewer("0.10.0", "0.9.9") and not g._NS.VersionNewer("dev", "0.6.1")
        assert not g._NS.VersionNewer("0.6.1", "0.6.1") and g._NS.VersionNewer("1.0", "0.9.9.9")
        # Deux guildiens à des versions différentes : celle que les deux ont atteinte.
        lua = boot()
        g = lua.globals()
        login(lua)
        receive(lua, JAINA + "\t\t9.9.9")
        receive(lua, uther + "\t\t9.9.8", "Uther-Forever")
        assert any("Addon 9.9.8 disponible" in m for m in list(g._CHAT.values()))
        assert not any("Addon 9.9.9" in m for m in list(g._CHAT.values()))

    def test_reload_that_changed_nothing_does_not_ask_again_forever(self):
        uther = JAINA.replace("00000JAI", "00000UTH").replace("Jaina Portvaillant", "Uther Lumière")

        def session(count, age):
            """Une session qui commence après `count` rechargements restés sans effet, le dernier il y a `age` s."""
            lua = boot()
            g = lua.globals()
            tried = lua.table(version="9.9.9", n=count, t=g._CLOCK.now - age)
            g.WoWForeverGuildeDB = lua.table(upgradeTried=tried)
            login(lua)
            receive(lua, JAINA + "\t\t9.9.9")
            receive(lua, uther + "\t\t9.9.9", "Uther-Forever")
            return lua, g

        # J'ai rechargé pour la 9.9.9 il y a une minute et je suis toujours en retard : pas de popup, une ligne qui
        # dit quoi faire, une seule fois.
        lua, g = session(1, 60)
        receive(lua, JAINA + "\t\t9.9.9")
        missing = [m for m in list(g._CHAT.values()) if "toujours pas sur ce PC" in m]
        assert len(missing) == 1 and "9.9.9" in missing[0]
        assert "Réglages" in missing[0] and "Vérifier" in missing[0]
        g._ADVANCE(10 * 60)
        assert popup(g) is None
        # Un quart d'heure après, le compagnon a pu arriver : une seconde proposition, la dernière.
        g._ADVANCE(6 * 60)
        assert popup(g).which == "WFG_UPGRADE" and "9.9.9" in popup(g).message
        g._NS.UI.Dialogs.WFG_UPGRADE.OnReload(None, "9.9.9")
        assert g.WoWForeverGuildeDB.upgradeTried.n == 2
        # Deux rechargements sans effet : plus de popup pour cette version, quelle que soit l'attente.
        lua, g = session(2, 10**6)
        g._ADVANCE(3600)
        assert popup(g) is None and any("toujours pas sur ce PC" in m for m in list(g._CHAT.values()))
        # Une version encore plus récente repart de zéro.
        receive(lua, JAINA + "\t\t10.0.0")
        receive(lua, uther + "\t\t10.0.0", "Uther-Forever")
        g._ADVANCE(60)
        assert popup(g).which == "WFG_UPGRADE" and "10.0.0" in popup(g).message
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_version_comes_from_the_code_not_from_the_toc_the_game_loaded(self):
        # Le client ne lit le .toc qu'à son lancement : après une mise à jour copiée jeu ouvert puis /reload, le
        # nouveau code tourne avec l'ancien .toc en mémoire. Le code porte donc sa version, égale à celle du .toc.
        source = (ADDON_DIR / "Core.lua").read_text(encoding="utf-8")
        assert re.search(r'^local CODE_VERSION = "(.+)"$', source, re.M).group(1) == toc_version()
        lua = boot()
        g = lua.globals()
        g._NS.TOC_VERSION = "0.0.1"  # ce que le jeu a lu à son lancement, avant la mise à jour
        g.WoWForeverGuildeDB = lua.table(upgradeTried=lua.table(version=toc_version(), n=1, t=1))
        login(lua)
        assert toc_version() == g._NS.VERSION
        # La version attendue est là : la tentative est oubliée, et l'addon ne se croit pas en retard.
        assert g.WoWForeverGuildeDB.upgradeTried is None
        receive(lua, JAINA + "\t\t" + toc_version())
        receive(
            lua,
            JAINA.replace("00000JAI", "00000UTH").replace("Jaina Portvaillant", "Uther Lumière")
            + "\t\t"
            + toc_version(),
            "Uther-Forever",
        )
        g._ADVANCE(60)
        assert popup(g) is None and not any("disponible" in m for m in list(g._CHAT.values()))
        # Il dit seulement de relancer le jeu, qui n'a pas relu la liste des fichiers.
        assert any("relance le jeu" in m and "0.0.1" in m for m in list(g._CHAT.values()))
        # Jeu relancé : plus rien à dire.
        lua = boot()
        login(lua)
        assert not any("relance le jeu" in m for m in list(lua.globals()._CHAT.values()))

    def test_position_line_stays_under_255_bytes_and_still_decodes(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_SUBZONE = string.rep('Sous-zone interminable ', 12)")
        line = g._NS.Positions.Encode(g._NS.char, 1429, 0.123456, 0.5)
        assert len(line.encode("utf-8")) <= 255
        msg = g._NS.Positions.Decode(line)
        assert (msg.guid, msg.map, msg.x, msg.sub, msg.spec) == (
            "Player-1-000ABC01",
            1429,
            0.1235,
            "",
            "Amélioration 0/8/1",
        )


class TestWanted:
    """Têtes mises à prix : un joueur qui tue un membre prend un point, dernière position sur la carte 5 min."""

    def test_death_by_a_player_never_targeted_is_recognised_from_the_units_around(self):
        # Un voleur sorti de nulle part : jamais ciblé, mais sa plaque de nom est encore là quand on lit le récapitulatif.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("""
          _GUILD = true
          _RECAPS = { [1] = { { sourceName = 'Garrosh Hurlenfer', amount = 900 } } }
          C_DeathInfo = { GetDeathRecapEvents = function(id) return _RECAPS[id] end }
          _UNITS = { nameplate3 = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true } }
        """)
        g._DIE()
        g._ADVANCE(1)
        (line,) = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        fields = line.split("\t")
        assert fields[7] == "Garrosh Hurlenfer" and fields[11:13] == ["1", "WARRIOR"]
        assert g._NS.DeathSource() == "tueur d'après récap (récap présent), joueur oui d'après autour"
        assert g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"].points == 1
        # Une créature autour qui porte le nom du récapitulatif : pas un joueur, pas de Wanted.
        lua.execute("""
          _RECAPS[2] = { { sourceName = 'Sanglier des Tarides', amount = 300 } }
          _UNITS = { nameplate1 = { name = 'Sanglier des Tarides', hostile = true } }
        """)
        g._DIE()
        g._ADVANCE(1)
        line = [s.text for s in addon_sent(g) if s.text.startswith("D\t")][-1]
        assert line.split("\t")[11:13] == ["0", ""]
        assert g._NS.DeathSource() == "tueur d'après récap (récap présent), joueur non d'après autour"
        assert "sanglier des tarides" not in [k for k in g.WoWForeverGuildeDB.wanted]

    def test_death_by_a_player_seen_before_the_fight_is_wanted_even_if_names_were_secret(self):
        # Sa plaque de nom est passée hors combat (lisible) ; en combat la cible est secrète ; le récapitulatif ne donne
        # que son prénom. Le joueur vu dans les 10 dernières minutes est reconnu.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("""
          _GUILD = true
          _UNITS = { nameplate1 = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true } }
        """)
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate1")
        lua.execute("_UNITS = {}; _TARGET = { name = _SECRET, hostile = true }")
        g._FIRE("PLAYER_REGEN_DISABLED")
        g._FIRE("PLAYER_TARGET_CHANGED")
        lua.execute("""
          _RECAPS = { [1] = { { sourceName = 'Garrosh', amount = 900 } } }
          C_DeathInfo = { GetDeathRecapEvents = function(id) return _RECAPS[id] end }
        """)
        g._DIE()
        lua.execute("_TARGET = nil")
        g._ADVANCE(1)
        (line,) = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        fields = line.split("\t")
        assert fields[7] == "Garrosh Hurlenfer" and fields[11:13] == ["1", "WARRIOR"]
        assert g._NS.DeathSource() == "tueur d'après récap (récap présent), joueur oui d'après joueur vu"
        assert list(g.WoWForeverGuildeDB.errors.values()) == []
        # Vu il y a plus de dix minutes : oublié, le tueur redevient inconnu.
        lua.execute("_RECAPS[2] = _RECAPS[1]")
        g._ADVANCE(601)
        g._DIE()
        g._ADVANCE(1)
        line = [s.text for s in addon_sent(g) if s.text.startswith("D\t")][-1]
        assert line.split("\t")[11:13] == ["0", ""]
        assert g._NS.DeathSource() == "tueur d'après récap (récap présent), joueur inconnu"

    def test_death_keeps_the_remembered_player_when_the_client_clears_the_target(self):
        # Ciblé hors combat, puis le client vide la cible à la mort et il n'y a pas de récapitulatif : le souvenir
        # donne le tueur ET dit que c'est un joueur.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(
            "_GUILD = true; _TARGET = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true }"
        )
        g._FIRE("PLAYER_TARGET_CHANGED")
        lua.execute("_TARGET = nil")
        g._DIE()
        g._ADVANCE(1)
        (line,) = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        fields = line.split("\t")
        assert fields[7] == "Garrosh Hurlenfer" and fields[11:13] == ["1", "WARRIOR"]
        assert g._NS.DeathSource() == "tueur d'après mémoire (récap absent), joueur oui d'après mémoire"
        assert g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"].points == 1

    def test_one_death_is_announced_once_and_the_pvp_notice_wins(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        now = g._CLOCK.now
        pve = f"D	1	Player-1-00000JAI	Jaina	Portvaillant	MAGE	60	Sanglier des Tarides	Durotar		{now}	0		1411	0.4000	0.6000"
        pvp = f"D	1	Player-1-00000JAI	Jaina	Portvaillant	MAGE	60	Garrosh Hurlenfer	Durotar		{now + 5}	1	MAGE	1411	0.4000	0.6000"
        sounds = lambda: len(list(g._SOUNDS.values()))  # noqa: E731
        # Un ancien addon annonce deux fois la même mort, PvE puis PvP : l'avis JcJ remplace l'autre, un point.
        receive(lua, pve)
        toast = g.WoWForeverGuildeDeath
        assert "JcJ" not in toast.header.text and sounds() == 1
        receive(lua, pvp)
        assert "JcJ" in toast.header.text and sounds() == 2
        assert g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"].points == 1
        # Tout ce qui suit dans la minute est un doublon : ni popup, ni point (PvE comme PvP).
        receive(lua, pve)
        receive(lua, pvp.replace(str(now + 5), str(now + 9)))
        assert "JcJ" in toast.header.text and sounds() == 2
        assert g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"].points == 1
        # Une minute plus tard, c'est une autre mort.
        g._ADVANCE(60)
        receive(lua, pvp.replace(str(now + 5), str(now + 70)))
        assert sounds() == 3 and g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"].points == 2
        # À l'envoi : un second PLAYER_DEAD sans retour à la vie ne compte ni n'annonce rien.
        lua.execute("_GUILD = true")
        char = g._NS.char
        deaths = char.counters.deaths or 0
        g._DIE()
        g._FIRE("PLAYER_DEAD")
        g._ADVANCE(1)
        assert char.counters.deaths == deaths + 1
        assert len([s for s in addon_sent(g) if s.text.startswith("D	")]) == 1
        lua.execute("_UNITS.player = { name = 'Thrall', dead = true }")
        g._FIRE("PLAYER_ALIVE")  # esprit libéré : toujours mort
        g._FIRE("PLAYER_DEAD")
        assert char.counters.deaths == deaths + 1
        lua.execute("_UNITS.player = nil")
        g._FIRE("PLAYER_ALIVE")  # ressuscité sur place : la mort suivante compte
        g._FIRE("PLAYER_DEAD")
        assert char.counters.deaths == deaths + 2

    def test_pvp_death_notice_always_says_pvp_and_colors_the_killer(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("WoWForeverGuildeDB.settings.wantedAlerts = false")
        now = g._CLOCK.now
        pvp = f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\t\t{now}\t1\tMAGE\t1411\t0.4000\t0.6000"
        receive(lua, pvp)
        toast = g.WoWForeverGuildeDeath
        # Alertes Wanted coupées : l'avis dit quand même JcJ, sans la prime ; tueur coloré
        # à sa classe ; la phrase vient du même lot que les morts PvE.
        assert toast.shown is True and "JcJ" in toast.header.text
        assert toast.footer.text == "Niveau 60 · Mage · Durotar" and not toast.reward.shown
        assert (
            "|cff69ccf0Jaina Portvaillant|r" in toast.text.text
            and "|cff69ccf0Garrosh Hurlenfer|r" in toast.text.text
        )
        assert g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"].points == 1
        assert not any("Wanted :" in m for m in list(g._CHAT.values()))
        # Alertes actives : la prime remplace la mention.
        lua.execute("WoWForeverGuildeDB.settings.wantedAlerts = true")
        toast.shown = False  # le popup précédent a fait son temps
        receive(lua, pvp.replace("00000JAI", "00000JA2"))
        assert "JcJ" in toast.header.text
        assert toast.footer.text == "Niveau 60 · Mage · Durotar"
        assert toast.reward.shown and toast.reward.text == "Wanted · 2 points sur Garrosh Hurlenfer"
        # Mort PvE : ni JcJ ni couleur sur la créature.
        pve = f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tSanglier des Tarides\tDurotar\t\t{now}\t0\t\t1411\t0.4000\t0.6000"
        g._ADVANCE(60)  # une autre mort : dans la minute, l'annonce PvE d'un mort PvP serait un doublon
        receive(lua, pve)
        assert "JcJ" not in toast.header.text and toast.footer.text == "Niveau 60 · Mage · Durotar"
        assert (
            "|cff69ccf0Jaina Portvaillant|r" in toast.text.text
            and "|cffffffffSanglier" not in toast.text.text
        )

    def test_battlegrounds_and_arenas_neither_announce_deaths_nor_count_wanted(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("""
          _GUILD = true
          _INSTANCE = 'pvp'; _INSTANCE_NAME = 'Goulet des Chanteguerres'
          _TARGET = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true }
        """)
        g._FIRE("PLAYER_TARGET_CHANGED")
        g._DIE()
        g._ADVANCE(1)
        # La mort compte au journal, mais rien ne part, l'événement n'a pas de tueur joueur, le tableau reste vide.
        assert g._NS.char.counters.deaths == 1
        assert [s.text for s in addon_sent(g) if s.text.startswith("D\t")] == []
        death = [e for e in g._NS.char.events.values() if e.k == "death"][-1]
        assert death.player is None and death.kclass is None
        assert g._NS.DeathSource() == "mort en champ de bataille ou en arène : ni annonce, ni Wanted"
        assert list(g.WoWForeverGuildeDB.wanted.keys()) == []
        # Une victoire honorable en champ de bataille : le kill compte (événement marqué `bg`), mais ni prime, ni
        # tableau Wanted, ni message « K ».
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        assert (g._NS.char.counters.pk, g._NS.char.counters.bounty) == (1, None)
        (pk,) = [e for e in g._NS.char.events.values() if e.k == "pk"]
        assert (pk.name, pk.prime, pk.bg) == ("Garrosh Hurlenfer", 0, True)
        assert list(g.WoWForeverGuildeDB.wanted.keys()) == []
        assert [s.text for s in addon_sent(g) if s.text.startswith("K\t")] == []
        # De retour dehors, tout reprend (plus tard : deux kills du même nom dans la fenêtre ne comptent qu'une fois).
        lua.execute("_INSTANCE = nil; _INSTANCE_NAME = nil")
        g._ADVANCE(5)
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        assert g._NS.char.counters.pk == 2
        assert [e for e in g._NS.char.events.values() if e.k == "pk"][-1].bg is None
        g._DIE()
        lua.execute("_TARGET = nil")
        g._ADVANCE(1)
        (line,) = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        assert line.split("\t")[11:13] == ["1", "WARRIOR"]

    def test_death_by_a_player_marks_him_wanted_with_his_last_position(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        lua.execute("""
          _GUILD = true
          _MAP = { id = 1429, x = 0.25, y = 0.75 }
          _TARGET = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true }
        """)
        g._FIRE("PLAYER_TARGET_CHANGED")
        g._DIE()
        lua.execute("_TARGET = nil")
        g._ADVANCE(1)
        # La ligne « D » porte, après les neuf champs d'origine : tueur joueur, sa classe, carte, x, y du mort.
        (line,) = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        fields = line.split("\t")
        assert fields[7:10] == ["Garrosh Hurlenfer", "Forêt d'Elwynn", ""]
        assert fields[11:] == ["1", "WARRIOR", "1429", "0.2500", "0.7500"]
        death = [e for e in g._NS.char.events.values() if e.k == "death"][-1]
        assert (death.player, death.kclass, death.map, death.x, death.y) == (
            True,
            "WARRIOR",
            1429,
            0.25,
            0.75,
        )
        # Ma propre mort nourrit mon tableau tout de suite ; l'écho de mon message est un doublon.
        entry = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        assert (entry.name, entry["class"], entry.points, entry.kills) == (
            "Garrosh Hurlenfer",
            "WARRIOR",
            1,
            0,
        )
        assert (entry.last.victim, entry.last.map, entry.last.x, entry.last.zone) == (
            "Thrall Fils-de-Durotan",
            1429,
            0.25,
            "Forêt d'Elwynn",
        )
        assert any(
            "Wanted :" in m and "Garrosh Hurlenfer" in m and "Prime portée à 1" in m
            for m in list(g._CHAT.values())
        )
        receive(lua, line, "Thrall-Forever")
        assert entry.points == 1 and len(list(entry.victims.values())) == 1
        # L'avis de décès porte la prime : un seul cadre flottant, pas deux.
        toast = g.WoWForeverGuildeDeath
        assert toast.shown is True and "JcJ" in toast.header.text
        assert toast.footer.text == "Niveau 60 · Chaman · Forêt d'Elwynn"
        assert toast.reward.text == "Wanted · 1 point sur Garrosh Hurlenfer"
        # Tête de mort rouge sur la carte, là où il a frappé, avec la prime en chiffre.
        ((icon, pin),) = list(g._PINS.added.items())
        assert (pin.map, pin.x, pin.y) == (1429, 0.25, 0.75)
        assert icon.points.text == "1" and icon.alpha > 0.99
        assert icon.skull.texture == "Interface\\TargetingFrame\\UI-RaidTargetingIcons"
        # Il tue Jaina ailleurs : la prime monte (jamais remise à zéro), la tête de mort suit la dernière victime.
        jaina = f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\tOrgrimmar\t{g._CLOCK.now}\t1\tWARRIOR\t1411\t0.4000\t0.6000"
        toast.shown = False  # le popup précédent a fait son temps
        receive(lua, jaina)
        assert entry.points == 2 and len(list(entry.victims.values())) == 2
        assert (entry.last.victim, entry.last.map) == ("Jaina Portvaillant", 1411)
        ((icon, pin),) = list(g._PINS.added.items())
        assert (pin.map, pin.x, pin.y) == (1411, 0.4, 0.6) and icon.points.text == "2"
        assert toast.footer.text == "Niveau 60 · Mage · Durotar"
        assert toast.reward.shown and toast.reward.text == "Wanted · 2 points sur Garrosh Hurlenfer"
        g._NS.MapUI.ShowWantedTooltip(entry, icon)
        lines = list(g.GameTooltip.lines.values())
        assert lines[0] == "|cffffffffGarrosh Hurlenfer|r  WANTED"
        assert lines[1:5] == [
            "WARRIOR · prime de 2 points",
            "a tué |cff69ccf0Jaina Portvaillant|r ici · à l'instant",
            "Durotar · Orgrimmar",
            "Victimes : Jaina Portvaillant, Thrall Fils-de-Durotan",
        ]
        # Ancienne version en face (neuf champs) ou créature : avis de décès ordinaire, pas de prime.
        g._ADVANCE(6)
        assert not toast.shown
        receive(
            lua,
            f"D\t1\tPlayer-1-00000UTH\tUther\tLumière\tPALADIN\t58\tGarrosh Hurlenfer\tMarais\t\t{g._CLOCK.now}",
            "Uther-Forever",
        )
        assert (
            entry.points == 2
            and "JcJ" not in toast.header.text
            and toast.footer.text == "Niveau 58 · PALADIN · Marais"
        )
        receive(
            lua,
            f"D\t1\tPlayer-1-00000UTH\tUther\tLumière\tPALADIN\t58\tSanglier\tMarais\t\t{g._CLOCK.now}\t0\t\t1429\t0.1000\t0.1000",
            "Uther-Forever",
        )
        assert "sanglier" not in dict(g.WoWForeverGuildeDB.wanted)
        # Fenêtre /mf wanted : une ligne par ennemi, prime décroissante.
        g.SlashCmdList.WOWFOREVERGUILDE("wanted")
        assert g.WoWForeverGuildeWanted.shown is True
        rows = list(g._NS.WantedUI.Lines().values())
        assert (
            len(rows) == 1
            and "Garrosh Hurlenfer" in rows[0].text
            and "prime de 2 points" in rows[0].text
            and "Jaina" in rows[0].text
        )
        name, _, prime, killed, last, when = list(rows[0].cells.values())
        assert "Garrosh Hurlenfer" in name and "2 points" in prime and killed == ""
        assert "a tué" in last and "Jaina" in last and "Durotar" in last and when != ""
        assert [h.text for h in g.WoWForeverGuildeWanted.columnHeaders.values()] == [
            "Tête mise à prix",
            "Points",
            "Dernier fait",
        ]
        row = next(f for f in g._FRAMES.values() if f.post and f.entry)
        row.post.scripts.OnClick()
        form = g.WoWForeverGuildeBounties
        assert g._NS.UI.Shown("bounties") and form.editor.shown and form.name.text == "Garrosh Hurlenfer"
        assert form.gold.focused and form.kills.text == "1" and popup(g) is None
        # Cinq minutes plus tard la tête de mort a disparu ; la prime, elle, reste.
        g._ADVANCE(301)
        assert list(g._PINS.added.items()) == [] and entry.points == 2
        # Alertes Wanted décochées : ni prime dans l'avis, ni tête de mort, mais l'avis dit quand même JcJ (mort
        # PvP) ; recochées : la tête de mort revient si encore fraîche.
        g._NS.Wanted.SetAlerts(False)
        receive(
            lua,
            f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\t\t{g._CLOCK.now}\t1\tWARRIOR\t1411\t0.5000\t0.5000",
        )
        assert entry.points == 3 and list(g._PINS.added.items()) == [] and "JcJ" in toast.header.text
        assert toast.footer.text == "Niveau 60 · Mage · Durotar" and not toast.reward.shown
        g._NS.Wanted.SetAlerts(True)
        assert len(list(g._PINS.added.items())) == 1
        # L'export porte les nouveaux champs de la mort ; le tableau Wanted reste local (le site le recalcule).
        payload = decode_export(logout_code(lua))
        death = next(e for e in payload["characters"][0]["events"] if e["k"] == "death")
        assert (death["player"], death["kclass"], death["map"], death["x"], death["y"]) == (
            True,
            "WARRIOR",
            1429,
            0.25,
            0.75,
        )
        assert "wanted" not in payload and list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_death_line_drops_subzone_then_zone_to_stay_under_255_bytes(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("""
          _GUILD = true
          _SUBZONE = string.rep('Sous-zone interminable ', 12)
          _TARGET = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true }
        """)
        g._DIE()
        g._ADVANCE(1)
        (line,) = [s.text for s in addon_sent(g) if s.text.startswith("D\t")]
        assert len(line.encode("utf-8")) <= 255
        info = g._NS.ParseDeathLine(line)
        assert (info.zone, info.sub, info.player, info.kclass, info.map) == (
            "Forêt d'Elwynn",
            "",
            True,
            "WARRIOR",
            1429,
        )


class TestWantedKills:
    """Lot 2 : kills par la guilde (message de victoire honorable), message « K », poignée de main « W »."""

    def test_bounty_popup_shows_even_with_wanted_alerts_off(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; WoWForeverGuildeDB.settings.wantedAlerts = false")
        receive(
            lua,
            f"D	1	Player-1-00000JAI	Jaina	Portvaillant	MAGE	60	Garrosh Hurlenfer	Durotar		{g._CLOCK.now}	1	WARRIOR	1411	0.4000	0.6000",
        )
        toast = g.WoWForeverGuildeDeath
        toast.shown = False
        chat_before = len(list(g._CHAT.values()))
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        # Mon kill : popup or « Prime encaissée », sans ligne de chat.
        assert toast.shown is True and "Prime encaissée" in toast.header.text
        assert toast.reward.text == "1 point Wanted"
        assert (
            "|cff0070ddThrall Fils-de-Durotan|r" in toast.text.text and "Garrosh Hurlenfer" in toast.text.text
        )
        assert not any("Prime encaissée :" in m for m in list(g._CHAT.values())[chat_before:])
        # Le « K » d'un guildien pour un autre recherché : popup aussi.
        toast.shown = False
        receive(
            lua,
            f"K	1	Player-1-00000UTH	Uther Lumière	PALADIN	Vol'jin	3	1	{g._CLOCK.now}	1411	0.1000	0.2000	Durotar	Orgrimmar	SHAMAN",
            "Uther-Forever",
        )
        assert toast.shown is True and "Vol'jin" in toast.text.text
        assert toast.footer.text == "Durotar" and toast.reward.text == "3 points Wanted"
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_honorable_kill_is_read_from_the_retail_strings_links_and_unknown_messages(self):
        # Chaînes du client 12.0 (frFR), nom en lien de joueur, message des points reçus (même événement, pas un kill),
        # message d'une forme inconnue qui nomme un recherché.
        lua = boot()
        g = lua.globals()
        lua.execute("""
          COMBATLOG_HONORGAIN = "%s meurt (victoire honorable : %s). Vous gagnez %d points d’honneur."
          COMBATLOG_HONORGAIN_NO_RANK = "%s meurt (victoire honorable). Vous gagnez %d points d’honneur."
          COMBATLOG_HONORGAIN_EXHAUSTION1 = "%s meurt (victoire honorable : %s). Vous gagnez %d points d’honneur (bonus de %s de %s)."
        """)
        login(lua)
        lua.execute("_GUILD = true")
        receive(
            lua,
            f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\t\t{g._CLOCK.now}\t1\tWARRIOR\t1411\t0.4000\t0.6000",
        )
        entry = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        char = g._NS.char
        patterns = list(g._NS.Wanted.HonorPatterns().values())
        assert (
            patterns[0] == "^(.-) meurt %(victoire honorable : "
            and patterns[1] == "^(.-) meurt %(victoire honorable%)%. Vous gagnez "
        )
        assert g._NS.Wanted.HonorSource() == "aucun message cette session · victoires honorables lues : 2340"
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "|Hplayer:Garrosh Hurlenfer|h[Garrosh Hurlenfer]|h meurt (victoire honorable : Grunt). Vous gagnez 15 points d’honneur.",
        )
        assert (entry.kills, char.counters.pk, char.counters.bounty) == (1, 1, 1)
        assert g._NS.Wanted.HonorSource() == (
            "dernier message « Garrosh Hurlenfer meurt (victoire honorable : Grunt). Vous gagnez 15 points d’honneur. »"
            " → Garrosh Hurlenfer (motif) · victoires honorables lues : 2340"
        )
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Sylvanas meurt (victoire honorable). Vous gagnez 12 points d’honneur.",
        )
        assert char.counters.pk == 2
        # Les points reçus arrivent par le même événement : pas un kill.
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", "Vous avez reçu 27 points d’honneur.")
        assert char.counters.pk == 2
        assert g._NS.Wanted.HonorSource().endswith(
            "→ aucun joueur reconnu · victoires honorables lues : 2340"
        )
        # Forme inconnue : le seul recherché nommé compte ; nommé par son prénom aussi ; un inconnu, non.
        g._ADVANCE(61)
        garrosh_strikes_again(lua)
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", "Honneur : Garrosh Hurlenfer tombe sous vos coups (+14).")
        assert (entry.kills, char.counters.pk) == (2, 3)
        assert g._NS.Wanted.HonorSource().endswith(
            "→ Garrosh Hurlenfer (recherché) · victoires honorables lues : 2340"
        )
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", "Honneur : Sylvanas tombe sous vos coups (+14).")
        assert char.counters.pk == 3
        # Message secret : rien, mais /mf api le dit.
        lua.execute("_FIRE('CHAT_MSG_COMBAT_HONOR_GAIN', _SECRET)")
        assert char.counters.pk == 3 and g._NS.Wanted.HonorSource().startswith("dernier message « (secret) »")
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_kill_counter_is_a_safety_net_when_the_honor_message_is_missing(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        receive(
            lua,
            f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\t\t{g._CLOCK.now}\t1\tWARRIOR\t1411\t0.4000\t0.6000",
        )
        entry = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        char = g._NS.char
        # Le compteur bouge, aucun message : après le délai, le kill compte, nommé d'après la cible morte.
        lua.execute(
            "_TARGET = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true, dead = true }; _HK = 2341"
        )
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        lua.execute("_TARGET = nil")
        assert (char.counters.pk or 0) == 0
        g._ADVANCE(3)
        assert (entry.kills, char.counters.pk, char.counters.bounty) == (1, 1, 1)
        assert [e for e in char.events.values() if e.k == "pk"][-1].name == "Garrosh Hurlenfer"
        assert len(wanted_sent(g, "K")) == 1
        assert g._NS.Wanted.HonorSource() == (
            "dernier message « (aucun message), victoires honorables 2340 → 2341 » → Garrosh Hurlenfer (compteur)"
            " · victoires honorables lues : 2341"
        )
        # Message et compteur pour le même kill : une fois, dans les deux ordres.
        g._ADVANCE(61)
        garrosh_strikes_again(lua)
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        lua.execute("_HK = 2342")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert (entry.kills, char.counters.pk) == (2, 2)
        g._ADVANCE(61)
        garrosh_strikes_again(lua)
        lua.execute("_HK = 2343")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(1)
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        g._ADVANCE(3)
        assert (entry.kills, char.counters.pk) == (3, 3)
        # Un message d'une forme inconnue qui ne nomme personne, puis le compteur : le kill compte, sans nom (pas de Wanted).
        g._ADVANCE(61)
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", "Vous avez vaincu un adversaire.")
        lua.execute("_HK = 2344")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert (entry.kills, char.counters.pk) == (3, 4)
        last = [e for e in char.events.values() if e.k == "pk"][-1]
        assert (last.name, last.prime) == ("", 0)
        assert g._NS.Wanted.HonorSource().startswith(
            "dernier message « Vous avez vaincu un adversaire., victoires honorables 2343 → 2344 » → aucun joueur reconnu"
        )
        # Une cible morte alliée ne nomme pas le kill.
        g._ADVANCE(61)
        lua.execute(
            "_TARGET = { name = 'Uther Lumière', class = 'PALADIN', hostile = false, player = true, dead = true }; _HK = 2345"
        )
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert char.counters.pk == 5 and [e for e in char.events.values() if e.k == "pk"][-1].name == ""
        # Le compteur qui ne bouge pas, ou illisible : rien.
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert char.counters.pk == 5
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_dead_target_counts_the_kill_when_neither_message_nor_counter_spoke(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        receive(
            lua,
            f"D	1	Player-1-00000JAI	Jaina	Portvaillant	MAGE	60	Garrosh Hurlenfer	Durotar		{g._CLOCK.now}	1	WARRIOR	1411	0.4000	0.6000",
        )
        entry = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        char = g._NS.char
        toast = g.WoWForeverGuildeDeath
        toast.shown = False
        # Ciblé vivant, combat, puis son cadavre sous ma cible : rien ne parle, le kill compte après la fenêtre.
        lua.execute(
            "_TARGET = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true }"
        )
        g._FIRE("PLAYER_TARGET_CHANGED")
        g._FIRE("PLAYER_REGEN_DISABLED")
        lua.execute("_TARGET.dead = true")
        g._FIRE("UNIT_HEALTH", "target")
        assert (char.counters.pk or 0) == 0
        g._ADVANCE(3)
        assert (entry.kills, char.counters.pk, char.counters.bounty) == (1, 1, 1)
        assert toast.shown is True and "Prime encaissée" in toast.header.text
        assert g._NS.Wanted.HonorSource().startswith(
            "dernier message « (cadavre de Garrosh Hurlenfer ciblé, ni message ni compteur) » → Garrosh Hurlenfer (cadavre)"
        )
        # Le même cadavre, re-ciblé ou à la fin du combat : une seule fois.
        g._FIRE("PLAYER_TARGET_CHANGED")
        g._FIRE("PLAYER_REGEN_ENABLED")
        g._ADVANCE(3)
        assert (entry.kills, char.counters.pk) == (1, 1)
        # Le message de victoire honorable qui arrive juste après ne compte pas deux fois.
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        assert (entry.kills, char.counters.pk) == (1, 1)
        # Message pendant la fenêtre du cadavre : le message compte, le cadavre se tait.
        g._ADVANCE(120)
        garrosh_strikes_again(lua)
        lua.execute(
            "_TARGET = { name = 'Garrosh Hurlenfer', class = 'WARRIOR', hostile = true, player = true }"
        )
        g._FIRE("PLAYER_TARGET_CHANGED")
        lua.execute("_TARGET.dead = true")
        g._FIRE("UNIT_HEALTH", "target")
        g._ADVANCE(1)
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        g._ADVANCE(3)
        assert (entry.kills, char.counters.pk) == (2, 2)
        assert [e for e in char.events.values() if e.k == "pk"][-1].name == "Garrosh Hurlenfer"
        # Un cadavre jamais ciblé vivant, ou allié, ne compte pas.
        g._ADVANCE(120)
        lua.execute(
            "_TARGET = { name = 'Sylvanas', class = 'HUNTER', hostile = true, player = true, dead = true }"
        )
        g._FIRE("PLAYER_TARGET_CHANGED")
        g._ADVANCE(3)
        lua.execute("_TARGET = { name = 'Uther Lumière', class = 'PALADIN', hostile = false, player = true }")
        g._FIRE("PLAYER_TARGET_CHANGED")
        lua.execute("_TARGET.dead = true")
        g._FIRE("UNIT_HEALTH", "target")
        g._ADVANCE(3)
        assert char.counters.pk == 2
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_mf_prime_rehearses_the_popup_without_recording(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        g.SlashCmdList.WOWFOREVERGUILDE("prime Garrosh")
        assert g.WoWForeverGuildeDeath is None  # aucun popup : le cadre n'a même pas été construit
        assert any("n'est pas au tableau (0 recherchés : aucun)" in m for m in list(g._CHAT.values()))
        receive(
            lua,
            f"D	1	Player-1-00000JAI	Jaina	Portvaillant	MAGE	60	Garrosh Hurlenfer	Durotar		{g._CLOCK.now}	1	WARRIOR	1411	0.4000	0.6000",
        )
        g.WoWForeverGuildeDeath.shown = False  # l'avis de décès a fait son temps
        g.SlashCmdList.WOWFOREVERGUILDE("prime garrosh")
        toast = g.WoWForeverGuildeDeath
        assert toast.shown is True and "Prime encaissée" in toast.header.text
        assert "Garrosh Hurlenfer" in toast.text.text and toast.reward.text == "1 point Wanted"
        assert any("Essai : popup pour" in m and "(prime de 1 point)" in m for m in list(g._CHAT.values()))
        char = g._NS.char
        assert (char.counters.pk or 0) == 0 and wanted_sent(g, "K") == []
        assert g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"].kills == 0
        g.SlashCmdList.WOWFOREVERGUILDE("prime")
        assert any("/mf prime <nom>" in m for m in list(g._CHAT.values()))
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_everyone_reads_the_same_phrase_for_the_same_event(self):
        def client(random_seed):
            """Un guildien de plus : son propre tirage au hasard ne doit rien changer à la phrase affichée."""
            lua = boot()
            login(lua)
            lua.execute(f"_GUILD = true; math.randomseed({random_seed})")
            return lua, lua.globals()

        def line(*fields):
            return "\t".join(str(field) for field in fields)

        def shown(lua):
            toast = lua.globals().WoWForeverGuildeDeath
            return toast.text.text, toast.footer.text

        now = 1764000100
        # Avis de décès : la graine est le mort et l'heure de sa mort, portés par le message.
        death = line(
            "D", 1, "Player-1-00000JAI", "Jaina", "Portvaillant", "MAGE", 60, "Sanglier", "Durotar", "", now
        )
        texts = set()
        for random_seed in (1, 2, 3):
            lua, _ = client(random_seed)
            receive(lua, death + "\t0\t\t1411\t0.4000\t0.6000")
            texts.add(shown(lua))
        assert len(texts) == 1
        # D'une mort à l'autre, la phrase change : le choix reste varié.
        variety = set()
        for offset in range(12):
            lua, _ = client(1)
            receive(lua, line(death.rsplit("\t", 1)[0], now + offset) + "\t0\t\t1411\t0.4000\t0.6000")
            variety.add(shown(lua)[0])
        assert len(variety) >= 6

        # Kill à plusieurs : chaque chasseur annonce le sien, à une seconde près, et les annonces n'arrivent pas
        # dans le même ordre partout. Une seule annonce, la même phrase, les mêmes noms dans le même ordre.
        hunters = [
            ("Player-1-00000VAR", "Varian Wrynn", "WARRIOR", "Varian-Forever", now + 1),
            ("Player-1-00000JAI", "Jaina Portvaillant", "MAGE", "Jaina-Forever", now),
            ("Player-1-00000UTH", "Uther Lumière", "PALADIN", "Uther-Forever", now + 2),
        ]

        def kill(order, victim="Sylvanas", pack=hunters):
            lua, g = client(sum(order))
            popups = 0
            toast = None
            for index in order:
                guid, name, cls, sender, t = pack[index]
                receive(lua, line("H", 1, guid, name, cls, victim, t, "Durotar", "", ""), sender)
                toast = g.WoWForeverGuildeFeed1
                popups += 1 if toast.shown else 0
                toast.shown = True  # reste à l'écran : les suivants le complètent sur place
            assert g._NS.UI.ToastSource().count("affiché") == 1  # un seul popup, jamais remis en file
            assert g._NS.Cut("é" * 40, 61) == "é" * 30 and g._NS.Cut("abc", 60) == "abc"
            assert list(g.WoWForeverGuildeDB.errors.values()) == []
            entry = g.WoWForeverGuildeDB.history[1]
            assert entry.text == toast.item.text and entry.footer == toast.footer.text
            return entry.text, entry.footer

        orders = [(0, 1, 2), (2, 1, 0), (1, 2, 0), (1, 0, 2)]
        results = {kill(order) for order in orders}
        assert len(results) == 1
        (text, footer) = next(iter(results))
        assert "Jaina Portvaillant|r, |cffffffffUther Lumière|r et |cffffffffVarian Wrynn|r" in text
        assert footer == "Durotar"
        # Sans le nom de la victime (le jeu ne le donne pas toujours) : pareil.
        assert len({kill(order, victim="") for order in orders}) == 1
        # Un raid : cinq noms au plus, les mêmes chez tous (les premiers par ordre alphabétique).
        raid = [
            (f"Player-1-0000{i:04d}", name, "WARRIOR", f"{name}-Forever", now + i % 3)
            for i, name in enumerate(["Zaela", "Baine", "Cairne", "Drek", "Eitrigg", "Anduin", "Falstad"])
        ]
        forward = kill(tuple(range(7)), pack=raid)
        backward = kill(tuple(reversed(range(7))), pack=raid)
        assert forward == backward
        assert (
            "Anduin|r, |cffffffffBaine|r, |cffffffffCairne|r, |cffffffffDrek|r et |cffffffffEitrigg|r"
            in forward[0]
        )
        assert "Zaela" not in forward[0] and "Falstad" not in forward[0]

        # Prime encaissée : le « K » du chasseur, ou celui d'un coéquipier une seconde après, donnent la même phrase.
        def bounty(guid, name, cls, sender, t):
            lua, _ = client(t)
            receive(
                lua,
                line(
                    "K",
                    1,
                    guid,
                    name,
                    cls,
                    "Vol'jin",
                    3,
                    1,
                    t,
                    1411,
                    "0.1000",
                    "0.2000",
                    "Durotar",
                    "Orgrimmar",
                    "SHAMAN",
                ),
                sender,
            )
            text, footer = shown(lua)
            assert (
                footer == "Durotar" and lua.globals().WoWForeverGuildeDeath.reward.text == "3 points Wanted"
            )
            return text.replace(name, "X")

        assert bounty("Player-1-00000UTH", "Uther Lumière", "PALADIN", "Uther-Forever", now) == bounty(
            "Player-1-00000UTH", "Uther Lumière", "PALADIN", "Uther-Forever", now
        )
        first = bounty("Player-1-00000UTH", "Uther Lumière", "PALADIN", "Uther-Forever", now)
        mate = bounty("Player-1-00000JAI", "Jaina Portvaillant", "MAGE", "Jaina-Forever", now + 1)
        assert first.replace("|cffffffff", "").replace("|cff69ccf0", "") == mate.replace(
            "|cffffffff", ""
        ).replace("|cff69ccf0", "")

    def test_popup_phrases_agree_with_whoever_fills_them(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        fill = g._NS.Phrases.Fill
        # « de » et « à » se contractent ou s'élident selon le nom : une cause de mort porte son article.
        template = "Sur recommandation {de_tueur}, face {a_tueur}."
        assert [
            fill(template, lua.table(tueur=killer)) for killer in ("le feu", "une chute", "Arthas", "Hogger")
        ] == [
            "Sur recommandation du feu, face au feu.",
            "Sur recommandation d'une chute, face à une chute.",
            "Sur recommandation d'Arthas, face à Arthas.",
            "Sur recommandation de Hogger, face à Hogger.",
        ]
        # Majuscule en tête de chaque phrase, même quand un nom commun l'ouvre.
        roles = lua.table(personnage="Thrall", tueur="une chute")
        assert fill("{personnage} a tenté un truc. {tueur} a dit non.", roles) == (
            "Thrall a tenté un truc. Une chute a dit non."
        )
        # Kill à plusieurs : le verbe suit.
        template = "{tueur} {a|ont} livré."
        assert fill(template, lua.table(tueur="Thrall")) == "Thrall a livré."
        assert fill(template, lua.table(tueur="Thrall et Jaina"), True) == "Thrall et Jaina ont livré."
        # Un nom coloré s'élide d'après son nom nu.
        colored = lua.table(tueur=lua.table(plain="Uther", shown="|cfff58cbaUther|r"))
        assert fill("Victoire {de_tueur}.", colored) == "Victoire d'|cfff58cbaUther|r."
        # Tous les lots, avec chaque sorte de tueur : aucune variable oubliée, aucune faute de contraction.
        text = lua.eval("""(function()
          local ns, out = _NS, {}
          for _, killer in ipairs({ "le feu", "une chute", "l'épuisement", "quelque chose", "Sanglier des Tarides", "Arthas" }) do
            for _, t in ipairs(ns.PHRASES) do
              out[#out + 1] = ns.Phrases.Fill(t, { personnage = "un adversaire", tueur = killer })
            end
          end
          for _, plural in ipairs({ false, true }) do
            for _, t in ipairs(ns.KILL_PHRASES) do
              local hunters = plural and "Thrall et Uther" or "Uther"
              out[#out + 1] = ns.Phrases.Fill(t, { personnage = "un adversaire", tueur = hunters }, plural)
            end
          end
          for _, t in ipairs(ns.BOUNTY_PHRASES) do
            out[#out + 1] = ns.Phrases.Fill(t, { chasseur = "Uther", ennemi = "Arthas" })
          end
          return table.concat(out, "\\n")
        end)()""")
        lines = text.split("\n")
        assert len(lines) == 6 * 20 + 2 * 12 + 10
        for line in lines:
            assert line[0].isupper() and line[-1] in ".?!", line
            for wrong in (
                "{",
                "}",
                " de le feu",
                " à le feu",
                " de un",
                " de Arthas",
                " de Uther",
                ". u",
                ". l",
                ". q",
            ):
                assert wrong not in line, line
        assert not any("Thrall et Uther a " in line or "Thrall et Uther vient" in line for line in lines)
        # Les avis de décès ont leur source à la racine du dépôt : les deux listes restent identiques.
        source = (ADDON_DIR.parents[1] / "templates-morts").read_text(encoding="utf-8").splitlines()
        assert source == list(g._NS.PHRASES.values())

    def test_every_honorable_kill_outside_battlegrounds_is_announced(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        honor = "Sylvanas meurt, victoire honorable (Points d'honneur estimés : 50)"
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", honor)
        toast = g.WoWForeverGuildeFeed1
        # Le fil des victoires honorables, chasseur et victime dedans ; le pied dit où.
        assert toast.shown is True and "Victoire honorable" in toast.header.text
        assert "Sylvanas" in toast.text.text and "{" not in toast.text.text
        assert "|cff0070ddThrall Fils-de-Durotan|r" in toast.text.text
        assert toast.footer.text == "Forêt d'Elwynn"
        (h,) = wanted_sent(g, "H")
        assert h.split("	")[:8] == [
            "H",
            "1",
            "Player-1-000ABC01",
            "Thrall Fils-de-Durotan",
            "SHAMAN",
            "Sylvanas",
            str(g._CLOCK.now),
            "Forêt d'Elwynn",
        ]
        assert wanted_sent(g, "K") == [] and "sylvanas" not in dict(g.WoWForeverGuildeDB.wanted)
        # Mon écho ne refait pas de popup. Crédit de groupe : le « H » d'un coéquipier pour la même victime n'en
        # fait pas un second, il ajoute son nom au mien (même phrase, accordée au pluriel) ; sa répétition ne
        # change rien.
        toast.shown = False
        receive(lua, h, "Thrall-Forever")
        assert toast.shown is False
        toast.shown = True
        mate = f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE	Sylvanas	{g._CLOCK.now}	Durotar		"
        receive(lua, mate)
        assert toast.footer.text == "Forêt d'Elwynn"
        # Les chasseurs par ordre alphabétique, pas par ordre d'arrivée : la même liste chez tous.
        assert "|cff69ccf0Jaina Portvaillant|r et |cff0070ddThrall Fils-de-Durotan|r" in toast.text.text
        toast.shown = False
        receive(lua, mate)
        assert toast.shown is False and len(wanted_sent(g, "H")) == 1
        g._ADVANCE(20)
        # Le kill d'un guildien sur un autre joueur : popup chez moi, chasseur et victime à leur couleur de classe.
        receive(
            lua,
            f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE	Nazgrel	{g._CLOCK.now}	Durotar	Tranchecolline	SHAMAN",
        )
        assert toast.shown is True and "Victoire honorable" in toast.header.text
        assert toast.footer.text == "Durotar"
        assert (
            "|cff0070ddNazgrel|r" in toast.text.text and "|cff69ccf0Jaina Portvaillant|r" in toast.text.text
        )
        assert len(wanted_sent(g, "H")) == 1  # je ne relaie rien
        # Les victoires disposent de leur propre réglage.
        g.WoWForeverGuildeDB.settings.showKills = False
        toast.shown = False
        receive(
            lua,
            f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE	Rexxar	{g._CLOCK.now}	Durotar		",
        )
        assert toast.shown is False
        g.WoWForeverGuildeDB.settings.showKills = True
        # En champ de bataille : le kill compte, mais ni popup ni message.
        lua.execute('_INSTANCE = "pvp"')
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN", "Saurfang meurt, victoire honorable (Points d'honneur estimés : 50)"
        )
        assert toast.shown is False and len(wanted_sent(g, "H")) == 1
        assert g._NS.char.counters.pk == 2
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_player_killed_again_gets_a_new_popup_and_rapid_kills_share_the_feed(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        honor = "Sylvanas meurt, victoire honorable (Points d'honneur estimés : 50)"
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", honor)
        toast = g.WoWForeverGuildeFeed1
        assert toast.shown is True and len(wanted_sent(g, "H")) == 1
        # Elle revient et je la retue 30 s plus tard : nouveau popup, nouveau « H » (avant : rien pendant 60 s).
        g._ADVANCE(30)
        toast.shown = False
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", honor)
        assert toast.shown is True and len(wanted_sent(g, "H")) == 2
        # Chez un guildien, pareil : deux kills de Jaina sur Nazgrel à 30 s d'écart font deux popups, mais la
        # répétition du second (même chasseur, même heure de kill), même 40 s après, n'en refait pas.
        g._ADVANCE(30)
        first = f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE	Nazgrel	{g._CLOCK.now}	Durotar		"
        toast.shown = False
        receive(lua, first)
        assert toast.shown is True
        g._ADVANCE(30)
        second = f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE	Nazgrel	{g._CLOCK.now}	Durotar		"
        toast.shown = False
        receive(lua, second)
        assert toast.shown is True
        g._ADVANCE(40)
        toast.shown = False
        receive(lua, second)
        assert toast.shown is False
        # Le « H » d'un coéquipier pour le même kill (autre chasseur, quelques secondes après) : pas de second
        # popup, son nom s'ajoute à celui déjà affiché ; sa répétition tardive ne refait rien.
        g._ADVANCE(60)
        kill = g._CLOCK.now
        receive(
            lua,
            f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE	Rexxar	{kill}	Durotar		",
        )
        assert toast.shown is True and "Rexxar" in toast.text.text
        g._ADVANCE(2)
        mate = f"H	1	Player-1-00000UTH	Uther Lumière	PALADIN	Rexxar	{kill + 1}	Durotar		"
        receive(lua, mate, "Uther-Forever")
        assert toast.footer.text == "Durotar" and "Rexxar" in toast.text.text
        assert "|cff69ccf0Jaina Portvaillant|r et |cffffffffUther Lumière|r" in toast.text.text
        third = f"H	1	Player-1-00000VAR	Varian Wrynn	WARRIOR	Rexxar	{kill + 2}	Durotar		"
        receive(lua, third, "Varian-Forever")
        assert (
            "|cff69ccf0Jaina Portvaillant|r, |cffffffffUther Lumière|r et |cffffffffVarian Wrynn|r"
            in toast.text.text
        )
        g._ADVANCE(30)
        toast.shown = False
        receive(lua, mate, "Uther-Forever")
        assert toast.shown is False
        # Les deux victoires arrivent sur deux lignes, chacune a ses propres quatre secondes.
        g._ADVANCE(60)
        receive(
            lua,
            f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE	Saurfang	{g._CLOCK.now}	Durotar		",
        )
        g._ADVANCE(1)
        receive(
            lua,
            f"H	1	Player-1-00000UTH	Uther Lumière	PALADIN	Zaela	{g._CLOCK.now}	Durotar		",
            "Uther-Forever",
        )
        assert "Zaela" in toast.text.text and "Saurfang" in g.WoWForeverGuildeFeed2.text.text
        g._ADVANCE(2)
        assert g.WoWForeverGuildeFeed2.shown
        g._ADVANCE(1)
        assert toast.shown and "Zaela" in toast.text.text and not g.WoWForeverGuildeFeed2.shown
        source = g._NS.UI.ToastSource()
        assert "il y a 4 s affiché « Jaina Portvaillant abat Saurfang · Durotar »" in source
        assert "il y a 3 s affiché « Uther Lumière abat Zaela · Durotar »" in source
        assert source.endswith("fil : 1")
        g._ADVANCE(1)
        assert not toast.shown
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_kills_in_a_row_make_a_double_kill_then_a_rampage_heard_by_the_guild(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")

        def kill(name):
            g._FIRE(
                "CHAT_MSG_COMBAT_HONOR_GAIN",
                f"{name} meurt, victoire honorable (Points d'honneur estimés : 50)",
            )

        def sounds():
            return [path.rsplit("\\", 1)[-1] for path in g._SOUND_FILES.values()]

        def honor(guid, by, cls, victim, t, streak):
            return f"H\t1\tPlayer-1-{guid}\t{by}\t{cls}\t{victim}\t{t}\tDurotar\t\t\t{streak}"

        # Un kill seul : pas de série, rien dans le « H », le cadre n'est même pas construit.
        kill("Sylvanas")
        assert g.WoWForeverGuildeStreak is None and sounds() == []
        assert len(wanted_sent(g, "H")[-1].split("\t")) == 10
        # Le deuxième à moins de 18 s : double kill, texte et voix, et la série part dans le « H ».
        g._ADVANCE(10)
        kill("Nazgrel")
        streak = g.WoWForeverGuildeStreak
        assert streak.shown is True and streak.title.text == "DOUBLE KILL !"
        assert streak.names.text == "|cff0070ddThrall Fils-de-Durotan|r"
        assert sounds() == ["double-kill.mp3"]
        assert g._SOUND_FILES[1] == "Interface\\AddOns\\WoWForeverGuilde\\Sounds\\double-kill.mp3"
        assert wanted_sent(g, "H")[-1].split("\t")[10] == "2"
        # Mon écho ne rejoue rien ; puis un palier par kill : triple, killing spree, dominating, rampage.
        receive(lua, wanted_sent(g, "H")[-1], "Thrall-Forever")
        assert sounds() == ["double-kill.mp3"]
        for name in ("Rexxar", "Saurfang", "Zaela", "Garrosh"):
            g._ADVANCE(17)
            kill(name)
        assert sounds() == [
            "double-kill.mp3",
            "triple-kill.mp3",
            "killing-spree.mp3",
            "dominating.mp3",
            "rampage.mp3",
        ]
        assert streak.title.text == "RAMPAGE !" and wanted_sent(g, "H")[-1].split("\t")[10] == "6"
        # Le texte s'efface seul ; passé 18 s sans kill, la série repart de zéro.
        g._ADVANCE(5)
        assert streak.shown is False
        g._ADVANCE(14)
        kill("Kargath")
        assert streak.shown is False and len(sounds()) == 5
        assert len(wanted_sent(g, "H")[-1].split("\t")) == 10

        # La série d'un guildien arrive par son « H » : affichée telle quelle, une fois (sa répétition ne rejoue rien).
        g._ADVANCE(60)
        now = g._CLOCK.now
        jaina = honor("00000JAI", "Jaina Portvaillant", "MAGE", "Rexxar", now, 3)
        receive(lua, jaina)
        assert streak.shown is True and streak.title.text == "TRIPLE KILL !"
        assert streak.names.text == "|cff69ccf0Jaina Portvaillant|r" and sounds()[-1] == "triple-kill.mp3"
        receive(lua, jaina)
        assert len(sounds()) == 6
        # Kill à plusieurs : le coéquipier du même kill, au même palier, ajoute son nom sans rejouer la voix ;
        # une série plus courte pour la même victime est ignorée.
        receive(lua, honor("00000UTH", "Uther Lumière", "PALADIN", "Rexxar", now + 1, 3), "Uther-Forever")
        assert streak.names.text == "|cff69ccf0Jaina Portvaillant|r et |cffffffffUther Lumière|r"
        receive(lua, honor("00000VAR", "Varian Wrynn", "WARRIOR", "Rexxar", now + 1, 2), "Varian-Forever")
        assert streak.title.text == "TRIPLE KILL !" and len(sounds()) == 6
        # Le « K » d'une prime porte la série lui aussi (dernier champ).
        g._ADVANCE(30)
        beeps = len(list(g._SOUNDS.values()))
        receive(
            lua,
            f"K\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tGarrosh\t1\t1\t{g._CLOCK.now}\t\t\t\tDurotar\t\tWARRIOR\t4",
        )
        # La voix de la série l'emporte : la prime du même kill reste muette (ni voix ni bip).
        assert streak.title.text == "KILLING SPREE !" and sounds()[-1] == "killing-spree.mp3"
        assert len(sounds()) == 7 and len(list(g._SOUNDS.values())) == beeps
        # Au-delà du dernier palier (8), le monster kill se rejoue.
        for n in (7, 8, 9):
            g._ADVANCE(30)
            receive(lua, honor("00000JAI", "Jaina Portvaillant", "MAGE", "Saurfang", g._CLOCK.now, n))
        assert streak.title.text == "MONSTER KILL !"
        assert sounds()[-3:] == ["unstoppable.mp3", "monster-kill.mp3", "monster-kill.mp3"]

        # Réglages : la voix coupée, le texte reste ; le texte coupé, plus rien.
        settings = g.WoWForeverGuildeDB.settings
        settings.soundStreaks = False
        g._ADVANCE(30)
        receive(lua, honor("00000JAI", "Jaina Portvaillant", "MAGE", "Zaela", g._CLOCK.now, 2))
        assert streak.shown is True and streak.title.text == "DOUBLE KILL !" and len(sounds()) == 10
        settings.showStreaks = False
        g._ADVANCE(30)
        receive(lua, honor("00000JAI", "Jaina Portvaillant", "MAGE", "Kargath", g._CLOCK.now, 5))
        assert streak.shown is False and len(sounds()) == 10
        # /mf serie 4 : essai du texte et de la voix, même réglages coupés ; fichier absent, le diagnostic le dit.
        lua.execute("_SOUND_FILES_PRESENT = false")
        g.SlashCmdList.WOWFOREVERGUILDE("serie 4")
        assert streak.shown is True and streak.title.text == "KILLING SPREE !"
        assert sounds()[-1] == "killing-spree.mp3"
        assert "killing-spree.mp3 : pas joué" in g._NS.UI.StreakSource()
        assert any("Essai : KILLING SPREE !" in m for m in list(g._CHAT.values()))
        # En champ de bataille : ni série ni voix.
        settings.showStreaks, settings.soundStreaks = True, True
        lua.execute('_INSTANCE = "pvp"')
        g._ADVANCE(60)
        count = len(sounds())
        kill("Sylvanas")
        g._ADVANCE(5)
        kill("Nazgrel")
        assert len(sounds()) == count
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_cashed_bounty_has_its_voice_instead_of_the_beep(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")

        def bounty(enemy, points):
            g._ADVANCE(120)
            now = g._CLOCK.now
            receive(
                lua,
                f"K\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\t{enemy}\t{points}\t1\t{now}\t\t\t\tDurotar\t\tWARRIOR",
            )
            return (
                [path.rsplit("\\", 1)[-1] for path in g._SOUND_FILES.values()],
                len(list(g._SOUNDS.values())),
            )

        # Une prime : sa voix, sans le bip ; à partir de 3 points, la voix des grosses primes.
        # Une petite prime (1 ou 2 points) : l'une de ses deux voix, tirée d'après la phrase, donc la même chez
        # tous les guildiens ; sur plusieurs primes, les deux sortent.
        small = {"wicked-sick.mp3", "godlike.mp3"}
        files, beeps = bounty("Garrosh", 1)
        assert len(files) == 1 and files[0] in small and beeps == 0
        files, beeps = bounty("Nazgrel", 2)
        assert len(files) == 2 and files[1] in small and beeps == 0
        for enemy in ["Sylvanas", "Thrall", "Voljin", "Cairne", "Baine", "Rokhan", "Eitrigg", "Grom"]:
            files, beeps = bounty(enemy, 1)
        assert set(files) == small and beeps == 0
        assert bounty("Rexxar", 3)[0][-1] == "holy-shit.mp3"
        assert "Prime encaissée" in g.WoWForeverGuildeDeath.header.text
        # Fichier absent : le bip habituel revient ; voix décochées : le bip, sans rien demander au jeu.
        lua.execute("_SOUND_FILES_PRESENT = false")
        files, beeps = bounty("Saurfang", 1)
        assert beeps == 1
        g.WoWForeverGuildeDB.settings.soundStreaks = False
        assert bounty("Zaela", 5) == (files, 2)
        # Ni voix ni son des morts : silence.
        g.WoWForeverGuildeDB.settings.soundDeaths = False
        assert bounty("Kargath", 1) == (files, 2)
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_streak_is_announced_even_when_a_teammate_already_announced_the_kill(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        honor = "{} meurt, victoire honorable (Points d'honneur estimés : 50)"
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", honor.format("Sylvanas"))
        assert len(wanted_sent(g, "H")) == 1
        # Le « H » de Jaina pour Nazgrel arrive avant mon propre message de victoire : son popup est passé, mais
        # mon kill prolonge ma série, je l'annonce quand même pour que la guilde l'entende.
        g._ADVANCE(8)
        receive(
            lua, f"H\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tNazgrel\t{g._CLOCK.now}\tDurotar\t\t"
        )
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", honor.format("Nazgrel"))
        sent = wanted_sent(g, "H")
        assert len(sent) == 2 and sent[-1].split("\t")[5] == "Nazgrel" and sent[-1].split("\t")[10] == "2"
        assert g.WoWForeverGuildeStreak.title.text == "DOUBLE KILL !"
        # Sans série, rien de changé : le popup déjà passé par un coéquipier ne fait pas de « H ».
        g._ADVANCE(60)
        receive(
            lua, f"H\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tRexxar\t{g._CLOCK.now}\tDurotar\t\t"
        )
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", honor.format("Rexxar"))
        assert len(wanted_sent(g, "H")) == 2
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_the_kill_log_of_the_session_goes_to_the_site_with_the_errors(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        assert g._NS.Wanted.KillLog() == ""
        # Un kill lu dans le message, un message illisible (valeur secrète en combat), un « H » reçu.
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN", "Sylvanas meurt, victoire honorable (Points d'honneur estimés : 50)"
        )
        lua.execute("_COMBAT = true")
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", "Vous avez vaincu un adversaire.")
        lua.execute("_COMBAT = false")
        receive(
            lua, f"H\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tNazgrel\t{g._CLOCK.now}\tDurotar\t\t"
        )
        lines = g._NS.Wanted.KillLog().split(" | ")
        assert [line.split(" ", 1)[1] for line in lines] == [
            "message « Sylvanas meurt, victoire honorable (Points d'honne » → Sylvanas (motif)",
            "kill « Sylvanas » : popup, H accepté",
            "combat message « Vous avez vaincu un adversaire. » → aucun nom",
            "reçu H de Jaina Portvaillant : Nazgrel → popup",
        ]
        # Rien de noté tant qu'on joue ; à la déconnexion, le journal est rangé parmi les relevés (où = « vh »),
        # pas parmi les erreurs, et part au site avec elles.
        assert list(g.WoWForeverGuildeDB.errors.values()) == []
        assert list(g.WoWForeverGuildeDB.reports.values()) == []
        (exported,) = decode_export(logout_code(lua))["errors"]
        assert exported["where"] == "vh" and "kill « Sylvanas » : popup, H accepté" in exported["error"]
        (entry,) = list(g.WoWForeverGuildeDB.reports.values())
        assert entry.where == "vh" and list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_kill_the_game_does_not_name_is_announced_and_named_afterwards(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        char = g._NS.char
        # Forever : « Vous avez reçu 5 points d'honneur. », sans nom, et je survole un coéquipier mort dans les
        # cadres de groupe : il n'est pas la victime. Le kill s'annonce quand même, « un adversaire ».
        lua.execute(
            "_UNITS.mouseover = { name = 'Morgul', class = 'MAGE', hostile = false, player = true, dead = true }; _HK = 2341"
        )
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", "Vous avez reçu 5 points d’honneur.")
        g._ADVANCE(3)
        toast = g.WoWForeverGuildeFeed1
        assert toast.shown is True and "Victoire honorable" in toast.header.text
        assert toast.footer.text == "Forêt d'Elwynn" and "n adversaire" in toast.text.text
        assert "Morgul" not in toast.text.text and "{" not in toast.text.text
        (h,) = wanted_sent(g, "H")
        kill = g._CLOCK.now
        assert h.split("\t")[5:7] == ["", str(kill)] and char.counters.pk == 1
        assert "mouseover joueur mort allié" in g._NS.Wanted.KillLog()
        # Le nom arrive après les quatre secondes du fil. L'historique et le « H » sont corrigés
        # pour le même kill, sans rejouer l'annonce.
        lua.execute("_UNITS.mouseover = nil")
        lua.execute("_TARGET = { name = 'Garrosh', class = 'WARRIOR', hostile = true, player = true }")
        g._FIRE("PLAYER_TARGET_CHANGED")
        g._ADVANCE(2)
        lua.execute("_TARGET.dead = true")
        g._FIRE("UNIT_HEALTH", "target")
        g._ADVANCE(3)
        assert char.counters.pk == 1
        assert not toast.shown
        history = g.WoWForeverGuildeDB.history
        assert len(history) == 1 and history[1].footer == "Forêt d'Elwynn"
        assert "Garrosh" in history[1].text and "n adversaire" not in history[1].text
        sent = wanted_sent(g, "H")
        assert len(sent) == 2 and sent[1].split("\t")[5:7] == ["Garrosh", str(kill)]
        # Chez un guildien : un « H » sans nom fait un popup ; celui d'un coéquipier du chasseur s'y ajoute ; le nom
        # qui suit (même chasseur, même heure de kill) le complète sans en refaire un.
        g._ADVANCE(120)
        t = g._CLOCK.now
        receive(lua, f"H\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\t\t{t}\tDurotar\t\t")
        assert toast.footer.text == "Durotar" and "n adversaire" in toast.text.text
        g._ADVANCE(1)
        receive(
            lua, f"H\t1\tPlayer-1-00000UTH\tUther Lumière\tPALADIN\t\t{t + 1}\tDurotar\t\t", "Uther-Forever"
        )
        assert "n adversaire" in toast.text.text
        assert "|cff69ccf0Jaina Portvaillant|r et |cffffffffUther Lumière|r" in toast.text.text
        g._ADVANCE(1)
        receive(lua, f"H\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tNazgrel\t{t}\tDurotar\t\tSHAMAN")
        assert "|cff0070ddNazgrel|r" in toast.text.text and "n adversaire" not in toast.text.text
        assert "|cff69ccf0Jaina Portvaillant|r et |cffffffffUther Lumière|r" in toast.text.text
        # Le popup a fait son temps : le nom qui arrive trop tard ne le rejoue pas.
        g._ADVANCE(120)
        t = g._CLOCK.now
        receive(lua, f"H\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\t\t{t}\tDurotar\t\t")
        g._ADVANCE(20)
        g._ADVANCE(20)
        assert toast.shown is False
        receive(lua, f"H\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tRexxar\t{t}\tDurotar\t\t")
        assert toast.shown is False
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_second_kill_read_from_the_counter_is_not_the_late_name_of_the_first(self):
        # Vu en jeu (0.7.3) : un kill sans nom, puis 22 s plus tard le compteur bouge de nouveau avec un nom lisible.
        # C'est une autre victime : elle compte, a son propre « H » (sa propre heure de kill) et son popup.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        char = g._NS.char
        lua.execute("_HK = 2341")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        first = g._CLOCK.now
        assert char.counters.pk == 1
        g._ADVANCE(19)
        lua.execute(
            "_UNITS.mouseover = { name = 'Lool', surname = 'Xd', class = 'MAGE', hostile = true, player = true, dead = true }; _HK = 2342"
        )
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert char.counters.pk == 2
        sent = [h.split("\t") for h in wanted_sent(g, "H")]
        assert [h[5:7] for h in sent if h[5] == ""][0] == ["", str(first)]
        named = [h for h in sent if h[5] == "Lool Xd"]
        assert named and all(h[6] == str(g._CLOCK.now) for h in named)
        log = g._NS.Wanted.KillLog()
        assert "c'est le kill sans nom" not in log and "kill « Lool Xd » : popup" in log
        assert "Lool Xd" in g.WoWForeverGuildeFeed1.text.text
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_kill_the_game_does_not_name_takes_the_name_of_the_enemy_seen_dying(self):
        # Forever ne nomme pas la victime et, en combat, rien n'est sous la cible ni le survol. Mais sa plaque de nom
        # l'a montrée vivante puis morte juste avant que le compteur bouge : c'est elle.
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        char = g._NS.char
        marco = "name = 'Marco', surname = 'Nancer', class = 'MAGE', player = true, guid = 'Player-1-00MARCO'"
        lua.execute(f"_UNITS.nameplate1 = {{ {marco}, hostile = true }}")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate1")
        g._ADVANCE(30)
        # Mort : il n'est plus attaquable, sa santé tombe, sa plaque disparaît.
        lua.execute(f"_UNITS.nameplate1 = {{ {marco}, hostile = true, dead = true }}")
        g._FIRE("UNIT_HEALTH", "nameplate1")
        g._FIRE("NAME_PLATE_UNIT_REMOVED", "nameplate1")
        lua.execute("_UNITS.nameplate1 = nil; _HK = 2341")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._FIRE("CHAT_MSG_COMBAT_HONOR_GAIN", "Vous avez reçu 5 points d’honneur.")
        g._ADVANCE(3)
        assert char.counters.pk == 1
        (h,) = wanted_sent(g, "H")
        assert h.split("	")[5] == "Marco Nancer" and h.split("	")[9] == "MAGE"
        assert "« Marco Nancer » [vu mourir]" in g._NS.Wanted.KillLog()
        assert "Marco Nancer" in g.WoWForeverGuildeFeed1.text.text
        # Un allié vu mort, une créature, un ennemi mort il y a longtemps : aucun ne donne son nom.
        g._ADVANCE(120)
        lua.execute("""
          _UNITS.nameplate2 = { name = 'Morgul', class = 'MAGE', player = true, dead = true }
          _UNITS.nameplate3 = { name = 'Sanglier', hostile = true, dead = true }
          _HK = 2342
        """)
        g._FIRE("UNIT_HEALTH", "nameplate2")
        g._FIRE("UNIT_HEALTH", "nameplate3")
        g._FIRE("UNIT_HEALTH", "raid7")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert char.counters.pk == 2
        assert wanted_sent(g, "H")[-1].split("	")[5] == ""
        # Deux ennemis vus mourir en même temps : on ne tranche pas, le kill reste sans nom, et le journal le dit.
        g._ADVANCE(120)
        for i, name in ((4, "Kam"), (5, "Sid")):
            lua.execute(f"_UNITS.nameplate{i} = {{ name = '{name}', hostile = true, player = true }}")
            g._FIRE("NAME_PLATE_UNIT_ADDED", f"nameplate{i}")
        g._ADVANCE(10)
        lua.execute("_UNITS.nameplate4.dead = true; _UNITS.nameplate5.dead = true; _HK = 2343")
        g._FIRE("UNIT_HEALTH", "nameplate4")
        g._FIRE("UNIT_HEALTH", "nameplate5")
        lua.execute("_UNITS.nameplate4 = nil; _UNITS.nameplate5 = nil")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert char.counters.pk == 3 and wanted_sent(g, "H")[-1].split("	")[5] == ""
        assert "plusieurs vus mourir" in g._NS.Wanted.KillLog()
        # Le suivant, seul à mourir depuis : Kam et Sid, déjà vus morts, ne brouillent plus.
        g._ADVANCE(120)
        lua.execute("_UNITS.nameplate6 = { name = 'Lool', surname = 'Xd', hostile = true, player = true }")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate6")
        lua.execute("_UNITS.nameplate6.dead = true; _HK = 2344")
        g._FIRE("NAME_PLATE_UNIT_REMOVED", "nameplate6")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert char.counters.pk == 4 and wanted_sent(g, "H")[-1].split("	")[5] == "Lool Xd"
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_kills_in_quick_succession_each_count_at_the_counter(self):
        """Journal du 15 novembre (Skreez, 22:48) : compteur 83 → 84 → 85 → 86 en cinq secondes, un seul kill compté."""
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        char = g._NS.char
        lua.execute(
            "_TARGET = { name = 'Nallyozz Eel', class = 'MAGE', hostile = true, player = true, dead = true }; _HK = 2341"
        )
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")  # l'événement arrive en double : « rien à compter »
        # Le deuxième avant que le premier soit compté, le troisième juste après : la cible, elle, n'a pas changé.
        g._ADVANCE(1)
        lua.execute("_HK = 2342")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        lua.execute("_HK = 2343")
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        assert char.counters.pk == 3
        assert [e.name for e in char.events.values() if e.k == "pk"].count("Nallyozz Eel") == 1
        assert "déjà compté" in g._NS.Wanted.KillLog()
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_my_kill_gives_its_name_to_the_guild_when_a_teammates_popup_had_none(self):
        """Journal du 15 novembre (PouxSeins, 23:07) : le « H » sans nom d'un coéquipier, puis mon kill, nommé."""
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        receive(
            lua,
            f"H	1	Player-1-00000JAI	Jaina Portvaillant	MAGE		{g._CLOCK.now}	Durotar		",
        )
        assert wanted_sent(g, "H") == []
        lua.execute(
            "_TARGET = { name = 'Ywilz Ashbringer', class = 'PALADIN', hostile = true, player = true, dead = true }; _HK = 2341"
        )
        g._FIRE("PLAYER_PVP_KILLS_CHANGED")
        g._ADVANCE(3)
        (h,) = wanted_sent(g, "H")
        assert h.split("	")[5] == "Ywilz Ashbringer"
        assert "kill « Ywilz Ashbringer » : popup complété" in g._NS.Wanted.KillLog()
        assert "Ywilz Ashbringer" in g.WoWForeverGuildeFeed1.text.text
        # Le popup a déjà son nom : le kill suivant d'un coéquipier sur le même joueur ne fait pas de « H ».
        receive(
            lua,
            f"H	1	Player-1-00000UTH	Uther	PALADIN	Ywilz Ashbringer	{g._CLOCK.now}	Durotar		",
        )
        assert len(wanted_sent(g, "H")) == 1
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_kill_announcement_is_retried_when_refused_and_repeated_out_of_combat(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        source = g._NS.Wanted.AnnounceSource
        assert source() == "aucun K ni H envoyé cette session · K et H reçus : 0"
        # Le jeu refuse l'envoi (code 3) : mon popup passe, le « H » est retenté toutes les 5 s jusqu'à passer.
        lua.execute(
            "_REAL_SEND = C_ChatInfo.SendAddonMessage; C_ChatInfo.SendAddonMessage = function() return 3 end"
        )
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN", "Sylvanas meurt, victoire honorable (Points d'honneur estimés : 50)"
        )
        assert g.WoWForeverGuildeFeed1.shown is True and wanted_sent(g, "H") == []
        g._ADVANCE(5)
        assert source() == "dernier H envoyé : refusé (3) · 2 essais · K et H reçus : 0"
        lua.execute("C_ChatInfo.SendAddonMessage = _REAL_SEND")
        g._ADVANCE(5)
        assert len(wanted_sent(g, "H")) == 1
        assert source() == "dernier H envoyé : accepté · 3 essais · K et H reçus : 0"
        g._ADVANCE(60)
        assert len(wanted_sent(g, "H")) == 1  # parti hors combat : pas de répétition
        # En combat : parti tout de suite, puis une seconde fois à la sortie du combat (un receveur en combat a pu
        # ne pas le lire) ; chez qui l'a déjà lu, la répétition ne refait pas de popup.
        lua.execute("_COMBAT = true")
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN", "Nazgrel meurt, victoire honorable (Points d'honneur estimés : 50)"
        )
        assert len(wanted_sent(g, "H")) == 2
        g._ADVANCE(10)
        assert len(wanted_sent(g, "H")) == 2
        lua.execute("_COMBAT = false")
        g._ADVANCE(5)
        sent = wanted_sent(g, "H")
        assert len(sent) == 3 and sent[1] == sent[2]
        assert source() == "dernier H envoyé : accepté · 2 essais · répété hors combat · K et H reçus : 0"
        g._ADVANCE(60)
        assert len(wanted_sent(g, "H")) == 3
        # Un combat qui dure : plus d'essai 45 s après le kill.
        lua.execute("_COMBAT = true")
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN", "Rexxar meurt, victoire honorable (Points d'honneur estimés : 50)"
        )
        g._ADVANCE(50)
        lua.execute("_COMBAT = false")
        g._ADVANCE(30)
        assert len(wanted_sent(g, "H")) == 4
        # Mon écho et le « H » d'un guildien sont comptés pour /mf api.
        receive(lua, sent[2], "Thrall-Forever")
        assert source().endswith("K et H reçus : 1")
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_guild_kill_on_someone_wanted_here_cashes_the_bounty(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        receive(
            lua,
            f"D	1	Player-1-00000JAI	Jaina	Portvaillant	MAGE	60	Garrosh Hurlenfer	Durotar		{g._CLOCK.now}	1	WARRIOR	1411	0.4000	0.6000",
        )
        entry = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        toast = g.WoWForeverGuildeDeath
        # Le chasseur ne le savait pas recherché (son tableau est en retard) : il annonce une simple victoire.
        g._ADVANCE(120)
        receive(
            lua,
            f"H	1	Player-1-00000UTH	Uther Lumière	PALADIN	Garrosh	{g._CLOCK.now}	Durotar		WARRIOR",
        )
        assert entry.kills == 1 and (entry.last.kind, entry.last.by) == ("kill", "Uther Lumière")
        assert toast.shown is True and "Prime encaissée" in toast.header.text
        # La prime est encaissée : il quitte le tableau, et un second kill n'est plus qu'une victoire honorable.
        assert entry.points == 0 and list(g._NS.Wanted.Sorted().values()) == []
        g._ADVANCE(120)
        receive(
            lua,
            f"H	1	Player-1-00000UTH	Uther Lumière	PALADIN	Garrosh	{g._CLOCK.now}	Durotar		WARRIOR",
        )
        assert entry.kills == 1 and "Victoire honorable" in g.WoWForeverGuildeFeed1.header.text
        # Il retue un membre : de nouveau recherché, la prime repart de 1. Une mort PvP garde son avis « WANTED ».
        g._ADVANCE(120)
        receive(
            lua,
            f"D	1	Player-1-00000UTH	Uther	Lumière	PALADIN	60	Garrosh Hurlenfer	Durotar		{g._CLOCK.now}	1	WARRIOR	1411	0.4000	0.6000",
        )
        assert "JcJ" in toast.header.text and entry.points == 1
        assert [e.name for e in g._NS.Wanted.Sorted().values()] == ["Garrosh Hurlenfer"]
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_honorable_kill_of_a_wanted_player_cashes_the_bounty(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute(FAKE_PINS)
        lua.execute("_GUILD = true; _MAP = { id = 1429, x = 0.3, y = 0.3 }")
        # Garrosh a tué Jaina : prime 1.
        receive(
            lua,
            f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\t\t{g._CLOCK.now}\t1\tWARRIOR\t1411\t0.4000\t0.6000",
        )
        entry = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        # Je l'abats : le message de victoire honorable nomme la victime (le prénom seul suffit s'il est unique).
        g.WoWForeverGuildeDeath.shown = False  # l'avis de décès a fait son temps
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        assert (entry.kills, entry.points, entry.cashed) == (1, 0, g._CLOCK.now)  # encaissée : remise à zéro
        assert (entry.last.kind, entry.last.by, entry.last.map, entry.last.x) == (
            "kill",
            "Thrall Fils-de-Durotan",
            1429,
            0.3,
        )
        char = g._NS.char
        assert (char.counters.pk, char.counters.bounty) == (1, 1)
        pk = [e for e in char.events.values() if e.k == "pk"][-1]
        assert (pk.name, pk.prime, pk.map, pk.zone) == ("Garrosh", 1, 1429, "Forêt d'Elwynn")
        (k,) = wanted_sent(g, "K")
        assert k.split("\t")[:9] == [
            "K",
            "1",
            "Player-1-000ABC01",
            "Thrall Fils-de-Durotan",
            "SHAMAN",
            "Garrosh Hurlenfer",
            "1",
            "1",
            str(g._CLOCK.now),
        ]
        toast = g.WoWForeverGuildeDeath
        assert (
            toast.shown is True
            and "Prime encaissée" in toast.header.text
            and "Garrosh Hurlenfer" in toast.text.text
        )
        assert "|cff0070ddThrall Fils-de-Durotan|r" in toast.text.text
        assert toast.footer.text == "Forêt d'Elwynn" and toast.reward.text == "1 point Wanted"
        assert any(
            "Prime encaissée :" in m and "a abattu" in m and "1 point." in m for m in list(g._CHAT.values())
        )
        # Prime encaissée : sa tête de mort quitte la carte et il quitte le tableau, jusqu'à sa prochaine victime.
        assert list(g._PINS.added.items()) == [] and list(g._NS.Wanted.Sorted().values()) == []
        # Crédit de groupe : l'écho de mon « K » et celui d'un coéquipier pour le même kill ne comptent pas deux fois.
        receive(lua, k, "Thrall-Forever")
        receive(
            lua,
            f"K\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tGarrosh Hurlenfer\t1\t1\t{g._CLOCK.now}\t1429\t0.3000\t0.3000\tForêt d'Elwynn\t\tWARRIOR",
        )
        assert entry.kills == 1
        # Un joueur qui n'est pas recherché : événement pk sans prime, pas de « K », rien au tableau ; un popup
        # « Victoire honorable » (cf. test_every_honorable_kill_outside_battlegrounds_is_announced).
        toast.shown = False
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN", "Sylvanas meurt, victoire honorable (Points d'honneur estimés : 50)"
        )
        assert (char.counters.pk, char.counters.bounty) == (2, 1)
        assert g.WoWForeverGuildeFeed1.shown and "Victoire honorable" in g.WoWForeverGuildeFeed1.header.text
        assert len(wanted_sent(g, "K")) == 1 and "sylvanas" not in dict(g.WoWForeverGuildeDB.wanted)
        # Un « K » d'un guildien pour un ennemi que je ne connaissais pas : créé, prime annoncée puis encaissée.
        toast.shown = False  # le popup précédent a fait son temps
        receive(
            lua,
            f"K\t1\tPlayer-1-00000UTH\tUther Lumière\tPALADIN\tVol'jin\t3\t1\t{g._CLOCK.now}\t1411\t0.1000\t0.2000\tDurotar\tOrgrimmar\tSHAMAN",
            "Uther-Forever",
        )
        voljin = g.WoWForeverGuildeDB.wanted["vol'jin"]
        assert (voljin.points, voljin.kills, voljin["class"], voljin.last.by) == (
            0,
            1,
            "SHAMAN",
            "Uther Lumière",
        )
        assert (
            toast.shown is True and toast.footer.text == "Durotar" and toast.reward.text == "3 points Wanted"
        )
        # Les motifs viennent des chaînes du jeu (avec et sans rang).
        patterns = list(g._NS.Wanted.HonorPatterns().values())
        assert patterns[0] == "^(.-) meurt, victoire honorable Rang : " and patterns[1].startswith(
            "^(.-) meurt, victoire honorable %("
        )
        assert list(g.WoWForeverGuildeDB.errors.values()) == []
        # L'export porte les événements pk et les compteurs ; le site en fera les chasseurs de primes.
        payload = decode_export(logout_code(lua))
        c = payload["characters"][0]
        assert c["counters"]["pk"] == 2 and c["counters"]["bounty"] == 1
        assert [(e["name"], e["prime"]) for e in c["events"] if e["k"] == "pk"] == [
            ("Garrosh", 1),
            ("Sylvanas", 0),
        ]

    def test_a_cashed_bounty_is_shared_by_the_group_and_not_revived_by_a_late_table(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        garrosh_strikes_again(lua)
        entry = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        char = g._NS.char
        g._ADVANCE(120)
        # Mon coéquipier l'annonce le premier : la prime est encaissée chez moi aussi…
        killed = g._CLOCK.now
        receive(
            lua,
            f"K\t1\tPlayer-1-00000JAI\tJaina Portvaillant\tMAGE\tGarrosh Hurlenfer\t1\t1\t{killed}"
            "\t1429\t0.3000\t0.3000\tForêt d'Elwynn\t\tWARRIOR",
        )
        assert (entry.points, entry.kills, entry.cashed) == (0, 1, killed)
        # … et mon message de victoire honorable pour ce même kill me la crédite (crédit de groupe), sans « K ».
        g._ADVANCE(2)
        g._FIRE(
            "CHAT_MSG_COMBAT_HONOR_GAIN",
            "Garrosh meurt, victoire honorable Rang : Grunt (Points d'honneur estimés : 198)",
        )
        assert (entry.kills, char.counters.pk, char.counters.bounty) == (1, 1, 1)
        assert [e for e in char.events.values() if e.k == "pk"][-1].prime == 1
        assert wanted_sent(g, "K") == []
        # Un tableau en retard (ou un addon d'avant la 0.6.10, sans heure d'encaissement) ne ressuscite pas la prime.
        item = f"Garrosh Hurlenfer|WARRIOR|5|0|{killed}|1411|0.4000|0.6000"
        receive(lua, f"W\t1\t{item}")
        receive(lua, f"W\t1\t{item}|{killed - 3600}")
        assert entry.points == 0 and list(g._NS.Wanted.Sorted().values()) == []
        # Un tableau plus à jour que le mien (encaissé plus tard, deux morts depuis) est suivi.
        receive(lua, f"W\t1\tGarrosh Hurlenfer|WARRIOR|2|2|{killed + 900}|1411|0.4000|0.6000|{killed + 600}")
        assert (entry.points, entry.kills, entry.cashed) == (2, 2, killed + 600)
        # Mon résumé porte l'heure d'encaissement, et les primes encaissées (zéro) pour les autres tableaux.
        receive(lua, f"W\t1\tVol'jin|SHAMAN|0|1|{killed}||||{killed}")
        lines = list(g._NS.Wanted.EncodeDigest().values())
        assert len(lines) == 1 and lines[0].split("\t")[2:] == [
            f"Garrosh Hurlenfer|WARRIOR|2|2|{killed + 900}|1411|0.4000|0.6000|{killed + 600}",
            f"Vol'jin|SHAMAN|0|1|{killed}||||{killed}",
        ]
        assert [e.name for e in g._NS.Wanted.Sorted().values()] == ["Garrosh Hurlenfer"]
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_handshake_shares_the_table_with_a_member_who_logs_in(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        g._ADVANCE(1)  # 8 s après la connexion : je demande le tableau
        assert wanted_sent(g, "W") == ["W\t1"]
        # Je connais deux ennemis ; un membre se connecte et demande : je réponds entre 1 et 6 s, en une ligne.
        receive(
            lua,
            f"D\t1\tPlayer-1-00000JAI\tJaina\tPortvaillant\tMAGE\t60\tGarrosh Hurlenfer\tDurotar\t\t{g._CLOCK.now}\t1\tWARRIOR\t1411\t0.4000\t0.6000",
        )
        receive(
            lua,
            f"D\t1\tPlayer-1-00000UTH\tUther\tLumière\tPALADIN\t58\tVol'jin\tDurotar\t\t{g._CLOCK.now - 100}\t1\tSHAMAN\t1411\t0.1000\t0.2000",
            "Uther-Forever",
        )
        receive(lua, "W\t1")
        g._ADVANCE(7)
        digests = [t for t in wanted_sent(g, "W") if t != "W\t1"]
        assert len(digests) == 1
        items = digests[0].split("\t")[2:]
        assert items[0].startswith("Garrosh Hurlenfer|WARRIOR|1|0|") and items[1].startswith(
            "Vol'jin|SHAMAN|1|0|"
        )
        # Quelqu'un répond avant moi : je me tais ; son résumé relève Garrosh au maximum de chaque valeur.
        lua.execute("_ADDON_SENT = {}")
        receive(lua, "W\t1")
        receive(
            lua, f"W\t1\tGarrosh Hurlenfer|WARRIOR|4|2|{g._CLOCK.now}|1411|0.5000|0.5000", "Uther-Forever"
        )
        g._ADVANCE(7)
        assert wanted_sent(g, "W") == []
        garrosh = g.WoWForeverGuildeDB.wanted["garrosh hurlenfer"]
        assert (garrosh.points, garrosh.kills, garrosh.last.kind, garrosh.last.x) == (4, 2, "seen", 0.5)
        rows = list(g._NS.WantedUI.Lines().values())
        assert (
            "prime de 4 points" in rows[0].text
            and "abattu 2 fois" in rows[0].text
            and "vu pour la dernière fois" in rows[0].text
        )
        # Résumé long : découpé en lignes de 255 octets au plus, toutes décodables.
        lua.execute(
            f"for i = 1, 30 do _NS.Wanted.RecordDeath({{ player = true, killer = 'Ennemi numéro ' .. i, guid = 'G' .. i, name = 'V', t = {g._CLOCK.now} + i }}) end"
        )
        lines = list(g._NS.Wanted.EncodeDigest().values())
        assert len(lines) > 1 and all(len(line.encode("utf-8")) <= 255 for line in lines)
        assert sum(len(list(g._NS.Wanted.DecodeDigest(line)["items"].values())) for line in lines) == 32
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_an_enemy_is_read_with_surname_and_not_doubled_with_its_first_name(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        now = g._CLOCK.now
        # Le jeu rend « prénom, nom de famille » en deux valeurs : l'ennemi est lu en entier.
        lua.execute("_TARGET = { name = 'Garrosh', surname = 'Hurlenfer', hostile = true, player = true }")
        assert g._NS.UnitDisplayName("target") == "Garrosh Hurlenfer"
        lua.execute("_TARGET = { name = _SECRET, hostile = true, player = true }")
        assert g._NS.UnitDisplayName("target") is None
        lua.execute("_TARGET = nil")

        def death(killer: str, offset: int) -> None:
            lua.execute(
                f"_NS.Wanted.RecordDeath({{ player = true, killer = '{killer}', guid = 'G{offset}',"
                f" name = 'V', t = {now} + {offset} }})"
            )

        # Connu par son prénom (addon d'avant), puis nommé en entier, puis de nouveau par son prénom : un seul.
        death("Garrosh", 1)
        death("Garrosh Hurlenfer", 2)
        death("Garrosh", 3)
        wanted = g.WoWForeverGuildeDB.wanted
        assert sorted(wanted.keys()) == ["garrosh hurlenfer"]
        assert (wanted["garrosh hurlenfer"].name, wanted["garrosh hurlenfer"].points) == (
            "Garrosh Hurlenfer",
            3,
        )
        # Deux ennemis du même prénom : le prénom seul ne tranche pas.
        death("Garrosh Autre", 4)
        death("Garrosh", 5)
        assert sorted(wanted.keys()) == ["garrosh", "garrosh autre", "garrosh hurlenfer"]
        assert list(g.WoWForeverGuildeDB.errors.values()) == []


class TestBountyPlates:
    """Tête de mort sur la plaque de nom d'un joueur adverse recherché (réglage « Afficher les primes »)."""

    GARROSH = "{ name = 'Garrosh', surname = 'Hurlenfer', class = 'WARRIOR', hostile = true, player = true, guid = 'Player-1-00000EVIL' }"

    def start(self):
        lua = boot()
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        return lua, g

    def wanted(self, lua, g, killer="Garrosh Hurlenfer", offset=1):
        lua.execute(
            f"_NS.Wanted.RecordDeath({{ player = true, killer = '{killer}', guid = 'G{offset}',"
            f" name = 'V', t = {g._CLOCK.now} + {offset} }})"
        )

    def test_a_wanted_enemy_gets_a_skull_on_its_plate_and_only_him(self):
        lua, g = self.start()
        marks = g._NS.Nameplates
        assert g.WoWForeverGuildeDB.settings.bountyPlates is True
        self.wanted(lua, g)
        lua.execute(f"""
          _UNITS = {{
            nameplate1 = {self.GARROSH},
            nameplate2 = {{ name = 'Varian', surname = 'Wrynn', hostile = true, player = true }},
            nameplate3 = {{ name = 'Garrosh Hurlenfer', hostile = true }},
            nameplate4 = {{ name = 'Garrosh', surname = 'Hurlenfer', player = true }},
          }}
        """)
        for i in range(1, 5):
            g._FIRE("NAME_PLATE_UNIT_ADDED", f"nameplate{i}")
        icon = marks.Mark("nameplate1")
        assert icon.shown is True and icon.parent.token == "nameplate1"
        assert (icon.point[1], icon.point[2].token, icon.point[3]) == ("BOTTOM", "nameplate1", "TOP")
        assert icon.skull.texture == "Interface\\TargetingFrame\\UI-RaidTargetingIcons"
        # Ni le joueur sans prime, ni la créature du même nom, ni l'allié.
        assert [marks.Mark(f"nameplate{i}") for i in (2, 3, 4)] == [None, None, None]
        assert (
            "1 plaque(s) marquée(s)"
            in [c for c in g._NS.collectors.values() if c.name == "nameplates"][0].status()
        )
        # La plaque disparaît : l'icône est rendue, et resservira pour un autre.
        lua.execute("_UNITS.nameplate1 = nil")
        g._FIRE("NAME_PLATE_UNIT_REMOVED", "nameplate1")
        assert marks.Mark("nameplate1") is None and icon.shown is False
        assert lua.eval("function(icon) return icon.parent == UIParent end")(icon) is True
        lua.execute(f"_UNITS.nameplate7 = {self.GARROSH}")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate7")
        assert lua.eval("function(icon) return _NS.Nameplates.Mark('nameplate7') == icon end")(icon) is True
        assert icon.parent.token == "nameplate7"
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_the_skull_follows_the_table_and_the_setting(self):
        lua, g = self.start()
        marks = g._NS.Nameplates
        lua.execute(f"_UNITS = {{ nameplate1 = {self.GARROSH} }}")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate1")
        assert marks.Mark("nameplate1") is None
        # Il tue un membre pendant que sa plaque est affichée : la tête de mort arrive.
        self.wanted(lua, g)
        assert marks.Mark("nameplate1").shown is True
        # Réglage décoché puis recoché (case de l'onglet Réglages).
        g.SlashCmdList.WOWFOREVERGUILDE("reglages")
        check = g.WoWForeverGuildeSettings.checks.bountyPlates
        check.checked = False
        check.scripts.OnClick(check)
        assert g.WoWForeverGuildeDB.settings.bountyPlates is False and marks.Mark("nameplate1") is None
        check.checked = True
        check.scripts.OnClick(check)
        assert marks.Mark("nameplate1").shown is True
        # Prime encaissée par un guildien : la tête de mort s'en va.
        lua.execute(f"""
          _NS.Wanted.RecordKillMessage({{ name = 'Garrosh Hurlenfer', class = 'WARRIOR', points = 1, kills = 1,
            t = {g._CLOCK.now} + 5, by = 'Jaina', byClass = 'MAGE', zone = '', sub = '' }}, 'Jaina')
        """)
        assert marks.Mark("nameplate1") is None
        # Champ de bataille : le Wanted est hors jeu, les plaques aussi.
        self.wanted(lua, g, offset=10)
        assert marks.Mark("nameplate1").shown is True
        lua.execute("_INSTANCE = 'pvp'")
        g._FIRE("PLAYER_ENTERING_WORLD")
        assert marks.Mark("nameplate1") is None
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_after_an_update_and_a_reload_the_new_file_is_not_loaded_yet(self):
        # Le jeu ne relit la liste des fichiers qu'à son lancement : mise à jour puis /reload, NameplateUI.lua manque.
        # Rien ne casse : le tableau se remplit, la case retient le choix, les plaques attendront la relance du jeu.
        lua = boot([f for f in toc_files() if f != "NameplateUI.lua"])
        g = lua.globals()
        login(lua)
        lua.execute("_GUILD = true")
        assert g._NS.Nameplates is None
        self.wanted(lua, g)
        g.SlashCmdList.WOWFOREVERGUILDE("reglages")
        check = g.WoWForeverGuildeSettings.checks.bountyPlates
        check.checked = False
        check.scripts.OnClick(check)
        assert g.WoWForeverGuildeDB.settings.bountyPlates is False
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_secret_name_in_combat_is_found_by_guid_or_after_the_fight(self):
        lua, g = self.start()
        marks = g._NS.Nameplates
        self.wanted(lua, g)
        self.wanted(lua, g, killer="Sylvanas Coursevent", offset=2)
        # Garrosh a été lu hors combat ; en combat sa plaque revient avec un nom secret : reconnu par son identifiant.
        lua.execute(f"_UNITS = {{ nameplate1 = {self.GARROSH} }}")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate1")
        lua.execute("_UNITS = {}")
        g._FIRE("NAME_PLATE_UNIT_REMOVED", "nameplate1")
        lua.execute("""
          _COMBAT = true
          _UNITS = {
            nameplate2 = { name = _SECRET, hostile = true, player = true, guid = 'Player-1-00000EVIL' },
            nameplate3 = { name = _SECRET, hostile = true, player = true, guid = 'Player-1-00000SYL' },
          }
        """)
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate2")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate3")
        assert marks.Mark("nameplate2").shown is True
        # Sylvanas n'a jamais été lue : rien tant que son nom est secret, la tête de mort à la fin du combat.
        assert marks.Mark("nameplate3") is None
        lua.execute(
            "_COMBAT = false; _UNITS.nameplate3.name = 'Sylvanas'; _UNITS.nameplate3.surname = 'Coursevent'"
        )
        g._FIRE("PLAYER_REGEN_ENABLED")
        assert marks.Mark("nameplate3").shown is True and marks.Mark("nameplate2").shown is True
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_plate_the_game_keeps_for_itself_is_left_alone_and_noted_once(self):
        lua, g = self.start()
        marks = g._NS.Nameplates
        self.wanted(lua, g)
        lua.execute(f"_UNITS = {{ nameplate1 = {self.GARROSH}, nameplate2 = {self.GARROSH} }}")
        # Le jeu ne donne pas le cadre de la plaque : pas d'icône, pas d'erreur.
        lua.execute("_PLATES_FORBIDDEN = true")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate1")
        assert marks.Mark("nameplate1") is None
        assert list(g.WoWForeverGuildeDB.errors.values()) == []
        # Le jeu refuse l'ancrage : noté une seule fois, dit par le diagnostic.
        lua.execute("_PLATES_FORBIDDEN = nil; _PARENT_REFUSED = true")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate1")
        g._FIRE("NAME_PLATE_UNIT_ADDED", "nameplate2")
        assert marks.Mark("nameplate1") is None and marks.Mark("nameplate2") is None
        errors = list(g.WoWForeverGuildeDB.errors.values())
        assert [e.where for e in errors] == ["plaques"] and "SetParent refusé" in errors[0].error
        status = [c for c in g._NS.collectors.values() if c.name == "nameplates"][0].status()
        assert "ancrage refusé" in status


class TestPureModules:
    @pytest.fixture
    def lua(self):
        return boot(["Locales/frFR.lua", "Data.lua", "Json.lua", "Base64.lua", "Store.lua", "Journal.lua"])

    def test_json_matches_python(self, lua):
        ns = lua.globals()._NS
        encode = ns.Json.encode
        assert json.loads(encode(lua.eval('{ b = 1, a = "é\\"\\n", c = { 1, 2, 3 }, d = { x = true, y = false }, e = 1.5, f = -0 }'))) == {
            "a": 'é"\n', "b": 1, "c": [1, 2, 3], "d": {"x": True, "y": False}, "e": 1.5, "f": 0,
        }  # fmt: skip
        assert encode(lua.eval("{}")) == "{}"
        assert json.loads(encode(ns.Json.array(lua.eval("{}")))) == []
        assert json.loads(encode(lua.eval("{ [1] = 'a', [3] = 'c' }"))) == {
            "1": "a",
            "3": "c",
        }  # trou → objet
        assert json.loads(encode(lua.eval("{ [10] = 1, [2] = 2 }"))) == {"10": 1, "2": 2}
        assert json.loads(encode(lua.eval("{ s = '\\0\\1' }"))) == {"s": "\x00\x01"}
        assert json.loads(encode(lua.eval("{ n = 2^53 * 4 }"))) == {
            "n": 3.6028797018964e16
        }  # trop grand : flottant
        assert encode(lua.eval("0/0")) == "null"

    def test_base64_matches_python(self, lua):
        encode = lua.globals()._NS.Base64.encode
        for raw in [b"", b"f", b"fo", b"foo", b"foob", b"fooba", b"foobar", bytes(range(256))]:
            assert (
                encode(raw.decode("latin-1")).encode("latin-1") == base64.b64encode(raw)
                if raw.isascii()
                else True
            )
        assert encode("foobar") == "Zm9vYmFy" and encode("fo") == "Zm8="

    def test_journal_prunes_old_days_and_caps_events(self, lua):
        g = lua.globals()
        lua.execute("""
          local entry = { counters = { x = 1 }, journal = { ["2020-01-01"] = { x = 0 } }, events = {} }
          _NS.Data.MAX_EVENTS = 3
          for i = 1, 5 do _NS.Journal.Event(entry, "e", { i = i }, i) end
          _NS.Journal.Snapshot(entry, _CLOCK.now)
          _ENTRY = entry
        """)
        entry = g._ENTRY
        assert [entry.events[i].i for i in range(1, 4)] == [3, 4, 5]
        assert entry.journal["2020-01-01"] is None and entry.journal[g.date("%Y-%m-%d")].x == 1


AUCTION_HOUSE = """
  _AUCTIONS = {
    [7] = { itemLink = "|cffffffff|Hitem:2589:0:0|h[Étoffe de lin]|h|r", quantity = 1, buyoutAmount = 500 },
    [8] = { itemLink = "|cffffffff|Hitem:2589:0:0|h[Étoffe de lin]|h|r", quantity = 1, buyoutAmount = 500 },
  }
  C_AuctionHouse = {
    PlaceBid = function() end,
    GetAuctionInfoByID = function(id) return _AUCTIONS[id] end,
    StartCommoditiesPurchase = function() end,
    ConfirmCommoditiesPurchase = function() end,
    PostItem = function() end,
    PostCommodity = function() end,
  }
  C_Item.GetItemID = function(location) return location.item end
  C_Item.GetItemName = function(location) return location.name end
  -- Courriers : { type, objet, joueur, enchère, achat immédiat, dépôt, commission, days = jours restants, link, count }.
  _MAILS = {}
  function GetInboxNumItems() return #_MAILS end
  function GetInboxInvoiceInfo(i) local m = _MAILS[i] if m then return unpack(m, 1, 7) end end
  function GetInboxHeaderInfo(i) return "icon", "paper", "Hôtel des ventes", "Vente réussie", 0, 0, _MAILS[i].days, 0 end
  function GetInboxItemLink(i) return _MAILS[i].link end
  function GetInboxItem(i) return "objet", 0, "icon", _MAILS[i].count end
"""


class TestTrades:
    def trades(self, g) -> list:
        return list(g.WoWForeverGuildeDB.trades.list.values())

    def test_purchases_are_noted_when_the_game_confirms_them(self):
        lua = boot()
        lua.execute(AUCTION_HOUSE)
        login(lua)
        g = lua.globals()
        # Achat immédiat d'un objet : noté à la confirmation du jeu, avec ce que le jeu dit de l'enchère.
        g.C_AuctionHouse.PlaceBid(7, 500)
        g._FIRE("AUCTION_HOUSE_PURCHASE_COMPLETED", 7)
        # Une enchère sous le prix d'achat immédiat n'est pas un achat ; une confirmation sans PlaceBid non plus.
        g.C_AuctionHouse.PlaceBid(8, 100)
        g._FIRE("AUCTION_HOUSE_PURCHASE_COMPLETED", 8)
        g._FIRE("AUCTION_HOUSE_PURCHASE_COMPLETED", 9)
        (buy,) = self.trades(g)
        assert (buy.k, buy.src, buy.item, buy.name, buy.qty, buy.price, buy.total) == (
            "buy", "bid", 2589, "Étoffe de lin", 1, 500, 500,
        )  # fmt: skip
        assert (buy.n, buy.char, buy.realm, buy.faction) == (1, g._PLAYER.guid, "Forever", g._PLAYER.faction)
        # Marchandise : le prix est celui que le jeu annonce pour la quantité, noté quand l'achat réussit.
        g.C_AuctionHouse.StartCommoditiesPurchase(2589, 20)
        g._FIRE("COMMODITY_PRICE_UPDATED", 50, 1000)
        g.C_AuctionHouse.ConfirmCommoditiesPurchase(2589, 20)
        g._FIRE("COMMODITY_PURCHASE_SUCCEEDED")
        # Un prix demandé puis abandonné, un achat refusé : rien.
        g.C_AuctionHouse.StartCommoditiesPurchase(2589, 5)
        g._FIRE("COMMODITY_PRICE_UPDATED", 50, 250)
        g._FIRE("COMMODITY_PURCHASE_SUCCEEDED")
        g.C_AuctionHouse.StartCommoditiesPurchase(2589, 5)
        g._FIRE("COMMODITY_PRICE_UPDATED", 50, 250)
        g.C_AuctionHouse.ConfirmCommoditiesPurchase(2589, 5)
        g._FIRE("COMMODITY_PURCHASE_FAILED")
        g._FIRE("COMMODITY_PURCHASE_SUCCEEDED")
        _, bulk = self.trades(g)
        assert (bulk.k, bulk.src, bulk.item, bulk.qty, bulk.price, bulk.total) == (
            "buy",
            "commodity",
            2589,
            20,
            50,
            1000,
        )
        payload = decode_export(logout_code(lua))
        assert [(t["n"], t["k"], t["item"], t["total"]) for t in payload["trades"]] == [
            (1, "buy", 2589, 500),
            (2, "buy", 2589, 1000),
        ]
        assert not [e for e in payload["errors"]]
        # Case « Envoyer mes achats et ventes » décochée : les notes restent, l'export ne les porte plus.
        g.WoWForeverGuildeDB.settings.shareTrades = False
        assert "trades" not in decode_export(logout_code(lua))
        assert len(self.trades(g)) == 2

    def test_sales_are_read_once_from_the_auction_house_mail(self):
        lua = boot()
        lua.execute(AUCTION_HOUSE)
        login(lua)
        g = lua.globals()
        # La mise en vente donne l'identifiant de l'objet et son prix à l'unité : la facture n'a que le nom.
        lua.execute("C_AuctionHouse.PostCommodity({ item = 2589, name = 'Étoffe de lin' }, 2, 10, 60)")
        lua.execute("""
          _MAILS = {
            { "seller", "Étoffe de lin", "Garrosh", 300, 300, 10, 15, days = 29.5 },
            { "seller", "Étoffe de lin", "Garrosh", 300, 300, 10, 15, days = 29.5 },
            { "seller_temp_invoice", "Étoffe de lin", "Garrosh", 120, 120, 4, 6, days = 29.9 },
            { "buyer", "Barre de fer", "Jaina", 800, 800, 0, 0, days = 29.9, link = "|Hitem:3575:0|h[Barre de fer]|h", count = 4 },
            { "buyer", "Barre de fer", "Jaina", 700, 900, 0, 0, days = 29.9, link = "|Hitem:3575:0|h[Barre de fer]|h", count = 4 },
          }
        """)
        g._FIRE("MAIL_SHOW")
        g._FIRE("MAIL_INBOX_UPDATE")
        g._ADVANCE(1)
        # Deux ventes pareilles arrivées ensemble sont deux ventes ; la vente en attente et l'achat immédiat
        # (noté à l'achat) ne comptent pas ; l'enchère emportée, si.
        first, second, won = self.trades(g)
        for sale in (first, second):
            assert (sale.k, sale.src, sale.item, sale.name, sale.qty, sale.price) == (
                "sell", "mail", 2589, "Étoffe de lin", 5, 60,
            )  # fmt: skip
            assert (sale.total, sale.fee, sale.deposit) == (300, 15, 10)
            assert sale.t == g._CLOCK.now - 43200  # arrivé il y a une demi-journée (30 jours de vie)
        assert (won.k, won.src, won.item, won.qty, won.price, won.total) == ("buy", "mail", 3575, 4, 175, 700)
        # La boîte relue plus tard : rien de plus.
        g._ADVANCE(600)
        lua.execute("for _, m in ipairs(_MAILS) do m.days = m.days - 600 / 86400 end")
        g._FIRE("MAIL_INBOX_UPDATE")
        g._ADVANCE(1)
        assert len(self.trades(g)) == 3
        # /mf ventes : ce que le client offre, ce qui est noté, la réponse brute du jeu ; noté pour le site.
        g.SlashCmdList.WOWFOREVERGUILDE("ventes")
        chat = "\n".join(g._CHAT.values())
        assert "GetInboxInvoiceInfo" in chat and "1 achats et 2 ventes notés" in chat
        assert "Étoffe de lin" in chat and "seller | Étoffe de lin | Garrosh | 300" in chat
        assert [r.where for r in g.WoWForeverGuildeDB.reports.values()] == ["ventes"]
        assert list(g.WoWForeverGuildeDB.errors.values()) == []

    def test_a_purchase_the_game_does_not_describe_is_named_by_its_mail(self):
        lua = boot()
        lua.execute(AUCTION_HOUSE)
        login(lua)
        g = lua.globals()
        g.C_AuctionHouse.PlaceBid(42, 800)  # enchère inconnue de GetAuctionInfoByID
        g._FIRE("AUCTION_HOUSE_PURCHASE_COMPLETED", 42)
        (buy,) = self.trades(g)
        assert (buy.item, buy.qty, buy.total) == (None, None, 800)
        lua.execute("""
          _MAILS = { { "buyer", "Barre de fer", "Jaina", 800, 800, 0, 0, days = 30, link = "|Hitem:3575:0|h[Barre de fer]|h", count = 4 } }
        """)
        g._FIRE("MAIL_INBOX_UPDATE")
        g._ADVANCE(1)
        (buy,) = self.trades(g)
        assert (buy.src, buy.item, buy.name, buy.qty, buy.price) == ("bid", 3575, "Barre de fer", 4, 200)


def test_export_format_in_lua_matches_python_decoder():
    lua = boot(
        [
            "Libs/LibStub/LibStub.lua",
            "Libs/LibDeflate/LibDeflate.lua",
            "Locales/frFR.lua",
            "Data.lua",
            "Json.lua",
            "Base64.lua",
            "Store.lua",
            "Journal.lua",
            "Export.lua",
        ]
    )
    code = lua.globals()._NS.Export.Encode(
        lua.eval(
            "{ v = 1, characters = _NS.Json.array({ { guid = 'g', name = 'Nalu', level = 12, exported_at = 1 } }) }"
        )
    )
    assert re.match(r"^WFG1:[0-9a-f]{8}:[A-Za-z0-9+/=]+$", code)
    assert decode_export(code)["characters"][0]["name"] == "Nalu"
