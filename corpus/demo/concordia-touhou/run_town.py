# -*- coding: utf-8 -*-
"""东方小镇骨架：4 个角色 × 7 天 × 每天 3 个时段，GM 每天抛一个事件，地点可切换。

和 run_demo.py 的区别：
  1. 每个角色有「今日计划」——行为不再飘（plan 组件）；
  2. 每回合的输入是「地点 + 传闻 + 同一地点的旁人动作」——不再只有自己的记忆；
  3. 角色可以离场（动作里写「（前往：地点名）」），地点来自库里的 92 个地点；
  4. 行为模型用本地消融模型（默认 qwen35-08b-abliterated）。

跑法：
  python run_town.py --model qwen35-08b-abliterated:latest --days 7 --ticks 3
  python run_town.py --model qwen3.5:4b --days 2 --show-prompt   # 对比
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import re
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "..", "data"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "scripts")))

import m10_embed  # noqa: E402
import ollama_lm  # noqa: E402
import touhou_context as TC  # noqa: E402
from concordia.agents import entity_agent_with_logging  # noqa: E402
from concordia.components.agent import (concat_act_component, memory as memory_component,
                                        observation)  # noqa: E402
from concordia.associative_memory import basic_associative_memory  # noqa: E402
from concordia.typing import entity as entity_lib  # noqa: E402


def embed(text: str):
    """bge-m3 向量（Concordia 只要 Callable[[str], np.ndarray]）。"""
    import numpy as np
    v = m10_embed.get_embeddings([text])[0]
    return (v / (float(np.linalg.norm(v)) + 1e-9)).astype(np.float32)

CAST = [
    ("博丽灵梦", "博丽神社"),
    ("雾雨魔理沙", "魔法森林"),
    ("十六夜咲夜", "红魔馆"),
    ("东风谷早苗", "守矢神社"),
]
TICKS = ["上午", "午后", "夜晚"]

PLACES = []
_LOC_CON = sqlite3.connect(os.path.join(DATA, "touhou.db"), check_same_thread=False)
try:
    PLACES = [r[0] for r in _LOC_CON.execute("SELECT name FROM locations")]
except Exception:
    pass
_LOC_CON.close()


class TownContext(TC.TouhouContext):
    """档案 + 计划 + 当前场景 + 最近见闻。"""

    def __init__(self, name, place, at_work=20.0, recent=5):
        super().__init__(name=name, at_work=at_work, place=place)
        self.plan = ""
        self.scene = ""
        self.recent = collections.deque(maxlen=recent)
        self.rumor = ""

    @property
    def place(self) -> str:
        return self._place

    @place.setter
    def place(self, v: str) -> None:
        self._place = v

    def set_plan(self, plan: str) -> None:
        self.plan = plan

    def set_scene(self, place: str, scene: str, rumor: str) -> None:
        self.place = place
        self.scene = scene
        self.rumor = rumor

    def push(self, text: str) -> None:
        self.recent.append(text)

    def _make_pre_act_value(self) -> str:
        parts = [self._card(), f"你此刻在{self.place}。"]
        if self.plan:
            parts.append("你今天原本的打算：\n" + self.plan)
        facts = self._facts()
        if facts:
            parts.append("你记得的关于自己的事：\n" + facts)
        if self.rumor:
            parts.append("今天镇上的传闻：\n" + self.rumor)
        if self.recent:
            parts.append("刚才发生的事：\n" + "\n".join(f"- {x}" for x in self.recent))
        if self.scene:
            parts.append("此刻眼前：\n" + self.scene)
        sem = self._sem()
        if sem:
            parts.append("由此想到的相关记录：\n" + sem)
        return "\n\n".join(p for p in parts if p)


def build_agents(lm, at_work: float):
    agents, ctxs = {}, {}
    for name, place in CAST:
        ctx = TownContext(name, place, at_work=at_work)
        bank = basic_associative_memory.AssociativeMemoryBank(sentence_embedder=embed)
        comps = {
            "见闻": observation.LastNObservations(
                history_length=6, memory_component_key="记忆"),
            "记忆": memory_component.AssociativeMemory(memory_bank=bank),
            "写入记忆": observation.ObservationToMemory(
                memory_component_key="记忆"),
            "场景": ctx,
        }
        act = concat_act_component.ConcatActComponent(
            model=lm, component_order=["场景"], prefix_entity_name=False)
        agent = entity_agent_with_logging.EntityAgentWithLogging(
            agent_name=name, act_component=act, context_components=comps)
        agents[name], ctxs[name] = agent, ctx
    return agents, ctxs


def make_plan(lm, name: str, ctx: TownContext, day: int) -> str:
    prompt = (f"你是东方 Project 的{name}，现在是幻想乡的第 {day} 天早上。\n"
              f"你今天待的地方大概率是{ctx.place}。可选地点："
              + "、".join(PLACES[:40]) + "。\n"
              "请用两行写你今天打算做的两件事，每行不超过 16 字，只写动作，不要解释、不要编号。")
    text = lm.sample_text(prompt, max_tokens=60, temperature=0.8)
    text = re.split(r"</think>|<\|im_end\|>", text)[0]
    lines = [x.strip(" -·*1.2、") for x in text.splitlines() if x.strip()]
    return "\n".join(lines[:2])[:120]


GM_CALL = ("你是幻想乡的旁白。请用一句话（不超过 30 字）写今天发生的一件小事，"
           "可以发生在以下地点之一：{places}。只输出这句话。")


def gm_event(lm, day: int) -> str:
    rnd = random.Random(day * 7 + 1)
    places = "、".join(rnd.sample(PLACES, 6) or ["博丽神社"])
    text = lm.sample_text(GM_CALL.format(places=places), max_tokens=60, temperature=0.9)
    text = re.split(r"</think>|<\|im_end\|>", text)[0]
    return (text or "").strip().splitlines()[0][:80] if text else ""


GO_RE = re.compile(r"[（(]前往[：:]\s*([^）)]+)[）)]")
LOC_NAMES = []
try:
    _c = sqlite3.connect(os.path.join(DATA, "touhou.db"), check_same_thread=False)
    LOC_NAMES = [r[0] for r in _c.execute("SELECT name FROM locations ORDER BY length(name)")]
    _c.close()
except Exception:
    pass


def short_place(p: str) -> str:
    p = (p or "").strip()
    for sep in ("（", "(", " ", "<"):
        p = p.split(sep)[0]
    return p.strip()


def canon_place(p: str) -> str:
    sp = short_place(p)
    if not sp:
        return ""
    for name in LOC_NAMES:
        if name == sp:
            return name
    cands = [n for n in LOC_NAMES if sp in n or n in sp]
    if cands:
        return min(cands, key=len)        # 「红魔馆」优先于「红魔馆大图书馆（…）」
    return sp
JUNK_RE = re.compile(r"(</?think>|<\|im_end\|>|<\|endoftext\|>|^\s*[*#>\-]+)")


def clean_action(text: str, name: str = "") -> str:
    t = (text or "").strip()
    t = re.split(r"</think>|<\|im_end\|>", t)[0]
    t = JUNK_RE.sub("", t).strip()
    t = t.replace("\n", " ")
    t = re.sub(r"\s{2,}", " ", t)
    if name:
        t = re.sub(rf"^\s*{re.escape(name)}\s*[：:]\s*", "", t)
        t = re.sub(rf"^(我是|我叫)?\s*{re.escape(name)}\s*[，,]?\s*", "", t)
    return t[:160]


def move_to(text: str, current: str) -> str:
    m = GO_RE.search(text)
    if not m:
        return current
    want = canon_place(m.group(1))
    return want or current


def run(args):
    lm = ollama_lm.OllamaLanguageModel(model=args.model, num_ctx=8192, temp_floor=args.temp)
    agents, ctxs = build_agents(lm, at_work=args.at_work)
    spec = entity_lib.ActionSpec(
        call_to_action=("现在轮到{name}行动。用一句话写{name}此刻的动作或台词，20~40字，"
                        "只写自己，不要替别人说话。如果要离开这里，在句末加「（前往：地点名）」。"),
        output_type=entity_lib.OutputType.FREE)
    lines = [f"# 东方小镇｜模型 {args.model}｜{len(CAST)} 角色 × {args.days} 天 × {args.ticks} 时段"]
    t0 = time.time()
    for day in range(1, args.days + 1):
        rumor = gm_event(lm, day)
        lines.append(f"\n===== 第 {day} 天 =====")
        if rumor:
            lines.append(f"[传闻] {rumor}")
        plans = {}
        for name, _ in CAST:
            plans[name] = make_plan(lm, name, ctxs[name], day)
            ctxs[name].set_plan(plans[name])
            ctxs[name].push(f"今天早上你写下计划：{plans[name]}")
        for tick in range(args.ticks):
            phase = TICKS[tick % len(TICKS)]
            # 每个时段：先看谁在哪儿，再依次行动
            place_log: dict[str, list[str]] = {}
            for name, _ in CAST:
                here = place_log.get(ctxs[name].place, [])
                ctxs[name].set_scene(ctxs[name].place,
                                     ("在场的人：" + "、".join(here)) if here else "这里暂时只有你一个人。",
                                     rumor)
                ctxs[name].push(f"[第{day}天 {phase}] 你在{ctxs[name].place}。")
                action = clean_action(agents[name].act(spec), name)
                new_place = move_to(action, ctxs[name].place)
                disp = GO_RE.sub("", action).strip()
                ctxs[name].scene = disp
                if new_place != ctxs[name].place:
                    moved = f"（{ctxs[name].place} → {new_place}）"
                else:
                    moved = ""
                ctxs[name].place = new_place
                show_place = short_place(ctxs[name].place).split(" ")[0]
                lines.append(f"[第{day}天 {phase}·{show_place}] {name}：{disp}{moved}")
                place_log.setdefault(ctxs[name].place, []).append(name)
                for o, _ in CAST:
                    if o != name and ctxs[o].place == ctxs[name].place:
                        ctxs[o].push(f"{name}：{disp}")
                print(lines[-1], flush=True)
            print("", flush=True)
        for name, _ in CAST:
            ctxs[name].set_plan("")
    lines.append(f"\n[完成] {lm.calls} 次调用 / {lm.total_secs:.1f} s / "
                 f"{(time.time() - t0):.1f} s 总耗时")
    out = args.out or os.path.join(HERE, f"town-{args.days}d.log")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n" + lines[-1], flush=True)
    if args.json:
        meta = {"model": args.model, "calls": lm.calls, "secs": round(lm.total_secs, 1),
                "in_tok": lm.prompt_tokens, "out_tok": lm.output_tokens,
                "days": args.days, "agents": [c[0] for c in CAST]}
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        print("meta ->", args.json)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="qwen35-08b-abliterated:latest")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--ticks", type=int, default=3)
    p.add_argument("--at-work", type=float, default=20.0)
    p.add_argument("--out", default="")
    p.add_argument("--json", default="")
    p.add_argument("--temp", type=float, default=0.9)
    args = p.parse_args()
    run(args)


if __name__ == "__main__":
    main()
