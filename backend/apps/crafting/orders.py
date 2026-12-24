"""Mutations communes au site et au journal de l'addon."""

from types import SimpleNamespace

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.notifications import services as notify

from .models import CraftRequest, CraftStatus
from .serializers import CraftRequestSerializer


@transaction.atomic
def place(user, data):
    form = CraftRequestSerializer(data=data, context={"request": SimpleNamespace(user=user)})
    form.is_valid(raise_exception=True)
    return create(user, form)


@transaction.atomic
def create(user, form):
    craft = form.save(requester=user)
    notify.craft_requested(craft)
    return craft


@transaction.atomic
def transition(user, pk, action, character=None, *, version=None):
    craft = CraftRequest.objects.select_for_update().get(pk=pk)
    if version is not None and version != craft.updated_at.isoformat():
        raise ValidationError("Commande modifiée entre-temps. Consulte le dernier état.")
    officer = user.is_officer_or_above
    manager = officer or user.pk == craft.requester_id
    crafter = craft.crafter
    assigned = crafter and crafter.owner_id == user.pk
    if action == "take":
        if craft.status != CraftStatus.OPEN:
            raise ValidationError({"detail": "Cette demande n'est plus ouverte."})
        if not character or not character.owner.is_active or (character.owner_id != user.pk and not officer):
            raise PermissionDenied("Ce personnage n'est pas disponible.")
        if not character.known_recipes.filter(recipe=craft.recipe).exists():
            raise ValidationError({"character": f"{character.name} ne connaît pas cette recette."})
        if craft.target_character_id and craft.target_character_id != character.pk and not officer:
            raise PermissionDenied("Cette demande cible un autre crafteur.")
        craft.status = CraftStatus.TAKEN
        craft.crafter = character
        craft.taken_at = timezone.now()
    elif action == "cancel":
        if not craft.is_active:
            raise ValidationError({"detail": "Cette demande est déjà close."})
        if not manager:
            raise PermissionDenied("Seul le demandeur ou un officier peut annuler.")
        craft.status = CraftStatus.CANCELLED
    elif action in ("deliver", "release"):
        if craft.status != CraftStatus.TAKEN:
            raise ValidationError({"detail": "Cette demande n'est pas prise en charge."})
        if not (assigned or officer or (manager and action == "deliver")):
            raise PermissionDenied("Tu ne peux pas modifier cette demande.")
        if action == "deliver":
            craft.status = CraftStatus.DELIVERED
            craft.delivered_at = timezone.now()
        else:
            craft.status = CraftStatus.OPEN
            craft.crafter = None
            craft.taken_at = None
    else:
        raise ValidationError("Action inconnue.")
    craft.save()
    if action == "release" and crafter:
        notify.craft_released(craft, crafter)
    else:
        notify.craft_updated(craft)
    return craft
