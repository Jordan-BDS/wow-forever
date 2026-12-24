from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.generics import get_object_or_404
from rest_framework.request import Request
from rest_framework.response import Response

from apps.characters.models import Character

from . import orders
from .models import CraftRequest, CraftStatus
from .serializers import CraftRequestSerializer, TakeSerializer

QUERYSET = CraftRequest.objects.select_related(
    "requester",
    "recipient__owner",
    "recipient__player_class",
    "recipe__profession",
    "recipe__product__item_set",
    "target_character__player_class",
    "target_character__owner",
    "crafter__player_class",
    "crafter__owner",
).prefetch_related(
    "recipe__known_by__character__owner",
    "recipe__known_by__character__player_class",
    "recipe__known_by__character__professions",
)


def my_recipe_ids(user) -> set[int]:
    return set(
        Character.objects.filter(owner=user)
        .values_list("known_recipes__recipe_id", flat=True)
        .exclude(known_recipes__recipe_id=None)
    )


class CraftRequestViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    """Demandes de craft : création par tout membre ; prise, livraison et annulation selon le rôle."""

    serializer_class = CraftRequestSerializer
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("scope", str, description="open (défaut), mine, doable, all"),
        ]
    )
    def list(self, request: Request, *args, **kwargs) -> Response:
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        queryset = QUERYSET
        if self.action != "list":
            return queryset
        scope = self.request.query_params.get("scope", "open")
        user = self.request.user
        if scope == "mine":
            return queryset.filter(requester=user)
        if scope == "doable":
            known = my_recipe_ids(user)
            mine_chars = Character.objects.filter(owner=user)
            return queryset.filter(
                (
                    Q(status=CraftStatus.OPEN, recipe_id__in=known)
                    & (Q(target_character=None) | Q(target_character__in=mine_chars))
                )
                | Q(status=CraftStatus.TAKEN, crafter__in=mine_chars)
            ).exclude(requester=user)
        if scope == "all":
            return queryset
        return queryset.filter(status=CraftStatus.OPEN)

    def perform_create(self, serializer):
        orders.create(self.request.user, serializer)

    def _change(self, request, pk, action, character=None):
        get_object_or_404(CraftRequest.objects.only("pk"), pk=pk)
        craft = orders.transition(request.user, pk, action, character)
        return Response(self.get_serializer(craft).data)

    @extend_schema(request=TakeSerializer, responses=CraftRequestSerializer)
    @action(detail=True, methods=["post"])
    def take(self, request: Request, pk=None) -> Response:
        serializer = TakeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._change(request, pk, "take", serializer.validated_data["character"])

    @extend_schema(request=None, responses=CraftRequestSerializer)
    @action(detail=True, methods=["post"])
    def deliver(self, request: Request, pk=None) -> Response:
        return self._change(request, pk, "deliver")

    @extend_schema(request=None, responses=CraftRequestSerializer)
    @action(detail=True, methods=["post"])
    def release(self, request: Request, pk=None) -> Response:
        return self._change(request, pk, "release")

    @extend_schema(request=None, responses=CraftRequestSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk=None) -> Response:
        return self._change(request, pk, "cancel")
