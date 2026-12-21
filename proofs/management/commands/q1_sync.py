"""Q1: by default, are Django signals executed synchronously or asynchronously?

Two independent proofs:

  1. A receiver that sleeps for 2 seconds. If save() takes ~2 seconds to
     return, the caller was blocked until the receiver finished.
  2. A receiver that raises. The exception reaches the caller's save() call,
     which is only possible if the caller was still inside the save when the
     receiver ran.
"""

import threading
import time

from django.core.management.base import BaseCommand
from django.db.models.signals import post_save

from proofs.models import Widget

SLEEP_SECONDS = 2.0
_t0 = 0.0


def elapsed() -> str:
    return f"+{time.perf_counter() - _t0:6.3f}s"


def slow_receiver(sender, instance, created, **kwargs):
    print(f"  [receiver] start   at {elapsed()} on thread {threading.current_thread().name}")
    time.sleep(SLEEP_SECONDS)
    print(f"  [receiver] finish  at {elapsed()}")


def exploding_receiver(sender, instance, created, **kwargs):
    print(f"  [receiver] raising RuntimeError at {elapsed()}")
    raise RuntimeError("receiver failed on purpose")


class Command(BaseCommand):
    help = "Prove that Django signals are synchronous by default."

    def handle(self, *args, **options):
        global _t0

        print("Q1: are Django signals synchronous or asynchronous by default?")
        print()

        print(f"Proof 1: time widget.save() while a post_save receiver sleeps {SLEEP_SECONDS:.0f}s")
        post_save.connect(slow_receiver, sender=Widget, dispatch_uid="q1.slow")
        try:
            _t0 = time.perf_counter()
            widget = Widget(name=f"q1-proof-{time.time()}")
            print(f"  [caller]   about to call widget.save() at {elapsed()}")
            widget.save()
            print(f"  [caller]   save() returned after {time.perf_counter() - _t0:.3f}s")
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="q1.slow")

        print()
        print("  If the dispatch were asynchronous, save() would have returned at")
        print(f"  once and the receiver would still be sleeping. It returned only")
        print(f"  after ~{SLEEP_SECONDS:.0f}s, once the receiver was done.")
        print()

        print("Proof 2: let a post_save receiver raise and see whether the caller sees it")
        post_save.connect(exploding_receiver, sender=Widget, dispatch_uid="q1.explode")
        try:
            _t0 = time.perf_counter()
            widget = Widget(name=f"q1-explode-{time.time()}")
            try:
                widget.save()
            except RuntimeError as exc:
                print(f"  [caller]   save() raised {type(exc).__name__}: {exc} at {elapsed()}")
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="q1.explode")

        print()
        print("  The receiver's exception travelled back into the caller's save()")
        print("  call. An asynchronous dispatch could not do that, because the")
        print("  caller would already have moved on.")
        print()
        print("Answer: Django signals are synchronous by default.")
