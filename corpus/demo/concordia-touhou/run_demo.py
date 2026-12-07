# -*- coding: utf-8 -*-
"""最小可行 demo：两个角色、一个地点、三天（Concordia + 本机 Ollama + 我的语料库）。

跑法：
    python corpus/demo/concordia-touhou/run_demo.py            # 默认 qwen3.5:9b
    python corpus/demo/concordia-touhou/run_demo.py --model qwen3.5:4b --days 1

它验证三件事：
  1. Concordia 的 LanguageModel 能不能接本地 Ollama（能，见 ollama_lm.py）
  2. 它要求外部给的 embedder 能不能换成 bge-m3（能，AssociativeMemoryBank(embedder)）
  3. 我的 SQLite 检索能不能当 ContextComponent 用（能，见 touhou_context.py）
"""
from __future__ import annotations

import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "scripts")))

import numpy as np
from concordia.agents import entity_agent_with_logging
from concordia.associative_memory import basic_associative_memory
from concordia.components.agent import (concat_act_component, constant, memory as memory_component,
                                        observation)
from concordia.typing import entity as entity_lib

import m10_embed
from ollama_lm import OllamaLanguageModel
from touhou_context import TouhouContext

CAST = {
    "博丽灵梦": "博丽神社的巫女。性格乐天、懒散，怕麻烦，遇到异变才认真。说话直白。",
    "雾雨魔理沙": "普通的魔法使，住在魔法森林。好奇心旺盛、爱炫耀、嘴硬心软。说话带点自大。",
}
PLACE = "博丽神社"
ACT_SPEC = "现在你要决定接下来做什么。只写你这一回合的动作或一句话，第三人称，40 字以内，不要解释。"


def embed(text: str) -> np.ndarray:
    v = m10_embed.get_embeddings([text])[0]
    return v / (np.linalg.norm(v) + 1e-9)


def build_agent(name: str, persona: str, model, at_work: float, place: str):
    bank = basic_associative_memory.AssociativeMemoryBank(sentence_embedder=embed)
    comps = {
        "角色": constant.Constant(state=f"你正在扮演东方 Project 的 {name}。{persona}"
                                      "用第一人称想、第三人称写。不要提到自己是 AI 或模型。",
                                 pre_act_label="角色"),
        "档案": TouhouContext(name=name, at_work=at_work, place=place),
        "记忆": memory_component.AssociativeMemory(memory_bank=bank),
        "见闻": observation.LastNObservations(history_length=8, memory_component_key="记忆"),
        "写入记忆": observation.ObservationToMemory(memory_component_key="记忆"),
    }
    act = concat_act_component.ConcatActComponent(
        model=model,
        component_order=["角色", "档案", "见闻", "记忆"],
        prefix_entity_name=False,
    )
    return entity_agent_with_logging.EntityAgentWithLogging(
        agent_name=name, act_component=act, context_components=comps)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3.5:9b")
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--at", type=float, default=6.0, help="从哪一部正作开始（TH06）")
    ap.add_argument("--log", default=os.path.join(HERE, "demo.log"))
    ap.add_argument("--show-prompt", action="store_true")
    a = ap.parse_args()

    model = OllamaLanguageModel(model=a.model, num_ctx=8192)
    if a.show_prompt:
        model.on_prompt = lambda prompt: (print("=" * 30, "PROMPT", "=" * 30),
                                          print(prompt[:2500]), print("=" * 70))
    agents = {n: build_agent(n, p, model, a.at, PLACE) for n, p in CAST.items()}
    log = open(a.log, "w", encoding="utf-8")

    def say(s):
        print(s)
        log.write(s + "\n")
        log.flush()

    say(f"# 东方小镇 demo｜模型 {a.model}｜地点 {PLACE}｜起始 TH{int(a.at):02d}｜{a.days} 天")
    t0 = time.time()
    for day in range(1, a.days + 1):
        say(f"\n===== 第 {day} 天 =====")
        # 每天开头推一条环境观察
        for n in agents:
            agents[n].observe(f"第{day}天早上，{PLACE}很安静，{', '.join(k for k in agents if k != n)}也在。")
        for rnd in range(1, a.rounds + 1):
            for n, ag in agents.items():
                spec = entity_lib.ActionSpec(
                    call_to_action=f"现在是第{day}天第{rnd}回合，你在{PLACE}。{ACT_SPEC}",
                    output_type=entity_lib.OutputType.FREE)
                act = ag.act(spec).strip()
                say(f"[{n}] {act}")
                # 同场景的其他人看到
                for other in agents:
                    if other != n:
                        agents[other].observe(f"{n}：{act}")
    dt = time.time() - t0
    say(f"\n# 结束：{model.calls} 次模型调用，{dt:.0f}s，"
        f"输入 {model.prompt_tokens} tok / 输出 {model.output_tokens} tok，"
        f"平均 {model.total_secs / max(model.calls, 1):.1f}s/次")
    log.close()


if __name__ == "__main__":
    main()
