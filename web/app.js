const MAX_POS = 15;
const MIN_POS = 1;

const materials = {
  concrete: { className: "concrete", label: "混凝土立柱", thick: "厚", maxHp: 25, mult: 0.4, pen: 0, penMult: 0 },
  steelThin: { className: "steel-thin", label: "钢板", thick: "薄", maxHp: 25, mult: 0.7, pen: 30, penMult: 0.5 },
  steelThick: { className: "steel-thick", label: "钢板", thick: "厚", maxHp: 50, mult: 0.4, pen: 0, penMult: 0 },
  woodThin: { className: "wood-thin", label: "木板", thick: "薄", maxHp: 5, mult: 1, pen: 70, penMult: 0.7 },
  woodThick: { className: "wood-thick", label: "木板", thick: "厚", maxHp: 20, mult: 1, pen: 50, penMult: 0.5 }
};

const state = {
  player: null,
  enemy: null,
  covers: [],
  mode: "main",
  pending: null,
  gameOver: false
};

const $ = (id) => document.getElementById(id);

function newWeapon({ name, type, skill, damage, ammo, dv, suppress = false, suppressCost = 10, shotCount = 1 }) {
  return {
    name,
    type,
    skill,
    damage,
    ammo,
    maxAmmo: ammo,
    dv,
    suppress,
    suppressCost,
    shotCount
  };
}

function newFighter(kind) {
  const isPlayer = kind === "player";
  return {
    name: isPlayer ? "Solo" : "Booster",
    hp: isPlayer ? 40 : 25,
    maxHp: isPlayer ? 40 : 25,
    sp: isPlayer ? 11 : 7,
    ref: isPlayer ? 8 : 6,
    dex: isPlayer ? 7 : 6,
    handgun: isPlayer ? 6 : 4,
    shoulder: isPlayer ? 6 : 4,
    melee: isPlayer ? 4 : 3,
    pos: isPlayer ? 15 : 1,
    coverId: null,
    suppressed: false,
    weapons: [
      newWeapon({
        name: "Heavy Pistol（重型手枪）",
        type: "pistol",
        skill: "Handgun",
        damage: "3d6",
        ammo: 8,
        dv: { close: 13, mid: 15, far: 20 }
      }),
      newWeapon({
        name: "Assault Rifle（突击步枪）",
        type: "rifle",
        skill: "Shoulder Arms",
        damage: "5d6",
        ammo: 30,
        dv: { close: 17, mid: 16, far: 15 },
        suppress: true,
        suppressCost: 10,
        shotCount: 3
      }),
      newWeapon({
        name: "Sword（剑）",
        type: "melee",
        skill: "Melee Weapon",
        damage: "3d6",
        ammo: 0,
        dv: { close: 15 }
      })
    ]
  };
}

function resetGame() {
  state.player = newFighter("player");
  state.enemy = newFighter("enemy");
  state.covers = createCovers();
  state.mode = "main";
  state.pending = null;
  state.gameOver = false;
  $("battleLog").innerHTML = "";
  log("Test Arena 已载入。开局双方都暴露在火线上。", "system");
  render();
}

function createCovers() {
  const groups = [
    shuffle([2, 3, 4, 5]).slice(0, 2),
    shuffle([6, 7, 8, 9, 10]).slice(0, 2),
    shuffle([11, 12, 13, 14]).slice(0, 2)
  ];
  const positions = shuffle(groups.flat());
  const defs = [
    ["concreteA", materials.concrete, "混凝土立柱A"],
    ["concreteB", materials.concrete, "混凝土立柱B"],
    ["steelThin", materials.steelThin],
    ["woodThick", materials.woodThick],
    ["woodThin", materials.woodThin],
    ["steelThick", materials.steelThick]
  ];
  return defs.map(([id, material, customLabel], index) => ({
    id,
    material,
    label: customLabel || material.label,
    pos: positions[index],
    hp: material.maxHp,
    maxHp: material.maxHp,
    usedBy: null
  }));
}

function shuffle(items) {
  const copy = [...items];
  for (let i = copy.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function rangeValue() {
  return Math.max(1, Math.abs(state.player.pos - state.enemy.pos) + 1);
}

function rangeBand() {
  const value = rangeValue();
  if (value >= 10) return "far";
  if (value >= 5) return "mid";
  return "close";
}

function rangeLabel() {
  const value = rangeValue();
  if (value >= 13) return "很远 / 远距离";
  if (value >= 10) return "远 / 远距离";
  if (value >= 7) return "中距 / 中距离";
  if (value >= 5) return "较近 / 中距离";
  if (value >= 2) return "近 / 近距离";
  return "非常近 / 近距离";
}

function render() {
  renderArena();
  renderStatus();
  renderActions();
}

function renderArena() {
  const track = $("arenaTrack");
  track.innerHTML = "";
  for (let pos = MAX_POS; pos >= MIN_POS; pos -= 1) {
    const zone = document.createElement("div");
    zone.className = "zone";
    zone.dataset.pos = pos;

    state.covers.filter((cover) => cover.pos === pos && cover.hp > 0).forEach((cover) => {
      const coverEl = document.createElement("div");
      coverEl.className = `cover ${cover.material.className}`;
      if (cover.hp < cover.maxHp) coverEl.classList.add("damaged");
      coverEl.title = coverText(cover);

      const hp = document.createElement("div");
      hp.className = "cover-hp";
      const bar = document.createElement("span");
      bar.style.width = `${Math.max(0, cover.hp / cover.maxHp * 100)}%`;
      hp.appendChild(bar);
      zone.appendChild(coverEl);
      zone.appendChild(hp);
    });

    state.covers.filter((cover) => cover.pos === pos && cover.hp <= 0).forEach((cover) => {
      const coverEl = document.createElement("div");
      coverEl.className = `cover destroyed ${cover.material.className}`;
      coverEl.title = `${coverText(cover)} 已摧毁`;
      zone.appendChild(coverEl);
    });

    if (state.player.pos === pos) zone.appendChild(token("ally-token", state.player.coverId ? "" : "exposed"));
    if (state.enemy.pos === pos) zone.appendChild(token("enemy-token", state.enemy.coverId ? "" : "exposed"));
    track.appendChild(zone);
  }
}

function token(kind, extra) {
  const el = document.createElement("div");
  el.className = `token ${kind} ${extra}`;
  return el;
}

function renderStatus() {
  $("rangeText").textContent = `Solo ${state.player.pos} / Booster ${state.enemy.pos}；双方距离值 ${rangeValue()}（${rangeLabel()}）`;
  $("playerStats").innerHTML = `HP ${state.player.hp}/${state.player.maxHp}，护甲 SP ${state.player.sp}，<span class="ammo">AR ${rifle(state.player).ammo}/${rifle(state.player).maxAmmo}</span>`;
  $("enemyStats").innerHTML = `HP ${state.enemy.hp}/${state.enemy.maxHp}，护甲 SP ${state.enemy.sp}，<span class="ammo">AR ${rifle(state.enemy).ammo}/${rifle(state.enemy).maxAmmo}</span>`;
  $("playerHpBar").style.width = `${Math.max(0, state.player.hp / state.player.maxHp * 100)}%`;
  $("enemyHpBar").style.width = `${Math.max(0, state.enemy.hp / state.enemy.maxHp * 100)}%`;
  $("playerCoverStatus").textContent = coverStatus(state.player);
  $("enemyCoverStatus").textContent = coverStatus(state.enemy);
}

function coverStatus(fighter) {
  const cover = getCover(fighter.coverId);
  if (cover && cover.hp > 0) return `已躲入：${coverText(cover)}`;
  const local = state.covers.filter((item) => item.pos === fighter.pos && item.hp > 0 && !item.usedBy);
  if (local.length) return `暴露中，可用掩体：${local.map((item) => `${coverText(item)}（当前位置）`).join("、")}`;
  return "暴露中，无掩体。";
}

function coverText(cover) {
  return `${cover.label}（${cover.material.thick}）`;
}

function coverDistanceText(cover, fighter = state.player) {
  const distance = Math.abs(cover.pos - fighter.pos);
  if (distance === 0) return "当前位置";
  return `距你 ${distance} 格`;
}

function renderActions() {
  const actions = $("actions");
  actions.innerHTML = "";
  const title = $("actionTitle");

  if (state.gameOver) {
    title.textContent = "战斗结束";
    addButton("重新开始", resetGame, "primary");
    return;
  }

  if (state.mode === "main") {
    title.textContent = "行动";
    addButton("移动", () => setMode("move"), "primary");
    addButton("攻击", () => setMode("attack"));
    addButton("压制", () => setMode("suppress"));
    addButton("掩体", () => setMode("cover"));
    addButton("跳过，让敌人行动", enemyTurn, "warning");
    return;
  }

  if (state.mode === "move") {
    title.textContent = "移动";
    addButton("向前推进 1 格", moveCloser, "primary");
    addButton("拉开距离 1 格", moveAway);
    addButton("返回", () => setMode("main"));
    return;
  }

  if (state.mode === "attack") {
    title.textContent = "选择武器攻击";
    availableWeapons(state.player).forEach((weapon) => addButton(weaponLabel(weapon), () => playerAttack(weapon), weapon.type === "rifle" ? "primary" : ""));
    addButton("返回", () => setMode("main"));
    return;
  }

  if (state.mode === "suppress") {
    title.textContent = "压制";
    addButton("火力压制", () => suppressEnemy(), "primary");
    addButton("压制移动：前进 4 格", () => suppressMove("forward"));
    addButton("压制移动：后退 4 格", () => suppressMove("back"));
    addButton("返回", () => setMode("main"));
    return;
  }

  if (state.mode === "cover") {
    title.textContent = "掩体";
    state.covers.filter((cover) => cover.hp > 0 && (!cover.usedBy || cover.usedBy === "Solo")).forEach((cover) => {
      const distanceLabel = coverDistanceText(cover);
      addButton(`躲入 ${coverText(cover)}<br>${distanceLabel}`, () => takeCover(cover), cover.pos === state.player.pos ? "primary" : "");
    });
    addButton("返回", () => setMode("main"));
    return;
  }

  if (state.mode === "counterPrompt") {
    title.textContent = "是否反击？";
    addButton("反击", () => setMode("counterWeapon"), "primary");
    addButton("不反击", () => resolveEnemyMove(false), "warning");
    return;
  }

  if (state.mode === "counterWeapon") {
    title.textContent = "选择反击武器";
    availableWeapons(state.player).filter((weapon) => weapon.type !== "melee").forEach((weapon) => {
      addButton(weaponLabel(weapon), () => resolveEnemyMove(true, weapon), weapon.type === "rifle" ? "primary" : "");
    });
    addButton("放弃反击", () => resolveEnemyMove(false));
  }

  function addButton(label, handler, kind = "") {
    const button = document.createElement("button");
    button.innerHTML = label;
    if (kind) button.classList.add(kind);
    button.addEventListener("click", handler);
    actions.appendChild(button);
  }
}

function weaponLabel(weapon) {
  const ammo = weapon.type === "melee" ? "无弹药限制" : `弹药 <span class="ammo">${weapon.ammo}/${weapon.maxAmmo}</span>`;
  return `<span class="weapon-name">${weapon.name}</span><br>${weapon.damage}，${ammo}`;
}

function setMode(mode) {
  state.mode = mode;
  render();
}

function moveCloser() {
  if (rangeValue() <= 1) {
    log("你已经在非常近的距离。");
    return;
  }
  leaveCover(state.player);
  state.player.pos += state.player.pos > state.enemy.pos ? -1 : 1;
  log(`Solo 向前推进，现在位置 ${state.player.pos}。`, "system");
  setMode("main");
}

function moveAway() {
  leaveCover(state.player);
  if (state.player.pos >= state.enemy.pos && state.player.pos < MAX_POS) state.player.pos += 1;
  else if (state.player.pos <= state.enemy.pos && state.player.pos > MIN_POS) state.player.pos -= 1;
  else log("你已经在最远距离。");
  log(`Solo 拉开距离，现在位置 ${state.player.pos}。`, "system");
  setMode("main");
}

function takeCover(cover) {
  const oldPos = state.player.pos;
  const shots = exposureShots(Math.abs(cover.pos - oldPos));
  leaveCover(state.player);
  state.player.pos = cover.pos;
  cover.usedBy = "Solo";
  state.player.coverId = cover.id;
  log(`Solo 冲向 ${coverText(cover)}，移动 ${Math.abs(cover.pos - oldPos)} 格。`, "system");
  if (shots > 0) enemyOpportunityFire(shots);
  log(`Solo 躲到 ${coverText(cover)} 后面。`, "hit");
  endPlayerAction(false);
}

function playerAttack(weapon) {
  attack(state.player, state.enemy, weapon);
  endPlayerAction();
}

function suppressEnemy() {
  const weapon = rifle(state.player);
  if (weapon.ammo < weapon.suppressCost) {
    log(`突击步枪弹药不足，无法形成完整火力压制。`, "danger");
    endPlayerAction();
    return;
  }
  weapon.ammo -= weapon.suppressCost;
  const check = roll(10) + state.player.ref + state.player.shoulder;
  const dv = weapon.dv[rangeBand()];
  log(`Solo 使用 <span class="weapon-name">${weapon.name}</span> 火力压制，消耗 <span class="ammo">${weapon.suppressCost}</span> 发，剩余 <span class="ammo">${weapon.ammo}/${weapon.maxAmmo}</span>。`, "system");
  if (check >= dv) {
    state.enemy.suppressed = true;
    log(`压制成功。Booster 缩在掩体后，下一次无法探头开火。`, "hit");
  } else {
    log(`压制失败：${check} vs ${dv}。`, "miss");
  }
  endPlayerAction();
}

function suppressMove(direction) {
  const weapon = rifle(state.player);
  const cost = 12;
  if (weapon.ammo < cost) {
    log(`突击步枪需要 ${cost} 发才能压制移动，当前弹药不足。`, "danger");
    return;
  }
  weapon.ammo -= cost;
  leaveCover(state.player);
  const start = state.player.pos;
  const delta = direction === "forward" ? (state.player.pos > state.enemy.pos ? -4 : 4) : (state.player.pos > state.enemy.pos ? 4 : -4);
  state.player.pos = clamp(state.player.pos + delta, MIN_POS, MAX_POS);
  log(`Solo 边压制边移动，从 ${start} 到 ${state.player.pos}，消耗 <span class="ammo">${cost}</span> 发，剩余 <span class="ammo">${weapon.ammo}/${weapon.maxAmmo}</span>。`, "system");
  state.enemy.suppressed = true;
  endPlayerAction();
}

function enemyTurn() {
  if (state.enemy.suppressed) {
    state.enemy.suppressed = false;
    log("Booster 被压制，只能缩着，无法探头开火。", "miss");
    setMode("main");
    return;
  }

  const active = getCover(state.enemy.coverId);
  const bestForward = forwardCoverForEnemy();
  if (!active) {
    const cover = nearestCover(state.enemy, 3);
    if (cover) {
      beginEnemyMove(cover, "Booster 发现自己暴露，准备移动到掩体。");
      return;
    }
  }
  if (rangeValue() > 6 && bestForward) {
    beginEnemyMove(bestForward, "Booster 开始压缩你的生存空间。");
    return;
  }
  attack(state.enemy, state.player, bestEnemyWeapon());
  setMode("main");
  render();
}

function beginEnemyMove(cover, message) {
  state.pending = {
    coverId: cover.id,
    oldCoverId: state.enemy.coverId,
    start: state.enemy.pos,
    shots: exposureShots(Math.abs(cover.pos - state.enemy.pos)),
    message
  };
  log(message, "system");
  if (state.pending.shots > 0) {
    log(`Booster 移动途中暴露了空挡。你有 ${state.pending.shots} 次反击机会。`, "danger");
    state.mode = "counterPrompt";
  } else {
    resolveEnemyMove(false);
  }
  render();
}

function resolveEnemyMove(counter, weapon = null) {
  const pending = state.pending;
  if (!pending) return;
  if (counter && weapon) {
    for (let i = 1; i <= pending.shots; i += 1) {
      if (state.enemy.hp <= 0) break;
      log(`空挡反击 ${i}/${pending.shots}：`, "system");
      attack(state.player, state.enemy, weapon);
    }
  } else {
    log("你选择不反击，继续保持位置。", "miss");
  }

  if (state.enemy.hp > 0) {
    leaveCover(state.enemy);
    const cover = getCover(pending.coverId);
    state.enemy.pos = cover.pos;
    state.enemy.coverId = cover.id;
    cover.usedBy = "Booster";
    log(`Booster 移动到 ${coverText(cover)} 后面。`, "system");
  } else {
    log("Booster 没能抵达掩体。", "danger");
  }

  state.pending = null;
  state.mode = "main";
  checkGameOver();
  render();
}

function attack(attacker, defender, weapon) {
  if (!weapon) return;
  if (weapon.type !== "melee" && weapon.ammo < weapon.shotCount) {
    log(`${attacker.name} 的 <span class="weapon-name">${weapon.name}</span> 弹药不足。`, "danger");
    return;
  }
  if (weapon.type === "melee" && rangeBand() !== "close") {
    log(`${attacker.name} 挥动 <span class="weapon-name">${weapon.name}</span>，距离太远，没有造成伤害。`, "miss");
    return;
  }

  const skill = weapon.type === "pistol" ? attacker.handgun : weapon.type === "rifle" ? attacker.shoulder : attacker.melee;
  const stat = weapon.type === "melee" ? attacker.dex : attacker.ref;
  const dv = weapon.type === "melee" ? 15 : weapon.dv[rangeBand()];
  const check = roll(10) + stat + skill;
  if (weapon.type !== "melee") weapon.ammo -= weapon.shotCount;

  log(`${attacker.name} 使用 <span class="weapon-name">${weapon.name}</span> 攻击，${weapon.type === "melee" ? "" : `消耗 <span class="ammo">${weapon.shotCount}</span> 发，剩余 <span class="ammo">${weapon.ammo}/${weapon.maxAmmo}</span>。`}`, "system");
  if (check < dv) {
    log(`检定 ${check} vs ${dv}，没有命中。`, "miss");
    return;
  }

  let damage = rollDice(weapon.damage);
  if (weapon.type === "rifle") {
    const hits = burstHits(check, dv);
    const notation = hits === 1 ? "3d6" : hits === 2 ? "4d6" : "5d6";
    damage = rollDice(notation);
    log(`三发点射命中 ${hits} 发，伤害档位 ${notation}。`, "hit");
  }

  const cover = getCover(defender.coverId);
  if (cover && weapon.type !== "melee") {
    const coverDamage = Math.max(1, Math.floor(damage.total * cover.material.mult));
    cover.hp = Math.max(0, cover.hp - coverDamage);
    log(`${defender.name} 躲在 ${coverText(cover)} 后面。掩体承受 ${coverDamage} 点伤害，剩余 ${cover.hp}/${cover.maxHp}。`, cover.hp <= 0 ? "danger" : "miss");
    if (cover.hp <= 0) {
      cover.usedBy = null;
      defender.coverId = null;
      log(`${coverText(cover)} 被摧毁。`, "danger");
    }
    if (cover.material.pen > 0 && roll(100) <= cover.material.pen) {
      const through = Math.floor(damage.total * cover.material.penMult);
      applyDamage(defender, through, "穿透伤害");
    }
    return;
  }

  applyDamage(defender, damage.total, `伤害 ${damage.rolls.join("+")}=${damage.total}`);
}

function burstHits(check, dv) {
  let hits = 0;
  [0, 3, 6].forEach((penalty) => {
    if (check >= dv + penalty) hits += 1;
  });
  return Math.max(1, hits);
}

function applyDamage(defender, raw, label) {
  const absorbed = Math.min(defender.sp, raw);
  const loss = Math.max(0, raw - defender.sp);
  defender.hp = Math.max(0, defender.hp - loss);
  if (loss > 0 && defender.sp > 0) defender.sp -= 1;
  log(`${label}；护甲吸收 ${absorbed}，${defender.name} HP 损失 ${loss}。`, loss > 0 ? "danger" : "miss");
  checkGameOver();
}

function enemyOpportunityFire(shots) {
  const weapon = bestEnemyWeapon();
  for (let i = 1; i <= shots; i += 1) {
    if (state.player.hp <= 0) break;
    log(`Booster 抓空挡射击 ${i}/${shots}。`, "danger");
    attack(state.enemy, state.player, weapon);
  }
}

function endPlayerAction(runEnemy = true) {
  checkGameOver();
  state.mode = "main";
  render();
  if (runEnemy && !state.gameOver) enemyTurn();
}

function bestEnemyWeapon() {
  const rifleWeapon = rifle(state.enemy);
  if (rifleWeapon.ammo >= rifleWeapon.shotCount) return rifleWeapon;
  return state.enemy.weapons[0];
}

function availableWeapons(fighter) {
  return fighter.weapons.filter((weapon) => {
    if (weapon.type !== "melee" && weapon.ammo < weapon.shotCount) return false;
    if (weapon.type === "melee" && rangeBand() !== "close") return false;
    return true;
  });
}

function rifle(fighter) {
  return fighter.weapons.find((weapon) => weapon.type === "rifle");
}

function nearestCover(fighter, maxMove) {
  const candidates = state.covers
    .filter((cover) => cover.hp > 0 && !cover.usedBy)
    .map((cover) => ({ cover, dist: Math.abs(cover.pos - fighter.pos) }))
    .filter((item) => item.dist <= maxMove)
    .sort((a, b) => a.dist - b.dist || coverScore(b.cover) - coverScore(a.cover));
  return candidates[0]?.cover || null;
}

function forwardCoverForEnemy() {
  const currentDistance = Math.abs(state.player.pos - state.enemy.pos);
  const candidates = state.covers
    .filter((cover) => cover.hp > 0 && !cover.usedBy)
    .map((cover) => ({ cover, dist: Math.abs(cover.pos - state.enemy.pos), toPlayer: Math.abs(state.player.pos - cover.pos) }))
    .filter((item) => item.dist <= 4 && item.toPlayer < currentDistance)
    .sort((a, b) => a.dist - b.dist || coverScore(b.cover) - coverScore(a.cover));
  return candidates[0]?.cover || null;
}

function coverScore(cover) {
  const base = cover.material.className.includes("thick") || cover.material.className === "concrete" ? 100 : 50;
  return base + cover.hp;
}

function leaveCover(fighter) {
  const cover = getCover(fighter.coverId);
  if (cover) cover.usedBy = null;
  fighter.coverId = null;
}

function getCover(id) {
  return state.covers.find((cover) => cover.id === id) || null;
}

function exposureShots(move) {
  if (move <= 0) return 0;
  if (move <= 2) return 1;
  if (move <= 5) return 2;
  return 3;
}

function roll(sides) {
  return Math.floor(Math.random() * sides) + 1;
}

function rollDice(notation) {
  const [countText, sideText] = notation.split("d");
  const count = Number(countText);
  const sides = Number(sideText);
  const rolls = Array.from({ length: count }, () => roll(sides));
  return { rolls, total: rolls.reduce((sum, value) => sum + value, 0) };
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function checkGameOver() {
  if (state.player.hp <= 0) {
    state.gameOver = true;
    log("Solo 已经无法继续战斗。", "danger");
  }
  if (state.enemy.hp <= 0) {
    state.gameOver = true;
    log("Booster 倒下了。", "hit");
  }
}

function log(message, type = "") {
  const logPanel = $("battleLog");
  const entry = document.createElement("p");
  if (type) entry.className = type;
  entry.innerHTML = message;
  logPanel.appendChild(entry);
  logPanel.scrollTop = logPanel.scrollHeight;
}

$("newGameButton").addEventListener("click", resetGame);
$("clearLogButton").addEventListener("click", () => {
  $("battleLog").innerHTML = "";
});

resetGame();
