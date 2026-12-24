"""
Lecture des instantanés bruts : état courant d'un personnage, valeur des compteurs à une date, séries pour les
courbes. Tout vient du JSON écrit par l'addon (`CharacterSnapshot.data`), jamais d'une table recalculée.

Un personnage peut être joué depuis plusieurs installations de l'addon (deux PC, une réinstallation) : chacune
compte depuis zéro et ne connaît pas les autres. Le site garde le dernier instantané de chaque installation et
les fusionne (`merge_installs`) : compteurs additionnés, journal additionné jour par jour, créatures et
événements réunis, totaux tenus par le jeu (victoires honorables, temps de jeu) au maximum, état (équipement,
talents, métiers…) de l'export le plus récent. Les fonctions de lecture reçoivent cet instantané fusionné.
"""

from __future__ import annotations

import json
import threading
import time
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from django.db.models import Count, Max
from django.utils import timezone

from apps.characters.models import Character
from apps.gamedata.models import Item

from . import memory
from .models import CharacterSnapshot, ImportBatch, SnapshotStatus
from .services import PARIS

APPLIED = (SnapshotStatus.APPLIED, SnapshotStatus.CREATED)
MOBS_PER_CHARACTER = 30
# Compteurs cumulés, journal, événements et créatures s'additionnent entre installations ; tout le reste est
# un état, pris sur l'export le plus récent.
MERGED_KEYS = ("counters", "journal", "events", "mobs", "pvp", "played", "counting_since", "previous_guids")
# Totaux tenus par le jeu lui-même dans les compteurs : jamais additionnés (le temps de jeu, hors compteurs,
# est traité à part dans merge_installs).
GAME_TOTALS = {"hk", "hk_lifetime"}


@dataclass
class MergedSnapshot:
    """Dernier état d'un personnage, toutes installations de l'addon confondues."""

    character: Character
    exported_at: datetime
    data: dict
    installs: int = 1
    #: Installation → horodatage (epoch) du dernier export qu'elle a fourni : ce que contient cet état.
    bases: dict[str, int] = field(default_factory=dict)
    #: Instantanés qui ont servi, à conserver si cet état est recopié dans un addon (marque du compagnon).
    sources: list = field(default_factory=list)

    @property
    def character_id(self) -> int:
        return self.character.pk


def _latest_per_install(snapshots) -> list[CharacterSnapshot]:
    """Le plus récent instantané de chaque installation, du plus récent au plus ancien."""
    seen: set[str] = set()
    kept = []
    for snapshot in snapshots:  # déjà triés par -exported_at
        install = snapshot.batch.install_id
        if install in seen:
            continue
        seen.add(install)
        kept.append(snapshot)
    return kept


DATA_BATCH = 200  # instantanés dont le contenu est lu par requête
DATA_CHUNK = 10  # contenus reçus à la fois de la base : chacun pèse des centaines de Ko une fois lu
# Ce que la liste des instantanés ne lit pas : leur contenu (lu ensuite pour les seuls qui servent), et de
# l'envoi qui les a portés, que l'installation (`install_id`) ; son export brut (`code`, des dizaines de Ko)
# était lu pour chacun des milliers d'instantanés, des centaines de Mo à chaque fusion.
UNREAD = ("data", "batch__code", "batch__summary", "batch__errors")


def _load_latest_data(groups: list[list[CharacterSnapshot]], share: bool = False) -> None:
    """Lit le contenu (`data`) du dernier instantané de chaque installation, pour chaque liste d'instantanés
    d'un personnage chargée sans lui (`defer`). Un personnage garde un instantané par jour et par
    installation, de plusieurs dizaines de Ko chacun, alors que la fusion ne lit que le dernier de chaque
    installation ; une base plus ancienne, quand une marque du compagnon en désigne une, est lue à la demande
    (une requête par instantané, à l'accès au champ).

    `share` : pour la fusion gardée en mémoire, chaque contenu est réduit dès sa lecture (`_share_days`), et
    les contenus sont lus par petits paquets : ils ne sont jamais tous en mémoire sous leur forme entière."""
    wanted = {s.pk: s for group in groups for s in _latest_per_install(group)}
    pks = list(wanted)
    for start in range(0, len(pks), DATA_BATCH):
        rows = CharacterSnapshot.objects.filter(pk__in=pks[start : start + DATA_BATCH])
        for pk, data in rows.values_list("pk", "data").iterator(chunk_size=DATA_CHUNK):
            if share:
                _share_days(data)
            wanted[pk].data = data


def latest_snapshot(character: Character) -> MergedSnapshot | None:
    snapshots = list(
        CharacterSnapshot.objects.filter(character=character, status__in=APPLIED)
        .select_related("batch")
        .defer(*UNREAD)
        .order_by("-exported_at")
    )
    _load_latest_data([snapshots])
    return merge_installs(character, snapshots) if snapshots else None


#: Le résultat de `latest_snapshots`, gardé par le processus : (version des instantanés, monotonic, résultat).
_latest: tuple[tuple, float, dict[int, MergedSnapshot]] | None = None
_latest_lock = threading.Lock()
LATEST_TTL = 300  # s : délai maximal pour voir ce que la version ne voit pas (membre désactivé, nom changé)


def _latest_version() -> tuple:
    """Ce qui change dès qu'un instantané est ajouté, remplacé ou écarté : nombre et plus grand numéro."""
    row = CharacterSnapshot.objects.filter(status__in=APPLIED).aggregate(n=Count("id"), last=Max("id"))
    return (row["n"], row["last"])


def reset_latest_snapshots() -> None:
    global _latest
    with _latest_lock:
        _latest = None


def latest_snapshots() -> dict[int, MergedSnapshot]:
    """Dernier instantané de chaque personnage, installations fusionnées, tel que les pages de la guilde le
    lisent (primes, Wanted, classements, titres, état du compagnon). Le résultat ne doit pas être modifié :
    il est partagé entre les requêtes.

    La fusion pèse des dizaines de Mo et quelques secondes : une page en demande plusieurs à la fois
    (primes, classements, Wanted), servies par les threads d'un même worker, et chacune la refaisait de son
    côté, autant de copies en mémoire, que le worker ne rendait plus (prod, 20 décembre : le serveur de 2 Go
    à court de mémoire, un worker tué). Un seul thread la calcule, les autres attendent et prennent la
    sienne ; elle resert tant qu'aucun instantané n'a changé, `LATEST_TTL` au plus."""
    global _latest
    with _latest_lock:
        version = _latest_version()
        if _latest is not None and _latest[0] == version and time.monotonic() - _latest[1] < LATEST_TTL:
            return _latest[2]
        _latest = None  # l'ancienne fusion n'est plus tenue pendant le calcul de la nouvelle
        result = _merge_latest_snapshots()
        _latest = (version, time.monotonic(), result)
        # La glibc garde ce que la fusion a libéré au milieu de son tas : après chaque fusion le worker
        # restait 70 Mo plus haut (prod, 20 décembre : 235 Mo après quelques fusions, 163 en le rendant).
        memory.release(force=True)
        return result


def _merge_latest_snapshots() -> dict[int, MergedSnapshot]:
    """Une requête pour la liste des instantanés, sans leur contenu, une pour les personnages, puis le contenu
    des instantanés qui servent (`_load_latest_data`).

    Ce que la fusion lit en passant compte autant que ce qu'elle garde : Python ne rend pas au système une
    zone de mémoire tant qu'il y reste un objet, et le worker restait au niveau du pic (prod, 20 décembre :
    154 Mo pour une fusion de 40). De la liste, seuls l'installation et la date sont donc lus, et pas le
    personnage et son joueur avec chacun des milliers d'instantanés ; et les instantanés d'un personnage sont
    lâchés dès sa fusion faite, avec la base plus ancienne lue pour lui (pour 82 personnages sur 128, un
    instantané entier chacun, que la liste gardait tous jusqu'à la fin) : 114 Mo."""
    per_character: dict[int, list[CharacterSnapshot]] = {}
    queryset = (
        CharacterSnapshot.objects.filter(
            status__in=APPLIED, character__isnull=False, character__owner__is_active=True
        )
        .select_related("batch")
        .only("character_id", "exported_at", "batch__install_id")
        .order_by("-exported_at")
    )
    for snapshot in queryset.iterator(chunk_size=500):
        per_character.setdefault(snapshot.character_id, []).append(snapshot)
    characters = Character.objects.select_related("owner", "player_class").in_bulk(list(per_character))
    _load_latest_data(list(per_character.values()), share=True)
    result = {}
    for character_id in list(per_character):
        snapshots = per_character.pop(character_id)
        character = characters.get(character_id)
        if character is None:  # supprimé entre les deux requêtes
            continue
        merged = merge_installs(character, snapshots)
        if merged.installs > 1:  # son journal vient d'être recalculé, jour par jour
            _share_days(merged.data)
        result[character_id] = merged
    return result


# Ce qui, dans un instantané, se répète d'un jour à l'autre : chaque jour du journal recopie tous les
# compteurs du personnage (kills par créature, par boss…), et la plupart n'ont pas bougé depuis la veille.
SHARED_KEYS = ("journal", "counters")


def _share_days(data: Any) -> None:
    """Dans un instantané que la fusion garde en mémoire, ne garde qu'un exemplaire de ce qui est identique
    d'un jour du journal à l'autre. Le journal fait les quatre cinquièmes d'un instantané (prod, 20 décembre :
    23 Mo de JSON sur 29 pour 138 instantanés) et s'allonge d'un jour par jour, jusqu'à 60."""
    if not isinstance(data, dict):
        return
    pool: dict = {}
    for key in SHARED_KEYS:
        if key in data:
            data[key] = _share(data[key], pool)


def _share(value: Any, pool: dict) -> Any:
    """`value` où deux morceaux identiques (mêmes valeurs, mêmes types, clés dans le même ordre) sont un seul
    objet, pris dans `pool`. Le résultat se lit comme `value` ; il ne se modifie pas."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, dict):
        items = [(_share(k, pool), _share(v, pool)) for k, v in value.items()]
        # Les morceaux déjà partagés se reconnaissent à leur identité : `pool` les tient en vie.
        key = (dict, *(id(part) for item in items for part in item))
        found = pool.get(key)
        if found is None:
            found = pool[key] = dict(items)
        return found
    if isinstance(value, list):
        parts = [_share(part, pool) for part in value]
        key = (list, *map(id, parts))
        found = pool.get(key)
        if found is None:
            found = pool[key] = parts
        return found
    return pool.setdefault((type(value), value), value)


# --- fusion des installations ------------------------------------------------------------------------------


def _add(a: Any, b: Any, key: str = "") -> Any:
    """Additionne deux valeurs de compteurs : dictionnaires clé à clé, nombres sommés (`first` : minimum ;
    `last` et totaux du jeu : maximum), texte conservé (le premier non vide)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = {k: deepcopy(v) for k, v in a.items()}
        for k, v in b.items():
            out[k] = _add(out[k], v, k) if k in out else deepcopy(v)
        return out
    if _is_number(a) and _is_number(b):
        if key == "first":
            return min(a, b)
        if key == "last" or key in GAME_TOTALS:
            return max(a, b)
        return a + b
    if isinstance(a, str) and a:
        return a
    return deepcopy(b) if b not in (None, "") else deepcopy(a)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _counters_at(data: dict, export_day: date, day: date) -> dict | None:
    """Compteurs cumulés d'une installation en fin de `day` : l'état courant à partir du jour de l'export,
    sinon la dernière entrée du journal à cette date ou avant, sinon rien (l'installation n'existait pas)."""
    if day >= export_day:
        return _dict(data.get("counters"))
    journal = _dict(data.get("journal"))
    candidates = sorted(k for k in journal if isinstance(k, str) and k <= day.isoformat())
    return _dict(journal[candidates[-1]]) if candidates else None


def _subtract(a: Any, b: Any, key: str = "") -> Any:
    """Ce que `a` a de plus que `b` : dictionnaires clé à clé, nombres soustraits (jamais négatifs), dates
    (`first`, `last`) et totaux du jeu gardés tels quels."""
    if isinstance(a, dict):
        b = _dict(b)
        return {k: _subtract(v, b.get(k), k) for k, v in a.items()}
    if _is_number(a) and _is_number(b):
        if key in ("first", "last") or key in GAME_TOTALS:
            return a
        return max(0, a - b)
    return deepcopy(a)


def _epoch(moment: datetime) -> int:
    return int(moment.timestamp())


def _seed_bases(data: dict) -> dict[str, int]:
    """Marque écrite par le compagnon quand il a recopié l'état du site dans l'addon : installation →
    horodatage du dernier export de celle-ci qui était compris."""
    bases = _dict(_dict(data.get("seed")).get("bases"))
    return {str(install): int(at) for install, at in bases.items() if _is_number(at)}


def _seed_at(data: dict) -> int | None:
    """Quand le compagnon a recopié l'état du site dans ce fichier (epoch), ou None sans marque."""
    at = _dict(data.get("seed")).get("at")
    return int(at) if _is_number(at) else None


def _day_of_epoch(at: int) -> date:
    return datetime.fromtimestamp(at, UTC).astimezone(PARIS).date()


def _base_snapshot(snapshots, install: str, limit: int) -> CharacterSnapshot | None:
    """Le plus récent instantané de `install` daté au plus de `limit` (`snapshots` du plus récent au plus
    ancien)."""
    return next(
        (b for b in snapshots if b.batch.install_id == install and _epoch(b.exported_at) <= limit), None
    )


def _since(data: dict, base: dict, limit: int, base_day: date) -> dict:
    """La part d'un instantané postérieure à `base` (l'export de la même installation déjà compris
    ailleurs) : compteurs, créatures et champs de bataille en différence, événements et journal après."""
    out = {k: deepcopy(v) for k, v in data.items() if k not in MERGED_KEYS}
    base_counters = _dict(base.get("counters"))
    out["counters"] = _subtract(_dict(data.get("counters")), base_counters)
    out["mobs"] = _subtract(_dict(data.get("mobs")), _dict(base.get("mobs")))
    out["events"] = [
        e for e in (data.get("events") or []) if isinstance(e, dict) and number(e.get("t")) > limit
    ]
    out["journal"] = {
        key: _subtract(entry, base_counters)
        for key, entry in _dict(data.get("journal")).items()
        if isinstance(key, str) and key > base_day.isoformat() and isinstance(entry, dict)
    }
    pvp = deepcopy(_dict(data.get("pvp")))
    pvp["bg"] = _subtract(_dict(pvp.get("bg")), _dict(_dict(base.get("pvp")).get("bg")))
    out["pvp"] = pvp
    for key in ("played", "counting_since", "previous_guids"):
        if key in data:
            out[key] = deepcopy(data[key])
    return out


# Ce qui ne peut que croître dans une même installation : si un export en a moins que celui qui a servi de
# base à sa complétion, c'est la complétion qui a perdu des chiffres, pas le joueur.
GUARDED_KEYS = ("counters", "journal", "events", "mobs", "previous_guids")
GUARDED_PVP = ("bg", "hk_lifetime")


def _max(a: Any, b: Any, key: str = "") -> Any:
    """Le plus grand de deux états d'une même installation : dictionnaires clé à clé, nombres au maximum
    (`first` au minimum), listes réunies (sans doublon), texte conservé. Rien n'est copié : `a` lui-même
    quand `b` n'apporte rien, sinon un nouveau dictionnaire ou une nouvelle liste qui reprend tels quels les
    éléments de `a` et de `b` inchangés. Le résultat se lit, il ne se modifie pas."""
    if isinstance(a, dict) and isinstance(b, dict):
        if a == b:  # le cas des jours passés du journal : comparés d'un bloc, sans les parcourir
            return a
        out = None
        for k, v in b.items():
            value = _max(a[k], v, k) if k in a else v
            if k not in a or value is not a[k]:
                if out is None:
                    out = dict(a)
                out[k] = value
        return a if out is None else out
    if isinstance(a, list) and isinstance(b, list):
        if not b or a == b:
            return a
        seen = {json.dumps(e, sort_keys=True) for e in a}
        extra = [e for e in b if json.dumps(e, sort_keys=True) not in seen]
        return a + extra if extra else a
    if _is_number(a) and _is_number(b):
        if key == "first":
            return a if a <= b else b
        return a if a >= b else b
    if a in (None, "", {}, []):
        return a if b == a else b
    return a


def _guarded(data: dict, base: dict) -> dict | None:
    """`data`, l'export le plus récent d'une installation, relevé au niveau de `base`, l'export de la même
    installation que sa marque désigne : None si rien ne manquait, sinon l'état relevé, qui reprend la marque
    de la base (celle que porte `data` vient d'une complétion qui a perdu des chiffres).

    Il manque presque toujours des événements : l'addon n'en garde que les plus récents, la base a ceux qu'il
    a jetés depuis. L'état relevé n'est pas une copie : il reprend tels quels les champs de `data` et de
    `base` inchangés (copier tout l'instantané, journal compris, prenait 80 % de `latest_snapshots`)."""
    changes: dict[str, Any] = {}
    for key in GUARDED_KEYS:
        if key not in base:
            continue
        if key in data:
            value = _max(data[key], base[key], key)
            if value is not data[key]:
                changes[key] = value
        elif base[key] not in (None, {}, []):
            changes[key] = base[key]
    base_pvp = {
        k: v for k, v in _dict(base.get("pvp")).items() if k in GUARDED_PVP and v not in (None, {}, 0)
    }
    if base_pvp:
        pvp = _dict(data.get("pvp"))
        raised = {k: _max(pvp.get(k), v, k) for k, v in base_pvp.items()}
        same = isinstance(data.get("pvp"), dict) and all(k in pvp and raised[k] is pvp[k] for k in raised)
        if not same:
            changes["pvp"] = {**pvp, **raised}
    if not changes:
        return None
    guarded = {**data, **changes}
    if "seed" in base:
        guarded["seed"] = deepcopy(base["seed"])
    else:
        guarded.pop("seed", None)
    return guarded


def _seeded_state(character: Character, snapshots, bases: dict[str, int]) -> dict | None:
    """L'état que le compagnon a recopié dans une installation : la fusion des instantanés que sa marque
    désigne (conservés par le nettoyage, `kept`). None s'il n'en reste aucun."""
    sources = [
        s
        for s in snapshots
        if s.batch.install_id in bases and _epoch(s.exported_at) <= bases[s.batch.install_id]
    ]
    return merge_installs(character, sources).data if sources else None


def merge_installs(character: Character, snapshots: list[CharacterSnapshot]) -> MergedSnapshot:
    """Fusionne le dernier instantané de chaque installation. `snapshots` : tous les instantanés appliqués du
    personnage, du plus récent au plus ancien (les anciens servent de base quand une installation a été
    recopiée dans une autre par le compagnon : on ne compte alors que ce qu'elle a fait depuis).

    Quand plusieurs installations portent une marque, la plus récente gagne : son fichier contient l'état
    du site au moment de sa complétion, il est compté entier. Chaque autre installation n'apporte que ce
    qu'elle a fait depuis l'export que ce fichier comprend (sa base dans la marque) ; si elle a elle-même été
    complétée après cet export, son fichier contient aussi l'état du site d'alors, et elle n'apporte que ce
    qu'elle a fait depuis cette complétion (différence avec l'état recopié, rejoué à partir des instantanés
    conservés). Appliquer toutes les marques à la fois retranchait à chacune ce que l'autre contenait, et
    le tronc commun n'était compté par personne."""
    latest = _latest_per_install(snapshots)
    primary = latest[0]
    bases: dict[str, int] = {}
    datas: dict[str, dict] = {}
    for s in latest:
        install = s.batch.install_id
        bases[install] = _epoch(s.exported_at)
        data = _dict(s.data)
        own = _seed_bases(data).get(install)
        if own is not None and (base := _base_snapshot(snapshots, install, own)) is not None:
            data = _guarded(data, _dict(base.data)) or data
        datas[install] = data
    if len(latest) == 1:
        return MergedSnapshot(
            character, primary.exported_at, datas[primary.batch.install_id], 1, bases, latest
        )

    marked = [(at, s) for s in latest if (at := _seed_at(datas[s.batch.install_id])) is not None]
    parts: list[tuple[dict, date]] = []
    if not marked:
        parts = [(datas[s.batch.install_id], day_of(s)) for s in latest]
    else:
        _, winner = max(marked, key=lambda m: (m[0], _epoch(m[1].exported_at)))
        limits = _seed_bases(datas[winner.batch.install_id])
        parts.append((datas[winner.batch.install_id], day_of(winner)))
        for s in latest:
            install = s.batch.install_id
            if s is winner:
                continue
            data = datas[install]
            limit = limits.get(install)
            own_at = _seed_at(data)
            if own_at is not None and (limit is None or own_at > limit):
                seeded = _seeded_state(character, snapshots, _seed_bases(data))
                if seeded is not None:
                    parts.append((_since(data, seeded, own_at, _day_of_epoch(own_at)), day_of(s)))
                    continue
            if limit is not None:
                if _epoch(s.exported_at) <= limit:
                    continue  # entièrement comprise dans le gagnant
                base = _base_snapshot(snapshots, install, limit)
                if base is not None:
                    data = _since(data, _dict(base.data), limit, day_of(base))
            parts.append((data, day_of(s)))
    data = {k: deepcopy(v) for k, v in datas[primary.batch.install_id].items() if k not in MERGED_KEYS}

    counters: dict = {}
    mobs: dict = {}
    events: list = []
    bg: dict = {}
    guids: list = []
    since = []
    for part, _ in parts:
        counters = _add(counters, _dict(part.get("counters")))
        mobs = _add(mobs, _dict(part.get("mobs")))
        events.extend(e for e in (part.get("events") or []) if isinstance(e, dict))
        bg = _add(bg, _dict(_dict(part.get("pvp")).get("bg")))
        guids.extend(g for g in (part.get("previous_guids") or []) if g not in guids)
        if _is_number(part.get("counting_since")):
            since.append(part["counting_since"])
    data["counters"] = counters
    data["mobs"] = mobs
    data["events"] = sorted(events, key=lambda e: number(e.get("t")))
    data["previous_guids"] = guids
    if since:
        data["counting_since"] = min(since)

    # Journal : chaque jour connu d'au moins une installation vaut la somme de l'état de chacune ce jour-là.
    days = sorted({k for part, _ in parts for k in _dict(part.get("journal")) if isinstance(k, str)})
    journal: dict = {}
    for key in days:
        try:
            day = date.fromisoformat(key)
        except ValueError:
            continue
        total: dict = {}
        for part, export_day in parts:
            at = _counters_at(part, export_day, day)
            if at is not None:
                total = _add(total, at)
        journal[key] = total
    data["journal"] = journal

    pvp = deepcopy(_dict(parts[0][0].get("pvp")))
    lifetime = [_dict(p.get("pvp")).get("hk_lifetime") for p, _ in parts]
    lifetime = [value for value in lifetime if _is_number(value)]
    if lifetime:
        pvp["hk_lifetime"] = max(lifetime)
    if bg:
        pvp["bg"] = bg
    if pvp:
        data["pvp"] = pvp
    played = [p["played"] for p, _ in parts if _is_number(p.get("played"))]
    if played:
        data["played"] = max(played)
    return MergedSnapshot(character, primary.exported_at, data, len(latest), bases, latest)


# --- état pour le compagnon ---------------------------------------------------------------------------------

STATE_EVENTS = 500  # plafonds de l'addon (Data.MAX_EVENTS, Data.MAX_MOBS)
STATE_MOBS = 500


def companion_state(user) -> dict:
    """L'état fusionné de chaque personnage du joueur, tel que le compagnon le recopie dans l'addon d'un PC
    (complétion au lancement, jeu fermé). Les instantanés qui ont servi sont conservés : la marque que le
    compagnon écrit les désigne comme bases pour ne pas compter deux fois."""
    characters = []
    kept: list[int] = []
    queryset = Character.objects.filter(owner=user).exclude(guid="").order_by("name")
    for character in queryset:
        merged = latest_snapshot(character)
        if merged is None:
            continue
        data = merged.data
        mobs = {k: v for k, v in _dict(data.get("mobs")).items() if isinstance(v, dict)}
        if len(mobs) > STATE_MOBS:
            top = sorted(mobs.items(), key=lambda kv: -number(kv[1].get("n")))[:STATE_MOBS]
            mobs = dict(top)
        events = [e for e in (data.get("events") or []) if isinstance(e, dict)][-STATE_EVENTS:]
        characters.append(
            {
                "guid": character.guid,
                "name": data.get("name") or character.name,
                "surname": data.get("surname") or character.surname,
                "realm": data.get("realm") or character.realm,
                "class": data.get("class"),
                "race": data.get("race"),
                "level": data.get("level") if _is_number(data.get("level")) else character.level,
                "counting_since": data.get("counting_since")
                if _is_number(data.get("counting_since"))
                else None,
                "counters": _dict(data.get("counters")),
                "journal": _dict(data.get("journal")),
                "events": events,
                "mobs": mobs,
                "pvp": _dict(data.get("pvp")),
                "played": data.get("played") if _is_number(data.get("played")) else None,
                "previous_guids": [g for g in (data.get("previous_guids") or []) if isinstance(g, str)],
                "bases": merged.bases,
            }
        )
        kept.extend(s.pk for s in merged.sources)
    CharacterSnapshot.objects.filter(pk__in=kept, kept=False).update(kept=True)
    from apps.crafting.workshop import guild_workshop

    from .bounties import companion_bounties  # imports locaux : ces modules lisent celui-ci
    from .wanted import companion_wanted

    # Le tableau Wanted et les primes de toute la guilde : un joueur seul en ligne les a quand même.
    return {
        "seed_at": _epoch(timezone.now()),
        "characters": characters,
        "wanted": companion_wanted(),
        "bounties": companion_bounties(user),
        "workshop": guild_workshop(user),
    }


def number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def counter(counters: Any, key: str) -> float:
    """Lit `a.b` dans un dict imbriqué ; tout ce qui n'est pas un nombre vaut 0."""
    node = counters
    for part in key.split("."):
        if not isinstance(node, dict):
            return 0.0
        node = node.get(part)
    return number(node)


def day_of(snapshot: CharacterSnapshot | MergedSnapshot) -> date:
    return snapshot.exported_at.astimezone(PARIS).date()


def counters_at(snapshot: CharacterSnapshot | MergedSnapshot, day: date) -> tuple[dict | None, date | None]:
    """Compteurs cumulés en fin de `day` : l'état courant si `day` est le jour de l'export ou après, sinon la
    dernière entrée du journal à cette date ou avant. Renvoie aussi le jour réellement utilisé."""
    data = snapshot.data if isinstance(snapshot.data, dict) else {}
    if day >= day_of(snapshot):
        return (data.get("counters") if isinstance(data.get("counters"), dict) else {}), day_of(snapshot)
    journal = data.get("journal") if isinstance(data.get("journal"), dict) else {}
    key = day.isoformat()
    candidates = sorted(k for k in journal if isinstance(k, str) and k <= key)
    if not candidates:
        return None, None
    chosen = candidates[-1]
    return (journal[chosen] if isinstance(journal[chosen], dict) else {}), date.fromisoformat(chosen)


def earliest_known(snapshot: CharacterSnapshot | MergedSnapshot) -> tuple[dict, date]:
    """Première valeur connue (plus ancienne entrée du journal, sinon l'état courant)."""
    data = snapshot.data if isinstance(snapshot.data, dict) else {}
    journal = data.get("journal") if isinstance(data.get("journal"), dict) else {}
    keys = sorted(k for k in journal if isinstance(k, str))
    if keys:
        first = keys[0]
        return (journal[first] if isinstance(journal[first], dict) else {}), date.fromisoformat(first)
    return (data.get("counters") if isinstance(data.get("counters"), dict) else {}), day_of(snapshot)


def counting_since_day(snapshot: CharacterSnapshot) -> date | None:
    """Jour (Paris) où l'addon a commencé à compter ce personnage : ses compteurs étaient alors à zéro."""
    data = snapshot.data if isinstance(snapshot.data, dict) else {}
    value = data.get("counting_since")
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not value > 0:
        return None
    try:
        return datetime.fromtimestamp(value, tz=UTC).astimezone(PARIS).date()
    except (OverflowError, OSError, ValueError):
        return None


@dataclass(frozen=True, slots=True)
class CounterWindow:
    """Deux lectures du journal partagées par tous les compteurs de la période."""

    current: dict
    baseline: dict | None = None
    since: date | None = None

    def delta(self, key: str) -> tuple[float, date | None]:
        value = counter(self.current, key)
        if self.baseline is not None:
            value = max(0.0, value - counter(self.baseline, key))
        return value, self.since


def counter_window(
    snapshot: CharacterSnapshot | MergedSnapshot, start: date | None, end_day: date
) -> CounterWindow:
    """Progression d'un compteur entre la veille de `start` et la fin de `end_day`.

    Sans valeur connue avant `start` : si l'addon a commencé à compter pendant la période (`counting_since`),
    la base est zéro ; sinon la plus ancienne valeur connue sert de base. Dans les deux cas le jour de départ
    réel est renvoyé quand il est postérieur à `start` (« depuis le »)."""
    current, _ = counters_at(snapshot, end_day)
    if current is None or start is None:
        return CounterWindow(current or {})
    baseline, _ = counters_at(snapshot, start - timedelta(days=1))
    since = None
    if baseline is None:
        counting_since = counting_since_day(snapshot)
        if counting_since is not None and counting_since >= start:
            baseline, since_day = {}, counting_since
        else:
            baseline, since_day = earliest_known(snapshot)
        since = since_day if since_day > start else None
    return CounterWindow(current, baseline, since)


def delta(
    snapshot: CharacterSnapshot | MergedSnapshot, key: str, start: date | None, end_day: date
) -> tuple[float, date | None]:
    return counter_window(snapshot, start, end_day).delta(key)


# --- état d'un personnage pour sa fiche ----------------------------------------------------------------


def _iso(ts: Any) -> str | None:
    if isinstance(ts, (int, float)) and ts > 0:
        return datetime.fromtimestamp(ts, tz=UTC).isoformat()
    return None


def character_progress(character: Character, now: datetime | None = None) -> dict | None:
    snapshot = latest_snapshot(character)
    if snapshot is None:
        return None
    now = now or timezone.now()
    data = snapshot.data if isinstance(snapshot.data, dict) else {}
    counters = data.get("counters") if isinstance(data.get("counters"), dict) else {}
    today = now.astimezone(PARIS).date()
    week_start = today - timedelta(days=6)

    def tile(key: str) -> dict:
        value, _ = delta(snapshot, key, week_start, today)
        return {"total": counter(counters, key), "week": value}

    bosses = counters.get("bosses") if isinstance(counters.get("bosses"), dict) else {}
    boss_list = sorted(
        (
            {
                "id": int(k) if str(k).isdigit() else None,
                "name": v.get("name") or str(k),
                "kills": int(number(v.get("n"))),
                "first": _iso(v.get("first")),
                "last": _iso(v.get("last")),
            }
            for k, v in bosses.items()
            if isinstance(v, dict)
        ),
        key=lambda b: (-b["kills"], b["name"]),
    )

    mobs_raw = data.get("mobs") if isinstance(data.get("mobs"), dict) else {}
    per_mob = counters.get("mobs") if isinstance(counters.get("mobs"), dict) else {}
    mobs = sorted(
        (
            {
                "id": int(k) if str(k).isdigit() else None,
                "key": str(k),
                "name": v["name"]
                if isinstance(v.get("name"), str) and v["name"]
                else (f"Créature {k}" if str(k).isdigit() else str(k)),
                "kills": int(number(v.get("n"))),
                "week": int(delta(snapshot, f"mobs.{k}", week_start, today)[0]) if k in per_mob else 0,
                "last": _iso(v.get("last")),
            }
            for k, v in mobs_raw.items()
            if isinstance(v, dict) and number(v.get("n")) > 0
        ),
        key=lambda m: (-m["kills"], m["name"]),
    )

    gear_raw = data.get("gear") if isinstance(data.get("gear"), dict) else {}
    item_ids = [p["id"] for p in gear_raw.values() if isinstance(p, dict) and isinstance(p.get("id"), int)]
    items = {i.id: i for i in Item.objects.filter(id__in=item_ids)}
    gear = []
    for slot, piece in gear_raw.items():
        if not isinstance(piece, dict) or not isinstance(piece.get("id"), int):
            continue
        item = items.get(piece["id"])
        gear.append(
            {
                "slot": slot,
                "item_id": piece["id"],
                "enchant_id": piece.get("ench") if isinstance(piece.get("ench"), int) else None,
                "name": item.name if item else None,
                "quality": item.quality if item else None,
                "icon": item.icon if item else None,
                "item_level": item.item_level if item else None,
            }
        )

    reputations_raw = data.get("reputations") if isinstance(data.get("reputations"), dict) else {}
    reputations = sorted(
        (
            {
                "id": int(k) if str(k).isdigit() else None,
                "name": v.get("n") or str(k),
                "value": int(number(v.get("v"))),
                "reaction": int(number(v.get("r"))) or None,
            }
            for k, v in reputations_raw.items()
            if isinstance(v, dict)
        ),
        key=lambda r: (-(r["reaction"] or 0), -r["value"]),
    )

    lockouts = [
        {
            "name": lk.get("name"),
            "reset_at": _iso(lk.get("reset_at")),
            "raid": bool(lk.get("raid")),
            "killed": int(number(lk.get("killed"))),
            "bosses": int(number(lk.get("bosses"))),
        }
        for lk in (data.get("lockouts") or [])
        if isinstance(lk, dict)
    ]

    pvp = data.get("pvp") if isinstance(data.get("pvp"), dict) else {}
    bg = pvp.get("bg") if isinstance(pvp.get("bg"), dict) else {}
    battlegrounds = sorted(
        (
            {"map": k, "played": int(number(v.get("played"))), "won": int(number(v.get("won")))}
            for k, v in bg.items()
            if isinstance(v, dict)
        ),
        key=lambda b: -b["played"],
    )

    events = [e for e in (data.get("events") or []) if isinstance(e, dict)]
    levels = [
        {"at": _iso(e.get("t")), "level": int(number(e.get("level")))}
        for e in events
        if e.get("k") == "level" and _iso(e.get("t"))
    ]

    journal = data.get("journal") if isinstance(data.get("journal"), dict) else {}
    series = [
        {
            "day": day,
            "deaths": counter(c, "deaths"),
            "boss_kills": counter(c, "boss_kills"),
            "kills": counter(c, "kills"),
            "bg_played": counter(c, "bg_played"),
            "mining": counter(c, "gathering.mining"),
            "herbalism": counter(c, "gathering.herbalism"),
            "skinning": counter(c, "gathering.skinning"),
            "fishing": counter(c, "gathering.fishing"),
            "quests": counter(c, "quests"),
        }
        for day, c in sorted(journal.items())
        if isinstance(c, dict)
    ]

    syncs = [
        {
            "received_at": b.received_at.isoformat(),
            "source": b.source,
            "device": b.device.name if b.device else None,
        }
        for b in ImportBatch.objects.filter(snapshots__character=character)
        .select_related("device")
        .distinct()
        .order_by("-received_at")[:5]
    ]

    gathering = counters.get("gathering") if isinstance(counters.get("gathering"), dict) else {}
    return {
        "synced_at": snapshot.exported_at.isoformat(),
        "counting_since": _iso(data.get("counting_since")),
        "played": data.get("played") if isinstance(data.get("played"), (int, float)) else None,
        "tiles": {
            "boss_kills": tile("boss_kills"),
            "dungeons_done": tile("dungeons_done"),
            "raids_done": tile("raids_done"),
            "deaths": tile("deaths"),
            "kills": tile("kills"),
            "bg_played": tile("bg_played"),
            "bg_won": tile("bg_won"),
            "quests": tile("quests"),
            "crafted_total": tile("crafted_total"),
            "hk": tile("hk"),
        },
        "gathering": {
            k: int(number(gathering.get(k))) for k in ("mining", "herbalism", "skinning", "fishing")
        },
        "gathering_week": {
            k: delta(snapshot, f"gathering.{k}", week_start, today)[0]
            for k in ("mining", "herbalism", "skinning", "fishing")
        },
        "pvp": {
            "hk_lifetime": pvp.get("hk_lifetime")
            if isinstance(pvp.get("hk_lifetime"), (int, float))
            else None,
            "rank": pvp.get("rank") if isinstance(pvp.get("rank"), (int, float)) else None,
            "battlegrounds": battlegrounds,
        },
        "attunements": {k: bool(v) for k, v in (data.get("attunements") or {}).items()}
        if isinstance(data.get("attunements"), dict)
        else {},
        "lockouts": lockouts,
        "reputations": reputations,
        "bosses": boss_list,
        "mobs": mobs[:MOBS_PER_CHARACTER],
        "mobs_distinct": len(mobs),
        "gear": gear,
        "spec_tab": data.get("spec_tab") if isinstance(data.get("spec_tab"), int) else None,
        "levels": levels,
        "series": series,
        "syncs": syncs,
    }
