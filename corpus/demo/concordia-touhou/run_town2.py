# -*- coding: utf-8 -*-
"""东方小镇骨架 v2：计划 + GM + 地点 + 同场对话 + 上下文压缩 + 审查兜底。

相比 v1（run_town.py 首次版）多三样：
  1. **同场对话**：同一地点的角色会真的来回说几轮（不是各写一句就完）；
  2. **上下文压缩**：用 Concordia 自带的 QuestionOfRecentMemories 把「记忆」
     压成一句概括再进 prompt，而不是把见闻原样堆进去；
  3. **审查兜底**：行为默认用标准模型，输出被拒（或明显跑偏）时自动换消融模型重试，
     平时不碰消融版。

跑法：
  python run_town2.py --days 7 --ticks 3
  python run_town2.py --model qwen3.5:9b --fallback ""     # 不用兜底，纯标准模型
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
from concordia.associative_memory import basic_associative_memory  # noqa: E402
from concordia.components.agent import (all_similar_memories, concat_act_component,
                                        memory as memory_component, observation,
                                        question_of_recent_memories)  # noqa: E402
from concordia.typing import entity as entity_lib  # noqa: E402

CAST = [
    ("博丽灵梦", "博丽神社"),
    ("雾雨魔理沙", "魔法森林"),
    ("十六夜咲夜", "红魔馆"),
    ("东风谷早苗", "守矢神社"),
]
TICKS = ["上午", "午后", "夜晚"]
REFUSAL = re.compile(r"我不能|无法(提供|协助|满足)|作为(一个)?\s*AI|抱歉[，,]?\s*我|不适合|违规|不恰当")

_db = sqlite3.connect(os.path.join(DATA, "touhou.db"), check_same_thread=False)
LOC_NAMES = [r[0] for r in _db.execute("SELECT name FROM locations ORDER BY length(name) DESC")]
_db.close()


def embed(text: str):
    import numpy as np
    v = m10_embed.get_embeddings([text])[0]
    return (v / (float(np.linalg.norm(v)) + 1e-9)).astype(np.float32)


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
    return min(cands, key=len) if cands else ""


class FallbackLM(ollama_lm.OllamaLanguageModel):
    """标准模型先上；被拒（或明显跑飞）时才请消融模型重来一次。"""

    def __init__(self, model: str, fallback_model: str = "", **kw):
        super().__init__(model=model, **kw)
        self._fb = (ollama_lm.OllamaLanguageModel(model=fallback_model, num_ctx=8192)
                    if fallback_model else None)
        self.fallbacks = 0

    def sample_text(self, prompt: str, **kw) -> str:
        out = super().sample_text(prompt, **kw)
        if self._fb is not None and REFUSAL.search(out or ""):
            self.fallbacks += 1
            alt = self._fb.sample_text(prompt, **kw)
            if alt and not REFUSAL.search(alt):
                return alt
        return out


NOISE = re.compile(r"虚构|没有(关于)?|无法(概括|提供)|作为\s*AI|请提供更多|不存在的个体|截至当前")


class CompressedMemory(question_of_recent_memories.QuestionOfRecentMemories):
    """Concordia 自带的「问记忆」压缩，外加两道过滤：
    记忆还是空的时候它会瞎聊（「这是虚构角色」），这类回答直接丢掉；
    太短、没信息的也丢掉，省下的 prompt 才是净收益。"""

    def _make_pre_act_value(self) -> str:
        out = super()._make_pre_act_value() or ""
        out = re.sub(r"^\s*(概括|Answer)[：:]\s*", "", out).strip()
        if not out or NOISE.search(out) or len(out) < 6:
            return ""
        return out


class TownContext(TC.TouhouContext):
    def __init__(self, name, place, at_work=20.0, recent=6):
        super().__init__(name=name, at_work=at_work, place=place)
        self.plan = ""
        self.scene = ""
        self.rumor = ""
        self.recap = ""
        self.recent = collections.deque(maxlen=recent)

    @property
    def place(self) -> str:
        return self._place

    @place.setter
    def place(self, v: str) -> None:
        self._place = v

    def set_plan(self, plan: str) -> None:
        self.plan = plan

    def set_scene(self, place: str, scene: str, rumor: str) -> None:
        self.place, self.scene, self.rumor = place, scene, rumor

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
        if self.recap:
            parts.append("前情提要：\n" + self.recap)
        if self.recent:
            parts.append("刚才发生的事：\n" + "\n".join(f"- {x}" for x in self.recent))
        if self.scene:
            parts.append("此刻眼前：\n" + self.scene)
        sem = self._sem()
        if sem:
            parts.append("由此想到的相关记录：\n" + sem)
        return "\n\n".join(p for p in parts if p)


def build_agents(lm, at_work: float, compress: str = "recap"):
    agents, ctxs = {}, {}
    recent = 4 if compress == "recap" else 8
    for name, place in CAST:
        ctx = TownContext(name, place, at_work=at_work, recent=recent)
        bank = basic_associative_memory.AssociativeMemoryBank(sentence_embedder=embed)
        comps = {
            "记忆": memory_component.AssociativeMemory(memory_bank=bank),
            "写入记忆": observation.ObservationToMemory(memory_component_key="记忆"),
            "见闻": observation.LastNObservations(history_length=4,
                                                 memory_component_key="记忆"),
            "场景": ctx,
        }
        if compress == "qa":
            comps["经过"] = CompressedMemory(
                model=lm, pre_act_label="刚才的经过",
                question="最近发生了哪些具体的人和事？用一两句写最有用的。",
                answer_prefix="", add_to_memory=False,
                memory_component_key="记忆", num_memories_to_retrieve=15,
                terminators=("\n",))
        act = concat_act_component.ConcatActComponent(
            model=lm, component_order=["场景", "见闻"] + (["经过"] if compress == "qa" else []),
            prefix_entity_name=False)
        agents[name] = entity_agent_with_logging.EntityAgentWithLogging(
            agent_name=name, act_component=act, context_components=comps)
        ctxs[name] = ctx
    return agents, ctxs


def make_plan(lm, name: str, ctx: TownContext, day: int) -> str:
    prompt = (f"你是东方 Project 的{name}，现在是幻想乡的第 {day} 天早上，你在{ctx.place}。\n"
              "请用两行写你今天打算做的两件事，每行不超过 16 字，只写动作，不要解释、不要编号。")
    text = lm.sample_text(prompt, max_tokens=60, temperature=0.8)
    text = re.split(r"</think>|<\|im_end\|>", text)[0]
    lines = [x.strip(" -·*1.2、") for x in text.splitlines() if x.strip()]
    return "\n".join(lines[:2])[:120]


GM_CALL = ("你是幻想乡的旁白。请用一句话（不超过 30 字）写今天发生的一件小事，"
           "可以发生在以下地点之一：{places}。只输出这句话。")


def gm_event(lm, day: int) -> str:
    rnd = random.Random(day * 7 + 1)
    text = lm.sample_text(GM_CALL.format(places="、".join(rnd.sample(LOC_NAMES, 6))),
                          max_tokens=60, temperature=0.9)
    text = re.split(r"</think>|<\|im_end\|>", text)[0]
    return (text or "").strip().splitlines()[0][:80] if text else ""


GO_RE = re.compile(r"[（(]前往[：:]\s*([^）)]+)[）)]")
JUNK_RE = re.compile(r"(</?think>|<\|im_end\|>|<\|endoftext\|>|^\s*[*#>\-]+)")


LEAD_META = re.compile(r"^\s*[（(][^）)]{0,40}[）)]\s*")
HONOR = re.compile(r"(博丽灵梦|灵梦|雾雨魔理沙|魔理沙|十六夜咲夜|咲夜|东风谷早苗|早苗)"
                   r"(老师|学姐|学妹|前辈|小姐|大人|酱|君|姐|哥|桑|san|sama|妹妹|弟弟)")


def clean_action(text: str, name: str = "") -> str:
    t = re.split(r"</think>|<\|im_end\|>", (text or "").strip())[0]
    t = JUNK_RE.sub("", t).strip().replace("\n", " ")
    t = re.sub(r"\s{2,}", " ", t)
    t = HONOR.sub(lambda m: m.group(1), t)
    t = LEAD_META.sub("", t)
    if name:
        t = re.sub(rf"^\s*{re.escape(name)}\s*[：:]\s*", "", t)
        t = re.sub(rf"^(我是|我叫)\s*{re.escape(name)}\s*[，,]?\s*", "", t)
    return t[:160]


def move_to(text: str, current: str) -> str:
    m = GO_RE.search(text)
    return (canon_place(m.group(1)) or current) if m else current


FIND_RE = re.compile(r"[（(]去找[：:]\s*([^）)]+)[）)]")


def find_target(text: str, ctxs: dict, me: str) -> str:
    m = FIND_RE.search(text)
    if not m:
        return ""
    tgt = m.group(1).strip()
    for n in ctxs:
        if n == me:
            continue
        if tgt == n or tgt in n or n in tgt:
            return n
    return ""


def converse(lm, names, ctxs, place, rumor, day, phase, rounds=2) -> list[str]:
    """同场对话：轮流开口，每轮每人一句。"""
    if len(names) < 2:
        return []
    out = []
    history: list[str] = []
    for _ in range(rounds):
        for name in names:
            others = [n for n in names if n != name]
            prompt = (
                f"你是东方 Project 的{name}，现在是第 {day} 天{phase}，你在{place}。\n"
                f"在场的人：{'、'.join(names)}（你是其中一个，不要说自己的名字，也不要用名字称呼自己）。\n"
                + (f"今天的传闻：{rumor}\n" if rumor else "")
                + ("刚才的对话：\n" + "\n".join(history[-4:]) + "\n" if history else "（还没人开口）\n")
                + ("（不要重复上面任何一句的意思，说下一件事：做什么、去哪里、要不要一起）\n"
                   if history else "")
                + f"轮到你{name}开口，对{'、'.join(others)}说一句自然的中文台词，18~36字。"
                  "不要复述或总结别人刚说过的话，不要用「是啊」「说得对」开头，直接说你的反应或下一步打算。"
                  "要接上对方刚说的内容（如果对方提到了地点、东西、事情，就顺着回应）；"
                  "用「」括起来，只输出台词，不要旁白，不要写说话人。")
            text = clean_action(lm.sample_text(prompt, max_tokens=80, temperature=0.95), name)
            text = re.sub(rf"{re.escape(name)}(小姐|酱|大人|同学|前辈)", "你", text)
            text = HONOR.sub(lambda m: m.group(1), text)
            m = re.search(r"[「“\"](.+?)[」”\"]", text)
            line = (m.group(1) if m else text).strip()[:80]
            if not line or re.search(r"注：|提示中|设定|```|\*\*", line):
                continue
            history.append(f"{name}：「{line}」")
            out.append(f"{name}：「{line}」")
    return out


def end_of_day(lm, name: str, ctx: TownContext, day: int) -> None:
    """把今天攒的见闻压成一句提要，然后清空——这是「压缩」真正发生的地方。"""
    if not ctx.recent:
        return
    body = "\n".join(f"- {x}" for x in ctx.recent)
    prompt = (f"你是东方 Project 的{name}。下面是你第 {day} 天经历的事：\n{body}\n\n"
              "请用不超过 50 字概括今天对你最重要的一两件事（保留人名、地点），只输出这句话。")
    text = lm.sample_text(prompt, max_tokens=80, temperature=0.5)
    text = re.split(r"</think>|<\|im_end\|>", text or "")[0].strip().replace("\n", " ")[:80]
    if text and not NOISE.search(text):
        ctx.recap = (ctx.recap + "\n" + text).strip()[-200:]
    ctx.recent.clear()


def run(args):
    lm = FallbackLM(model=args.model, fallback_model=args.fallback, num_ctx=8192,
                    temp_floor=args.temp)
    plens: list[int] = []
    fh = open(args.dump, "w", encoding="utf-8") if args.dump else None

    def _on_prompt(prompt: str) -> None:
        plens.append(len(prompt))
        if fh is not None:
            fh.write(prompt.replace("\n\n", "\n---\n") + "\n===== PROMPT END =====\n")
            fh.flush()
    lm.on_prompt = _on_prompt
    agents, ctxs = build_agents(lm, at_work=args.at_work, compress=args.compress)
    spec = entity_lib.ActionSpec(
        call_to_action=("现在轮到{name}行动。用一句话写{name}此刻新做的一件事或说的话，20~50字。"
                        "要求：只写自己；不要复述、模仿或重复别人刚才做过的事；"
                        "不要写「{name}：」这种前缀；台词直接写进「」里；"
                        "如果要离开这里，在句末加「（前往：地点名）」；如果想去找某人，写「（去找：名字）」。"),
        output_type=entity_lib.OutputType.FREE)
    lines = [f"# 东方小镇 v2｜模型 {args.model}（兜底 {args.fallback or '无'}）｜"
             f"{len(CAST)} 角色 × {args.days} 天 × {args.ticks} 时段"]
    t0 = time.time()
    talks = 0
    for day in range(1, args.days + 1):
        rumor = gm_event(lm, day)
        lines.append(f"\n===== 第 {day} 天 =====")
        if rumor:
            lines.append(f"[传闻] {rumor}")
        for name, _ in CAST:
            plans = make_plan(lm, name, ctxs[name], day)
            ctxs[name].set_plan(plans)
            ctxs[name].push(f"今天早上你写下计划：{plans}")
        # 每天午后办一场集会：随机挑 2~3 人去同一个热闹地方，保证能撞见、能对话
        meeters: dict[str, str] = {}
        if args.meet and args.ticks > 1:
            rnd = random.Random(day * 31 + 5)
            hub = rnd.choice(["人类村落", "香霖堂", "博丽神社", "魔法森林", "红魔馆"])
            for name, _ in rnd.sample(CAST, k=min(3, len(CAST))):
                ctxs[name].place = hub
                meeters[name] = hub
                ctxs[name].push(f"今天午后{hub}有集会，你过去了。")
        for tick in range(args.ticks):
            phase = TICKS[tick % len(TICKS)]
            for name, _ in CAST:
                here = [o for o, _ in CAST if o != name and ctxs[o].place == ctxs[name].place]
                ctxs[name].set_scene(ctxs[name].place,
                                     ("在场的人：" + "、".join(here)) if here else "这里暂时只有你一个人。",
                                     rumor)
                action = clean_action(agents[name].act(spec), name)
                new_place = move_to(action, ctxs[name].place)
                who_go = find_target(action, ctxs, name)
                if who_go:
                    new_place = ctxs[who_go].place
                disp = FIND_RE.sub("", GO_RE.sub("", action)).strip()
                ctxs[name].scene = disp
                moved = f"（{ctxs[name].place} → {new_place}）" if new_place != ctxs[name].place else ""
                ctxs[name].place = new_place
                show = short_place(ctxs[name].place).split(" ")[0]
                lines.append(f"[第{day}天 {phase}·{show}] {name}：{disp}{moved}")
                for o, _ in CAST:
                    if o != name and ctxs[o].place == ctxs[name].place:
                        ctxs[o].push(f"{name}：{disp}")
                print(lines[-1], flush=True)
            # 同一地点的人真的聊几句
            by_place: dict[str, list[str]] = {}
            for name, _ in CAST:
                by_place.setdefault(ctxs[name].place, []).append(name)
            for place, names in by_place.items():
                if len(names) < 2:
                    continue
                rnd = max(1, min(args.rounds, 3 - len(names)))
                talk = converse(lm, names, ctxs, place, rumor, day, phase, rounds=rnd)
                if not talk:
                    continue
                talks += 1
                lines.append(f"—— {short_place(place)} 的对话 ——")
                for t in talk:
                    lines.append("  " + t)
                    print("  " + t, flush=True)
                    who = t.split("：")[0]
                    for o in names:
                        if o != who:
                            ctxs[o].push(t)
            print("", flush=True)
        for name, _ in CAST:
            ctxs[name].set_plan("")
            if args.compress == "recap":
                end_of_day(lm, name, ctxs[name], day)
    stats = (f"\n[完成] {lm.calls + (lm._fb.calls if lm._fb else 0)} 次调用 / "
             f"{lm.total_secs + (lm._fb.total_secs if lm._fb else 0):.1f} s / "
             f"兜底 {lm.fallbacks} 次 / 对话 {talks} 场 / 总耗时 {time.time() - t0:.1f} s")
    lines.append(stats)
    out = args.out or os.path.join(HERE, f"town2-{args.days}d.log")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(stats, flush=True)
    if args.json:
        meta = {"model": args.model, "fallback_model": args.fallback, "compress": args.compress,
                "prompt_avg": round(sum(plens) / max(1, len(plens)), 1),
                "prompt_max": max(plens) if plens else 0, "prompts": len(plens),
                "calls": lm.calls + (lm._fb.calls if lm._fb else 0),
                "fallbacks": lm.fallbacks, "talks": talks,
                "secs": round(time.time() - t0, 1), "days": args.days}
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        print("meta ->", args.json)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="qwen3.5:4b")
    p.add_argument("--fallback", default="qwen35-4b-abliterated:latest")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--ticks", type=int, default=3)
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--temp", type=float, default=0.9)
    p.add_argument("--meet", type=int, default=1)
    p.add_argument("--dump", default="")
    p.add_argument("--compress", default="recap", choices=["none", "qa", "recap"])
    p.add_argument("--at-work", type=float, default=20.0)
    p.add_argument("--out", default="")
    p.add_argument("--json", default="")
    run(p.parse_args())


if __name__ == "__main__":
    main()
