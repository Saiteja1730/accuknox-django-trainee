"""A receiver wired to a model by the app config.

``audit_widget_save`` is connected to ``Widget.post_save`` in
``proofs.apps.ProofsConfig.ready()``. It records the thread it ran on and the
transaction state it saw, which is the same information the three management
commands prove step by step.
"""

import threading

from django.db import connection
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import SignalLog, Widget


@receiver(post_save, sender=Widget, dispatch_uid="proofs.audit_widget_save")
def audit_widget_save(sender, instance, created, **kwargs):
    SignalLog.objects.create(
        widget_name=instance.name,
        created=created,
        thread_name=threading.current_thread().name,
        in_atomic_block=connection.in_atomic_block,
    )
