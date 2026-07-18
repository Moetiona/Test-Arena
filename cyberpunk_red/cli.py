from __future__ import annotations

import random
import sys

from .combat import Encounter
from .models import create_demo_enemy, create_demo_player
from .rules import skill_check


def build_encounter(seed: int | None = None) -> tuple[Encounter, random.Random]:
    rng = random.Random(seed)
    return Encounter(create_demo_player(), create_demo_enemy(), rng=rng), rng


def print_lines(lines: list[str]) -> None:
    for line in lines:
        print(line)


def choose_weapon(
    encounter: Encounter,
    prompt: str = "选择武器编号 > ",
    ranged_only: bool = False,
    suppressive_only: bool = False,
) -> int | None:
    weapon_choices = encounter.player_weapon_choices(
        ranged_only=ranged_only,
        suppressive_only=suppressive_only,
    )
    print_lines(encounter.player_weapon_options(ranged_only, suppressive_only))
    weapon_choice = input(prompt).strip()
    if not weapon_choice.isdigit():
        print("请输入武器编号。")
        return None
    display_index = int(weapon_choice) - 1
    if display_index < 0 or display_index >= len(weapon_choices):
        print("没有这个武器。")
        return None
    return weapon_choices[display_index][0]


def choose_player_opportunity_weapon(encounter: Encounter, shot_count: int) -> int | None:
    print(f"\nBooster 移动途中暴露了空挡。你有 {shot_count} 次反击机会。")
    print("是否反击？")
    choice = input("1. 反击 / 2. 不反击 > ").strip()
    if choice != "1":
        return None

    weapon_choices = encounter.player_opportunity_weapon_choices()
    print("选择反击武器：")
    print_lines(encounter.player_opportunity_weapon_options())
    weapon_choice = input("选择武器编号 > ").strip()
    if not weapon_choice.isdigit():
        print("请输入武器编号。")
        return None
    display_index = int(weapon_choice) - 1
    if display_index < 0 or display_index >= len(weapon_choices):
        print("没有这个武器。")
        return None
    return weapon_choices[display_index][0]


def handle_move_menu(encounter: Encounter) -> None:
    print("移动：")
    print("1. 向前推进")
    print("2. 拉开距离")
    print("0. 返回")
    choice = input("> ").strip()
    print()

    if choice == "1":
        print(encounter.move_closer())
    elif choice == "2":
        print(encounter.move_away())
    elif choice == "0":
        return
    else:
        print("没有这个选项。")


def handle_attack_menu(encounter: Encounter, rng: random.Random) -> None:
    print("可用武器：")
    weapon_index = choose_weapon(encounter)
    if weapon_index is None:
        return
    print_lines(encounter.player_attack(weapon_index, rng))
    print_lines(encounter.enemy_turn(rng, choose_player_opportunity_weapon))


def handle_cover_menu(encounter: Encounter, rng: random.Random) -> None:
    print("掩体：")
    print("1. 选择掩体")
    print("2. 转移掩体并开火")
    print("0. 返回")
    choice = input("> ").strip()
    print()

    if choice == "1":
        print("可用掩体：")
        print_lines(encounter.cover_options())
        cover_choice = input("选择掩体编号 > ").strip()
        if cover_choice.isdigit():
            lines, used_turn = encounter.player_take_cover(int(cover_choice) - 1, rng)
            print_lines(lines)
        else:
            print("请输入掩体编号。")
    elif choice == "2":
        print("转移掩体时使用的远程武器：")
        weapon_index = choose_weapon(encounter, ranged_only=True)
        if weapon_index is None:
            return
        print("目标掩体：")
        print_lines(encounter.cover_options())
        cover_choice = input("移动到掩体编号 > ").strip()
        if cover_choice.isdigit():
            lines, used_turn = encounter.player_split_move_fire_to_cover(
                weapon_index,
                int(cover_choice) - 1,
                rng,
            )
            print_lines(lines)
        else:
            print("请输入掩体编号。")
    elif choice == "0":
        return
    else:
        print("没有这个选项。")


def handle_suppress_menu(encounter: Encounter, rng: random.Random) -> None:
    print("压制：")
    print("1. 压制敌人")
    print("2. 压制移动")
    print("0. 返回")
    choice = input("> ").strip()
    print()

    if choice == "1":
        print("可用于火力压制的武器：")
        weapon_index = choose_weapon(encounter, suppressive_only=True)
        if weapon_index is None:
            return
        lines, used_turn = encounter.player_suppress(weapon_index, rng)
        print_lines(lines)
        if used_turn:
            print_lines(encounter.enemy_turn(rng, choose_player_opportunity_weapon))
    elif choice == "2":
        print("可用于压制移动的武器：")
        weapon_index = choose_weapon(encounter, suppressive_only=True)
        if weapon_index is None:
            return

        direction_choice = input("方向：1 前进 / 2 后退 > ").strip()
        if direction_choice == "1":
            direction = "forward"
        elif direction_choice == "2":
            direction = "back"
        else:
            print("请输入 1 或 2。")
            return

        steps_choice = input("移动步数（1-4）> ").strip()
        if not steps_choice.isdigit():
            print("请输入移动步数。")
            return
        lines, used_turn = encounter.player_suppress_and_move(
            weapon_index,
            direction,
            int(steps_choice),
            rng,
        )
        print_lines(lines)
        if used_turn:
            print_lines(encounter.enemy_turn(rng, choose_player_opportunity_weapon))
    elif choice == "0":
        return
    else:
        print("没有这个选项。")


def run_demo(seed: int | None = 7) -> None:
    encounter, rng = build_encounter(seed)
    print(f"=== {encounter.name} 演示回合 ===")
    print(encounter.status())
    print()
    print(encounter.move_closer())
    print_lines(encounter.player_attack(0, rng))
    print_lines(encounter.enemy_turn(rng))
    print()
    print(encounter.status())


def run_interactive(seed: int | None = None) -> None:
    encounter, rng = build_encounter(seed)
    print("Cyberpunk RED Easy Mode 文字规则原型")
    print(f"战斗场景：{encounter.name}")
    print("输入数字选择行动；这是第一版命令行原型。")

    while encounter.player.is_alive and encounter.enemy.is_alive:
        print()
        print(encounter.status())
        print()
        print("1. 移动")
        print("2. 攻击")
        print("3. 压制")
        print("4. 掩体")
        print("5. 做 Athletics 检定")
        print("6. 跳过，让敌人行动")
        print("0. 退出")

        choice = input("> ").strip()
        print()

        if choice == "0":
            print("已退出。")
            return
        if choice == "1":
            handle_move_menu(encounter)
        elif choice == "2":
            handle_attack_menu(encounter, rng)
        elif choice == "3":
            handle_suppress_menu(encounter, rng)
        elif choice == "4":
            handle_cover_menu(encounter, rng)
        elif choice == "5":
            result = skill_check(encounter.player, "DEX", "Athletics", 15, rng)
            print(result.describe())
            print_lines(encounter.enemy_turn(rng, choose_player_opportunity_weapon))
        elif choice == "6":
            print_lines(encounter.enemy_turn(rng, choose_player_opportunity_weapon))
        else:
            print("没有这个选项。")

        if encounter.enemy.is_dying:
            print(f"{encounter.enemy.name} 倒下了。")
            return
        if encounter.player.is_dying or not encounter.player.is_alive:
            print(f"{encounter.player.name} 已经无法继续战斗。")
            return


def main() -> None:
    demo = "--demo" in sys.argv
    seed = None
    if "--seed" in sys.argv:
        index = sys.argv.index("--seed")
        if index + 1 < len(sys.argv):
            seed = int(sys.argv[index + 1])

    if demo:
        run_demo(seed if seed is not None else 7)
    else:
        run_interactive(seed)
