"""Tests that pin down the three answers and the Rectangle contract."""

import threading

from django.db import connection, transaction
from django.db.models.signals import post_save
from django.test import TestCase

from proofs.models import Widget
from proofs.rectangle import Rectangle


class RectangleTests(TestCase):
    def test_iteration_yields_length_then_width(self):
        self.assertEqual(list(Rectangle(10, 5)), [{"length": 10}, {"width": 5}])

    def test_iteration_order_of_keys(self):
        keys = [list(item.keys())[0] for item in Rectangle(1, 2)]
        self.assertEqual(keys, ["length", "width"])

    def test_requires_ints(self):
        with self.assertRaises(TypeError):
            Rectangle(10.5, 5)
        with self.assertRaises(TypeError):
            Rectangle(10, "5")


class SignalTests(TestCase):
    def test_signal_is_synchronous_on_the_same_thread_inside_the_transaction(self):
        seen = {}

        def receiver(sender, instance, created, **kwargs):
            seen["ident"] = threading.get_ident()
            seen["in_atomic_block"] = connection.in_atomic_block
            # True only if save() had already returned when the receiver ran.
            seen["ran_after_save_returned"] = seen.get("save_returned", False)

        post_save.connect(receiver, sender=Widget, dispatch_uid="tests.sync")
        try:
            Widget(name="test-sync").save()
            seen["save_returned"] = True
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="tests.sync")

        # Ran before save() returned: synchronous.
        self.assertFalse(seen["ran_after_save_returned"])
        # Ran on the calling thread.
        self.assertEqual(seen["ident"], threading.get_ident())
        # Ran inside the caller's transaction.
        self.assertTrue(seen["in_atomic_block"])

    def test_receiver_exception_rolls_back_the_caller(self):
        def receiver(sender, instance, created, **kwargs):
            raise RuntimeError("boom")

        post_save.connect(receiver, sender=Widget, dispatch_uid="tests.boom")
        try:
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    Widget(name="test-rollback").save()
        finally:
            post_save.disconnect(sender=Widget, dispatch_uid="tests.boom")

        self.assertFalse(Widget.objects.filter(name="test-rollback").exists())
