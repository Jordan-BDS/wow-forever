from django.urls import path

from . import views

urlpatterns = [
    path("pairing-code/", views.PairingCodeView.as_view(), name="sync-pairing-code"),
    path("pair/", views.PairView.as_view(), name="sync-pair"),
    path("devices/", views.DeviceListView.as_view(), name="sync-devices"),
    path("devices/<int:pk>/revoke/", views.DeviceRevokeView.as_view(), name="sync-device-revoke"),
    path("import/", views.ImportView.as_view(), name="sync-import"),
    path("imports/", views.ImportHistoryView.as_view(), name="sync-imports"),
    path("pending/", views.PendingSnapshotsView.as_view(), name="sync-pending"),
    path("pending/<int:pk>/resolve/", views.ResolveSnapshotView.as_view(), name="sync-resolve"),
    path("release/", views.ReleaseView.as_view(), name="sync-release"),
    path("companion/me/", views.CompanionStatusView.as_view(), name="sync-companion-me"),
    path("state/", views.CompanionStateView.as_view(), name="sync-state"),
    path(
        "characters/<int:pk>/progress/", views.CharacterProgressView.as_view(), name="sync-character-progress"
    ),
    path("rankings/", views.RankingsView.as_view(), name="sync-rankings"),
    path("highlights/", views.HighlightsView.as_view(), name="sync-highlights"),
    path("wanted/", views.WantedView.as_view(), name="sync-wanted"),
    path("bounties/", views.BountiesView.as_view(), name="sync-bounties"),
    path("bounties/<int:pk>/cancel/", views.BountyCancelView.as_view(), name="sync-bounty-cancel"),
    path("bounties/<int:pk>/payments/", views.BountyPaymentView.as_view(), name="sync-bounty-payments"),
    path("addon-errors/", views.AddonErrorsView.as_view(), name="sync-addon-errors"),
    path("auctions/", views.AuctionScansView.as_view(), name="sync-auctions"),
    path("auctions/rights/", views.AuctionRightsView.as_view(), name="sync-auction-rights"),
    path("auctions/reports/", views.AuctionReportsView.as_view(), name="sync-auction-reports"),
    path("auctions/items/<int:item_id>/", views.AuctionItemView.as_view(), name="sync-auction-item"),
    path(
        "auctions/favorites/<int:item_id>/",
        views.AuctionFavoriteItemView.as_view(),
        name="sync-auction-favorite-item",
    ),
    path(
        "auctions/favorites/<int:item_id>/alerts/",
        views.AuctionItemAlertsView.as_view(),
        name="sync-auction-item-alerts",
    ),
    path("auctions/recipes/", views.AuctionRecipesView.as_view(), name="sync-auction-recipes"),
    path(
        "auctions/recipes/<int:recipe_id>/",
        views.AuctionFavoriteRecipeView.as_view(),
        name="sync-auction-favorite-recipe",
    ),
]
