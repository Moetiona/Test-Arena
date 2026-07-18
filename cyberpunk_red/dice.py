from __future__ import annotations

import random


class Roll:
    def __init__(self, notation: str, values: tuple[int, ...]) -> None:
        self.notation = notation
        self.values = values

    @property
    def total(self) -> int:
        return sum(self.values)

    def describe(self) -> str:
        return f"{self.notation}: {list(self.values)} = {self.total}"


def roll_die(sides: int, rng: random.Random | None = None) -> int:
    if sides < 2:
        raise ValueError("Dice must have at least 2 sides.")
    roller = rng or random
    return roller.randint(1, sides)


def roll(notation: str, rng: random.Random | None = None) -> Roll:
    cleaned = notation.strip().lower()
    parts = cleaned.split("d", 1)
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError(f"Unsupported dice notation: {notation}")

    count = int(parts[0])
    sides = int(parts[1])
    if count < 1:
        raise ValueError("Dice count must be at least 1.")

    return Roll(
        notation=f"{count}d{sides}",
        values=tuple(roll_die(sides, rng) for _ in range(count)),
    )
