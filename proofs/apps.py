from django.apps import AppConfig


class ProofsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "proofs"

    def ready(self):
        # Importing signals is what wires the audit receiver onto
        # Widget.post_save (see proofs/signals.py).
        from . import signals  # noqa: F401
