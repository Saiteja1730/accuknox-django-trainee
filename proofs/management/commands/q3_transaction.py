"""Q3: do Django signals run in the same database transaction as the caller?

Four proofs:

  1. Inside transaction.atomic() the receiver reports the caller's connection
     as being in an atomic block, with autocommit off.
  2. A separate, independent connection cannot see the row while the receiver
     is running: the INSERT is not committed yet.
  3. If the receiver raises, the exception leaves the caller's atomic block
     and the caller's INSERT is rolled back with it, so the row never reaches
     the database.
  4. transaction.on_commit(), the supported escape hatch, fires only after the
     outermost atomic block commits, while the receiver fires before it.
"""

import sqlite3
import threading
import uuid

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.db.models.signals import post_save

from proofs.models import Widget

state = {}
events = []


def _row_visible_from_other_connection(pk: int):
    """Read the same sqlite file from a brand new connection in another thread."""
    db_path = str(settings.DATABASES["default"]["NAME"])
    result = {}

    def query():
        conn = sqlite3.connect(db_path, timeout=20)
        try:
            cur = conn.execute("SELECT COUNT(*) FROM proofs_widget WHERE id = ?", (pk,))
            result["visible"] = cur.fetchone()[0] > 0
        except sqlite3.Error as exc:
            result["error"] = str(exc)
        finally:
            conn.close()

    thread = threading.Thread(target=query, name="Other-Connection")
    thread.start()
    thread.join()
    return result.get("visible", f"could not read ({result.get('error')})")


def transaction_probe_receiver(sender, instance, created, **kwargs):
    state["in_atomic_block"] = connection.in_atomic_block
    state["autocommit"] = connection.autocommit
    state["visible_same_connection"] = Widget.objects.filter(pk=instance.pk).exists()
    state["visible_other_connection"] = _row_visible_from_other_connection(instance.pk)


def exploding_receiver(sender, instance, created, **kwargs):
    raise RuntimeError("receiver failed on purpose, after the INSERT")


def on_commit_receiver(sender, instance, created, **kwargs):
    events.append("receiver ran (inside the caller's transaction)")
    transaction.on_commit(lambda: events.append("on_commit callback ran (at COMMIT)"))


class Command(BaseCommand):
    help = "Prove that Django signals run inside the caller's transaction."

    def handle(self, *args, **options):
        print("Q3: do Django signals run in the same database transaction as the caller?")
        print()

        print("Proof 1+2: save inside transaction.atomic() and inspect the connection")
        post_save.connect(transaction_probe_receiver, sender=Widget, dispatch_uid="q3.probe")
        try:
            with transaction.atomic():
                print(
                    "  [caller]   inside atomic block: "
                    f"in_atomic_block={connection.in_atomic_block} "
                    f"autocommit={connection.autocommit}"
                )
                Widget(name=f"q3-tx-{uuid.uuid4().hex[:8]}").save()
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="q3.probe")

        print(
            f"  [receiver] in_atomic_block={state['in_atomic_block']} "
            f"autocommit={state['autocommit']}"
        )
        print(f"  [receiver] row visible on the caller's connection: {state['visible_same_connection']}")
        print(f"  [receiver] row visible from a separate connection: {state['visible_other_connection']}")
        print()
        print("  The receiver is inside the caller's open transaction, and the row it")
        print("  just watched being inserted is still invisible to any other")
        print("  connection, because nothing has been committed yet.")
        print()

        print("Proof 3: raise inside the receiver and let the exception leave the atomic block")
        post_save.connect(exploding_receiver, sender=Widget, dispatch_uid="q3.explode")
        probe_name = f"q3-rollback-{uuid.uuid4().hex[:8]}"
        try:
            with transaction.atomic():
                Widget(name=probe_name).save()
        except RuntimeError as exc:
            print(f"  [caller]   atomic block raised {type(exc).__name__}: {exc}")
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="q3.explode")

        still_there = Widget.objects.filter(name=probe_name).exists()
        print(f"  [caller]   row '{probe_name}' in the database afterwards: {still_there}")
        print()
        print("  The receiver's exception rolled the caller's INSERT back. That only")
        print("  happens because the receiver runs inside the caller's transaction.")
        print()

        print("Proof 4: compare when the receiver runs with when on_commit runs")
        events.clear()
        post_save.connect(on_commit_receiver, sender=Widget, dispatch_uid="q3.oncommit")
        try:
            with transaction.atomic():
                Widget(name=f"q3-oncommit-{uuid.uuid4().hex[:8]}").save()
                events.append("caller reached the end of the atomic block")
            events.append("caller's first statement after the atomic block")
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="q3.oncommit")

        for index, event in enumerate(events, start=1):
            print(f"  {index}. {event}")
        print()
        print("  on_commit exists precisely because the signal itself runs before the")
        print("  commit. Anything that must not run inside the caller's transaction")
        print("  has to be deferred with transaction.on_commit().")
        print()
        print("Answer: by default Django signals run in the same database transaction")
        print("as the caller.")
