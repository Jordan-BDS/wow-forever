"""Le site arbitre les commandes. Seules les actions locales remontent avec l'export WFG."""

import re
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.characters.models import Character, CharacterProfession, KnownRecipe
from apps.gamedata.models import Profession, Recipe

from . import orders
from .materials import ingredients, requirements
from .models import CraftRequest, CraftStatus, WorkshopReceipt

SCAN_AGE = timedelta(days=14)
MAX_ACTIONS = 40


def complete_professions():
    cutoff = timezone.now() - SCAN_AGE
    jobs = CharacterProfession.objects.filter(character__owner__is_active=True)
    all_jobs = set(jobs.values_list("profession_id", flat=True))
    incomplete = jobs.filter(Q(recipes_read_at=None) | Q(recipes_read_at__lt=cutoff))
    return all_jobs.difference(incomplete.values_list("profession_id", flat=True))


def guild_workshop(user):
    now = timezone.now()
    jobs = {p.pk: {"id": p.pk, "name": p.name, "slug": p.slug} for p in Profession.objects.all()}
    characters = []
    ids = set()
    for c in (
        Character.objects.filter(owner__is_active=True)
        .select_related("player_class")
        .prefetch_related("professions__specialization")
    ):
        ids.add(c.pk)
        professions = []
        for p in c.professions.all():
            read = p.recipes_read_at
            professions.append(
                {
                    "job": p.profession_id,
                    "skill": p.skill,
                    "spec": p.specialization.name if p.specialization_id else "",
                    "read": int(read.timestamp()) if read else 0,
                }
            )
        characters.append(
            {
                "id": c.pk,
                "name": c.full_name,
                "guid": c.guid,
                "owner": c.owner_id,
                "class": c.player_class.slug,
                "jobs": professions,
            }
        )
    makers = {}
    for recipe_id, char_id in (
        KnownRecipe.objects.filter(character_id__in=ids).order_by().values_list("recipe_id", "character_id")
    ):
        makers.setdefault(recipe_id, []).append(char_id)
    recipes = [
        {
            "id": r.pk,
            "job": r.profession_id,
            "name": r.name,
            "icon": r.icon,
            "yieldCount": max(1, r.quantity),
            "product": r.product_id,
            "productName": r.product.name if r.product_id and r.name != r.product.name else None,
            "productNameEn": r.product.name_en if r.product_id else None,
            "reagents": ingredients(r),
            "makers": makers.get(r.pk, []),
        }
        for r in Recipe.objects.select_related("product").order_by("name", "pk")
    ]
    requests = CraftRequest.objects.select_related("recipe", "requester", "recipient", "crafter").filter(
        Q(status__in=[CraftStatus.OPEN, CraftStatus.TAKEN])
        | (Q(updated_at__gte=now - timedelta(days=14)) & (Q(requester=user) | Q(crafter__owner=user)))
    )
    active = [
        {
            "id": c.pk,
            "recipe": c.recipe_id,
            "client": c.recipient.full_name if c.recipient else c.requester.display_name,
            "requester": c.requester_id,
            "target": c.target_character_id,
            "crafter": c.crafter_id,
            "qty": c.quantity,
            "note": c.note,
            "status": c.status,
            "version": c.updated_at.isoformat(),
            "components": list(requirements(c)),
            "materials": c.materials,
        }
        for c in requests
    ]
    results = list(
        WorkshopReceipt.objects.filter(owner=user).order_by("-pk").values("key", "error", "craft_id")[:1000]
    )
    return {
        "at": int(now.timestamp()),
        "account": user.pk,
        "maxAge": int(SCAN_AGE.total_seconds()),
        "jobs": list(jobs.values()),
        "characters": characters,
        "recipes": recipes,
        "orders": active,
        "results": results,
    }


def _positive(value):
    if type(value) is not int or not 0 < value <= 2147483647:
        raise ValidationError("Identifiant ou quantité invalide.")
    return value


def _apply(user, raw):
    action = raw.get("action")
    if raw.get("account") != user.pk:
        raise ValidationError("Compte du compagnon différent. Actualise le catalogue.")
    actor = Character.objects.filter(owner=user, guid=raw["guid"]).first()
    if not actor:
        raise ValidationError("Personnage non rattaché au compte. Vérifie ton profil.")
    if action == "create":
        note = raw.get("note", "")
        if not isinstance(note, str) or len(note) > 240:
            raise ValidationError("Note invalide.")
        data = {
            "recipe_id": _positive(raw.get("recipe")),
            "quantity": _positive(raw.get("qty")),
            "recipient_id": actor.pk,
            "note": note,
        }
        if raw.get("target") is not None:
            data["target_character_id"] = _positive(raw["target"])
        if "supplied" in raw:
            supplied = raw["supplied"]
            if (
                not isinstance(supplied, dict)
                or len(supplied) > 32
                or any(type(n) is not int for n in supplied.values())
            ):
                raise ValidationError("Quantités invalides.")
            data["supplied"] = supplied
        else:
            data["materials"] = raw.get("materials", "none")
        return orders.place(user, data)
    version = raw.get("version")
    if not isinstance(version, str) or not version:
        raise ValidationError("Version de commande manquante.")
    return orders.transition(user, _positive(raw.get("order")), action, actor, version=version)


def import_actions(user, actions, summary):
    if not isinstance(actions, list):
        return
    for raw in actions[:MAX_ACTIONS]:
        if not isinstance(raw, dict):
            continue
        key, guid = raw.get("key"), raw.get("guid")
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,96}", key):
            continue
        if not isinstance(guid, str) or not guid or len(guid) > 64:
            continue
        with transaction.atomic():
            receipt, new = WorkshopReceipt.objects.get_or_create(owner=user, key=key)
            if not new:
                continue
            try:
                receipt.craft = _apply(user, raw)
            except CraftRequest.DoesNotExist:
                receipt.error = "Cette commande n'existe plus."
            except APIException as error:
                detail = error.detail
                if isinstance(detail, dict):
                    detail = next(iter(detail.values()), "Demande invalide")
                if isinstance(detail, list):
                    detail = detail[0] if detail else "Demande invalide"
                receipt.error = str(detail)[:240]
            receipt.save()
            field = "craft_errors" if receipt.error else "craft_actions"
            summary[field] = summary.get(field, 0) + 1
