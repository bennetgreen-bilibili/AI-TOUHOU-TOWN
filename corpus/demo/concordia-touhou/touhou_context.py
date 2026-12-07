# -*- coding: utf-8 -*-
"""把 corpus/data/touhou.db + vectors.db 塞进 Concordia 的上下文。

这是整个接线的关键：Concordia 的每个 Component 只是"往 prompt 里贡献一段文字"，
所以「自定义记忆」= 写一个 _make_pre_act_value() 去查我的 SQLite。

和普通 RAG 不一样的两点（小镇需要，别的框架没有现成的）：
  1. 「存在 ≠ 登场」：卡里所有设定都在，但标注 debut / 是否已经露过面。
  2. 设定集不参与时间线截断（用户 2026-12-04 的口径），只有 --gate 才按序号过滤。
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys

from concordia.components.agent import action_spec_ignored

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, "..", "..", "scripts")
DATA = os.path.join(HERE, "..", "..", "data")
sys.path.insert(0, os.path.abspath(SCRIPTS))

import m10_embed  # noqa: E402  （语义检索，bge-m3）


def _j(v, default=""):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return v
    return v if v is not None else default


def _flat(v):
    """card_json 的字段是 [{text, works}]，拍成纯文本。"""
    v = _j(v, v)
    if isinstance(v, list):
        out = []
        for x in v:
            t = x.get("text", "") if isinstance(x, dict) else str(x)
            if t:
                out.append(t)
        return "、".join(dict.fromkeys(out))
    return str(v or "")


class TouhouContext(action_spec_ignored.ActionSpecIgnored):
    """一个角色的「档案 + 会随对话变长」的上下文。"""

    def __init__(
        self,
        name: str,
        at_work: float = 20.0,
        place: str = "博丽神社",
        top_k_sem: int = 3,
        gate: bool = False,
        pre_act_label: str = "你的档案",
    ):
        super().__init__(pre_act_label)
        self._name = name
        self._at = at_work
        self._place = place
        self._top_k = top_k_sem
        self._gate = gate
        self._last_observation = ""
        self._con = sqlite3.connect(os.path.join(os.path.abspath(DATA), "touhou.db"),
                                    check_same_thread=False)  # Concordia 组件跑在多个线程里
        self._con.row_factory = sqlite3.Row

    # ---- 组装 ----
    def pre_observe(self, observation: str) -> str:
        self._last_observation = observation
        return ""

    def _card(self) -> str:
        r = self._con.execute(
            "SELECT * FROM characters WHERE name = ? OR name LIKE ?",
            (self._name, f"%{self._name}%")).fetchone()
        if not r:
            return f"（库里没有 {self._name} 的条目）"
        try:
            card = json.loads(r["card_json"])
        except Exception:
            card = {}
        bits = [f"你是 {r['name']}。"]
        race, job = _flat(r["race"]), _flat(r["job"])
        if race:
            bits.append(f"种族：{race}。")
        if job:
            bits.append(f"职业：{job}。")
        if r["debut_work"]:
            d = r["debut"]
            if d is None or d <= 0:
                bits.append(f"原作初登场：{r['debut_work']}。")
            elif d <= self._at:
                bits.append(f"原作初登场：{r['debut_work']}（已经登场过）。")
            else:
                bits.append(f"原作初登场：{r['debut_work']}（按时间线，此时还没有在正作里露面，"
                            "但你已经存在、也在过日子）。")
        st = card.get("status") or ""
        sub = card.get("subtype") or ""
        KIND = {
            "undead": "你是亡灵：没有肉体，不需要吃饭睡觉，也不会老；在冥界、白玉楼这类地方照常生活。",
            "ghost": "你是幽灵：以灵体存在，可以漂浮、穿透物体，怕被超度成佛；日常不需要饮食。",
            "onryo": "你是怨灵：因强烈的怨恨与执念而存在，会被退治，执念越深越难成佛。",
            "poltergeist": "你是骚灵：由声音与情绪形成的灵，和死者的幽灵不是一回事；能演奏、能穿过物体。",
            "divine_spirit": "你是神灵：神格化的灵，力量与信仰有关，不靠血肉之躯行动。",
            "shikaisen": "你是尸解仙：肉身已蜕、留形于世，不老不死；不必像活人那样饮食作息。",
            "half": "你是半人半灵：一半是活人（要吃饭睡觉），一半是灵体（能穿墙、能感知灵）。",
        }
        if st == "spirit":
            bits.append("当前状态：" + KIND.get(sub,
                "你以灵体/亡者的形态存在，不算活人，但在幻想乡这是常态。"))
        elif st == "gone":
            bits.append("当前状态：你已不在这个时代（已退场），不该出现在这里。")
        elif sub in KIND:
            bits.append("当前状态：" + KIND[sub])
        note = (card.get("status_note") or "").strip()
        if note:
            bits.append(f"补充：{note}。")
        if card.get("desc"):
            bits.append(str(card["desc"]).strip() + "。")
        ab = _flat(card.get("ability"))
        if ab:
            bits.append(f"能力：{ab}。")
        back = _flat(r["residence"])
        if back:
            bits.append(f"平时待的地方：{back}。")
        return "".join(bits)

    def _facts(self) -> str:
        sql = ("SELECT subject,claim,tier,verified FROM extra_facts "
               "WHERE subject LIKE ? AND verified <> '不支持' ORDER BY tier, claim")
        rows = self._con.execute(sql, (f"%{self._name}%",)).fetchall()
        if self._gate:
            rows = [r for r in rows if r["tier"] == 1]
        if not rows:
            return ""
        seen = set()
        lines = []
        for r in rows:
            c = r['claim'].strip()
            if c in seen:
                continue
            seen.add(c)
            lines.append(f"- {c}")
            if len(lines) >= 9:
                break
        return "\n".join(lines)

    def _sem(self) -> str:
        """拿最近一条见闻去向量库里找相关的设定/台词。"""
        q = (self._last_observation or "").strip()
        if len(q) < 4:
            return ""
        try:
            hits = m10_embed.search(q, k=self._top_k, kinds={"fact", "line", "doc"})
        except Exception:
            return ""
        out = []
        for score, kind, _ref, text, meta in hits:
            if score < 0.45:
                continue
            if kind == "line":
                tag = f"{meta.get('work', '')}·{meta.get('speaker', '')}"
            elif kind == "doc":
                tag = f"{meta.get('work', '')}·{meta.get('title', '')}"
            else:
                tag = meta.get("subject", "")
            out.append(f"- [{tag}] {text[:80]}")
        return "\n".join(out)

    def _make_pre_act_value(self) -> str:
        card = self._card()
        facts = self._facts()
        sem = self._sem()
        place = (f"你此刻在{self._place}。"
                 if self._place else "")
        parts = [card, place]
        if facts:
            parts.append("你记得的关于自己的事：\n" + facts)
        if sem:
            parts.append("由此想到的相关记录：\n" + sem)
        return "\n".join(p for p in parts if p)

    # ---- 状态 ----
    def get_state(self):
        return {"name": self._name, "at": self._at, "place": self._place}

    def set_state(self, state):
        self._name = state.get("name", self._name)
