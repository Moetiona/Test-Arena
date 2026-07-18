from __future__ import annotations

import random

from .display import colorize, cover_color


MIN_DISTANCE_VALUE = 1
MAX_DISTANCE_VALUE = 15


class Weapon:
    def __init__(
        self,
        name: str,
        weapon_type: str,
        skill: str,
        stat: str,
        damage: str,
        ranges: tuple[str, ...],
        dv_by_distance: dict[str, int] | None = None,
        suppressive_capable: bool = False,
        magazine_capacity: int = 0,
        suppressive_ammo_cost: int = 5,
        shot_count: int = 1,
        recoil_penalties: tuple[int, ...] | None = None,
        burst_damage_by_hits: dict[int, str] | None = None,
    ) -> None:
        self.name = name
        self.weapon_type = weapon_type
        self.skill = skill
        self.stat = stat
        self.damage = damage
        self.ranges = ranges
        self.dv_by_distance = dv_by_distance or {}
        self.suppressive_capable = suppressive_capable
        self.magazine_capacity = magazine_capacity
        self.ammo = magazine_capacity
        self.suppressive_ammo_cost = suppressive_ammo_cost
        self.shot_count = shot_count
        self.recoil_penalties = recoil_penalties or ()
        self.burst_damage_by_hits = burst_damage_by_hits or {}

    @property
    def is_ranged(self) -> bool:
        return bool(self.dv_by_distance)

    @property
    def uses_burst_resolution(self) -> bool:
        return self.shot_count > 1 and bool(self.recoil_penalties)

    @property
    def is_enabled(self) -> bool:
        return self.weapon_type != "Shotgun"

    def attack_ammo_cost(self) -> int:
        return self.shot_count if self.is_ranged else 0

    def has_ammo(self, amount: int | None = None) -> bool:
        if amount is None:
            amount = self.attack_ammo_cost()
        return not self.is_ranged or self.ammo >= amount

    def spend_ammo(self, amount: int = 1) -> None:
        if self.is_ranged:
            self.ammo -= amount

    @property
    def colored_name(self) -> str:
        return colorize(self.name, "weapon")

    def ammo_count_text(self, ammo: int | None = None) -> str:
        current = self.ammo if ammo is None else ammo
        return colorize(f"{current}/{self.magazine_capacity}", "ammo")

    def ammo_text(self) -> str:
        if not self.is_ranged:
            return "无弹药限制"
        return f"弹药 {self.ammo_count_text()}"

    def target_for_distance(self, distance: str, fallback: int) -> int:
        return self.dv_by_distance.get(distance, fallback)

    def menu_text(self) -> str:
        burst = f"，{self.shot_count}发点射" if self.uses_burst_resolution else ""
        return f"{self.colored_name}：{self.damage}，技能 {self.skill}，{self.ammo_text()}{burst}"


class Cover:
    def __init__(
        self,
        name: str,
        material: str,
        thickness: str,
        max_hp: int,
        location: str,
        position: int,
        firearm_damage_multiplier: float = 1.0,
        penetration_chance: int = 0,
        penetration_damage_multiplier: float = 0.0,
    ) -> None:
        self.name = name
        self.material = material
        self.thickness = thickness
        self.max_hp = max_hp
        self.hp = max_hp
        self.location = location
        self.position = position
        self.firearm_damage_multiplier = firearm_damage_multiplier
        self.penetration_chance = penetration_chance
        self.penetration_damage_multiplier = penetration_damage_multiplier

    @property
    def is_destroyed(self) -> bool:
        return self.hp <= 0

    def take_damage(self, amount: int) -> int:
        damage = min(self.hp, amount)
        self.hp -= damage
        return damage

    def reduce_firearm_damage(self, amount: int) -> int:
        reduced = int(amount * self.firearm_damage_multiplier)
        if amount > 0 and reduced < 1:
            return 1
        return reduced

    @property
    def label(self) -> str:
        if self.material == "混凝土":
            return f"{self.name}（{self.thickness}）"
        return f"{self.material}（{self.thickness}）"

    @property
    def colored_label(self) -> str:
        return colorize(self.label, cover_color(self.material, self.thickness))

    @property
    def map_symbol(self) -> str:
        if self.material == "混凝土":
            return "日"
        if self.material == "木板":
            return "口"
        if self.material == "钢板":
            return "■"
        return "□"

    def status_text(
        self,
        used_by: str | None = None,
        observer_position: int | None = None,
    ) -> str:
        if self.is_destroyed:
            return f"{self.colored_label} HP 0/{self.max_hp} @ {self.location}（已摧毁）"
        state = f"{used_by} 躲在后面" if used_by else "未使用"
        penetration = (
            f"，穿透 {self.penetration_chance}% x{self.penetration_damage_multiplier:g}"
            if self.penetration_chance > 0
            else "，不可穿透"
        )
        if observer_position is None:
            location_text = f"位置 {self.position}"
        else:
            distance = abs(self.position - observer_position)
            distance_text = "当前位置" if distance == 0 else f"距你 {distance} 格"
            location_text = f"{distance_text} / 位置 {self.position}"
        return (
            f"{self.colored_label} HP {self.hp}/{self.max_hp} "
            f"@ {location_text}"
            f"（枪械伤害 x{self.firearm_damage_multiplier:g}{penetration}，{state}）"
        )


class Character:
    def __init__(
        self,
        name: str,
        max_hp: int,
        armor_sp: int,
        stats: dict[str, int],
        skills: dict[str, int],
        weapons: list[Weapon] | None = None,
        hp: int | None = None,
    ) -> None:
        self.name = name
        self.max_hp = max_hp
        self.armor_sp = armor_sp
        self.stats = stats
        self.skills = skills
        self.weapons = weapons or []
        self.hp = hp if hp is not None else max_hp
        self.death_save_failures = 0
        self.suppressed = False

    @property
    def is_seriously_wounded(self) -> bool:
        return 0 < self.hp <= self.max_hp // 2

    @property
    def is_dying(self) -> bool:
        return self.hp <= 0

    @property
    def is_alive(self) -> bool:
        return self.death_save_failures < 3

    def stat(self, name: str) -> int:
        return self.stats.get(name, 0)

    def skill(self, name: str) -> int:
        return self.skills.get(name, 0)

    def status_line(self) -> str:
        tags: list[str] = []
        if self.is_dying:
            tags.append("濒死")
        elif self.is_seriously_wounded:
            tags.append("重伤")
        if self.suppressed:
            tags.append("被压制")
        if not self.is_alive:
            tags.append("死亡")
        tag_text = f" [{' / '.join(tags)}]" if tags else ""
        return (
            f"{self.name}: HP {self.hp}/{self.max_hp}, "
            f"护甲 SP {self.armor_sp}, Death Save 失败 {self.death_save_failures}{tag_text}"
        )


def create_demo_player() -> Character:
    return Character(
        name="Solo",
        max_hp=40,
        armor_sp=11,
        stats={"REF": 8, "DEX": 7, "BODY": 7, "MOVE": 6},
        skills={"Handgun": 6, "Shoulder Arms": 6, "Melee Weapon": 4, "Athletics": 5},
        weapons=[
            Weapon(
                name="Heavy Pistol（重型手枪）",
                weapon_type="Pistol",
                skill="Handgun",
                stat="REF",
                damage="3d6",
                ranges=("近距离", "中距离", "远距离"),
                dv_by_distance={"近距离": 13, "中距离": 15, "远距离": 20},
                magazine_capacity=8,
            ),
            Weapon(
                name="Assault Rifle（突击步枪）",
                weapon_type="Assault Rifle",
                skill="Shoulder Arms",
                stat="REF",
                damage="5d6",
                ranges=("近距离", "中距离", "远距离"),
                dv_by_distance={"近距离": 17, "中距离": 16, "远距离": 15},
                suppressive_capable=True,
                magazine_capacity=30,
                suppressive_ammo_cost=10,
                shot_count=3,
                recoil_penalties=(0, 3, 6),
                burst_damage_by_hits={1: "3d6", 2: "4d6", 3: "5d6"},
            ),
            Weapon(
                name="Shotgun（霰弹枪）",
                weapon_type="Shotgun",
                skill="Shoulder Arms",
                stat="REF",
                damage="5d6",
                ranges=("近距离", "中距离", "远距离"),
                dv_by_distance={"近距离": 13, "中距离": 15, "远距离": 20},
                magazine_capacity=4,
            ),
            Weapon(
                name="Sword（剑）",
                weapon_type="Melee Weapon",
                skill="Melee Weapon",
                stat="DEX",
                damage="3d6",
                ranges=("近距离",),
            ),
        ],
    )


def create_demo_enemy() -> Character:
    return Character(
        name="Booster",
        max_hp=25,
        armor_sp=7,
        stats={"REF": 6, "DEX": 6, "BODY": 5, "MOVE": 5},
        skills={"Handgun": 4, "Shoulder Arms": 4, "Melee Weapon": 3, "Athletics": 3},
        weapons=[
            Weapon(
                name="Heavy Pistol（重型手枪）",
                weapon_type="Pistol",
                skill="Handgun",
                stat="REF",
                damage="3d6",
                ranges=("近距离", "中距离", "远距离"),
                dv_by_distance={"近距离": 13, "中距离": 15, "远距离": 20},
                magazine_capacity=8,
            ),
            Weapon(
                name="Assault Rifle（突击步枪）",
                weapon_type="Assault Rifle",
                skill="Shoulder Arms",
                stat="REF",
                damage="5d6",
                ranges=("近距离", "中距离", "远距离"),
                dv_by_distance={"近距离": 17, "中距离": 16, "远距离": 15},
                suppressive_capable=True,
                magazine_capacity=30,
                suppressive_ammo_cost=10,
                shot_count=3,
                recoil_penalties=(0, 3, 6),
                burst_damage_by_hits={1: "3d6", 2: "4d6", 3: "5d6"},
            ),
            Weapon(
                name="Shotgun（霰弹枪）",
                weapon_type="Shotgun",
                skill="Shoulder Arms",
                stat="REF",
                damage="5d6",
                ranges=("近距离", "中距离", "远距离"),
                dv_by_distance={"近距离": 13, "中距离": 15, "远距离": 20},
                magazine_capacity=4,
            ),
            Weapon(
                name="Sword（剑）",
                weapon_type="Melee Weapon",
                skill="Melee Weapon",
                stat="DEX",
                damage="3d6",
                ranges=("近距离",),
            ),
        ],
    )


def create_test_arena_covers(rng: random.Random | None = None) -> list[Cover]:
    roller = rng or random
    positions = (
        roller.sample([2, 3, 4, 5], 2)
        + roller.sample([6, 7, 8, 9, 10], 2)
        + roller.sample([11, 12, 13, 14], 2)
    )
    roller.shuffle(positions)
    return [
        Cover("混凝土立柱A", "混凝土", "厚", 25, "随机", positions[0], 0.4),
        Cover("混凝土立柱B", "混凝土", "厚", 25, "随机", positions[1], 0.4),
        Cover("钢板", "钢板", "薄", 25, "随机", positions[2], 0.7, 30, 0.5),
        Cover("木板", "木板", "厚", 20, "随机", positions[3], 1.0, 50, 0.5),
        Cover("薄木板", "木板", "薄", 5, "随机", positions[4], 1.0, 70, 0.7),
        Cover("厚钢板", "钢板", "厚", 50, "随机", positions[5], 0.4),
    ]
