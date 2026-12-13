# -*- coding: utf-8 -*-
"""combat/engine.py —— 实时弹幕内核（纯逻辑，无 pygame 依赖）。

设计要点：
- 480×640 纵向自机，60 帧定步长更新，固定 seed 可复现；
- 自机真实弹道：高速 3 路宽扇面散射 / Shift 低速 3 路集中高伤光束，需对准敌机输出；
- 敌机血量低于 55% 触发符卡宣言阶段（清弹转场 + 符卡横幅 + 8 字走位 + 强化弹幕）；
- 玩家按 X 释放自机符卡（清屏 + 伤害 + 宣言横幅）；
- 胜负与数值全部可测，窗口层只负责画和收键。
"""

import math
import random

W, H = 480, 640
PLAYER_R = 3.2
ENEMY_R = 26.0
GRAZE_R = 20.0
SPEED_NORMAL = 250.0
SPEED_FOCUS = 105.0
SHOT_CD = 0.08
PBULLET_SPEED = 680.0
PBULLET_R = 5.0
BULLET_R = 4.2
BOMB_DMG = 65.0
BOMB_INVULN = 1.6
SPELL_HP_RATIO = 0.55
KINDS = ("ring", "aimed", "rain", "spiral", "flower", "burst")


class Battle(object):
    """一场弹幕战。update(dt, input) 推进，result() 取结算。"""

    def __init__(self, spec, seed=17):
        self.spec = spec or {}
        self.seed = int(seed)
        self.rng = random.Random(self.seed)
        self.t = 0.0
        self.state = "running"
        self.bullets = []
        self.pbullets = []
        self.player = {
            "x": W / 2.0, "y": H - 96.0, "r": PLAYER_R,
            "hp": 3, "hp_max": 3, "lives": int(self.spec.get("lives", 3)),
            "bombs": int(self.spec.get("bombs", 2)),
            "invuln": 0.0, "focused": False, "graze": 0, "hits": 0,
            "shot_cd": 0.0, "hits_dealt": 0,
        }
        hp = float(self.spec.get("enemy_hp", 520))
        self.enemy_spells = list(self.spec.get("enemy_spells") or [])
        if self.spec.get("spell_name") and self.spec.get("spell_name") not in self.enemy_spells:
            self.enemy_spells.append(self.spec.get("spell_name"))
        self.player_spells = list(self.spec.get("player_spells") or [])
        if not self.player_spells and self.spec.get("player_spell"):
            self.player_spells = [self.spec.get("player_spell")]
        self._bomb_cast_count = 0
        self.enemy = {
            "name": self.spec.get("enemy", "?"),
            "x": W / 2.0, "y": 108.0,
            "hp": hp, "hp_max": hp,
            "phase": 0, "phase_t": 0.0, "spawn_t": 0.0,
            "hit_flash": 0.0,
            "spell_name": self.spec.get("spell_name") or (self.enemy_spells[-1] if self.enemy_spells else ""),
            "spell_active": False,
            "spell_stage": 0,
        }
        self.phases = list(self.spec.get("phases") or [])
        if not self.phases:
            self.phases = [{"kind": "ring", "interval": 0.7, "n": 10, "speed": 110}]
        self.flash = 0.0
        self.bomb_flash = 0.0
        self.spell_banner_t = 0.0
        self.spell_banner_text = ""
        self.player_banner_t = 0.0
        self.player_banner_text = ""

    # ------------------------------------------------------------------ 主循环
    def update(self, dt, inp=None):
        if self.state != "running":
            return
        dt = max(0.0, min(float(dt), 0.05))
        inp = inp or {}
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.bomb_flash = max(0.0, self.bomb_flash - dt)
        self.spell_banner_t = max(0.0, self.spell_banner_t - dt)
        self.player_banner_t = max(0.0, self.player_banner_t - dt)
        self.enemy["hit_flash"] = max(0.0, self.enemy["hit_flash"] - dt)

        p = self.player
        p["invuln"] = max(0.0, p["invuln"] - dt)
        p["shot_cd"] = max(0.0, p["shot_cd"] - dt)

        vx = (1 if inp.get("right") else 0) - (1 if inp.get("left") else 0)
        vy = (1 if inp.get("down") else 0) - (1 if inp.get("up") else 0)
        if vx and vy:
            vx *= 0.70710678
            vy *= 0.70710678
        focused = bool(inp.get("focus"))
        sp = SPEED_FOCUS if focused else SPEED_NORMAL
        nx = p["x"] + vx * sp * dt
        ny = p["y"] + vy * sp * dt
        # 支持触屏/鼠标相对拖拽位移（单指滑屏不挡自机，低速模式降灵敏度便于微调）
        rdx = float(inp.get("dx") or 0.0)
        rdy = float(inp.get("dy") or 0.0)
        if rdx or rdy:
            sens = 0.55 if focused else 1.0
            nx += max(-28.0, min(28.0, rdx * sens))
            ny += max(-28.0, min(28.0, rdy * sens))
        p["x"] = min(W - 14.0, max(14.0, nx))
        p["y"] = min(H - 14.0, max(72.0, ny))
        p["focused"] = focused

        if inp.get("bomb") and p["bombs"] > 0:
            self._bomb()
            if self.state != "running":
                return

        if p["shot_cd"] <= 0.0:
            p["shot_cd"] = SHOT_CD
            self._fire_player()

        self._enemy_update(dt)
        self._move_pbullets(dt)
        if self.state != "running":
            return
        self._move_bullets(dt)
        self._collide()

    # ------------------------------------------------------------------ 自机弹道
    def _fire_player(self):
        p = self.player
        px, py = p["x"], p["y"] - 10.0
        if p["focused"]:
            # 低速聚焦：三道平行密集高伤光束，适合对准敌机抢输出
            for dx in (-7.0, 0.0, 7.0):
                self.pbullets.append({
                    "x": px + dx, "y": py, "vx": 0.0, "vy": -PBULLET_SPEED * 1.15,
                    "dmg": 0.55, "focused": True,
                })
        else:
            # 高速散射：三路扇面，走位灵活时更容易蹭到敌机
            for dx, vx in ((-8.0, -75.0), (0.0, 0.0), (8.0, 75.0)):
                self.pbullets.append({
                    "x": px + dx, "y": py, "vx": vx, "vy": -PBULLET_SPEED,
                    "dmg": 0.42, "focused": False,
                })

    def _move_pbullets(self, dt):
        e = self.enemy
        ex, ey = e["x"], e["y"]
        hit_r2 = (ENEMY_R + PBULLET_R) ** 2
        alive = []
        for b in self.pbullets:
            b["x"] += b["vx"] * dt
            b["y"] += b["vy"] * dt
            if b["y"] < -20 or b["x"] < -20 or b["x"] > W + 20:
                continue
            dx = b["x"] - ex
            dy = b["y"] - ey
            if dx * dx + dy * dy <= hit_r2:
                self._damage_enemy(b["dmg"])
                self.player["hits_dealt"] += 1
                if self.state != "running":
                    self.pbullets = []
                    return
                continue
            alive.append(b)
        self.pbullets = alive

    def _damage_enemy(self, dmg):
        e = self.enemy
        e["hp"] -= float(dmg)
        e["hit_flash"] = 0.06
        if e["hp"] <= 0:
            e["hp"] = 0.0
            self.bullets = []
            self.state = "won"
            return
        if e["hp_max"] >= 30:
            if len(self.enemy_spells) >= 2:
                if e["spell_stage"] < 2 and e["hp"] <= e["hp_max"] * 0.40:
                    e["spell_stage"] = 2
                    e["spell_name"] = self.enemy_spells[-1]
                    self._trigger_spell()
                elif e["spell_stage"] < 1 and e["hp"] <= e["hp_max"] * 0.75:
                    e["spell_stage"] = 1
                    e["spell_name"] = self.enemy_spells[0]
                    self._trigger_spell()
            elif not e["spell_active"] and e["hp"] <= e["hp_max"] * SPELL_HP_RATIO:
                e["spell_stage"] = 2
                self._trigger_spell()

    def _trigger_spell(self):
        """血量进入符卡阶段：清屏转场 + 弹出符卡宣言。"""
        e = self.enemy
        e["spell_active"] = True
        self.bullets = []
        self.spell_banner_t = 2.4
        self.spell_banner_text = e["spell_name"] or ("%s · 终符" % e["name"])
        e["phase"] = (e["phase"] + 1) % len(self.phases)
        e["phase_t"] = 0.0
        e["spawn_t"] = 0.0

    # ------------------------------------------------------------------ 敌机
    def _enemy_update(self, dt):
        e = self.enemy
        if e["spell_active"]:
            e["x"] = W / 2.0 + math.sin(self.t * 0.72) * 140.0
            e["y"] = 108.0 + math.sin(self.t * 1.44) * 22.0
        else:
            e["x"] = W / 2.0 + math.sin(self.t * 0.55) * 125.0
            e["y"] = 108.0
        ph = self.phases[e["phase"] % len(self.phases)]
        e["phase_t"] += dt
        e["spawn_t"] += dt
        dur = float(ph.get("duration", 0) or 0)
        if dur and e["phase_t"] >= dur:
            e["phase"] = (e["phase"] + 1) % len(self.phases)
            e["phase_t"] = 0.0
            e["spawn_t"] = 0.0
            ph = self.phases[e["phase"] % len(self.phases)]
        interval = max(0.08, float(ph.get("interval", 0.6)))
        if e["spell_active"]:
            interval = max(0.08, interval * 0.88)
        guard = 0
        while e["spawn_t"] >= interval and guard < 6:
            e["spawn_t"] -= interval
            guard += 1
            self._spawn(ph)

    def _spawn(self, ph):
        kind = ph.get("kind", "ring")
        n = max(1, min(64, int(ph.get("n", 8))))
        speed = float(ph.get("speed", 110))
        e = self.enemy
        if e["spell_active"]:
            n = min(64, int(round(n * 1.15)))
            speed = round(speed * 1.08, 1)
        if kind == "ring":
            off = self.rng.random() * math.pi * 2
            for i in range(n):
                a = off + 2 * math.pi * i / n
                self._add(e["x"], e["y"], math.cos(a) * speed, math.sin(a) * speed, "ring")
        elif kind == "aimed":
            base = math.atan2(self.player["y"] - e["y"], self.player["x"] - e["x"])
            spread = math.radians(float(ph.get("spread", 10)))
            for i in range(n):
                a = base + (i - (n - 1) / 2.0) * spread
                self._add(e["x"], e["y"], math.cos(a) * speed, math.sin(a) * speed, "aimed")
        elif kind == "rain":
            for _ in range(n):
                self._add(self.rng.uniform(14, W - 14), -8, 0.0, speed, "rain")
        elif kind == "spiral":
            a0 = self.t * 2.2
            for i in range(n):
                a = a0 + 2 * math.pi * i / n
                self._add(e["x"], e["y"], math.cos(a) * speed, math.sin(a) * speed, "spiral")
        elif kind == "flower":
            a0 = self.t * 1.9
            for i in range(n):
                a = a0 + 2 * math.pi * i / n
                self._add(e["x"], e["y"], math.cos(a) * speed, math.sin(a) * speed, "flower")
                b = -a0 + 2 * math.pi * i / n
                self._add(e["x"], e["y"], math.cos(b) * speed * 0.78, math.sin(b) * speed * 0.78, "spiral")
        elif kind == "burst":
            off = self.rng.random() * math.pi * 2
            for i in range(n):
                a = off + 2 * math.pi * i / n
                sp = speed * (0.85 + 0.3 * (i % 2))
                self._add(e["x"], e["y"], math.cos(a) * sp, math.sin(a) * sp, "burst")

    def _add(self, x, y, vx, vy, kind):
        self.bullets.append({"x": x, "y": y, "vx": vx, "vy": vy,
                             "r": BULLET_R, "kind": kind, "grazed": False})

    # ------------------------------------------------------------------ 弹与碰撞
    def _move_bullets(self, dt):
        alive = []
        for b in self.bullets:
            b["x"] += b["vx"] * dt
            b["y"] += b["vy"] * dt
            if -40 < b["x"] < W + 40 and -40 < b["y"] < H + 40:
                alive.append(b)
        self.bullets = alive

    def _collide(self):
        p = self.player
        alive = []
        for b in self.bullets:
            dx = b["x"] - p["x"]
            dy = b["y"] - p["y"]
            d2 = dx * dx + dy * dy
            if d2 <= (b["r"] + p["r"]) ** 2:
                if p["invuln"] <= 0:
                    self._hit()
                continue
            if not b["grazed"] and d2 <= GRAZE_R ** 2 + (b["r"] + p["r"]) ** 2:
                b["grazed"] = True
                p["graze"] += 1
            alive.append(b)
        self.bullets = alive

    def _hit(self):
        p = self.player
        p["hits"] += 1
        p["hp"] -= 1
        p["invuln"] = 2.0
        self.flash = 0.25
        if p["hp"] <= 0:
            p["lives"] -= 1
            if p["lives"] <= 0:
                self.state = "lost"
                return
            p["hp"] = p["hp_max"]
            p["invuln"] = 2.6
            self.bullets = []

    def _bomb(self):
        p = self.player
        p["bombs"] -= 1
        p["invuln"] = max(p["invuln"], BOMB_INVULN)
        self.bullets = []
        self.bomb_flash = 0.55
        self.player_banner_t = 1.6
        if self.player_spells:
            sp_txt = self.player_spells[self._bomb_cast_count % len(self.player_spells)]
            self._bomb_cast_count += 1
        else:
            sp_txt = self.spec.get("player_spell") or "符卡解放"
        self.player_banner_text = sp_txt
        self._damage_enemy(BOMB_DMG)

    # ------------------------------------------------------------------ 结算
    def result(self):
        e = self.enemy
        return {
            "outcome": self.state if self.state != "running" else "running",
            "time": round(self.t, 2),
            "graze": int(self.player["graze"]),
            "hits": int(self.player["hits"]),
            "lives": int(self.player["lives"]),
            "bombs": int(self.player["bombs"]),
            "enemy": e["name"],
            "enemy_hp": round(float(e["hp"]), 1),
            "enemy_hp_max": round(float(e["hp_max"]), 1),
            "spell_triggered": bool(e["spell_active"]),
        }


def run_headless(spec, seconds=60.0, dt=1.0 / 60.0, inp=None, seed=17):
    """无窗口跑完一场；inp 可为固定字典或 callable(battle)->dict。"""
    b = Battle(spec, seed=seed)
    steps = int(seconds / dt)
    for _ in range(steps):
        if b.state != "running":
            break
        i = inp(b) if callable(inp) else (inp or {})
        b.update(dt, i)
    return b.result()
