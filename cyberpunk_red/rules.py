from __future__ import annotations

import random

from .dice import Roll, roll, roll_die
from .models import Character, Cover


class CheckResult:
    def __init__(
        self,
        actor: str,
        stat: str,
        skill: str,
        die: int,
        stat_value: int,
        skill_value: int,
        target: int,
    ) -> None:
        self.actor = actor
        self.stat = stat
        self.skill = skill
        self.die = die
        self.stat_value = stat_value
        self.skill_value = skill_value
        self.target = target

    @property
    def total(self) -> int:
        return self.die + self.stat_value + self.skill_value

    @property
    def success(self) -> bool:
        return self.total >= self.target

    def describe(self) -> str:
        outcome = "成功" if self.success else "失败"
        return (
            f"{self.actor} 检定 {self.stat}+{self.skill}: "
            f"1d10({self.die}) + {self.stat_value} + {self.skill_value} "
            f"= {self.total} vs {self.target} -> {outcome}"
        )


class DamageResult:
    def __init__(
        self,
        damage_roll: Roll,
        absorbed: int,
        hp_loss: int,
        armor_ablated: bool,
    ) -> None:
        self.roll = damage_roll
        self.absorbed = absorbed
        self.hp_loss = hp_loss
        self.armor_ablated = armor_ablated

    def describe(self) -> str:
        ablate = "护甲 SP -1" if self.armor_ablated else "护甲未削减"
        return (
            f"伤害 {self.roll.describe()}；护甲吸收 {self.absorbed}；"
            f"HP 损失 {self.hp_loss}；{ablate}"
        )


class CoverDamageResult:
    def __init__(
        self,
        damage_roll: Roll,
        reduced_damage: int,
        cover_damage: int,
        destroyed: bool,
    ) -> None:
        self.roll = damage_roll
        self.reduced_damage = reduced_damage
        self.cover_damage = cover_damage
        self.destroyed = destroyed

    def describe(self, cover: Cover) -> str:
        destroyed = "掩体被摧毁" if self.destroyed else f"掩体剩余 HP {cover.hp}/{cover.max_hp}"
        return (
            f"伤害 {self.roll.describe()}；{cover.colored_label} 枪械伤害 x{cover.firearm_damage_multiplier:g} "
            f"后为 {self.reduced_damage}；实际承受 {self.cover_damage} 点伤害；"
            f"{destroyed}"
        )


class PenetrationResult:
    def __init__(
        self,
        can_penetrate: bool,
        roll_value: int | None = None,
        success: bool = False,
        raw_damage: int = 0,
        penetration_damage: int = 0,
        absorbed: int = 0,
        hp_loss: int = 0,
        armor_ablated: bool = False,
    ) -> None:
        self.can_penetrate = can_penetrate
        self.roll_value = roll_value
        self.success = success
        self.raw_damage = raw_damage
        self.penetration_damage = penetration_damage
        self.absorbed = absorbed
        self.hp_loss = hp_loss
        self.armor_ablated = armor_ablated

    def describe(self, cover: Cover, target: Character) -> str:
        if not self.can_penetrate:
            return f"{cover.colored_label}无法被这次枪击穿透。"
        if not self.success:
            return (
                f"穿透判定：d100({self.roll_value}) > {cover.penetration_chance}，"
                f"子弹没有穿透{cover.colored_label}。"
            )

        ablate = "护甲 SP -1" if self.armor_ablated else "护甲未削减"
        return (
            f"穿透判定：d100({self.roll_value}) <= {cover.penetration_chance}，"
            f"穿透成功；原始伤害 {self.raw_damage} x{cover.penetration_damage_multiplier:g} "
            f"= {self.penetration_damage}；{target.name} 护甲吸收 {self.absorbed}；"
            f"HP 损失 {self.hp_loss}；{ablate}"
        )


def skill_check(
    actor: Character,
    stat: str,
    skill: str,
    target: int,
    rng: random.Random | None = None,
) -> CheckResult:
    return CheckResult(
        actor=actor.name,
        stat=stat,
        skill=skill,
        die=roll_die(10, rng),
        stat_value=actor.stat(stat),
        skill_value=actor.skill(skill),
        target=target,
    )


def apply_damage(
    target: Character,
    damage_notation: str,
    rng: random.Random | None = None,
) -> DamageResult:
    damage_roll = roll(damage_notation, rng)
    absorbed = min(target.armor_sp, damage_roll.total)
    hp_loss = max(0, damage_roll.total - target.armor_sp)
    armor_ablated = hp_loss > 0 and target.armor_sp > 0

    target.hp = max(target.hp - hp_loss, 0)
    if armor_ablated:
        target.armor_sp -= 1

    return DamageResult(damage_roll, absorbed, hp_loss, armor_ablated)


def apply_cover_damage(
    cover: Cover,
    damage_notation: str,
    rng: random.Random | None = None,
) -> CoverDamageResult:
    damage_roll = roll(damage_notation, rng)
    reduced_damage = cover.reduce_firearm_damage(damage_roll.total)
    cover_damage = cover.take_damage(reduced_damage)
    return CoverDamageResult(damage_roll, reduced_damage, cover_damage, cover.is_destroyed)


def apply_cover_penetration(
    cover: Cover,
    target: Character,
    raw_damage: int,
    rng: random.Random | None = None,
) -> PenetrationResult:
    if cover.penetration_chance <= 0 or cover.penetration_damage_multiplier <= 0:
        return PenetrationResult(can_penetrate=False)

    roller = rng or random
    roll_value = roller.randint(1, 100)
    if roll_value > cover.penetration_chance:
        return PenetrationResult(
            can_penetrate=True,
            roll_value=roll_value,
            success=False,
            raw_damage=raw_damage,
        )

    penetration_damage = int(raw_damage * cover.penetration_damage_multiplier)
    if raw_damage > 0 and penetration_damage < 1:
        penetration_damage = 1

    absorbed = min(target.armor_sp, penetration_damage)
    hp_loss = max(0, penetration_damage - target.armor_sp)
    armor_ablated = hp_loss > 0 and target.armor_sp > 0

    target.hp = max(target.hp - hp_loss, 0)
    if armor_ablated:
        target.armor_sp -= 1

    return PenetrationResult(
        can_penetrate=True,
        roll_value=roll_value,
        success=True,
        raw_damage=raw_damage,
        penetration_damage=penetration_damage,
        absorbed=absorbed,
        hp_loss=hp_loss,
        armor_ablated=armor_ablated,
    )


def death_save(actor: Character, rng: random.Random | None = None) -> tuple[int, bool]:
    die = roll_die(10, rng)
    body = actor.stat("BODY")
    success = die < body
    if not success:
        actor.death_save_failures += 1
    return die, success
