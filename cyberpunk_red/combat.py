from __future__ import annotations

import random
from typing import Callable

from .models import (
    Character,
    Cover,
    MAX_DISTANCE_VALUE,
    MIN_DISTANCE_VALUE,
    create_test_arena_covers,
)
from .display import colorize, cover_color
from .rules import (
    apply_cover_damage,
    apply_cover_penetration,
    apply_damage,
    death_save,
    skill_check,
)


DEFAULT_ATTACK_TARGET = 15
SUPPRESSIVE_MOVE_AMMO_COST = 12
SUPPRESSIVE_MOVE_MAX_STEPS = 4
PlayerOpportunityDecider = Callable[["Encounter", int], int | None]


class Encounter:
    def __init__(
        self,
        player: Character,
        enemy: Character,
        distance_value: int = MAX_DISTANCE_VALUE,
        attack_target: int = DEFAULT_ATTACK_TARGET,
        name: str = "Test Arena",
        rng: random.Random | None = None,
    ) -> None:
        self.name = name
        self.player = player
        self.enemy = enemy
        self.distance_value = distance_value
        self.attack_target = attack_target
        self.covers = create_test_arena_covers(rng)
        self.player_cover = None
        self.enemy_cover = None
        self.enemy_position = MIN_DISTANCE_VALUE

    @property
    def distance(self) -> str:
        range_value = self._range_value()
        if range_value >= 10:
            return "远距离"
        if range_value >= 5:
            return "中距离"
        return "近距离"

    def _range_value(self) -> int:
        return max(MIN_DISTANCE_VALUE, abs(self.distance_value - self.enemy_position) + 1)

    def distance_description(self) -> str:
        range_value = self._range_value()
        if range_value >= 13:
            return "很远"
        if range_value >= 10:
            return "远"
        if range_value >= 7:
            return "中距"
        if range_value >= 5:
            return "较近"
        if range_value >= 2:
            return "近"
        return "非常近"

    def move_closer(self) -> str:
        if self._range_value() == MIN_DISTANCE_VALUE:
            return "你已经在非常近的距离。"
        if self.distance_value > self.enemy_position:
            self.distance_value -= 1
        else:
            self.distance_value += 1
        lines = [f"你向前推进，现在距离值是 {self.distance_value}（{self.distance_description()} / {self.distance}）。"]
        if self.player_cover is not None:
            lines.append(f"你离开了原来的{self.player_cover.label}。")
            self.player_cover = None
        return "\n".join(lines)

    def move_away(self) -> str:
        if (
            self.distance_value == MAX_DISTANCE_VALUE
            and self.distance_value >= self.enemy_position
        ) or (
            self.distance_value == MIN_DISTANCE_VALUE
            and self.distance_value <= self.enemy_position
        ):
            return "你已经在最远距离。"
        if self.distance_value >= self.enemy_position:
            self.distance_value += 1
        else:
            self.distance_value -= 1
        self.distance_value = max(MIN_DISTANCE_VALUE, min(MAX_DISTANCE_VALUE, self.distance_value))
        lines = [f"你拉开距离，现在距离值是 {self.distance_value}（{self.distance_description()} / {self.distance}）。"]
        if self.player_cover is not None:
            lines.append(f"你离开了原来的{self.player_cover.label}。")
            self.player_cover = None
        return "\n".join(lines)

    def exposure_shots_for_move(self, destination_position: int) -> int:
        move_units = abs(self.distance_value - destination_position)
        return self.exposure_shots_for_enemy_move(move_units)

    def exposure_shots_for_enemy_move(self, move_units: int) -> int:
        if move_units <= 0:
            return 0
        if move_units <= 2:
            return 1
        if move_units <= 5:
            return 2
        return 3

    def _enemy_opportunity_fire(
        self,
        shot_count: int,
        rng: random.Random | None,
    ) -> list[str]:
        lines = []
        if shot_count <= 0 or self.enemy.is_dying or not self.enemy.is_alive:
            return lines
        if self.enemy.suppressed:
            return [f"{self.enemy.name}被火力压制，没能抓住你的移动空挡。"]

        lines.append(f"{self.enemy.name} 有 {shot_count} 次抓空挡开火机会。")
        for index in range(1, shot_count + 1):
            if self.player.is_dying or not self.player.is_alive:
                break
            lines.append(f"空挡射击 {index}/{shot_count}：")
            weapon_index = self._best_enemy_weapon_index()
            if weapon_index is None:
                lines.append(f"{self.enemy.name}没有可用武器抓空挡。")
                break
            result = self._attack(self.enemy, self.player, weapon_index, rng)
            lines.extend(result)
            if result and "已经没有子弹" in result[0]:
                break
        return lines

    def _player_opportunity_fire(
        self,
        shot_count: int,
        rng: random.Random | None,
        decider: PlayerOpportunityDecider | None = None,
    ) -> list[str]:
        lines = []
        if shot_count <= 0 or self.player.is_dying or not self.player.is_alive:
            return lines
        if self.player.suppressed:
            return [f"{self.player.name}被火力压制，没能抓住{self.enemy.name}的移动空挡。"]

        lines.append(f"{self.player.name} 有 {shot_count} 次反击机会。")
        if not self.player_opportunity_weapon_choices():
            lines.append(f"{self.player.name}没有可用远程武器反击。")
            return lines
        if decider is None:
            lines.append("你没有选择反击，放过这个空挡。")
            return lines

        weapon_index = decider(self, shot_count)
        if weapon_index is None:
            lines.append("你选择不反击，继续保持位置。")
            return lines
        if weapon_index < 0 or weapon_index >= len(self.player.weapons):
            lines.append("反击武器无效，你错过了这个空挡。")
            return lines
        weapon = self.player.weapons[weapon_index]
        if not weapon.is_enabled or not weapon.is_ranged or self.distance not in weapon.ranges:
            lines.append(f"{weapon.colored_name}现在不能用于反击。")
            return lines

        for index in range(1, shot_count + 1):
            if self.enemy.is_dying or not self.enemy.is_alive:
                break
            lines.append(f"空挡反击 {index}/{shot_count}：")
            if weapon.is_ranged and not weapon.has_ammo(weapon.attack_ammo_cost()):
                lines.append(f"{weapon.colored_name}弹药不足，无法继续反击。")
                break
            result = self._attack(self.player, self.enemy, weapon_index, rng)
            lines.extend(result)
            if result and "弹药不足" in result[0]:
                break
        return lines

    def cover_options(self) -> list[str]:
        options = []
        for index, cover in enumerate(self.covers, 1):
            if cover.is_destroyed:
                options.append(f"{index}. {cover.status_text()}")
            else:
                user = self._cover_user(cover)
                options.append(f"{index}. {cover.status_text(user, self.distance_value)}")
        return options

    def arena_sketch(self) -> str:
        cells = []
        for position in range(MAX_DISTANCE_VALUE, MIN_DISTANCE_VALUE - 1, -1):
            mark = "."
            if position == self.distance_value and position == self.enemy_position:
                mark = colorize("SB", "ally")
            elif position == self.distance_value:
                mark = colorize("S", "ally")
            elif position == self.enemy_position:
                mark = colorize("B", "enemy")
            covers_here = [
                cover for cover in self.covers
                if cover.position == position and not cover.is_destroyed
            ]
            if covers_here:
                cover = covers_here[0]
                cover_mark = colorize(
                    cover.map_symbol,
                    cover_color(cover.material, cover.thickness),
                )
                if position == self.distance_value:
                    mark = f"{mark}{cover_mark}"
                elif position == self.enemy_position:
                    mark = f"{mark}{cover_mark}"
                else:
                    mark = cover_mark
            cells.append(f"{position:02}:{mark}")

        return "\n".join(
            [
                "距离示意：格式为 距离:内容；S=Solo(亮绿), B=Booster(红), 日=混凝土, 口=木板, ■=钢板",
                " | ".join(cells),
            ]
        )

    def player_weapon_choices(
        self,
        ranged_only: bool = False,
        suppressive_only: bool = False,
    ) -> list[tuple[int, object]]:
        choices = []
        for index, weapon in enumerate(self.player.weapons):
            if not weapon.is_enabled:
                continue
            if ranged_only and not weapon.is_ranged:
                continue
            if suppressive_only and not weapon.suppressive_capable:
                continue
            choices.append((index, weapon))
        return choices

    def player_weapon_options(
        self,
        ranged_only: bool = False,
        suppressive_only: bool = False,
    ) -> list[str]:
        options = []
        for display_index, (_weapon_index, weapon) in enumerate(
            self.player_weapon_choices(ranged_only, suppressive_only),
            1,
        ):
            if weapon.is_ranged:
                target = weapon.target_for_distance(self.distance, self.attack_target)
                options.append(f"{display_index}. {weapon.menu_text()}，当前距离 DV {target}")
            else:
                options.append(f"{display_index}. {weapon.menu_text()}，只能在近距离使用")
        return options

    def player_opportunity_weapon_choices(self) -> list[tuple[int, object]]:
        choices = []
        preferred_types = ("Assault Rifle", "Pistol")
        for weapon_type in preferred_types:
            for index, weapon in enumerate(self.player.weapons):
                if not weapon.is_enabled or not weapon.is_ranged:
                    continue
                if weapon.weapon_type != weapon_type:
                    continue
                if self.distance not in weapon.ranges:
                    continue
                if not weapon.has_ammo(weapon.attack_ammo_cost()):
                    continue
                choices.append((index, weapon))
        return choices

    def player_opportunity_weapon_options(self) -> list[str]:
        options = []
        for display_index, (_weapon_index, weapon) in enumerate(
            self.player_opportunity_weapon_choices(),
            1,
        ):
            target = weapon.target_for_distance(self.distance, self.attack_target)
            options.append(f"{display_index}. {weapon.menu_text()}，当前距离 DV {target}")
        if not options:
            options.append("没有可用于反击的远程武器。")
        return options

    def player_suppressive_weapon_options(self) -> list[str]:
        options = self.player_weapon_options(suppressive_only=True)
        if not options:
            options.append("没有可用于火力压制的武器。")
        return options

    def player_take_cover(
        self,
        cover_index: int,
        rng: random.Random | None = None,
    ) -> tuple[list[str], bool]:
        if cover_index < 0 or cover_index >= len(self.covers):
            return ["没有这个掩体。"], False

        cover = self.covers[cover_index]
        valid, message = self._player_can_use_cover(cover)
        if not valid:
            return [message], False
        if self.player_cover is cover:
            return [f"你已经躲在{cover.colored_label}后面。"], False

        exposure_shots = self.exposure_shots_for_move(cover.position)
        if exposure_shots == 0:
            lines = [f"你就地躲入{cover.colored_label}后面。"]
        else:
            lines = [
                f"你从距离 {self.distance_value} 冲向距离 {cover.position} 的{cover.colored_label}。",
                "你在进入掩体前暴露在火线上。",
            ]
        if self.player_cover is not None:
            lines.append(f"你离开了原来的{self.player_cover.colored_label}。")
        self.player_cover = None

        lines.extend(self._enemy_opportunity_fire(exposure_shots, rng))

        if not self.player.is_alive or self.player.is_dying:
            lines.append("你没能抵达目标掩体。")
            return lines, True

        self.distance_value = cover.position
        self.player_cover = cover
        if exposure_shots > 0:
            lines.append(f"你抵达距离 {cover.position}，躲到{cover.colored_label}后面。")
        return lines, True

    def player_split_move_fire_to_cover(
        self,
        weapon_index: int,
        cover_index: int,
        rng: random.Random | None = None,
    ) -> tuple[list[str], bool]:
        if weapon_index < 0 or weapon_index >= len(self.player.weapons):
            return ["没有这个武器。"], False
        weapon = self.player.weapons[weapon_index]
        if not weapon.is_enabled:
            return [f"{weapon.colored_name}暂时禁用，不能使用。"], False
        if not weapon.is_ranged:
            return ["移动中开火只能使用远程武器。"], False
        if not weapon.has_ammo():
            return [f"{weapon.colored_name}已经没有子弹，不能移动中开火。"], False

        if cover_index < 0 or cover_index >= len(self.covers):
            return ["没有这个掩体。"], False

        destination = self.covers[cover_index]
        valid, message = self._player_can_use_cover(destination)
        if not valid:
            return [message], False
        if self.player_cover is destination:
            return [f"你已经躲在{destination.colored_label}后面。"], False

        lines = ["你开始转移掩体。"]
        exposure_shots = self.exposure_shots_for_move(destination.position)
        if self.player_cover is not None:
            lines.append(f"你离开了原来的{self.player_cover.colored_label}。")
        self.player_cover = None

        lines.append("你移动一段，在移动途中开火。")
        lines.extend(self.player_attack(weapon_index, rng))

        lines.append(f"{self.enemy.name} 趁你暴露在路上寻找反击窗口！")
        lines.extend(self._enemy_opportunity_fire(exposure_shots, rng))

        if not self.player.is_alive or self.player.is_dying:
            lines.append("你没能抵达目标掩体。")
            return lines, True
        if destination.is_destroyed:
            lines.append(f"{destination.colored_label}已经被摧毁，你没法躲到后面。")
            return lines, True

        self.distance_value = destination.position
        self.player_cover = destination
        lines.append(f"你继续移动到距离 {destination.position}，躲到{destination.colored_label}后面。")
        return lines, True

    def player_attack(self, weapon_index: int, rng: random.Random | None = None) -> list[str]:
        return self._attack(self.player, self.enemy, weapon_index, rng)

    def player_suppress(
        self,
        weapon_index: int,
        rng: random.Random | None = None,
    ) -> tuple[list[str], bool]:
        if weapon_index < 0 or weapon_index >= len(self.player.weapons):
            return ["没有这个武器。"], False

        weapon = self.player.weapons[weapon_index]
        if not weapon.suppressive_capable:
            return [f"{weapon.colored_name}不能进行火力压制。"], False
        if weapon.ammo <= 0:
            return [f"{weapon.colored_name}已经没有子弹，不能进行火力压制。"], False
        if weapon.ammo < weapon.suppressive_ammo_cost:
            spent = weapon.ammo
            weapon.spend_ammo(spent)
            lines = [
                f"{self.player.name} 尝试用{weapon.colored_name}进行火力压制。",
                f"{weapon.colored_name}只剩 {colorize(str(spent), 'ammo')} 发，"
                f"没能维持压制火力，弹匣打空。",
                f"{self.enemy.name}抓住停火空档立刻反击！",
            ]
            lines.extend(self.enemy_turn(rng))
            return lines, False
        if self.distance not in weapon.ranges:
            return [f"{weapon.colored_name}不能在{self.distance}进行火力压制。"], False

        target = weapon.target_for_distance(self.distance, self.attack_target)
        check = skill_check(self.player, weapon.stat, weapon.skill, target, rng)
        cover = self._active_cover_for(self.enemy)
        target_text = (
            f"{cover.colored_label}后的{self.enemy.name}"
            if cover is not None
            else self.enemy.name
        )
        lines = [
            f"{self.player.name} 使用{weapon.colored_name}对{target_text}进行火力压制。",
            f"{weapon.colored_name}消耗 {colorize(str(weapon.suppressive_ammo_cost), 'ammo')} 发，"
            f"剩余 {weapon.ammo_count_text(weapon.ammo - weapon.suppressive_ammo_cost)}。",
            check.describe(),
        ]
        weapon.spend_ammo(weapon.suppressive_ammo_cost)
        if check.success:
            self.enemy.suppressed = True
            lines.extend(self._force_enemy_to_nearest_cover(weapon_index, rng))
        else:
            lines.append("压制没有形成效果。")
        return lines, True

    def player_suppress_and_move(
        self,
        weapon_index: int,
        direction: str,
        steps: int,
        rng: random.Random | None = None,
    ) -> tuple[list[str], bool]:
        if weapon_index < 0 or weapon_index >= len(self.player.weapons):
            return ["没有这个武器。"], False

        weapon = self.player.weapons[weapon_index]
        if not weapon.suppressive_capable:
            return [f"{weapon.colored_name}不能进行火力压制。"], False
        if weapon.ammo < SUPPRESSIVE_MOVE_AMMO_COST:
            return [
                f"{weapon.colored_name}需要 {colorize(str(SUPPRESSIVE_MOVE_AMMO_COST), 'ammo')} "
                f"发才能边压制边移动，当前弹药不足。"
            ], False
        if self.distance not in weapon.ranges:
            return [f"{weapon.colored_name}不能在{self.distance}进行火力压制。"], False
        if steps < 1 or steps > SUPPRESSIVE_MOVE_MAX_STEPS:
            return [f"边压制边移动最多只能移动 {SUPPRESSIVE_MOVE_MAX_STEPS} 步。"], False
        if direction not in ("forward", "back"):
            return ["移动方向只能是前进或后退。"], False

        start_distance = self.distance_value
        if direction == "forward":
            destination = max(MIN_DISTANCE_VALUE, self.distance_value - steps)
            direction_text = "前进"
        else:
            destination = min(MAX_DISTANCE_VALUE, self.distance_value + steps)
            direction_text = "后退"

        moved_steps = abs(destination - start_distance)
        if moved_steps == 0:
            return [f"你已经不能继续{direction_text}了。"], False

        target = weapon.target_for_distance(self.distance, self.attack_target)
        check = skill_check(self.player, weapon.stat, weapon.skill, target, rng)
        cover = self._active_cover_for(self.enemy)
        target_text = (
            f"{cover.colored_label}后的{self.enemy.name}"
            if cover is not None
            else self.enemy.name
        )
        lines = [
            f"{self.player.name} 使用{weapon.colored_name}边压制{target_text}边{direction_text}。",
            f"{weapon.colored_name}消耗 {colorize(str(SUPPRESSIVE_MOVE_AMMO_COST), 'ammo')} 发，"
            f"剩余 {weapon.ammo_count_text(weapon.ammo - SUPPRESSIVE_MOVE_AMMO_COST)}。",
            check.describe(),
        ]
        weapon.spend_ammo(SUPPRESSIVE_MOVE_AMMO_COST)

        if self.player_cover is not None:
            lines.append(f"你离开了原来的{self.player_cover.colored_label}。")
            self.player_cover = None
        self.distance_value = destination
        lines.append(
            f"你在压制火力掩护下{direction_text} {moved_steps} 步，当前距离值是 "
            f"{self.distance_value}（{self.distance_description()} / {self.distance}）。"
        )

        if check.success:
            self.enemy.suppressed = True
            lines.extend(self._force_enemy_to_nearest_cover(weapon_index, rng))
        else:
            lines.append("压制没有形成效果，但移动已经完成。")
        return lines, True

    def enemy_turn(
        self,
        rng: random.Random | None = None,
        player_opportunity_decider: PlayerOpportunityDecider | None = None,
    ) -> list[str]:
        if self.enemy.is_dying or not self.enemy.is_alive:
            return [f"{self.enemy.name} 已经无法行动。"]
        if self.enemy.suppressed:
            self.enemy.suppressed = False
            cover = self._active_cover_for(self.enemy)
            if cover is not None:
                return [f"{self.enemy.name}被火力压制，只能缩在{cover.colored_label}后面，无法探头开火。"]
            return [f"{self.enemy.name}被火力压制，只能趴低躲避，无法探头开火。"]

        tactical_action = self._enemy_tactical_cover_action(rng, player_opportunity_decider)
        if tactical_action is not None:
            return tactical_action

        pressure_action = self._enemy_pressure_action(rng, player_opportunity_decider)
        if pressure_action is not None:
            return pressure_action

        weapon_index = self._best_enemy_weapon_index()
        if weapon_index is None:
            return [f"{self.enemy.name}没有可用武器。"]
        weapon = self.enemy.weapons[weapon_index]
        if weapon.ranges and self.distance not in weapon.ranges:
            if self.enemy_position != self.distance_value:
                if self.enemy_position < self.distance_value:
                    self.enemy_position += 1
                else:
                    self.enemy_position -= 1
                lines = [
                    f"{self.enemy.name} 向你逼近，现在位置是 {self.enemy_position}，"
                    f"双方距离值是 {self._range_value()}（{self.distance_description()} / {self.distance}）。"
                ]
                if self.enemy_cover is not None:
                    lines.append(f"{self.enemy.name} 离开了原来的{self.enemy_cover.colored_label}。")
                    self.enemy_cover = None
                return lines
        return self._attack(self.enemy, self.player, weapon_index, rng)

    def _attack(
        self,
        attacker: Character,
        defender: Character,
        weapon_index: int,
        rng: random.Random | None,
    ) -> list[str]:
        if attacker.is_dying or not attacker.is_alive:
            return [f"{attacker.name} 已经无法行动。"]
        if weapon_index < 0 or weapon_index >= len(attacker.weapons):
            return ["没有这个武器。"]

        weapon = attacker.weapons[weapon_index]
        if not weapon.is_enabled:
            return [f"{weapon.colored_name}暂时禁用，不能使用。"]
        attack_ammo_cost = weapon.attack_ammo_cost()
        if weapon.is_ranged and not weapon.has_ammo(attack_ammo_cost):
            return [
                f"{attacker.name} 的{weapon.colored_name}需要 "
                f"{colorize(str(attack_ammo_cost), 'ammo')} 发子弹，但弹药不足。"
            ]
        if self.distance not in weapon.ranges:
            if weapon.ranges == ("近距离",):
                return [
                    f"{attacker.name} 挥动{weapon.colored_name}攻击。",
                    f"距离太远，{weapon.colored_name}挥空了，没有造成伤害。",
                ]
            return [f"{weapon.colored_name} 不能在{self.distance}使用。"]

        target = weapon.target_for_distance(self.distance, self.attack_target)
        check = skill_check(attacker, weapon.stat, weapon.skill, target, rng)
        lines = [f"{attacker.name} 使用{weapon.colored_name}攻击。", check.describe()]
        if weapon.is_ranged:
            weapon.spend_ammo(attack_ammo_cost)
            lines.insert(
                1,
                f"{weapon.colored_name}消耗 {colorize(str(attack_ammo_cost), 'ammo')} 发，"
                f"剩余 {weapon.ammo_count_text()}。",
            )
        if not check.success:
            lines.append("攻击没有命中。")
            return lines

        if weapon.uses_burst_resolution:
            return self._resolve_burst_attack(
                attacker,
                defender,
                weapon,
                check.total,
                target,
                lines,
                rng,
            )

        cover = self._active_cover_for(defender)
        if cover is not None and weapon.is_ranged:
            lines.append(f"{defender.name} 躲在{cover.colored_label}后面。")
            damage = apply_cover_damage(cover, weapon.damage, rng)
            lines.append(damage.describe(cover))
            lines.extend(self._resolve_penetration(cover, defender, damage.roll.total, rng))
            if cover.is_destroyed:
                self._set_cover(defender, None)
            return lines

        damage = apply_damage(defender, weapon.damage, rng)
        lines.append(damage.describe())
        if defender.is_dying:
            die, saved = death_save(defender, rng)
            outcome = "通过" if saved else "失败"
            lines.append(f"{defender.name} 进入濒死，Death Save: 1d10({die}) -> {outcome}")
        elif defender.is_seriously_wounded:
            lines.append(f"{defender.name} 处于重伤。")
        return lines

    def _resolve_burst_attack(
        self,
        attacker: Character,
        defender: Character,
        weapon,
        attack_total: int,
        base_target: int,
        lines: list[str],
        rng: random.Random | None,
    ) -> list[str]:
        hit_count = 0
        for index, penalty in enumerate(weapon.recoil_penalties, 1):
            shot_target = base_target + penalty
            if attack_total >= shot_target:
                hit_count += 1
                result = "命中"
            else:
                result = "偏离"
            lines.append(
                f"第 {index} 发：{attack_total} vs {shot_target} "
                f"(后坐力 +{penalty}) -> {result}"
            )

        if hit_count == 0:
            lines.append("三发都没有命中。")
            return lines

        damage_notation = weapon.burst_damage_by_hits.get(hit_count, weapon.damage)
        lines.append(f"三发点射命中 {hit_count} 发，伤害档位 {damage_notation}。")

        cover = self._active_cover_for(defender)
        if cover is not None:
            lines.append(f"{defender.name} 躲在{cover.colored_label}后面。")
            damage = apply_cover_damage(cover, damage_notation, rng)
            lines.append(damage.describe(cover))
            lines.extend(self._resolve_penetration(cover, defender, damage.roll.total, rng))
            if cover.is_destroyed:
                self._set_cover(defender, None)
            return lines

        damage = apply_damage(defender, damage_notation, rng)
        lines.append(damage.describe())
        if defender.is_dying:
            die, saved = death_save(defender, rng)
            outcome = "通过" if saved else "失败"
            lines.append(f"{defender.name} 进入濒死，Death Save: 1d10({die}) -> {outcome}")
        elif defender.is_seriously_wounded:
            lines.append(f"{defender.name} 处于重伤。")
        return lines

    def _resolve_penetration(
        self,
        cover: Cover,
        defender: Character,
        raw_damage: int,
        rng: random.Random | None,
    ) -> list[str]:
        result = apply_cover_penetration(cover, defender, raw_damage, rng)
        lines = [result.describe(cover, defender)]
        if result.success:
            if defender.is_dying:
                die, saved = death_save(defender, rng)
                outcome = "通过" if saved else "失败"
                lines.append(f"{defender.name} 进入濒死，Death Save: 1d10({die}) -> {outcome}")
            elif defender.is_seriously_wounded:
                lines.append(f"{defender.name} 处于重伤。")
        return lines

    def _active_cover_for(self, character: Character) -> Cover | None:
        if character is self.player:
            if self.player_cover is not None and not self.player_cover.is_destroyed:
                return self.player_cover
        if character is self.enemy:
            if self.enemy_cover is not None and not self.enemy_cover.is_destroyed:
                return self.enemy_cover
        return None

    def _set_cover(self, character: Character, cover: Cover | None) -> None:
        if character is self.player:
            self.player_cover = cover
        elif character is self.enemy:
            self.enemy_cover = cover
            if cover is not None:
                self.enemy_position = cover.position

    def _enemy_available_covers(self) -> list[Cover]:
        covers = []
        for cover in self.covers:
            if cover.is_destroyed:
                continue
            user = self._cover_user(cover)
            if user is not None and user != self.enemy.name:
                continue
            covers.append(cover)
        return covers

    def _enemy_cover_score(self, cover: Cover) -> float:
        if cover.material == "混凝土":
            material_score = 4
        elif cover.material == "钢板" and cover.thickness == "厚":
            material_score = 4
        elif cover.material == "钢板":
            material_score = 3
        elif cover.thickness == "厚":
            material_score = 2
        else:
            material_score = 1
        return material_score * 100 + cover.hp

    def _enemy_best_nearby_cover(self, max_move_units: int = 3) -> Cover | None:
        enemy_position = self._enemy_position()
        candidates = []
        for cover in self._enemy_available_covers():
            move_units = abs(cover.position - enemy_position)
            if move_units > max_move_units:
                continue
            candidates.append((-self._enemy_cover_score(cover), move_units, cover.position, cover))
        if not candidates:
            return None
        return min(candidates)[3]

    def _enemy_move_to_cover(
        self,
        cover: Cover,
        reason: str,
        rng: random.Random | None,
        player_opportunity_decider: PlayerOpportunityDecider | None = None,
    ) -> list[str]:
        if self.enemy_cover is cover:
            return [f"{self.enemy.name}{reason}，继续缩在{cover.colored_label}后面。"]

        lines = []
        start_position = self._enemy_position()
        move_units = abs(cover.position - start_position)
        old_cover = self.enemy_cover
        if self.enemy_cover is not None:
            lines.append(f"{self.enemy.name}离开了原来的{self.enemy_cover.colored_label}。")
        if move_units > 0:
            lines.append(f"{self.enemy.name}向{cover.colored_label}移动，途中暴露了空挡。")
            lines.extend(
                self._player_opportunity_fire(
                    self.exposure_shots_for_enemy_move(move_units),
                    rng,
                    player_opportunity_decider,
                )
            )
            if self.enemy.is_dying or not self.enemy.is_alive:
                lines.append(f"{self.enemy.name}没能抵达{cover.colored_label}。")
                return lines
        if old_cover is not None:
            self.enemy_cover = None
        self.enemy_cover = cover
        self.enemy_position = cover.position
        lines.append(f"{self.enemy.name}{reason}，移动到{cover.colored_label}后面。")
        return lines

    def _enemy_tactical_cover_action(
        self,
        rng: random.Random | None,
        player_opportunity_decider: PlayerOpportunityDecider | None = None,
    ) -> list[str] | None:
        cover = self._active_cover_for(self.enemy)
        if cover is None:
            nearby_cover = self._enemy_best_nearby_cover(max_move_units=3)
            if nearby_cover is not None:
                return self._enemy_move_to_cover(
                    nearby_cover,
                    "发现自己暴露在火线上",
                    rng,
                    player_opportunity_decider,
                )
            return None

        if cover.hp > cover.max_hp * 0.35:
            return None

        replacement = self._enemy_best_nearby_cover(max_move_units=3)
        if replacement is None or replacement is cover:
            return None
        if self._enemy_cover_score(replacement) <= self._enemy_cover_score(cover):
            return None
        return self._enemy_move_to_cover(
            replacement,
            f"觉得{cover.colored_label}快撑不住了",
            rng,
            player_opportunity_decider,
        )

    def _enemy_forward_covers(self, max_move_units: int = 4) -> list[Cover]:
        enemy_position = self._enemy_position()
        candidates = []
        for cover in self._enemy_available_covers():
            if cover is self.enemy_cover:
                continue
            move_units = abs(cover.position - enemy_position)
            if move_units > max_move_units:
                continue
            if abs(self.distance_value - cover.position) >= abs(self.distance_value - enemy_position):
                continue
            candidates.append((move_units, -self._enemy_cover_score(cover), cover.position, cover))
        return [candidate[3] for candidate in sorted(candidates)]

    def _enemy_pressure_action(
        self,
        rng: random.Random | None,
        player_opportunity_decider: PlayerOpportunityDecider | None = None,
    ) -> list[str] | None:
        if self._range_value() <= 6:
            return None

        cover = self._active_cover_for(self.enemy)
        if cover is not None and cover.hp <= cover.max_hp * 0.35:
            return None

        forward_covers = self._enemy_forward_covers(max_move_units=4)
        if forward_covers:
            return self._enemy_move_to_cover(
                forward_covers[0],
                "开始压缩你的生存空间",
                rng,
                player_opportunity_decider,
            )

        if cover is not None:
            return None

        if self.enemy_position == self.distance_value:
            return None
        start_position = self.enemy_position
        destination = self.enemy_position
        if destination < self.distance_value:
            destination += 1
        else:
            destination -= 1
        lines = [
            f"{self.enemy.name}没有好掩体可用，仍然向你压近，"
            f"目标位置是 {destination}。"
        ]
        move_units = abs(destination - start_position)
        lines.extend(
            self._player_opportunity_fire(
                self.exposure_shots_for_enemy_move(move_units),
                rng,
                player_opportunity_decider,
            )
        )
        if self.enemy.is_dying or not self.enemy.is_alive:
            lines.append(f"{self.enemy.name}没能继续压近。")
            return lines
        self.enemy_position = destination
        lines.append(
            f"{self.enemy.name}压近到位置 {self.enemy_position}，"
            f"双方距离值是 {self._range_value()}。"
        )
        return lines

    def _enemy_position(self) -> int:
        return self.enemy_position

    def _nearest_enemy_cover(self) -> Cover | None:
        available = []
        enemy_position = self._enemy_position()
        for index, cover in enumerate(self.covers):
            if cover.is_destroyed:
                continue
            user = self._cover_user(cover)
            if user is not None and user != self.enemy.name:
                continue
            distance_from_enemy = abs(cover.position - enemy_position)
            available.append((distance_from_enemy, -cover.hp, index, cover))
        if not available:
            return None
        return min(available)[3]

    def _player_suppression_opening_fire(
        self,
        weapon_index: int,
        rng: random.Random | None,
    ) -> list[str]:
        weapon = self.player.weapons[weapon_index]
        attack_ammo_cost = weapon.attack_ammo_cost()
        if not weapon.has_ammo(attack_ammo_cost):
            return [
                f"你看到了空挡，但{weapon.colored_name}剩余弹药不足，无法立刻切三连发点射。"
            ]

        lines = ["你抓住对方转移掩体的空挡，切回三连发点射！"]
        lines.extend(self._attack(self.player, self.enemy, weapon_index, rng))
        return lines

    def _force_enemy_to_nearest_cover(
        self,
        weapon_index: int,
        rng: random.Random | None,
    ) -> list[str]:
        cover = self._nearest_enemy_cover()
        if cover is None:
            self.enemy_cover = None
            return [f"{self.enemy.name}被压制，附近没有可用掩体，只能趴低躲避。"]
        if self.enemy_cover is cover:
            return [f"{self.enemy.name}被压制，继续缩在{cover.colored_label}后面，不敢探头。"]

        start_position = self._enemy_position()
        move_units = abs(cover.position - start_position)
        lines = []
        if self.enemy_cover is not None:
            lines.append(f"{self.enemy.name}离开了原来的{self.enemy_cover.colored_label}。")
            self.enemy_cover = None

        if move_units >= 6:
            lines.append(
                f"{self.enemy.name}被压制，但最近的{cover.colored_label}距离 {move_units} 单位，太远了。"
            )
            lines.append(f"{self.enemy.name}不敢硬冲，只能原地趴低，没有掩体保护。")
            return lines

        if move_units >= 3:
            lines.append(
                f"{self.enemy.name}被压制，被迫冲向 {move_units} 单位外的{cover.colored_label}。"
            )
            lines.append(f"{self.enemy.name}在转移途中暴露了空挡。")
            lines.extend(self._player_suppression_opening_fire(weapon_index, rng))
            if self.enemy.is_dying or not self.enemy.is_alive:
                lines.append(f"{self.enemy.name}没能抵达掩体。")
                return lines
            if cover.is_destroyed:
                lines.append(f"{cover.colored_label}已经被摧毁，{self.enemy.name}没法躲到后面。")
                return lines
        else:
            lines.append(
                f"{self.enemy.name}被压制，扑向最近的{cover.colored_label}。"
            )

        self.enemy_cover = cover
        self.enemy_position = cover.position
        lines.append(f"{self.enemy.name}躲到{cover.colored_label}后面。")
        return lines

    def _best_enemy_weapon_index(self) -> int | None:
        preferred_types = ("Assault Rifle", "Pistol", "Melee Weapon")
        for weapon_type in preferred_types:
            for index, weapon in enumerate(self.enemy.weapons):
                if not weapon.is_enabled or weapon.weapon_type != weapon_type:
                    continue
                if self.distance not in weapon.ranges:
                    continue
                if weapon.is_ranged and not weapon.has_ammo(weapon.attack_ammo_cost()):
                    continue
                return index
        return None

    def _best_player_opportunity_weapon_index(self) -> int | None:
        preferred_types = ("Assault Rifle", "Pistol")
        for weapon_type in preferred_types:
            for index, weapon in enumerate(self.player.weapons):
                if not weapon.is_enabled or weapon.weapon_type != weapon_type:
                    continue
                if self.distance not in weapon.ranges:
                    continue
                if weapon.is_ranged and not weapon.has_ammo(weapon.attack_ammo_cost()):
                    continue
                return index
        return None

    def _player_can_use_cover(self, cover: Cover) -> tuple[bool, str]:
        if cover.is_destroyed:
            return False, f"{cover.colored_label}已经被摧毁，不能躲在后面。"
        user = self._cover_user(cover)
        if user is not None and user != self.player.name:
            return False, f"{cover.colored_label}已经被{user}占据，不能直接躲到那里。"
        return True, ""

    def _cover_user(self, cover: Cover) -> str | None:
        if self.player_cover is cover:
            return self.player.name
        if self.enemy_cover is cover:
            return self.enemy.name
        return None

    def _short_cover_label(self, cover: Cover) -> str:
        return cover.label

    def _player_cover_position_hint(self) -> str:
        if self.player_cover is not None and not self.player_cover.is_destroyed:
            label = self._short_cover_label(self.player_cover)
            return colorize(f"已躲入：{label}。", "safe")

        covers_here = [
            cover for cover in self.covers
            if cover.position == self.distance_value
            and not cover.is_destroyed
            and self._cover_user(cover) is None
        ]
        if not covers_here:
            return colorize("暴露中，无掩体。", "danger")

        labels = "、".join(self._short_cover_label(cover) for cover in covers_here)
        return colorize(f"暴露中，可用掩体：{labels}。未躲入。", "warning")

    def status(self) -> str:
        cover_lines = ["掩体："]
        for cover in self.covers:
            cover_lines.append(f"- {cover.status_text(self._cover_user(cover))}")
        return "\n".join(
            [
                f"战斗场景：{self.name}",
                (
                    f"位置：Solo {self.distance_value} / Booster {self.enemy_position}；"
                    f"双方距离值：{self._range_value()}（{self.distance_description()} / {self.distance}）"
                ),
                self.arena_sketch(),
                self.player.status_line(),
                self.enemy.status_line(),
                self._player_cover_position_hint(),
                *cover_lines,
            ]
        )
