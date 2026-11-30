from django.apps import AppConfig
from django.db.models.signals import post_migrate


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    verbose_name = "Accounts"

    def ready(self):
        from . import signals  # noqa: F401
        from .roles import sync_default_roles

        def _sync(sender, using="default", **kwargs):
            sync_default_roles(using=using)

        # Runs after every app's migrate (auth's create_permissions handler is connected first),
        # so permissions added by later phases are granted to default roles automatically.
        post_migrate.connect(_sync, dispatch_uid="accounts.sync_default_roles", weak=False)
