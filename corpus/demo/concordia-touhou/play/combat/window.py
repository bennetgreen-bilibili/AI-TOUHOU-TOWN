# -*- coding: utf-8 -*-
"""combat/window.py —— 480×640 实时弹幕窗（pygame-ce）。

用法（由 combat/launch.py 调用，也可手动跑）：
    python -m combat.window spec.json out.json [--bot] [--seconds 30] [--shot frame.png]
窗口标题：幻想乡日常 · 弹幕；方向键/WASD 移动，Shift 低速，X 放符卡，Esc 暂停。
"""

import json
import os
import sys

from . import engine

W, H = engine.W, engine.H
FPS = 60.0
DT = 1.0 / FPS

C_BG_TOP = (10, 12, 30)
C_BG_BOT = (26, 20, 46)
C_STAR = (170, 175, 210)
C_ENEMY = (232, 110, 150)
C_BULLET = {
    "ring": (255, 120, 160),
    "aimed": (120, 210, 255),
    "rain": (255, 220, 120),
    "spiral": (180, 150, 255),
}
C_PLAYER = (240, 240, 255)
C_HITBOX = (255, 70, 90)
C_HUD = (230, 232, 245)
C_DIM = (130, 136, 160)
C_WARN = (255, 90, 110)


def _load_spec(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _font(size):
    for name in ("microsoftyahei", "simhei", "simsun", "consolas"):
        path = _match(name)
        if path:
            return _font_obj(path, size)
    return _font_obj(None, size)


def _match(name):
    try:
        import pygame
        return pygame.font.match_font(name)
    except Exception:
        return None


def _font_obj(path, size):
    import pygame
    try:
        return pygame.font.Font(path, size) if path else pygame.font.Font(None, size)
    except Exception:
        return pygame.font.Font(None, size)


def _gradient(surface):
    import pygame
    for y in range(H):
        k = y / float(H)
        color = (int(C_BG_TOP[0] * (1 - k) + C_BG_BOT[0] * k),
                 int(C_BG_TOP[1] * (1 - k) + C_BG_BOT[1] * k),
                 int(C_BG_TOP[2] * (1 - k) + C_BG_BOT[2] * k))
        pygame.draw.line(surface, color, (0, y), (W, y))


def _stars():
    import random
    rng = random.Random(20261208)
    return [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(0.6, 1.8)) for _ in range(70)]


def _draw(screen, battle, font, small, stars, paused):
    import pygame
    _gradient(screen)
    for x, y, r in stars:
        pygame.draw.circle(screen, C_STAR, (int(x), int(y)), int(r) if r > 1 else 1)

    e = battle.enemy
    pygame.draw.circle(screen, (60, 26, 52), (int(e["x"]), int(e["y"])), 30)
    pygame.draw.circle(screen, C_ENEMY, (int(e["x"]), int(e["y"])), 22, 2)
    name = e["name"] or "ENEMY"
    txt = small.render(name, True, C_HUD)
    screen.blit(txt, (int(e["x"]) - txt.get_width() // 2, int(e["y"]) - 52))

    frac = max(0.0, e["hp"] / e["hp_max"]) if e["hp_max"] else 0.0
    pygame.draw.rect(screen, (50, 50, 70), (40, 26, W - 80, 8), border_radius=3)
    pygame.draw.rect(screen, C_ENEMY, (40, 26, int((W - 80) * frac), 8), border_radius=3)
    label = battle.spec.get("nature_label")
    if label:
        s = small.render("【%s】难度 %d/5" % (label, int(battle.spec.get("difficulty", 2))),
                         True, C_DIM)
        screen.blit(s, (16, 48))

    for b in battle.bullets:
        color = C_BULLET.get(b["kind"], (255, 255, 255))
        pygame.draw.circle(screen, color, (int(b["x"]), int(b["y"])), max(2, int(b["r"])))
        pygame.draw.circle(screen, (255, 255, 255), (int(b["x"]), int(b["y"])), max(1, int(b["r"]) - 3))

    p = battle.player
    if p["invuln"] > 0 and int(p["invuln"] * 12) % 2 == 0:
        pass
    else:
        px, py = int(p["x"]), int(p["y"])
        pygame.draw.polygon(screen, C_PLAYER, [(px, py - 12), (px - 9, py + 8), (px + 9, py + 8)])
        pygame.draw.circle(screen, C_HITBOX, (px, py), 3)
    if battle.bomb_flash > 0:
        s = pygame.Surface((W, H))
        s.set_alpha(int(90 * min(1.0, battle.bomb_flash * 2)))
        s.fill((180, 200, 255))
        screen.blit(s, (0, 0))
    if battle.flash > 0:
        s = pygame.Surface((W, H))
        s.set_alpha(int(70 * min(1.0, battle.flash * 4)))
        s.fill((255, 60, 80))
        screen.blit(s, (0, 0))

    hud = "LIVES %d   BOMBS %d   GRAZE %d   TIME %.1f" % (
        p["lives"], p["bombs"], p["graze"], battle.t)
    screen.blit(small.render(hud, True, C_HUD), (16, H - 26))
    screen.blit(small.render("WASD/ARROWS move   Shift slow   X spell   Esc pause", True, C_DIM),
                (16, H - 48))

    if paused:
        s = pygame.Surface((W, H))
        s.set_alpha(150)
        s.fill((0, 0, 0))
        screen.blit(s, (0, 0))
        t = font.render("PAUSED", True, C_HUD)
        screen.blit(t, (W // 2 - t.get_width() // 2, H // 2 - 20))


def _result_overlay(screen, font, small, result):
    import pygame
    s = pygame.Surface((W, H))
    s.set_alpha(170)
    s.fill((0, 0, 0))
    screen.blit(s, (0, 0))
    if result["outcome"] == "won":
        head, color = "SPELL CARD CLEAR", (255, 220, 120)
    elif result["outcome"] == "lost":
        head, color = "DEFEATED", C_WARN
    else:
        head, color = "CLOSED", C_DIM
    t = font.render(head, True, color)
    screen.blit(t, (W // 2 - t.get_width() // 2, 250))
    lines = [
        "time %.1fs" % result["time"],
        "graze %d   hits %d" % (result["graze"], result["hits"]),
    ]
    for i, ln in enumerate(lines):
        tt = small.render(ln, True, C_HUD)
        screen.blit(tt, (W // 2 - tt.get_width() // 2, 300 + i * 26))


def main(argv):
    import pygame
    spec_path = argv[0]
    out_path = argv[1] if len(argv) > 1 else ""
    bot = "--bot" in argv
    shot = ""
    seconds = 40.0
    if "--shot" in argv:
        try:
            shot = argv[argv.index("--shot") + 1]
        except IndexError:
            shot = ""
    if "--seconds" in argv:
        try:
            seconds = float(argv[argv.index("--seconds") + 1])
        except (IndexError, ValueError):
            seconds = 40.0
    spec = _load_spec(spec_path)
    battle = engine.Battle(spec, seed=int(spec.get("seed", 17)))

    pygame.init()
    pygame.display.set_caption("幻想乡日常 · 弹幕")
    screen = pygame.display.set_mode((W, H))
    clock = pygame.time.Clock()
    font = _font(34)
    small = _font(16)
    stars = _stars()

    paused = False
    acc = 0.0
    end_timer = None
    frames = 0
    quit_now = False
    while not quit_now:
        dt = clock.tick(FPS) / 1000.0
        frames += 1
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                quit_now = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE and battle.state == "running":
                    paused = not paused
                elif ev.key == pygame.K_x and battle.state == "running" and not paused:
                    battle.update(0.0, {"bomb": True})
        if bot:
            inp = {}
        else:
            keys = pygame.key.get_pressed()
            inp = {
                "left": keys[pygame.K_LEFT] or keys[pygame.K_a],
                "right": keys[pygame.K_RIGHT] or keys[pygame.K_d],
                "up": keys[pygame.K_UP] or keys[pygame.K_w],
                "down": keys[pygame.K_DOWN] or keys[pygame.K_s],
                "focus": keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT],
            }
        if not paused and battle.state == "running":
            acc += dt
            guard = 0
            while acc >= DT and guard < 5:
                battle.update(DT, inp)
                acc -= DT
                guard += 1
        _draw(screen, battle, font, small, stars, paused)
        if battle.state != "running" and end_timer is None:
            end_timer = 1.4
        if end_timer is not None:
            end_timer -= dt
            _result_overlay(screen, font, small, battle.result())
            if shot and frames > 1:
                try:
                    pygame.image.save(screen, shot)
                    shot = ""
                except Exception:
                    pass
        pygame.display.flip()
        if end_timer is not None and end_timer <= 0:
            break
        if bot and battle.t > seconds:
            break

    result = battle.result()
    if result["outcome"] == "running":
        result["outcome"] = "closed"
    if out_path:
        try:
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    pygame.quit()
    return 0


def _main():
    if len(sys.argv) < 2:
        print("usage: window.py spec.json out.json [--bot]")
        return 2
    return main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(_main())
