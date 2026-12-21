"""Rectangle class demo for the "Custom Classes in Python" part."""

from django.core.management.base import BaseCommand

from proofs.rectangle import Rectangle


class Command(BaseCommand):
    help = "Demonstrate the Rectangle class and its iteration order."

    def handle(self, *args, **options):
        print("Q4: Rectangle class")
        print()

        rectangle = Rectangle(10, 5)
        print(f"  rectangle = Rectangle(10, 5)  ->  {rectangle!r}")
        print()
        print("  Iterating over the instance yields, in order:")
        for item in rectangle:
            print(f"    {item}")
        print()
        print(f"  list(Rectangle(10, 5)) = {list(Rectangle(10, 5))}")
        print()

        keys = [list(item.keys())[0] for item in Rectangle(3, 7)]
        print(f"  keys in iteration order: {keys}")
        print()
        print("  Type checking is part of the contract (length:int, width:int):")
        for bad_args in ((10.5, 5), (10, "5")):
            try:
                Rectangle(*bad_args)
            except TypeError as exc:
                print(f"    Rectangle{bad_args} -> TypeError: {exc}")
        print()
        print("Answer: Rectangle(length, width) is iterable and yields")
        print("{'length': ...} first, then {'width': ...}.")
