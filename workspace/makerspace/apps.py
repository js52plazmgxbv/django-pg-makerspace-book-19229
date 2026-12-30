"""Application configuration for the makerspace catalog."""

from django.apps import AppConfig


class MakerspaceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "makerspace"

    def ready(self):
        """Wire the admin registrations and record the seed value.

        Importing the admin module here runs its model
        registrations as part of application startup, and the
        registered names plus the deterministic seed value are
        kept on the config for the health payload and the WSGI
        startup check to read back.
        """
        from . import admin as makerspace_admin
        from . import seed_shop

        self.admin_models = makerspace_admin.registered_model_names()
        self.seed_value = seed_shop.seed_value()
