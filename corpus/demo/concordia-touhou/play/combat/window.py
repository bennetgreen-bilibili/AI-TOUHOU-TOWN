# -*- coding: utf-8 -*-
"""combat/window.py —— 480×640 复古东方像素风实时弹幕窗（pygame-ce）。

视觉升级要点：
- 按支线地点自动切换像素风滚动背景（博丽神社 / 红魔馆 / 雾之湖），平滑纵向卷轴；
- 敌机背后叠加旋转像素魔法阵贴图（进入符卡阶段放大加速），角色专属像素精灵；
- 自机像素精灵 + 旋转聚焦光环 + 鲜红核心判定点 + 红白御札/金色聚焦灵弹贴图；
- 6 类东方弹幕像素贴图（绯红玉弹、冰蓝冰锥、金色星弹、紫光弹、蝶星弹、翠玉弹）；
- 敌机符卡宣言与自机符卡解放时滑入半透明横幅 + 放大角色像素切入（cut-in）。
"""

import json
import math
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
C_SPELL = (255, 210, 100)
C_BULLET = {
    "ring": (255, 120, 160),
    "aimed": (120, 210, 255),
    "rain": (255, 220, 120),
    "spiral": (180, 150, 255),
    "flower": (255, 150, 210),
    "burst": (130, 245, 195),
}
C_PLAYER = (240, 240, 255)
C_HITBOX = (255, 70, 90)
C_HUD = (235, 238, 248)
C_DIM = (155, 162, 188)
C_WARN = (255, 90, 110)

SPRITE_MAP = {
    "博丽灵梦": "sprite_reimu.png",
    "雾雨魔理沙": "sprite_marisa.png",
    "十六夜咲夜": "sprite_sakuya.png",
    "东风谷早苗": "sprite_sanae.png",
    "魂魄妖梦": "sprite_youmu.png",
    "琪露诺": "sprite_cirno.png",
    "蕾米莉亚·斯卡蕾特": "sprite_remilia.png",
    "芙兰朵露·斯卡蕾特": "sprite_flandre.png",
}


def _asset_dir():
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    if os.path.isdir(here):
        return here
    base = getattr(sys, "_MEIPASS", "")
    if base:
        p = os.path.join(base, "combat", "assets")
        if os.path.isdir(p):
            return p
    return here


def _load_img(name, alpha=True):
    import pygame
    path = os.path.join(_asset_dir(), name)
    if not os.path.exists(path):
        return None
    try:
        surf = pygame.image.load(path)
        return surf.convert_alpha() if alpha else surf.convert()
    except Exception:
        return None


def _pick_bg_name(place):
    place = str(place or "")
    if any(k in place for k in ("红魔馆", "地灵殿", "旧都", "魔界")):
        return "bg_mansion.png"
    if any(k in place for k in ("湖", "山", "林", "川", "河", "泉", "永远亭")):
        return "bg_lake.png"
    return "bg_shrine.png"


def _load_manifest():
    path = os.path.join(_asset_dir(), "manifest.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _load_assets(spec):
    import pygame
    mf = _load_manifest()
    smap = dict(SPRITE_MAP)
    smap.update(mf.get("sprites") or {})

    bg = _load_img(_pick_bg_name(spec.get("place")), alpha=False)
    if bg is not None and bg.get_size() != (W, H):
        bg = pygame.transform.smoothscale(bg, (W, H))

    mc = _load_img("magic_circle.png", alpha=True)
    bullets = {}
    for kind in engine.KINDS:
        img = _load_img("bullet_%s.png" % kind, alpha=True)
        if img is not None:
            bullets[kind] = img

    pfast = _load_img("pbullet_fast.png", alpha=True)
    pfocus = _load_img("pbullet_focus.png", alpha=True)

    player_name = spec.get("player") or "博丽灵梦"
    enemy_name = spec.get("enemy") or ""
    p_sprite = _load_img(smap.get(player_name, "sprite_reimu.png"), alpha=True)
    e_sprite = _load_img(smap.get(enemy_name, "sprite_generic.png"), alpha=True)
    e_cutin = _load_img("cutin_" + smap.get(enemy_name, "").replace("sprite_", ""), alpha=True)
    p_cutin = _load_img("cutin_" + smap.get(player_name, "").replace("sprite_", ""), alpha=True)

    return {
        "bg": bg,
        "magic_circle": mc,
        "bullets": bullets,
        "pfast": pfast,
        "pfocus": pfocus,
        "player": p_sprite,
        "enemy": e_sprite,
        "e_cutin": e_cutin,
        "p_cutin": p_cutin,
    }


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


def _fallback_bg():
    import pygame
    import random
    surf = pygame.Surface((W, H))
    for y in range(H):
        k = y / float(H)
        color = (int(C_BG_TOP[0] * (1 - k) + C_BG_BOT[0] * k),
                 int(C_BG_TOP[1] * (1 - k) + C_BG_BOT[1] * k),
                 int(C_BG_TOP[2] * (1 - k) + C_BG_BOT[2] * k))
        pygame.draw.line(surf, color, (0, y), (W, y))
    rng = random.Random(20261208)
    for _ in range(70):
        pygame.draw.circle(surf, C_STAR, (int(rng.uniform(0, W)), int(rng.uniform(0, H))), 1)
    return surf


def _draw_magic_circle_vec(screen, cx, cy, r, t, color):
    import pygame
    pygame.draw.circle(screen, color, (cx, cy), r, 1)
    pts = []
    for i in range(6):
        a = t * 1.4 + i * math.pi / 3.0
        pts.append((int(cx + math.cos(a) * r), int(cy + math.sin(a) * r)))
    pygame.draw.polygon(screen, color, [pts[0], pts[2], pts[4]], 1)
    pygame.draw.polygon(screen, color, [pts[1], pts[3], pts[5]], 1)


def _draw(screen, battle, font, small, assets, fallback_bg, paused):
    import pygame
    bg = assets["bg"]
    if bg is not None:
        scroll_y = int((battle.t * 36.0) % H)
        screen.blit(bg, (0, scroll_y - H))
        screen.blit(bg, (0, scroll_y))
    else:
        screen.blit(fallback_bg, (0, 0))

    e = battle.enemy
    ex, ey = int(e["x"]), int(e["y"])

    # 敌机旋转像素魔法阵
    mc = assets["magic_circle"]
    if mc is not None:
        angle = -(battle.t * (68.0 if e["spell_active"] else 38.0)) % 360
        scale = 1.08 if e["spell_active"] else 0.78
        rot = pygame.transform.rotozoom(mc, angle, scale)
        rect = rot.get_rect(center=(ex, ey))
        screen.blit(rot, rect, special_flags=pygame.BLEND_RGB_ADD)
    else:
        ring_col = (190, 140, 75) if e["spell_active"] else (110, 62, 115)
        _draw_magic_circle_vec(screen, ex, ey, 36 if e["spell_active"] else 30, battle.t, ring_col)

    # 敌机像素精灵 + 受击闪白
    edge_col = C_SPELL if e["spell_active"] else C_ENEMY
    e_spr = assets["enemy"]
    if e_spr is not None:
        bob = int(math.sin(battle.t * 4.2) * 3.0)
        rect = e_spr.get_rect(center=(ex, ey + bob))
        screen.blit(e_spr, rect)
        if e["hit_flash"] > 0:
            flash_s = pygame.Surface(e_spr.get_size(), pygame.SRCALPHA)
            flash_s.fill((255, 255, 255, 110))
            screen.blit(flash_s, rect, special_flags=pygame.BLEND_RGB_ADD)
    else:
        body_col = (255, 245, 250) if e["hit_flash"] > 0 else (68, 30, 58)
        pygame.draw.circle(screen, body_col, (ex, ey), 22)
        pygame.draw.circle(screen, edge_col, (ex, ey), 22, 2)

    name = e["name"] or "ENEMY"
    txt = small.render(name, True, C_HUD)
    screen.blit(txt, (ex - txt.get_width() // 2, ey + 30))

    # 血条 + 符卡阶段刻度线
    frac = max(0.0, e["hp"] / e["hp_max"]) if e["hp_max"] else 0.0
    bar_x, bar_y, bar_w, bar_h = 40, 18, W - 80, 10
    pygame.draw.rect(screen, (20, 20, 35), (bar_x - 2, bar_y - 2, bar_w + 4, bar_h + 4), border_radius=4)
    pygame.draw.rect(screen, (55, 55, 78), (bar_x, bar_y, bar_w, bar_h), border_radius=3)
    pygame.draw.rect(screen, edge_col, (bar_x, bar_y, int(bar_w * frac), bar_h), border_radius=3)
    if e["hp_max"] >= 30:
        mark_x = bar_x + int(bar_w * engine.SPELL_HP_RATIO)
        pygame.draw.line(screen, (255, 255, 255), (mark_x, bar_y - 2), (mark_x, bar_y + bar_h + 2), 1)

    label = battle.spec.get("nature_label")
    if label:
        s = small.render("【%s】难度 %d/5" % (label, int(battle.spec.get("difficulty", 2))), True, C_HUD)
        screen.blit(s, (16, 36))
    if e["spell_active"]:
        sp_txt = small.render("★ " + (e["spell_name"] or "终符"), True, C_SPELL)
        screen.blit(sp_txt, (W - sp_txt.get_width() - 16, 36))

    # 玩家子弹贴图
    pfast, pfocus = assets["pfast"], assets["pfocus"]
    for pb in battle.pbullets:
        px, py = int(pb["x"]), int(pb["y"])
        img = pfocus if pb.get("focused") else pfast
        if img is not None:
            screen.blit(img, img.get_rect(center=(px, py)))
        else:
            pygame.draw.circle(screen, (255, 235, 150) if pb.get("focused") else (130, 230, 255), (px, py), 3)

    # 敌方弹幕像素贴图
    bimgs = assets["bullets"]
    for b in battle.bullets:
        bx, by = int(b["x"]), int(b["y"])
        img = bimgs.get(b["kind"])
        if img is not None:
            screen.blit(img, img.get_rect(center=(bx, by)))
        else:
            color = C_BULLET.get(b["kind"], (255, 255, 255))
            br = max(2, int(b["r"]))
            pygame.draw.circle(screen, color, (bx, by), br)
            pygame.draw.circle(screen, (255, 255, 255), (bx, by), max(1, br - 3))

    # 自机像素精灵 + 低速聚焦光环与判定点
    p = battle.player
    if not (p["invuln"] > 0 and int(p["invuln"] * 12) % 2 == 0):
        px, py = int(p["x"]), int(p["y"])
        if p["focused"]:
            _draw_magic_circle_vec(screen, px, py, 24, -battle.t * 1.8, (255, 225, 145))
        p_spr = assets["player"]
        if p_spr is not None:
            screen.blit(p_spr, p_spr.get_rect(center=(px, py)))
        else:
            pygame.draw.polygon(screen, C_PLAYER, [(px, py - 12), (px - 9, py + 8), (px + 9, py + 8)])
        if p["focused"]:
            pygame.draw.circle(screen, (255, 255, 255), (px, py), 4)
            pygame.draw.circle(screen, C_HITBOX, (px, py), 3)

    # 底部敌机 X 轴游标
    pygame.draw.polygon(screen, edge_col, [(ex, H - 56), (ex - 6, H - 48), (ex + 6, H - 48)])

    # 敌机符卡宣言横幅 + 右侧立绘切入（cut-in）
    if battle.spell_banner_t > 0:
        alpha = int(205 * min(1.0, battle.spell_banner_t))
        bar_s = pygame.Surface((W, 56))
        bar_s.set_alpha(alpha)
        bar_s.fill((88, 16, 40))
        screen.blit(bar_s, (0, 144))
        pygame.draw.line(screen, C_SPELL, (0, 144), (W, 144), 2)
        pygame.draw.line(screen, C_SPELL, (0, 200), (W, 200), 2)
        if assets["e_cutin"] is not None:
            slide = int((1.0 - min(1.0, (2.4 - battle.spell_banner_t) * 3.5)) * 100)
            cut = assets["e_cutin"].copy()
            cut.set_alpha(min(230, alpha))
            screen.blit(cut, (W - cut.get_width() - 8 + slide, 108))
        elif assets["enemy"] is not None:
            slide = int((1.0 - min(1.0, (2.4 - battle.spell_banner_t) * 3.5)) * 80)
            bx, by = W - 52 + slide, 172
            pygame.draw.circle(screen, (52, 14, 30), (bx, by), 28)
            pygame.draw.circle(screen, C_SPELL, (bx, by), 28, 2)
            screen.blit(assets["enemy"], assets["enemy"].get_rect(center=(bx, by)))
        t1 = small.render("SPELL CARD", True, (255, 180, 195))
        t2 = small.render(battle.spell_banner_text, True, C_SPELL)
        screen.blit(t1, (22, 150))
        screen.blit(t2, (22, 172))

    # 自机符卡解放横幅 + 左侧切入
    if battle.player_banner_t > 0:
        alpha = int(195 * min(1.0, battle.player_banner_t))
        bar_s = pygame.Surface((W, 46))
        bar_s.set_alpha(alpha)
        bar_s.fill((22, 48, 102))
        screen.blit(bar_s, (0, H - 156))
        if assets["p_cutin"] is not None:
            cut = assets["p_cutin"].copy()
            cut.set_alpha(min(220, alpha))
            screen.blit(cut, (10, H - 205))
        elif assets["player"] is not None:
            bx, by = 42, H - 133
            pygame.draw.circle(screen, (16, 36, 78), (bx, by), 24)
            pygame.draw.circle(screen, (160, 225, 255), (bx, by), 24, 2)
            screen.blit(assets["player"], assets["player"].get_rect(center=(bx, by)))
        t2 = small.render("符卡解放 · " + battle.player_banner_text, True, (185, 240, 255))
        screen.blit(t2, (82, H - 142))

    if battle.bomb_flash > 0:
        s = pygame.Surface((W, H))
        s.set_alpha(int(95 * min(1.0, battle.bomb_flash * 2)))
        s.fill((180, 210, 255))
        screen.blit(s, (0, 0))
    if battle.flash > 0:
        s = pygame.Surface((W, H))
        s.set_alpha(int(75 * min(1.0, battle.flash * 4)))
        s.fill((255, 60, 80))
        screen.blit(s, (0, 0))

    # 底部半透明 HUD 底栏，保证在亮色背景上文字始终清晰
    hud_bg = pygame.Surface((W, 48))
    hud_bg.set_alpha(145)
    hud_bg.fill((8, 10, 20))
    screen.blit(hud_bg, (0, H - 48))
    hud = "LIVES %d   BOMBS %d   GRAZE %d   TIME %.1f" % (
        p["lives"], p["bombs"], p["graze"], battle.t)
    screen.blit(small.render(hud, True, C_HUD), (16, H - 24))
    screen.blit(small.render("WASD/方向键 移动   Shift 低速聚焦   X 符卡   Esc 暂停", True, C_DIM),
                (16, H - 44))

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
    s.set_alpha(175)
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
    init_w, init_h = (W, H) if bot else (int(W * 1.25), int(H * 1.25))
    flags = 0 if bot else pygame.RESIZABLE
    screen = pygame.display.set_mode((init_w, init_h), flags)
    canvas = pygame.Surface((W, H))
    clock = pygame.time.Clock()
    font = _font(34)
    small = _font(16)
    assets = _load_assets(spec)
    fallback_bg = _fallback_bg()

    paused = False
    acc = 0.0
    end_timer = None
    frames = 0
    quit_now = False
    dragging = False
    drag_dx, drag_dy = 0.0, 0.0
    while not quit_now:
        dt = clock.tick(FPS) / 1000.0
        frames += 1
        sw, sh = screen.get_size()
        scale = min(sw / float(W), sh / float(H)) if (sw and sh) else 1.0
        scale = max(0.25, scale)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                quit_now = True
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE and battle.state == "running":
                    paused = not paused
                elif ev.key == pygame.K_x and battle.state == "running" and not paused:
                    battle.update(0.0, {"bomb": True})
            elif ev.type == pygame.MOUSEBUTTONDOWN and not bot:
                if ev.button == 1:
                    dragging = True
                elif ev.button == 2 and battle.state == "running" and not paused:
                    battle.update(0.0, {"bomb": True})
            elif ev.type == pygame.MOUSEBUTTONUP and not bot:
                if ev.button == 1:
                    dragging = False
            elif ev.type == pygame.MOUSEMOTION and dragging and not bot:
                drag_dx += ev.rel[0] / scale
                drag_dy += ev.rel[1] / scale
        if bot:
            inp = {}
        else:
            keys = pygame.key.get_pressed()
            mbtns = pygame.mouse.get_pressed()
            inp = {
                "left": keys[pygame.K_LEFT] or keys[pygame.K_a],
                "right": keys[pygame.K_RIGHT] or keys[pygame.K_d],
                "up": keys[pygame.K_UP] or keys[pygame.K_w],
                "down": keys[pygame.K_DOWN] or keys[pygame.K_s],
                "focus": keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] or mbtns[2],
            }
        if not paused and battle.state == "running":
            acc += dt
            guard = 0
            while acc >= DT and guard < 5:
                step_inp = dict(inp)
                if drag_dx or drag_dy:
                    step_inp["dx"] = drag_dx
                    step_inp["dy"] = drag_dy
                    drag_dx, drag_dy = 0.0, 0.0
                battle.update(DT, step_inp)
                acc -= DT
                guard += 1
        _draw(canvas, battle, font, small, assets, fallback_bg, paused)
        if battle.state != "running" and end_timer is None:
            end_timer = 1.4
        if end_timer is not None:
            end_timer -= dt
            _result_overlay(canvas, font, small, battle.result())
            if shot and frames > 1:
                try:
                    pygame.image.save(canvas, shot)
                    shot = ""
                except Exception:
                    pass
        if (sw, sh) == (W, H):
            screen.blit(canvas, (0, 0))
        else:
            screen.fill((6, 7, 14))
            tw, th = int(W * scale), int(H * scale)
            scaled = pygame.transform.smoothscale(canvas, (tw, th))
            screen.blit(scaled, ((sw - tw) // 2, (sh - th) // 2))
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
