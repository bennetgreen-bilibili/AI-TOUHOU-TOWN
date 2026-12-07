# -*- coding: utf-8 -*-
"""Concordia 的 LanguageModel 接口 → 本机 Ollama（qwen3.5）。

Concordia 只要求两个方法：
  sample_text(prompt, max_tokens=..., terminators=..., temperature=...)
  sample_choice(prompt, responses) -> (index, text, info)

所以接本地模型就是一个 60 行的适配器；换成 vLLM / llama.cpp server / LM Studio
只需要改 _post 里的地址与字段。
"""
from __future__ import annotations

import json
import os
import random
import re
import time
from collections.abc import Collection, Mapping, Sequence
from urllib import request

from concordia.language_model import language_model

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA


class OllamaLanguageModel(language_model.LanguageModel):
    """把 Ollama /api/chat 包成 Concordia 的 LanguageModel。"""

    def __init__(self, model: str = "qwen3.5:9b", num_ctx: int = 8192,
                 think: bool = False, timeout: float = 600.0, temp_floor: float = 0.0):
        self._temp_floor = temp_floor
        self._model = model
        self._num_ctx = num_ctx
        self._think = think
        self._timeout = timeout
        self.calls = 0
        self.fallbacks = 0
        self._fb = None
        self.total_secs = 0.0
        self.prompt_tokens = 0
        self.output_tokens = 0
        self.on_prompt = None

    # ---- 底层 ----
    def _post(self, prompt: str, max_tokens: int, temperature: float,
              top_p: float, top_k: int, stop: Sequence[str]) -> str:
        temperature = max(temperature, self._temp_floor)
        body = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": self._think,
            "keep_alive": "30m",
            "options": {
                "num_ctx": self._num_ctx,
                "num_predict": max_tokens,
                "temperature": temperature,
                "top_p": top_p,
                "top_k": top_k,
                "stop": list(stop) if stop else [],
            },
        }
        req = request.Request(OLLAMA + "/api/chat",
                              data=json.dumps(body).encode(),
                              headers={"Content-Type": "application/json"})
        if self.on_prompt:
            self.on_prompt(prompt)
        t0 = time.time()
        with request.urlopen(req, timeout=self._timeout) as r:
            d = json.loads(r.read())
        self.calls += 1
        self.total_secs += time.time() - t0
        self.prompt_tokens += d.get("prompt_eval_count") or 0
        self.output_tokens += d.get("eval_count") or 0
        msg = d.get("message") or {}
        return (msg.get("content") or "").strip()

    # ---- Concordia 接口 ----
    def sample_text(
        self,
        prompt: str,
        *,
        max_tokens: int = language_model.DEFAULT_MAX_TOKENS,
        terminators: Collection[str] = language_model.DEFAULT_TERMINATORS,
        temperature: float = language_model.DEFAULT_TEMPERATURE,
        top_p: float = language_model.DEFAULT_TOP_P,
        top_k: int = language_model.DEFAULT_TOP_K,
        timeout: float = language_model.DEFAULT_TIMEOUT_SECONDS,
        seed: int | None = None,
    ) -> str:
        text = self._post(prompt, max_tokens, temperature, top_p, top_k,
                          terminators or ())
        # Ollama 的 stop 有时不生效，这里再兜一刀
        for term in terminators or ():
            if term and term in text:
                text = text.split(term)[0]
        return text.strip()

    def sample_choice(
        self,
        prompt: str,
        responses: Sequence[str],
        *,
        seed: int | None = None,
    ) -> tuple[int, str, Mapping[str, object]]:
        if not responses:
            raise ValueError("responses 不能为空")
        menu = "\n".join(f"{i + 1}. {r}" for i, r in enumerate(responses))
        ask = (f"{prompt}\n\n只能从下面 {len(responses)} 个选项里选一个，"
               f"只输出编号：\n{menu}\n\n编号：")
        try:
            out = self._post(ask, 8, 0.0, 1.0, 1, ())
            m = re.search(r"\d+", out)
            if m:
                idx = int(m.group()) - 1
                if 0 <= idx < len(responses):
                    return idx, responses[idx], {"raw": out}
        except Exception:       # 本地小模型偶尔不听话，退回随机
            pass
        idx = random.Random(seed).randrange(len(responses))
        return idx, responses[idx], {"fallback": True}

class OpenAIChatLM(OllamaLanguageModel):
    """OpenAI 兼容 /chat/completions（DeepSeek、Moonshot、vLLM、LM Studio…）。

    与 Ollama 版共用采样逻辑，只换 transport：
      OpenAI 版返回 usage.prompt_tokens / completion_tokens，也记进同样的计数器。
    """

    def __init__(self, model: str = "deepseek-flash", base_url: str = "https://api.deepseek.com",
                 api_key: str = "", timeout: float = 600.0, temp_floor: float = 0.0):
        super().__init__(model=model, timeout=timeout, temp_floor=temp_floor)
        self._base = base_url.rstrip("/") + "/chat/completions"
        self._key = api_key

    def _post(self, prompt: str, max_tokens: int, temperature: float,
              top_p: float, top_k: int, stop: Sequence[str]) -> str:
        t0 = time.time()
        body = {"model": self._model,
                "thinking": {"type": "disabled"},
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens + 256,  # 给 reasoning_content 留余量
                "temperature": max(self._temp_floor, temperature),
                "stream": False}
        if stop:
            body["stop"] = list(stop)[:4]
        req = request.Request(self._base, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                              headers={"Content-Type": "application/json",
                                       "Authorization": f"Bearer {self._key}"})
        with request.urlopen(req, timeout=self._timeout) as r:
            d = json.loads(r.read().decode("utf-8"))
        u = d.get("usage") or {}
        self.calls += 1
        self.total_secs += time.time() - t0
        self.prompt_tokens += u.get("prompt_tokens") or 0
        self.output_tokens += u.get("completion_tokens") or 0
        msg = (d.get("choices") or [{}])[0].get("message") or {}
        return (msg.get("content") or msg.get("reasoning") or
                msg.get("reasoning_content") or "").strip()
