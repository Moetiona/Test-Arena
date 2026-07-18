from __future__ import annotations

import pickle
import sys
from pathlib import Path

from cyberpunk_red.cli import build_encounter
from cyberpunk_red.rules import skill_check


STATE_PATH = Path(".arena_remote_state.pkl")


class RemoteOpportunityPrompt(Exception):
    def __init__(self, shot_count: int) -> None:
        self.shot_count = shot_count


def save_state(encounter, rng, pending: dict | None = None) -> None:
    with STATE_PATH.open("wb") as state_file:
        pickle.dump({"encounter": encounter, "rng": rng, "pending": pending}, state_file)


def load_state():
    if not STATE_PATH.exists():
        encounter, rng = build_encounter(7)
        save_state(encounter, rng)
        return encounter, rng, None
    with STATE_PATH.open("rb") as state_file:
        state = pickle.load(state_file)
    return state["encounter"], state["rng"], state.get("pending")


def print_lines(lines: list[str]) -> None:
    for line in lines:
        print(line)


def print_main(encounter) -> None:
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


def print_weapon_options(encounter, ranged_only: bool = False, suppressive_only: bool = False) -> None:
    print_lines(encounter.player_weapon_options(ranged_only, suppressive_only))


def weapon_index_from_display(encounter, choice: str, ranged_only: bool = False, suppressive_only: bool = False):
    choices = encounter.player_weapon_choices(ranged_only, suppressive_only)
    if not choice.isdigit():
        return None
    display_index = int(choice) - 1
    if display_index < 0 or display_index >= len(choices):
        return None
    return choices[display_index][0]


def opportunity_weapon_index_from_display(encounter, choice: str):
    choices = encounter.player_opportunity_weapon_choices()
    if not choice.isdigit():
        return None
    display_index = int(choice) - 1
    if display_index < 0 or display_index >= len(choices):
        return None
    return choices[display_index][0]


def opportunity_prompt_decider(encounter, shot_count: int):
    raise RemoteOpportunityPrompt(shot_count)


def opportunity_choice_decider(weapon_index: int | None):
    def decide(encounter, shot_count: int):
        return weapon_index

    return decide


def print_opportunity_prompt(encounter, shot_count: int) -> None:
    print(f"Booster 移动途中暴露了空挡。你有 {shot_count} 次反击机会。")
    print("是否反击？")
    print("1. 反击")
    print("2. 不反击")


def run_enemy_turn_remote(encounter, rng, weapon_index: int | None | str = "ask") -> bool:
    if weapon_index == "ask":
        decider = opportunity_prompt_decider
    else:
        decider = opportunity_choice_decider(weapon_index)

    try:
        print_lines(encounter.enemy_turn(rng, decider))
        return True
    except RemoteOpportunityPrompt as prompt:
        print_opportunity_prompt(encounter, prompt.shot_count)
        save_state(encounter, rng, {"kind": "enemy_opportunity_response"})
        return False


def finish_turn(encounter, rng) -> None:
    if encounter.enemy.is_dying:
        print(f"{encounter.enemy.name} 倒下了。")
        return
    if encounter.player.is_dying or not encounter.player.is_alive:
        print(f"{encounter.player.name} 已经无法继续战斗。")
        return
    print_main(encounter)


def handle_pending(encounter, rng, pending: dict, token: str):
    kind = pending["kind"]
    if token == "0" and kind not in {"enemy_opportunity_response", "enemy_opportunity_weapon"}:
        print("已返回主菜单。")
        save_state(encounter, rng)
        print_main(encounter)
        return

    if kind == "enemy_opportunity_response":
        if token == "1":
            print("选择反击武器：")
            print_lines(encounter.player_opportunity_weapon_options())
            save_state(encounter, rng, {"kind": "enemy_opportunity_weapon"})
            return
        if token in {"2", "0"}:
            completed = run_enemy_turn_remote(encounter, rng, None)
            if completed:
                save_state(encounter, rng)
                finish_turn(encounter, rng)
            return
        print("请输入 1 或 2。")
        save_state(encounter, rng, pending)
        return

    if kind == "enemy_opportunity_weapon":
        if token == "0":
            completed = run_enemy_turn_remote(encounter, rng, None)
            if completed:
                save_state(encounter, rng)
                finish_turn(encounter, rng)
            return
        weapon_index = opportunity_weapon_index_from_display(encounter, token)
        if weapon_index is None:
            print("没有这个武器。")
            save_state(encounter, rng, pending)
            return
        completed = run_enemy_turn_remote(encounter, rng, weapon_index)
        if completed:
            save_state(encounter, rng)
            finish_turn(encounter, rng)
        return

    if kind == "move":
        if token == "1":
            print(encounter.move_closer())
        elif token == "2":
            print(encounter.move_away())
        else:
            print("没有这个选项。")
        save_state(encounter, rng)
        print_main(encounter)
        return

    if kind == "attack_weapon":
        weapon_index = weapon_index_from_display(encounter, token)
        if weapon_index is None:
            print("没有这个武器。")
            save_state(encounter, rng, pending)
            return
        print_lines(encounter.player_attack(weapon_index, rng))
        completed = run_enemy_turn_remote(encounter, rng)
        if completed:
            save_state(encounter, rng)
            finish_turn(encounter, rng)
        return

    if kind == "suppress":
        if token == "1":
            print("可用于火力压制的武器：")
            print_weapon_options(encounter, suppressive_only=True)
            save_state(encounter, rng, {"kind": "suppress_weapon"})
            return
        if token == "2":
            print("可用于压制移动的武器：")
            print_weapon_options(encounter, suppressive_only=True)
            save_state(encounter, rng, {"kind": "suppress_move_weapon"})
            return
        print("没有这个选项。")
        save_state(encounter, rng, pending)
        return

    if kind == "suppress_weapon":
        weapon_index = weapon_index_from_display(encounter, token, suppressive_only=True)
        if weapon_index is None:
            print("没有这个武器。")
            save_state(encounter, rng, pending)
            return
        lines, used_turn = encounter.player_suppress(weapon_index, rng)
        print_lines(lines)
        if used_turn:
            completed = run_enemy_turn_remote(encounter, rng)
            if not completed:
                return
        save_state(encounter, rng)
        finish_turn(encounter, rng)
        return

    if kind == "suppress_move_weapon":
        weapon_index = weapon_index_from_display(encounter, token, suppressive_only=True)
        if weapon_index is None:
            print("没有这个武器。")
            save_state(encounter, rng, pending)
            return
        print("方向：1 前进 / 2 后退")
        save_state(encounter, rng, {"kind": "suppress_move_direction", "weapon_index": weapon_index})
        return

    if kind == "suppress_move_direction":
        if token == "1":
            direction = "forward"
        elif token == "2":
            direction = "back"
        else:
            print("请输入 1 或 2。")
            save_state(encounter, rng, pending)
            return
        print("移动步数（1-4）")
        save_state(encounter, rng, {
            "kind": "suppress_move_steps",
            "weapon_index": pending["weapon_index"],
            "direction": direction,
        })
        return

    if kind == "suppress_move_steps":
        if not token.isdigit():
            print("请输入移动步数。")
            save_state(encounter, rng, pending)
            return
        lines, used_turn = encounter.player_suppress_and_move(
            pending["weapon_index"],
            pending["direction"],
            int(token),
            rng,
        )
        print_lines(lines)
        if used_turn:
            completed = run_enemy_turn_remote(encounter, rng)
            if not completed:
                return
        save_state(encounter, rng)
        finish_turn(encounter, rng)
        return

    if kind == "cover":
        if token == "1":
            print("可用掩体：")
            print_lines(encounter.cover_options())
            save_state(encounter, rng, {"kind": "take_cover"})
            return
        if token == "2":
            print("转移掩体时使用的远程武器：")
            print_weapon_options(encounter, ranged_only=True)
            save_state(encounter, rng, {"kind": "split_weapon"})
            return
        print("没有这个选项。")
        save_state(encounter, rng, pending)
        return

    if kind == "take_cover":
        if not token.isdigit():
            print("请输入掩体编号。")
            save_state(encounter, rng, pending)
            return
        lines, _used_turn = encounter.player_take_cover(int(token) - 1, rng)
        print_lines(lines)
        save_state(encounter, rng)
        finish_turn(encounter, rng)
        return

    if kind == "split_weapon":
        weapon_index = weapon_index_from_display(encounter, token, ranged_only=True)
        if weapon_index is None:
            print("没有这个武器。")
            save_state(encounter, rng, pending)
            return
        print("目标掩体：")
        print_lines(encounter.cover_options())
        save_state(encounter, rng, {"kind": "split_cover", "weapon_index": weapon_index})
        return

    if kind == "split_cover":
        if not token.isdigit():
            print("请输入掩体编号。")
            save_state(encounter, rng, pending)
            return
        lines, _used_turn = encounter.player_split_move_fire_to_cover(
            pending["weapon_index"],
            int(token) - 1,
            rng,
        )
        print_lines(lines)
        save_state(encounter, rng)
        finish_turn(encounter, rng)
        return


def handle_main(encounter, rng, token: str) -> None:
    if token == "0":
        print("已退出远程 Arena。")
        save_state(encounter, rng)
        return
    if token == "1":
        print("移动：")
        print("1. 向前推进")
        print("2. 拉开距离")
        print("0. 返回")
        save_state(encounter, rng, {"kind": "move"})
        return
    if token == "2":
        print("可用武器：")
        print_weapon_options(encounter)
        save_state(encounter, rng, {"kind": "attack_weapon"})
        return
    if token == "3":
        print("压制：")
        print("1. 压制敌人")
        print("2. 压制移动")
        print("0. 返回")
        save_state(encounter, rng, {"kind": "suppress"})
        return
    if token == "4":
        print("掩体：")
        print("1. 选择掩体")
        print("2. 转移掩体并开火")
        print("0. 返回")
        save_state(encounter, rng, {"kind": "cover"})
        return
    if token == "5":
        result = skill_check(encounter.player, "DEX", "Athletics", 15, rng)
        print(result.describe())
        completed = run_enemy_turn_remote(encounter, rng)
        if completed:
            save_state(encounter, rng)
            finish_turn(encounter, rng)
        return
    if token == "6":
        completed = run_enemy_turn_remote(encounter, rng)
        if completed:
            save_state(encounter, rng)
            finish_turn(encounter, rng)
        return
    print("没有这个选项。")
    save_state(encounter, rng)


def main() -> None:
    args = sys.argv[1:]
    new_session = "--new" in args
    seed = 7
    if "--seed" in args:
        seed_index = args.index("--seed")
        if seed_index + 1 < len(args):
            seed = int(args[seed_index + 1])
    skip_indexes = set()
    for index, arg in enumerate(args):
        if arg == "--seed":
            skip_indexes.add(index)
            skip_indexes.add(index + 1)
        elif arg == "--new":
            skip_indexes.add(index)
    token = next((arg for index, arg in enumerate(args) if index not in skip_indexes), None)

    if new_session:
        encounter, rng = build_encounter(seed)
        save_state(encounter, rng)
        print("Cyberpunk RED Easy Mode 文字规则原型")
        print(f"战斗场景：{encounter.name}")
        print("远程 Arena 已开始。你输入菜单数字，我来执行。")
        print_main(encounter)
        return

    encounter, rng, pending = load_state()
    if token is None:
        print_main(encounter)
        return

    if pending:
        handle_pending(encounter, rng, pending, token.strip())
    else:
        handle_main(encounter, rng, token.strip())


if __name__ == "__main__":
    main()
