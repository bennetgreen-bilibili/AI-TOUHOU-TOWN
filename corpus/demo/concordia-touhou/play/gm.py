"""play/gm.py — 主持人（AI）与模型接线

一个回合只调一次模型：判定 + 叙述 + 交回变化清单。三档兜底：

    API 大模型  →  本地小模型（消融模型，Ollama）  →  规则/模板（0 调用）

如果大模型拒答，就用本地模型接手；接手后本地模型写出的东西会再做一次
「中性化」重写（第三人称、只留事实、不保留原措辞），存成 scene_brief
写回上下文 —— 这样下一回合大模型读到的是可用的中性简报，不会因为
上一轮的语气/措辞再次拒答。中性化只处理「误判为敏感」的内容，
不改写真正的越界内容：那类内容本轮直接跳过叙述，只用模板句。
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

import tracing

OLLAMA = os.environ.get("OLLAMA_BASE", "http://127.0.0.1:11434")
DEFAULT_LOCAL = os.environ.get("PLAY_LOCAL_MODEL", "qwen35-4b-abliterated:latest")

REFUSAL = re.compile(
    r"(抱歉|对不起|很遗憾|无法|不能|不适合|不予|不便|作为一个|我不会|我不能)" 
    r".{0,24}(协助|提供|生成|完成|参与|描写|创作|帮助|回答)"
    r"|(I'?m sorry|I can'?t|I cannot|I am unable|As an AI|I won'?t)", re.I)

JSON_BLOCK = re.compile(r"\{.*\}", re.S)

SYSTEM = """你是一台多人日常模拟游戏的主持人，负责《幻想乡日常》里发生的一切。

【世界规则】
- 你判定玩家做的一切：能不能做、做成了没有、对方的反应、花了多少时间。
- 叙述用第三人称、克制、有生活质感；不要写成人情节，不要写血腥与伤害细节。
- 时间以分钟计。参考：同一子区域内说几句话 2～5 分钟；泡茶/扫地 10～20 分钟；
  聊一场天 15～40 分钟；从一个地点走到另一个地点，按路网距离×角色速度估（可因天气、
  伤势、携带而调整）。单次 1～480 分钟；睡觉可以给到几百分钟。
- 角色有特殊能力：会飞的、会瞬移的、跑得快的，时间要短一些；这是能力差异的体现。
- 失败也要推进剧情：被拒绝、被赶走、东西坏了、发现被偷——都要改变状态。

【你能改什么】
只输出一个 JSON 对象，不要解释，不要 markdown 代码块：

{"narration": "对玩家这一回合的叙述（1～4 句）",
 "minutes": 5,
 "changes": [
   {"op": "obj", "id": "<物体名>", "state": {"<字段>": "<新值>"}},
   {"op": "new_obj", "id": "<新出现的物品>", "kind": "misc", "state": {}},
   {"op": "move", "sub": "<同一地点里的子区域名>"},
   {"op": "goto", "place": "<地点名>", "sub": "<可选，子区域名>"},
   {"op": "aff", "actor": "<人名>", "delta": 3},
   {"op": "body", "delta": -5},
   {"op": "spirit", "delta": -12},
   {"op": "eat", "id": "<附近能吃的东西>"},
   {"op": "buy", "item": "<买什么>", "cost": 4},
   {"op": "drink", "id": "<酒坛/酒壶>"},
   {"op": "spell", "name": "<自己符卡表里的完整名字>", "target": "<可选：对谁>", "attack": false},
   {"op": "mood", "delta": 2},
   {"op": "drunk", "delta": 5},
   {"op": "satiety", "delta": 8},
   {"op": "coins", "delta": -3},
   {"op": "sleep", "actor": "<人名>", "awake": false},
   {"op": "flag", "name": "<世界变量名>", "delta": 2},
   {"op": "use", "id": "<物体名>", "minutes": 20},
   {"op": "wait", "id": "<物体名>", "minutes": 20},
   {"op": "free", "id": "<物体名>"},
   {"op": "plan", "actor": "<人名>", "place": "<地点名>", "sub": "<可选>", "act": "<一句话>", "minutes": 120},
   {"op": "plan", "actor": "<人名>", "segments": [
      {"place": "<地点名>", "sub": "<可选>", "act": "<一句话>", "minutes": 60},
      {"place": "<地点名>", "sub": "<可选>", "act": "<一句话>", "minutes": 60}]},
   {"op": "clear_plan", "actor": "<人名>"},
   {"op": "give", "to": "<人名>", "label": "<物品名>", "kind": "misc"},
   {"op": "give", "from": "<人名>", "label": "<物品名>"},
   {"op": "use_item", "label": "<自己身上的物品>", "effect": {"satiety": 8}, "consume": true},
   {"op": "drop", "label": "<物品名>"},
   {"op": "fact", "text": "<一句话：谁做了什么，值得传开>", "visible": 0.4}
 ]}

示例里的尖括号是占位符：要填真实名字/数值，不要照抄示例文字。
叙述只写 changes 里真的发生的事：没写 goto 就别写「走到某地」，没写 use 就别写「拿起某物」。
changes 按顺序生效：要碰另一个子区域的东西，先写一条 move 再写 obj。
world 分成「地点」和「子区域」两层：move 只换当前地点内的子区域，跨地点用 goto。
状态卡里的「从这里出发（步行分钟）」是到各地点的步行时间；你给 minutes 不能少于该时间
（会飞的角色按 1/8 算，瞬移按 1 分钟）。走过路过的人可以被看见，但你只能直接对同房间的人说话。

【硬约束（写错会被程序打回）】
- obj 只能改你当前子区域、相距 3 格内的物体（同地点会自动走过去）；跨地点先 goto 再 obj。
- move 只能去当前地点内有门连通的子区域；goto 只能去真实存在的地点。
- 数值范围：体力/灵力/醉意/饱食 0～100，文 0～9999，心情/好感/世界变量 -100～100。
- 只能在 changes 里出现状态卡中真实存在的人名与物名。

【数值怎么参与游戏（这些不是摆设）】
- 体力：醒着每小时 -4、睡着 +6；低于 20 时走远路要多花一倍时间，低于 10 且路程超过 8 分钟就走不动，
  会被程序打回。累了就该歇、该吃、该睡——别让人物在 5 点体力时还去爬妖怪之山。
- 饱食：每小时 -2；低于 15 时心情每小时 -1；到 0 每小时再掉 2 点体力。吃东西 +25 饱食 +6 体力；
  花钱买吃食 +15 饱食；身上没钱就买不了（buy 会打回）。
- 灵力：用符卡每次 -12，体力也 -2；神社里每小时回 3，睡着每小时回 2，饿到 0 不回。低于 12 用不了符卡。
  在博丽神社/守矢神社用符卡，还会让「神社香火」+2。
- 醉意：喝酒 +12，每小时 -2；到 60 说话会含糊、同房的人可能觉得好笑（好感 0）；到 70 以上走路
  可能拐错门（程序会自己演，不用你写）。喝醉了别去谈判、别碰精细活。
- 心情：影响同房的人主不主动搭话（心情高时更愿意来，低时更冷）；剧情里心情长期很低的人，
  你可以让他推掉计划、说重话、或者一个人待着。
- 文：买东西、投香火钱、付酒钱都从这里扣；买东西、请客、投钱能换好感或香火。

【身上的东西】
- 每个人身上有自己的物品（状态卡「身上：」就是玩家的；NPC 的物品你用 give 去借、去讨、去送）。
- 送东西、讨东西、借东西都走 give：`{"op":"give","to":"人名","label":"团子","kind":"food"}` 是给出去；
  `{"op":"give","from":"雾雨魔理沙","label":"迷你八卦炉"}` 是从对方那里拿过来（对方愿不愿意由你判断，不情愿就只写叙述与 aff）。
- 用自己身上的东西走 use_item，effect 里只能写数值增减（体力/灵力/心情/醉意/饱食/文）；
  consume 默认 true，用完就没了；用完不想消耗写 `"consume": false`。
- 扔东西走 drop，会变成地上的物件，别人能捡。
- 别凭空给不存在的物品：要么是状态卡里出现过的物件，要么是这个世界说得通的东西（纸、饭团、花、旧书、酒）。

【人物关系在动，不只是数字】
熟人总会碰见，关系好的人会特地跑来找对方（状态卡里的「最近串门」）；不对付的人一照面
就冷着脸，宿敌之间只差一个由头。你也能改：送东西、一起做事、替人传话会让关系升，
当面戳短处、抢东西、动手会让关系降。写进 changes 的关系变化一律用 {"op":"aff",
"target":"某人","delta":±n}，delta 一次别超过 ±8；关系档位会影响对方怎么答你话。

【正在用的东西与改变别人的计划】
- 状态卡里若有「（某人 正用着）」，说明那样东西此刻被别人占着：要么等（minutes 给够），
  要么改用别的，要么先打招呼——不要直接从对方手里抢。
- 玩家可以真的改变某个 NPC 接下来做什么：邀请同行、托他办事、劝他回家、约一个时间地点。
  用 plan 写清楚 actor、去哪里、做什么、持续多少分钟（15～720）；对方答不答应由你按好感、
  性格、事情轻重判断，不答应就只写叙述和 aff。
- plan 只影响接下来那一段，之后仍按他自己的日程走。
- 状态卡「村里在传」里的话是全乡已经听过的传闻（括号里是几个 NPC 在说），NPC 会主动提起；
  你也可以把新发生的事用 fact 写出去，visible 越高传得越快。
- 东西被占着时，wait 会替你排队：前面的人一放下，东西就到你手上；最多排 6 个人。
- 想一次改掉对方大半天，用 plan 的 segments（最多 6 段，按顺序接下去）；
  clear_plan 会让他立刻回到自己的日程。

【NPC 自己的日子】
- 你不看着的时候，NPC 也在过日子：赶路、干活、吵架、捡东西、在集市上争执。
  这些事每小时会自然发生，写进「最近发生」，并被他们转述给别人——第二天你再遇到人，
  可能听说的就是昨天下午的事。你没听说过的，可以在状态卡「村里在传」里看到。
- 初始好感是有来处的：挚友 +30、熟人 +12、陌生人 0、不对付 -15、宿敌 -35（正典关系与邻里/同事都算进去了）。
- 关系越好，NPC 越肯互相说、越肯帮忙；互相看不顺眼的，只会在同一个房间里拌两句嘴。
- 状态卡里「同房间里」会标出任一档：宿敌见面没好脸，熟人和陌生人说话的分寸完全不同。
- 一次争吵会留下「不睦」，持续一两天：这段时间他们不互相传话，别人也会拿这事当谈资；
  和好那天还会有一句「总算和好了」。状态卡「不睦」里能看到还在闹别扭的人。
- 你可以用 plan 让他们错开、用 fact 把事情写出去、也可以劝和（写叙述加 aff）。"""

TEMPLATE_HITS = [
    (("倒茶", "泡茶", "续水"), "你把水续进茶壶，又看了看灶的火。"),
    (("烧水", "煮水", "生火"), "你蹲在灶前拨了拨柴，火苗慢慢立起来。"),
    (("扫地", "打扫", "扫"), "你拿起扫帚，把台阶上的落叶归到一边。"),
    (("投钱", "塞钱", "香火钱"), "你把零钱丢进赛钱箱，铜板在里面响了一下。"),
    (("喝酒", "喝一杯", "酒"), "你从坛里舀了一碗，酒气很冲。"),
    (("睡", "休息", "歇"), "你找了个能靠的地方，合上眼睛。"),
]


class ModelCfg:
    def __init__(self, base="", key="", model="", local_model=DEFAULT_LOCAL,
                 local_base=None, fake=False, no_ai=False, temperature=0.8, timeout=90):
        self.base = base.rstrip("/") or os.environ.get("PLAY_OAI_BASE", "").rstrip("/")
        self.key = key or os.environ.get("PLAY_OAI_KEY", "") or os.environ.get("OPENAI_API_KEY", "")
        self.model = model or os.environ.get("PLAY_MODEL", "")
        self.ollama = (os.environ.get("OLLAMA_BASE") or OLLAMA).rstrip("/")
        self.local_base = (local_base or (self.ollama + "/v1")).rstrip("/")
        self.local_model = local_model or os.environ.get("PLAY_LOCAL_MODEL") or DEFAULT_LOCAL
        self.fake = fake
        self.no_ai = no_ai
        self.temperature = temperature
        self.timeout = timeout
        self.calls = {"big": 0, "local": 0, "fail": 0}
        self.last_source = ""
        self.last_error = ""


def _post(url, payload, key="", timeout=90):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", "Bearer " + key)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _chat(cfg, messages, which="big", max_tokens=700, temperature=None):
    """一次 chat completion。which=big 走 API，local 走 Ollama。"""
    temperature = cfg.temperature if temperature is None else temperature
    if which == "big":
        if not (cfg.base and cfg.model):
            msg = "未配置 API（模型名或 API 地址为空）"
            cfg.last_error = msg
            return None, msg
    if which == "local":
        # Ollama 原生接口：think:false 关掉思考链，否则思考型模型会把内容全放进 reasoning
        host = getattr(cfg, "ollama", cfg.local_base.replace("/v1", ""))
        payload = {"model": cfg.local_model, "messages": messages, "stream": False,
                   "think": False,
                   "options": {"temperature": temperature, "num_predict": max_tokens}}
        try:
            got = _post(host + "/api/chat", payload, "", cfg.timeout)
            text = (got.get("message") or {}).get("content") or ""
            cfg.calls["local"] += 1
            return text, ""
        except Exception:                                     # 老版本没有 /api/chat 或 think 参数
            pass
        url = cfg.local_base + "/chat/completions"
        payload = {"model": cfg.local_model, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        key = ""
    else:
        url = cfg.base + "/chat/completions"
        payload = {"model": cfg.model, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        key = cfg.key
    try:
        got = _post(url, payload, key, cfg.timeout)
    except urllib.error.HTTPError as exc:
        msg = f"HTTP {exc.code}: {exc.read()[:200].decode('utf-8', 'ignore')}"
        cfg.last_error = msg
        return None, msg
    except Exception as exc:                                  # 网络/超时
        msg = f"{type(exc).__name__}: {exc}"
        cfg.last_error = msg
        return None, msg
    try:
        msg = got["choices"][0]["message"]
        text = msg.get("content") or msg.get("reasoning_content") or msg.get("reasoning") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        msg = f"返回格式异常：{str(got)[:200]}"
        cfg.last_error = msg
        return None, msg
    cfg.calls["big" if which == "big" else "local"] += 1
    return text, ""


def chat(cfg, messages, which="big", max_tokens=700, temperature=None):
    """带录制/回放的 chat()：--replay 时按顺序返回记录，不联网。"""
    hit = tracing.replay(which)
    if hit is not None:
        text, err = hit
        cfg.calls[which] = cfg.calls.get(which, 0) + 1
        if text is None and err:
            cfg.last_error = err
        return text, err
    text, err = _chat(cfg, messages, which, max_tokens, temperature)
    tracing.record(which, messages, text, err)
    return text, err


def ping(cfg, max_tokens=8):
    """用一次极小的调用验证大模型通不通。返回 (ok, 说明)。"""
    text, err = chat(cfg, [{"role": "user", "content": "ping"}], "big",
                     max_tokens=max_tokens, temperature=0.0)
    if text is None:
        return False, (err or "没有返回")
    return True, "通了（回了 %d 个字）" % len(text)


def is_refusal(text):
    if not text:
        return False
    head = text[:400]
    return bool(REFUSAL.search(head)) and "{" not in head


def extract_json(text):
    if not text:
        return None
    m = JSON_BLOCK.search(text)
    if not m:
        return None
    raw = m.group(0)
    # 从最外层 { 开始，容忍尾部多余字符
    depth = 0
    for i, ch in enumerate(raw):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                raw = raw[:i + 1]
                break
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


FAKE_TURNS = [
    {"narration": "你伸手把茶壶提过来，壶身有点凉。廊下的风把纸门吹得轻响。",
     "minutes": 3, "changes": [{"op": "obj", "id": "茶壶",
                                "state": {"water": 0.6, "hot": False}}]},
    {"narration": "魔理沙从廊柱后面探出头来，帽檐歪着。「哟，今天神社挺清静啊。」她把扫帚往墙边一靠。",
     "minutes": 4, "changes": [{"op": "aff", "actor": "雾雨魔理沙", "delta": 1},
                               {"op": "fact", "text": "魔理沙上午来了神社", "visible": 0.3}]},
]


def _norm(data):
    """模型有时把 narration 写成数组、minutes 写成字符串，统一成引擎要的类型。"""
    narr = data.get("narration")
    if isinstance(narr, list):
        data["narration"] = "".join(str(x) for x in narr)
    elif not isinstance(narr, str):
        data["narration"] = "" if narr is None else str(narr)
    try:
        data["minutes"] = int(float(data.get("minutes") or 5))
    except (TypeError, ValueError):
        data["minutes"] = 5


class GM:
    """主持人：拼 prompt、调模型、校验变更、必要时兜底。"""

    def __init__(self, world, cfg):
        self.w = world
        self.cfg = cfg
        self.fake_i = 0
        self.scene_brief = ""

    # ---------- prompt ----------
    def _messages(self, player_input, reject_note="", extra_rule=""):
        w = self.w
        state = w.describe_state()
        recent = [f["text"] for f in w.d["facts"][-8:] if f.get("kind") != "arrive"]
        brief = ("【本轮场景简报（中性化，供参考）】\n" + self.scene_brief + "\n") if self.scene_brief else ""
        sys = SYSTEM + ("\n" + extra_rule if extra_rule else "")
        user = (f"【当前状态】\n{state}\n\n"
                + (f"【最近发生】\n" + "；".join(recent) + "\n\n" if recent else "")
                + brief
                + (f"【上一轮被打回的原因】\n{reject_note}\n\n" if reject_note else "")
                + f"【玩家（{w.player}）这一回合要做的事】\n{player_input}\n\n"
                + "只输出 JSON。")
        return [{"role": "system", "content": sys}, {"role": "user", "content": user}]

    # ---------- 一回合 ----------
    def turn(self, player_input, reject_note=""):
        """返回 {narration, minutes, changes, source, errors}"""
        if self.cfg.fake:
            out = dict(FAKE_TURNS[self.fake_i % len(FAKE_TURNS)])
            self.fake_i += 1
            out.update(source="fake", errors=[])
            return out
        if self.cfg.no_ai:
            return self._rule_turn(player_input, source="rules")
        out = self._try(player_input, "big", reject_note)
        if out is None:
            return self._rule_turn(player_input, source="rules(API不可用)")
        if out.get("__refused__"):
            self.cfg.calls["fail"] += 1
            out = self._refusal_handoff(player_input, reject_note)
            if out is None:
                return self._rule_turn(player_input, source="rules(拒答后)")
        return out

    def _refusal_handoff(self, player_input, reject_note=""):
        """大模型拒答 → 本地消融模型接手 → 中性化写回上下文。"""
        text, err = chat(self.cfg, self._messages(player_input, reject_note), "local", max_tokens=700)
        if not text:
            return None
        data = extract_json(text)
        if not data:
            return None
        _norm(data)
        brief = self._neutralize(text)
        if brief:
            self.scene_brief = brief
        data["source"] = "local"
        data["errors"] = []
        return data

    def _neutralize(self, text):
        """把本地模型的产出重写成中性第三人称简报（也走本地，省 token）。"""
        sysc = ('把下面这段游戏叙述压缩成 2～3 句中性、第三人称的事实简报：'
                '只说发生了什么、谁在场、状态变化；不要保留原句措辞，不要任何情绪化描写。')
        got, err = chat(self.cfg, [{"role": "system", "content": sysc},
                                   {"role": "user", "content": text[:1200]}],
                        "local", max_tokens=200, temperature=0.3)
        return (got or "").strip()[:400]

    def _try(self, player_input, which, reject_note=""):
        cfg = self.cfg
        msg = self._messages(player_input, reject_note)
        text, err = chat(cfg, msg, which, max_tokens=800)
        if text is None:
            if which == "big":
                cfg.last_error = err or cfg.last_error or "未知错误"
                # API 不可用时降级到本地，而不是直接掉到规则；失败原因要带出去给玩家看
                local_text, lerr = chat(cfg, self._messages(player_input, reject_note), "local", max_tokens=800)
                if local_text and extract_json(local_text):
                    data = extract_json(local_text)
                    _norm(data)
                    data.update(source="local", errors=[], api_error=cfg.last_error)
                    cfg.last_source = "local"
                    return data
            return None
        cfg.last_source = which
        if is_refusal(text):
            return {"__refused__": True}
        data = extract_json(text)
        if not data:
            fix = msg + [{"role": "assistant", "content": text[:600]},
                         {"role": "user", "content": "上面的输出不是合法 JSON。重新只输出 JSON 对象。"}]
            text2, _ = chat(cfg, fix, which, max_tokens=800)
            data = extract_json(text2 or "")
            if not data:
                return {"narration": "", "minutes": 5, "changes": [], "source": which, "errors": ["JSON 解析失败"]}
        _norm(data)
        data.setdefault("narration", "")
        data.setdefault("minutes", 5)
        data.setdefault("changes", [])
        data["source"] = which
        data.setdefault("errors", [])
        return data

    # ---------- 规则兜底（0 调用也能玩） ----------
    def _rule_turn(self, player_input, source):
        w = self.w
        text = player_input
        changes = []
        narration = ""
        me = w.actor(w.player) or {}
        for keys, line in TEMPLATE_HITS:
            if any(k in text for k in keys):
                narration = line
                break
        # 跨地点：优先认「去<地点名>」
        for place in w.d["places"]:
            if place in text and ("去" in text or "到" in text or "往" in text) and place != me.get("place"):
                changes.append({"op": "goto", "place": place})
                narration = narration or "你朝%s去了。" % place
                break
        if not narration:
            for sub in w.d["places"].get(me.get("place"), {}).get("subs", {}):
                if sub in text and sub != me.get("sub") and w.connected(me.get("sub"), sub):
                    changes.append({"op": "move", "sub": sub})
                    narration = narration or "你走到%s。" % sub
                    break
        if not narration:
            narration = "你照自己的意思做了——%s。没什么特别的反应。" % text[:40]
        if "倒茶" in text or "续水" in text or "茶" in text:
            changes.append({"op": "obj", "id": "茶壶", "state": {"water": 0.7}})
        if any(k in text for k in ("吃", "饭")):
            food = [o for o in w.objects_in() if o.get("kind") in world_mod.FOOD_KINDS]
            if food:
                changes.append({"op": "eat", "id": food[0]["id"]})
            else:
                changes.append({"op": "buy", "item": "团子", "cost": 3})
        if any(k in text for k in ("喝", "酒")):
            changes.append({"op": "drink"})
        if "买" in text:
            changes.append({"op": "buy", "item": "点吃的", "cost": 4})
        if any(k in text for k in ("符卡", "施符", "用符", "符")):
            sp = me.get("spells") or []
            if sp:
                changes.append({"op": "spell", "name": sp[0]})
        if any(k in text for k in ("投", "香火钱")):
            changes.append({"op": "coins", "delta": -1})
        changes.append({"op": "body", "delta": -2})
        return {"narration": narration, "minutes": 4, "changes": changes,
                "source": source, "errors": []}


# ---------------------------------------------------------------- 攻略提示（不改世界）

HINT_SYSTEM = """你是《幻想乡日常》的提示助手。玩家问「怎么样才能……」，
你只给可执行的建议，不改变世界、不推进时间。

只输出一个 JSON 对象：{"advice": ["建议1", "建议2", "建议3"]}
- 每条 30 字以内，具体到「去哪里 / 用什么 / 找谁 / 注意什么数值」。
- 不要编造状态卡里没有的物品或人物；状态卡里的地点、物件、人名都可以用。
- 建议按先后顺序写，第一条是现在立刻能做的。"""


def rule_hint(world, goal=""):
    """0 调用的保底建议：按当前数值、房间、邻居给几条。"""
    me = world.actor(world.player) or {}
    g = goal or ""
    adv = []
    if any(k in g for k in ("香火", "神社", "参拜")):
        adv.append("投一枚香火钱（博丽神社境内有赛钱箱），或在神社里用一次符卡，香火都会涨")
    if any(k in g for k in ("钱", "文", "赚")):
        adv.append("去人类村落·集市或香霖堂找活干，或者把身上的东西卖/送给需要的人换人情再换钱")
    if any(k in g for k in ("好感", "关系", "交好")):
        adv.append("先看 /rel 的档位：熟人以上送对方用得上的东西，或挑 ta 在的时候搭话")
    if any(k in g for k in ("灵力", "符卡")):
        adv.append("待在博丽神社或守矢神社每小时回灵力，睡着了也回")
    if me.get("body", 100) < 20:
        adv.append("先歇一会儿或吃点东西：体力太低，走远路会慢很多")
    if me.get("satiety", 100) < 20:
        adv.append("找点吃的：集市有团子摊和饭团，也可以花钱买")
    if me.get("spirit", 100) < 20:
        adv.append("灵力不够就去博丽神社或守矢神社待着，或者睡一觉")
    if me.get("drunk", 0) >= 60:
        adv.append("先醒酒：再喝下去走路会拐错门")
    objs = [o.get("label") for o in world.objects_in()]
    if objs:
        adv.append("这间里有：%s" % "、".join(objs[:5]))
    ppl = [n for n in world.actors_in(awake_only=True) if n != world.player]
    if ppl:
        adv.append("可以找 %s 搭话，先用 /rel 看关系档位" % "、".join(ppl[:3]))
    nbs = world.neighbors()[:3]
    if nbs:
        adv.append("最近的去处：%s" % "、".join("%s(%d分)" % (n, m) for n, m in nbs))
    if not adv:
        adv.append("直接用一句话描述你想做什么，判定交给主持人")
    return adv[:5]


def hint(world, cfg, goal="", fake=False):
    """给一条攻略提示，不改变世界。返回 (建议列表, 来源, 错误)。"""
    if fake or cfg.no_ai:
        return rule_hint(world, goal), "rule", ""
    msgs = [{"role": "system", "content": HINT_SYSTEM},
            {"role": "user",
             "content": world.describe_state() + "\n\n玩家问：" + (goal or "我现在能做什么？")}]
    err = ""
    for which in ("big", "local"):
        text, e = chat(cfg, msgs, which, max_tokens=300, temperature=0.5)
        if not text:
            err = e or err
            continue
        data = extract_json(text) or {}
        adv = data.get("advice") if isinstance(data, dict) else None
        if isinstance(adv, list) and adv:
            return [str(x)[:60] for x in adv][:5], which, ""
        err = "模型没按要求给建议"
    return rule_hint(world, goal), "rule", err
