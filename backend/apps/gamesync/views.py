import threading

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import permissions, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsGM
from apps.characters.models import Character

from . import auctions, bounties, services
from .authentication import CompanionTokenAuthentication
from .format import ExportError
from .models import Bounty, CharacterSnapshot, CompanionDevice, ImportBatch, ImportSource
from .serializers import (
    CharacterSnapshotSerializer,
    CompanionDeviceSerializer,
    CompanionStatusSerializer,
    HighlightsSerializer,
    ImportBatchSerializer,
    ImportRequestSerializer,
    PairingCodeSerializer,
    PairRequestSerializer,
    PairResponseSerializer,
    ReleaseSerializer,
    ResolveRequestSerializer,
)

_RANKING = threading.Lock()  # un seul calcul de classements à la fois par processus


class PairingThrottle(AnonRateThrottle):
    scope = "pairing"
    rate = "20/hour"


class PairingCodeView(APIView):
    """Génère un code d'appairage à saisir dans le compagnon (valable 10 minutes, un seul à la fois)."""

    @extend_schema(request=None, responses=PairingCodeSerializer)
    def post(self, request: Request) -> Response:
        pairing = services.create_pairing_code(request.user)
        return Response(PairingCodeSerializer(pairing).data, status=status.HTTP_201_CREATED)


class PairView(APIView):
    """Appelé par le compagnon : échange le code contre un jeton longue durée."""

    authentication_classes: list = []
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PairingThrottle]

    @extend_schema(request=PairRequestSerializer, responses=PairResponseSerializer)
    def post(self, request: Request) -> Response:
        serializer = PairRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            device, token = services.pair_device(
                serializer.validated_data["code"], serializer.validated_data["device_name"]
            )
        except ExportError as exc:
            raise ValidationError({"code": str(exc)}) from exc
        payload = {"token": token, "device": device, "display_name": device.user.display_name}
        return Response(PairResponseSerializer(payload).data, status=status.HTTP_201_CREATED)


class DeviceListView(APIView):
    """Mes compagnons appairés (y compris révoqués, pour l'historique)."""

    @extend_schema(responses=CompanionDeviceSerializer(many=True))
    def get(self, request: Request) -> Response:
        devices = CompanionDevice.objects.filter(user=request.user)
        return Response(CompanionDeviceSerializer(devices, many=True).data)


class DeviceRevokeView(APIView):
    @extend_schema(request=None, responses=CompanionDeviceSerializer)
    def post(self, request: Request, pk: int) -> Response:
        device = get_object_or_404(CompanionDevice, pk=pk, user=request.user)
        services.revoke_device(device)
        return Response(CompanionDeviceSerializer(device).data)


class ImportView(APIView):
    """Reçoit un code d'export : collé par le joueur (session) ou envoyé par le compagnon (jeton)."""

    authentication_classes = [CompanionTokenAuthentication, SessionAuthentication]

    @extend_schema(
        request=ImportRequestSerializer,
        responses={
            201: ImportBatchSerializer,
            400: OpenApiResponse(description="Code illisible"),
            409: OpenApiResponse(description="Déjà importé"),
        },
    )
    def post(self, request: Request) -> Response:
        serializer = ImportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        device = request.auth if isinstance(request.auth, CompanionDevice) else None
        source = ImportSource.COMPANION if device else ImportSource.PASTE
        try:
            batch = services.import_code(
                request.user, serializer.validated_data["code"], source=source, device=device
            )
        except services.DuplicateImport as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except ExportError as exc:
            raise ValidationError({"code": str(exc)}) from exc
        return Response(ImportBatchSerializer(batch).data, status=status.HTTP_201_CREATED)


class ImportHistoryView(APIView):
    @extend_schema(responses=ImportBatchSerializer(many=True))
    def get(self, request: Request) -> Response:
        batches = (
            ImportBatch.objects.filter(user=request.user)
            .select_related("device")
            .prefetch_related("snapshots__character", "snapshots__candidate")[:20]
        )
        return Response(ImportBatchSerializer(batches, many=True).data)


class PendingSnapshotsView(APIView):
    """Personnages du jeu encore à rattacher, ou ignorés faute de niveau."""

    @extend_schema(responses=CharacterSnapshotSerializer(many=True))
    def get(self, request: Request) -> Response:
        return Response(CharacterSnapshotSerializer(services.pending_snapshots(request.user), many=True).data)


class ResolveSnapshotView(APIView):
    @extend_schema(request=ResolveRequestSerializer, responses=CharacterSnapshotSerializer)
    def post(self, request: Request, pk: int) -> Response:
        snapshot = get_object_or_404(
            CharacterSnapshot.objects.select_related("candidate", "batch"), pk=pk, user=request.user
        )
        serializer = ResolveRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        character = None
        if serializer.validated_data.get("character_id"):
            character = get_object_or_404(
                Character, pk=serializer.validated_data["character_id"], owner=request.user
            )
        try:
            result = services.resolve_snapshot(snapshot, serializer.validated_data["action"], character)
        except ExportError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(CharacterSnapshotSerializer(result).data)


class ReleaseView(APIView):
    """Dernière release du compagnon (null tant qu'aucune n'est publiée)."""

    @extend_schema(responses={200: ReleaseSerializer, 204: OpenApiResponse(description="Aucune release")})
    def get(self, request: Request) -> Response:
        release = services.latest_release()
        if release is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(ReleaseSerializer(release).data)


class CompanionStatusView(APIView):
    """Pour le compagnon : qui je suis, et mon dernier import."""

    authentication_classes = [CompanionTokenAuthentication]

    @extend_schema(responses=CompanionStatusSerializer)
    def get(self, request: Request) -> Response:
        device = request.auth
        last = (
            ImportBatch.objects.filter(user=request.user)
            .prefetch_related("snapshots__character", "snapshots__candidate")
            .first()
        )
        payload = {"display_name": request.user.display_name, "device": device, "last_import": last}
        return Response(CompanionStatusSerializer(payload).data)


class CompanionStateView(APIView):
    """Pour le compagnon : l'état fusionné de mes personnages (compteurs, journal, créatures, événements), à
    recopier dans l'addon d'un PC au lancement, jeu fermé, pour qu'aucune installation ne reparte de zéro."""

    authentication_classes = [CompanionTokenAuthentication]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        from . import progress

        return Response(progress.companion_state(request.user))


# --- fiche vivante et classements -------------------------------------------------------------------


class CharacterProgressView(APIView):
    """État d'un personnage tel que reçu du jeu (dernier instantané) : compteurs, accès, verrous…"""

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, pk: int) -> Response:
        character = get_object_or_404(Character.objects.select_related("owner"), pk=pk)
        from . import progress

        data = progress.character_progress(character)
        return Response({"available": data is not None, **(data or {})})


class WantedView(APIView):
    """La page Wanted : têtes mises à prix détaillées (morts, kills), chasseurs et victimes, par période."""

    @extend_schema(
        parameters=[
            OpenApiParameter("period", OpenApiTypes.STR, description="week (défaut), month, season, all")
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        from django.core.cache import cache

        from . import rankings, wanted

        period = request.query_params.get("period", "week")
        period = period if period in rankings.PERIODS else "week"
        key = f"gamesync:wanted:{period}"
        data = cache.get(key)
        if data is None:
            start, end = rankings.period_bounds(period, timezone.now())
            data = {"period": period, **wanted.wanted_report(None, start, end)}
            cache.set(key, data, 60)
        return Response(data)


class BountiesView(APIView):
    """Primes posées à la main sur des joueurs adverses : la liste avec les kills, les comptes et le registre
    des dettes (GET), une nouvelle prime (POST). Ouvert à tous les membres."""

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        return Response(bounties.report(request.user))

    @extend_schema(request=OpenApiTypes.OBJECT, responses={201: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        try:
            bounties.create(request.user, request.data)
        except bounties.BountyError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(bounties.report(request.user), status=status.HTTP_201_CREATED)


class BountyCancelView(APIView):
    """Annule une prime (son commanditaire, un officier ou le GM) : les kills déjà faits restent dus."""

    @extend_schema(request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, pk: int) -> Response:
        try:
            bounties.cancel(request.user, get_object_or_404(Bounty, pk=pk))
        except bounties.BountyError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(bounties.report(request.user))


class BountyPaymentView(APIView):
    """Le commanditaire (ou le GM) déclare avoir payé tout ce que la prime doit encore à un chasseur."""

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, pk: int) -> Response:
        try:
            bounties.pay(
                request.user,
                get_object_or_404(Bounty, pk=pk),
                request.data.get("hunter_id"),
                expected=request.data.get("expected"),
            )
        except bounties.BountyError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(bounties.report(request.user))


class AddonErrorsView(APIView):
    """GM : erreurs des collecteurs remontées par les addons de la guilde (14 derniers jours)."""

    permission_classes = [IsGM]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        return Response({"errors": services.addon_errors()})


# --- hôtel des ventes ---------------------------------------------------------------------------------


def _page(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 1


class CanUseAuctions(permissions.BasePermission):
    """Envoyer et lire les prix : la règle est dans `auctions.can_upload`, nulle part ailleurs."""

    message = "Réservé aux membres de la guilde."

    def has_permission(self, request, view) -> bool:
        return auctions.can_upload(request.user)


class AuctionRightsView(APIView):
    """Pour le compagnon : ce compte peut-il envoyer les scans de l'hôtel des ventes ? Il ne lit le fichier de
    scan et n'envoie quoi que ce soit que si oui."""

    authentication_classes = [CompanionTokenAuthentication, SessionAuthentication]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        return Response({"upload": auctions.can_upload(request.user)})


class AuctionScansView(APIView):
    """Membres : le compagnon envoie un scan complet de l'hôtel des ventes (POST), le site liste le dernier
    scan comparé à un scan de référence (GET)."""

    authentication_classes = [CompanionTokenAuthentication, SessionAuthentication]
    permission_classes = [CanUseAuctions]

    @extend_schema(
        parameters=[
            OpenApiParameter("house", OpenApiTypes.STR, description="hôtel (défaut : le dernier scanné)"),
            OpenApiParameter("q", OpenApiTypes.STR, description="nom ou ID d'objet"),
            OpenApiParameter(
                "sort", OpenApiTypes.STR, description="name (défaut), price, listed, up, down, sold, posted"
            ),
            OpenApiParameter(
                "order", OpenApiTypes.STR, description="asc ou desc, pour les tris name, price et listed"
            ),
            OpenApiParameter("since", OpenApiTypes.STR, description="prev (défaut), day, week"),
            OpenApiParameter(
                "category", OpenApiTypes.STR, description="type d'objet : une clé de `categories`"
            ),
            OpenApiParameter("favorites", OpenApiTypes.BOOL, description="seulement mes objets suivis"),
            OpenApiParameter("quality", OpenApiTypes.INT, description="rareté WoW de l’objet, de 0 à 7"),
            OpenApiParameter("page", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        params = request.query_params
        quality = params.get("quality", "")
        return Response(
            auctions.overview(
                house=params.get("house", ""),
                q=params.get("q", ""),
                sort=params.get("sort", "name"),
                since=params.get("since", "prev"),
                page=_page(params.get("page")),
                category=params.get("category", ""),
                user=request.user,
                favorites=params.get("favorites", "").lower() in ("1", "true"),
                quality=int(quality) if len(quality) == 1 and quality in "01234567" else None,
                order=params.get("order", ""),
            )
        )

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={
            201: OpenApiTypes.OBJECT,
            400: OpenApiResponse(description="Scan illisible"),
            409: OpenApiResponse(description="Déjà reçu"),
        },
    )
    def post(self, request: Request) -> Response:
        data = request.data if isinstance(request.data, dict) else {}
        device = request.auth if isinstance(request.auth, CompanionDevice) else None
        try:
            scan = auctions.store_scan(
                request.user,
                data.get("house"),
                data.get("scanned_at"),
                data.get("items"),
                device=device,
                timed=data.get("timed") is True,
            )
        except auctions.DuplicateScan as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        except auctions.AuctionError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(auctions.scan_summary(scan), status=status.HTTP_201_CREATED)


class AuctionReportsView(APIView):
    """Le compagnon dit ce qu'il a fait de ses fichiers de scan (POST) ; le GM lit ces constats (GET)."""

    authentication_classes = [CompanionTokenAuthentication, SessionAuthentication]
    permission_classes = [CanUseAuctions]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request) -> Response:
        if not IsGM().has_permission(request, self):
            raise PermissionDenied(IsGM.message)
        return Response({"reports": auctions.reports()})

    @extend_schema(request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request) -> Response:
        data = request.data if isinstance(request.data, dict) else {}
        device = request.auth if isinstance(request.auth, CompanionDevice) else None
        # « WoWForeverGuilde-Companion/0.7.12 » : la version, pour savoir qui n'est pas à jour.
        agent = request.headers.get("User-Agent", "")
        companion = agent.split("/", 1)[1] if agent.startswith("WoWForeverGuilde-Companion/") else ""
        try:
            read = auctions.store_reports(
                request.user, data.get("reports"), device=device, companion=companion
            )
        except auctions.AuctionError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response({"reports": read})


class AuctionItemView(APIView):
    """Membres : l'historique de prix d'un objet dans un hôtel des ventes."""

    permission_classes = [CanUseAuctions]

    @extend_schema(
        parameters=[OpenApiParameter("house", OpenApiTypes.STR)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, item_id: int) -> Response:
        return Response(auctions.item_history(item_id, request.query_params.get("house", ""), request.user))


class AuctionFavoriteItemView(APIView):
    """Membres : suivre (PUT) ou ne plus suivre (DELETE) un objet de l'hôtel des ventes."""

    permission_classes = [CanUseAuctions]

    @extend_schema(
        request=None, responses={204: None, 400: OpenApiResponse(description="Trop d'objets suivis")}
    )
    def put(self, request: Request, item_id: int) -> Response:
        try:
            auctions.set_favorite_item(request.user, item_id, True)
        except auctions.AuctionError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, item_id: int) -> Response:
        auctions.set_favorite_item(request.user, item_id, False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AuctionItemAlertsView(APIView):
    """Membres : poser ses deux seuils sur un objet (`buy_price`, `sell_price`, en cuivre, null pour aucun).
    L'objet est suivi s'il ne l'était pas."""

    permission_classes = [CanUseAuctions]

    @extend_schema(
        request=OpenApiTypes.OBJECT,
        responses={204: None, 400: OpenApiResponse(description="Prix invalide ou trop d'objets suivis")},
    )
    def put(self, request: Request, item_id: int) -> Response:
        data = request.data if isinstance(request.data, dict) else {}
        try:
            auctions.set_item_alerts(request.user, item_id, data.get("buy_price"), data.get("sell_price"))
        except auctions.AuctionError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class AuctionRecipesView(APIView):
    """Coût des composants et prix du produit au dernier scan pour les recettes de la page."""

    permission_classes = [CanUseAuctions]

    @extend_schema(
        parameters=[
            OpenApiParameter("house", OpenApiTypes.STR, description="hôtel (défaut : le dernier scanné)"),
            OpenApiParameter("q", OpenApiTypes.STR, description="recherche (défaut : les favorites)"),
            OpenApiParameter("scope", OpenApiTypes.STR, enum=["all", "favorites"]),
            OpenApiParameter("page", OpenApiTypes.INT),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        params = request.query_params
        return Response(
            auctions.recipe_costs(
                request.user,
                house=params.get("house", ""),
                q=params.get("q", ""),
                scope=params.get("scope", ""),
                page=_page(params.get("page")),
            )
        )


class AuctionFavoriteRecipeView(APIView):
    """Membres : suivre (PUT) ou ne plus suivre (DELETE) une recette."""

    permission_classes = [CanUseAuctions]

    @extend_schema(request=None, responses={204: None, 404: OpenApiResponse(description="Recette inconnue")})
    def put(self, request: Request, recipe_id: int) -> Response:
        try:
            auctions.set_favorite(request.user, recipe_id, True)
        except auctions.AuctionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request, recipe_id: int) -> Response:
        auctions.set_favorite(request.user, recipe_id, False)
        return Response(status=status.HTTP_204_NO_CONTENT)


class HighlightsView(APIView):
    """Les titres déjà attribués et la dernière prime ouverte, sans lire les exports."""

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: HighlightsSerializer})
    def get(self, request: Request) -> Response:
        from .rankings import current_titles

        return Response({"titles": current_titles(timezone.now()), "bounty": bounties.latest_open()})


class RankingsView(APIView):
    """Classements par joueur ou par personnage. La période awards correspond aux Roxors affichés."""

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "period", OpenApiTypes.STR, description="week (défaut), awards, month, season, all"
            ),
            OpenApiParameter("by", OpenApiTypes.STR, description="player (défaut) ou character"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        from django.core.cache import cache

        from . import dashboard, rankings

        period = request.query_params.get("period", "week")
        by = request.query_params.get("by", "player")
        period = period if period in rankings.RANKING_PERIODS else "week"
        by = by if by in ("player", "character") else "player"
        now = timezone.now()
        if (period, by) == ("week", "player"):
            prepared = dashboard.weekly_report(now)
            if prepared is not None:
                return Response(prepared)
        key = f"gamesync:rankings:{period}:{by}:{rankings.period_bounds(period, now)[1]}"
        data = cache.get(key)
        if data is None:
            # Un worker sert plusieurs requêtes à la fois (threads) : une seule calcule, les autres attendent
            # son résultat au lieu de refaire le même calcul chacune de son côté.
            with _RANKING:
                data = cache.get(key)
                if data is None:
                    data = rankings.compute_rankings(period, by, now)
                    cache.set(key, data, 60)
        return Response(data)
