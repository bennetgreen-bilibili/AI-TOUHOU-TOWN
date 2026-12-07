# -*- coding: utf-8 -*-
"""combat/engine.py —— 实时弹幕内核（纯逻辑，无 pygame 依赖）。

设计要点：
- 480×640 纵向自机，60 帧定步长更新，固定 seed 可复现；
- 弹幕种类由数据描述（kind/interval/n/speed），sidequest 模板只填数据；
- 胜负与数值全部可测，窗口层只负责画和收键。
"""

import math
import random

W, H = 480, 640
PLAYER_R = 3.2
GRAZE_R = 20.0
SPEED_NORMAL = 250.0
SPEED_FOCUS = 105.0
SHOT_CD = 0.085
SHOT_DMG = 1.0
BULLET_R = 4.2
BOMB_DMG = 70.0
BOMB_INVULN = 1.5
KINDS = ("ring", "aimed", "rain", "spiral")


class Battle(object):
    """一场弹幕战。update(dt, input) 推进，result() 取结算。"""

    def __init__(self, spec, seed=17):
        self.spec = spec or {}
        self.seed = int(seed)
        self.rng = random.Random(self.seed)
        self.t = 0.0
        self.state = "running"
        self.bullets = []
        self.player = {
            "x": W / 2.0, "y": H - 96.0, "r": PLAYER_R,
            "hp": 3, "hp_max": 3, "lives": int(self.spec.get("lives", 3)),
            "bombs": int(self.spec.get("bombs", 2)),
            "invuln": 0.0, "focused": False, "graze": 0, "hits": 0,
            "shot_cd": 0.0,
        }
        hp = float(self.spec.get("enemy_hp", 520))
        self.enemy = {
            "name": self.spec.get("enemy", "?"),
            "x": W / 2.0, "y": 108.0,
            "hp": hp, "hp_max": hp,
            "phase": 0, "phase_t": 0.0, "spawn_t": 0.0,
        }
        self.phases = list(self.spec.get("phases") or [])
        if not self.phases:
            self.phases = [{"kind": "ring", "interval": 0.7, "n": 10, "speed": 110}]
        self.flash = 0.0
        self.bomb_flash = 0.0

    # ------------------------------------------------------------------ 主循环
    def update(self, dt, inp=None):
        if self.state != "running":
            return
        dt = max(0.0, min(float(dt), 0.05))
        inp = inp or {}
        self.t += dt
        self.flash = max(0.0, self.flash - dt)
        self.bomb_flash = max(0.0, self.bomb_flash - dt)
        p = self.player
        p["invuln"] = max(0.0, p["invuln"] - dt)
        p["shot_cd"] = max(0.0, p["shot_cd"] - dt)

        vx = (1 if inp.get("right") else 0) - (1 if inp.get("left") else 0)
        vy = (1 if inp.get("down") else 0) - (1 if inp.get("up") else 0)
        if vx and vy:
            vx *= 0.70710678
            vy *= 0.70710678
        sp = SPEED_FOCUS if inp.get("focus") else SPEED_NORMAL
        p["x"] = min(W - 14.0, max(14.0, p["x"] + vx * sp * dt))
        p["y"] = min(H - 14.0, max(72.0, p["y"] + vy * sp * dt))
        p["focused"] = bool(inp.get("focus"))

        if inp.get("bomb") and p["bombs"] > 0:
            self._bomb()

        if p["shot_cd"] <= 0.0:
            p["shot_cd"] = SHOT_CD
            self.enemy["hp"] -= SHOT_DMG
            if self.enemy["hp"] <= 0:
                self.enemy["hp"] = 0.0
                self.state = "won"
                return

        self._enemy_update(dt)
        self._move_bullets(dt)
        self._collide()

    # ------------------------------------------------------------------ 敌机
    def _enemy_update(self, dt):
        e = self.enemy
        e["x"] = W / 2.0 + math.sin(self.t * 0.55) * 130.0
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
                self._add(self.rng.uniform(14, W - 14), -8,
                          0.0, speed, "rain")
        elif kind == "spiral":
            a0 = self.t * 2.2
            for i in range(n):
                a = a0 + 2 * math.pi * i / n
                self._add(e["x"], e["y"], math.cos(a) * speed, math.sin(a) * speed, "spiral")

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
                continue                      # 命中的弹消失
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
        self.enemy["hp"] -= BOMB_DMG
        self.bomb_flash = 0.5
        if self.enemy["hp"] <= 0:
            self.enemy["hp"] = 0.0
            self.state = "won"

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
