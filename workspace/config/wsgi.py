"""WSGI entry point for the makerspace catalog."""

import logging
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()

logger = logging.getLogger("makerspace")


def startup_wiring():
    """Verify the application wiring once the app registry is ready.

    The server entry point imports the app config, the admin
    registrations, the seed module, and both URL modules, and
    calls into each one, so a broken registration or route table
    fails at process start instead of on the first request.
    """
    from config import urls as root_urls
    from makerspace import admin as makerspace_admin
    from makerspace import seed_shop
    from makerspace import urls as makerspace_urls
    from makerspace.apps import MakerspaceConfig

    wiring = {
        "app": MakerspaceConfig.name,
        "admin_models": makerspace_admin.registered_model_names(),
        "seed": seed_shop.seed_value(),
        "root_routes": len(root_urls.urlpatterns),
        "shop_routes": len(makerspace_urls.urlpatterns),
    }
    if not wiring["admin_models"] or wiring["shop_routes"] == 0:
        raise RuntimeError(f"makerspace startup wiring incomplete: {wiring}")
    logger.info("makerspace startup wiring ok: %s", wiring)
    return wiring


startup_wiring()
