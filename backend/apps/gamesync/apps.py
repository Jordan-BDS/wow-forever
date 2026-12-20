from django.apps import AppConfig


class GamesyncConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.gamesync"
    verbose_name = "Synchronisation depuis le jeu"

    def ready(self) -> None:
        from django.core.signals import request_finished

        from . import memory

        request_finished.connect(memory.release_after_request, dispatch_uid="gamesync-release-memory")
