"""Rectangle class for the "Custom Classes in Python" part of the assignment.

Requirements:
  1. An instance is initialised with length:int and width:int.
  2. Instances can be iterated over.
  3. Iteration yields {'length': <value>} first, then {'width': <value>}.
"""

from typing import Iterator


class Rectangle:
    def __init__(self, length: int, width: int) -> None:
        if not isinstance(length, int) or isinstance(length, bool):
            raise TypeError(f"length must be an int, got {type(length).__name__}")
        if not isinstance(width, int) or isinstance(width, bool):
            raise TypeError(f"width must be an int, got {type(width).__name__}")
        self.length = length
        self.width = width

    def __iter__(self) -> Iterator[dict]:
        # Length first, then width, exactly as the assignment specifies.
        yield {"length": self.length}
        yield {"width": self.width}

    def __repr__(self) -> str:
        return f"Rectangle(length={self.length}, width={self.width})"
