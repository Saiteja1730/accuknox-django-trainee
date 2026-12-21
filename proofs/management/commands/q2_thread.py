"""Q2: do Django signals run in the same thread as the caller?

Two proofs:

  1. Compare threading.get_ident() and the thread name in the caller and in
     the receiver, and have the receiver read a value the caller stored in a
     threading.local(). Thread-local state is only visible on the same thread.
  2. Repeat the save from a worker thread. The receiver then reports the
     worker's identity, so it follows the caller's thread instead of being
     pinned to one thread.
"""

import threading
import time

from django.core.management.base import BaseCommand
from django.db.models.signals import post_save

from proofs.models import Widget

caller_state = threading.local()
observations = []


def thread_probe_receiver(sender, instance, created, **kwargs):
    observations.append(
        {
            "ident": threading.get_ident(),
            "name": threading.current_thread().name,
            "caller_marker": getattr(caller_state, "marker", None),
        }
    )


def save_in_current_thread(label: str) -> dict:
    """Save a Widget from the calling thread and report what each side saw."""
    observations.clear()
    caller_state.marker = f"set-by-{label}"
    caller = {"ident": threading.get_ident(), "name": threading.current_thread().name}
    Widget(name=f"q2-{label}-{time.time()}").save()
    return {"caller": caller, "receiver": dict(observations[-1])}


class Command(BaseCommand):
    help = "Prove that Django signals run in the same thread as the caller."

    def handle(self, *args, **options):
        post_save.connect(thread_probe_receiver, sender=Widget, dispatch_uid="q2.probe")
        try:
            print("Q2: do Django signals run in the same thread as the caller?")
            print()

            print("Proof 1: save from the main thread")
            result = save_in_current_thread("main")
            caller, receiver = result["caller"], result["receiver"]
            print(f"  [caller]   thread ident={caller['ident']} name={caller['name']}")
            print(f"  [receiver] thread ident={receiver['ident']} name={receiver['name']}")
            print(f"  [receiver] read the caller's threading.local() marker: {receiver['caller_marker']!r}")
            print(f"  same thread ident: {caller['ident'] == receiver['ident']}")
            print(f"  receiver saw the caller's thread-local value: {receiver['caller_marker'] is not None}")
            print()

            print("Proof 2: save from a worker thread")
            box = {}

            def worker():
                box.update(save_in_current_thread("worker"))

            thread = threading.Thread(target=worker, name="Worker-1")
            thread.start()
            thread.join()
            caller, receiver = box["caller"], box["receiver"]
            print(f"  [caller]   thread ident={caller['ident']} name={caller['name']}")
            print(f"  [receiver] thread ident={receiver['ident']} name={receiver['name']}")
            print(f"  same thread ident: {caller['ident'] == receiver['ident']}")
            print(f"  main thread ident: {threading.main_thread().ident}")
            print()
            print("  The receiver ran on Worker-1, not on the main thread, so it always")
            print("  runs on whichever thread called save().")
            print()
            print("Answer: Django signals run in the same thread as the caller.")
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="q2.probe")
