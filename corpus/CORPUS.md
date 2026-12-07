# 东方语料库 v0.6（TH06–TH20 + 设定集/小说/漫画全量 + 语义索引）

数据源：THBWiki（`thwiki.cc`，MediaWiki 1.39.10）。构建时间 2025-12。
所有数据均从 `action=query` 的 wikitext 解析得到，未经人工改写。

## 一、库里有什么

| 表 / 文件 | 数量 | 说明 |
|---|---|---|
| `works` | 15 正作（+5 旧作条目共 20） | TH06 红魔乡 → TH20 锦上京 |
| `characters` | **139** 张角色卡 | 排除旧作 TH01–05 与「未实际登场」；含茨歌仙/铃奈庵等书籍初登场角色 |
| `locations` | **92** 个地点 | `{{官方场景信息}}` 全量 |
| `dialogue_lines` | **23,148** 句 | 198 个中日对照页，逐句对齐日文/中文 |
| `status_events` | **5,040** 条 | 舞台事件：登场/离场/BGM/称号 |
| `extra_facts` | **1,308** 条 | 设定集/小说/漫画抽取的设定陈述，132 个主体，全部经 9b 复核 |
| `external_docs` | 995 | 外部出版物索引（293 个有文本；337 篇漫画转写另存 `external-manga.jsonl`）|
| `local_docs` | 0 | 留给你的本地资料 |

各作台词量：TH06 513、TH07 1033、TH08 1782、TH09 2200、TH10 518、TH11 1863、
TH12 1603、TH13 905、TH14 1195、TH15 1186、TH16 1059、TH17 2176、TH18 1353、
TH19 3004、TH20 2758。

文件（`corpus/data/`）：
- `touhou.db` — SQLite，**主入口**，含 FTS5(trigram) 全文索引
- `vectors.db` — SQLite，**语义索引**（26,279 条向量，bge-m3 1024 维，122 MB）
- `works.json` / `cards-all.jsonl` / `locations.jsonl` / `dialogues.jsonl` / `dialogue-index.json` / `local.jsonl`

## 二、角色卡结构（cards-all.jsonl）

```json
{
  "id": "kirisame-marisa", "page": "雾雨魔理沙", "debut": 0,
  "name": "雾雨魔理沙", "name_plain": "雾雨魔理沙", "jp": "霧雨　魔理沙（...）", "en": "Kirisame Marisa",
  "race": [{"text": "人类", "works": []}],
  "job":  [{"text": "魔法使", "works": []}],
  "ability_variants": [{"text": "操纵魔法程度的能力", "works": ["红魔乡"]}, ...],
  "desc": "普通的魔法使，最爱偷窃书籍",
  "facts": [{"text": "乖僻", "since": 6, "sources": [{"page": "游戏对话:东方红魔乡/...", "ordinal": 6, "kind": "dialogue"}]}],
  "voice": {"6": {"lines": 132, "stages": ["Stage 1", ...], "samples": [{"stage": "Stage 1", "zh": "...", "ja": "..."}]}}
}
```

- `since` = 该陈述最早可被佐证的作品序号；渲染时 `since <= at_work` 才可见。
- `ability_variants` 天然按作品分版本，渲染时同样按 `at_work` 过滤。
- `voice` 是把对话库挂回角色的结果：109 张卡有台词，覆盖 22,520 句。

## 三、地点结构（locations.jsonl）

`name / jp / en / category / located / related / games[{name,note,seq}] / books / facts[{text,source,since}] / debut`

`games` 是「出现作品」清单，带舞台说明（如「Stage 3后半，5，6，EX」）；`debut` 取最早出现的作品序号。

## 四、对话结构（dialogues.jsonl）

```json
{"work": 6, "work_name": "东方红魔乡", "page": "游戏对话:东方红魔乡/博丽灵梦/中日对照",
 "route": "博丽灵梦",
 "sections": [{"stage": "Stage 1",
   "turns": [{"speaker": "博丽灵梦", "speaker_raw": "博丽灵梦", "ja": "久々のお仕事だわ。\n気持ちいいわね", "zh": "好久没开工啦\n感觉真惬意"}],
   "events": ["道中前半", "[[露米娅]] 登场", "道中BOSS战"]}]}
```

说话人已展开模板并剥掉「？？？（X）」包装，129 个说话人。
`events` 保留原文的 `[[链接]]`，可按需清洗。

## 五、怎么查

```bash
python corpus/scripts/query.py stats
python corpus/scripts/query.py card 博丽灵梦 --at 6          # 截断到 TH06 的角色卡
python corpus/scripts/query.py loc 红魔馆 --at 6
python corpus/scripts/query.py say 神社 --work 6 --limit 5   # 台词检索
python corpus/scripts/query.py who 魔法森林
python corpus/scripts/query.py card 灵梦 --at 6 --json       # 给程序吃

# 语义检索（不是关键词，是"意思像"）
python corpus/scripts/query.py sem "谁最擅长做饭" -k 5
python corpus/scripts/query.py sem "永远亭的主人是谁" -k 3 --kind card
python corpus/scripts/query.py sem "关于月亮的台词" -k 5 --kind line
python corpus/scripts/query.py sem "晒黑的琪露诺" -k 3 --kind doc --kind fact
```

SQL 直接查（FTS5 索引需要 ≥3 字；2 字用 LIKE）：

```sql
SELECT speaker, zh FROM dialogue_lines WHERE work = 6 AND zh LIKE '%神社%';
SELECT name, debut FROM characters WHERE debut <= 6 ORDER BY debut;
```

## 六、管线（可重跑，全部幂等 + 磁盘缓存）

```
m0_works.py       → works.json          （{{官方游戏信息}} 43 页 → 15 正作）
m2_cards.py [--all] → cards-all.jsonl   （名册 178 → 卡 139，每角色 1 次 parse 展开 infobox）
m3_dialogues.py   → dialogues.jsonl     （ns=508 逐作列举，按 __DIALOGUE__ 行格式解析）
m3_normalize.py   → speaker 规范化       （expandtemplates 展开 {{蕾米莉亚}} 类简写）
m3_locations.py   → locations.jsonl     （{{官方场景信息}} 92 页）
m3_card_voice.py  → 卡片挂台词           （name/alias 匹配）
m4_external.py    → external.jsonl      （外部出版物原地索引，293 个有文本）
m8_vlm_ocr.py     → ocr.jsonl           （漫画/扫图逐页 VLM 转写，断点续跑）
m9_manga_docs.py  → external-manga.jsonl（按压缩包=一话拼文档，337 篇）
m6_extract.py     → extracted*.jsonl    （本地 4b 抽陈述，tier 1/2/3）
m6_merge.py       → extra_facts + FTS   （五道校验后入库）
m7_verify.py      → verify.jsonl        （本地 9b 逐条回原文复核）
apply_verdicts.py → extra_facts.verified（复核结论回写）
local_ingest.py   → local.jsonl         （corpus/local/ 下的本地资料）
build_db.py       → touhou.db           （汇总 + FTS5 trigram）
```

**重建顺序有坑**：`build_db.py` 会 `os.remove(DB)` 整库重建，`extra_facts` 随之消失。
正确顺序是 `build_db.py → m6_merge.py → apply_verdicts.py`，
复核结论的持久真源是 `verify.jsonl`，不随重建丢失。

缓存：`corpus/data/cache/`，同一参数不会二次请求（重跑几乎不耗网络）。
限速 0.8 s/请求，UA 已带联系方式。OCR 临时解压目录走 `D:\TOUHOU_CORPUS_TMP`，每个压缩包处理完即删。

## 七、已知边界

1. **早期时点卡片很薄**：角色 fact 陈述的第一出处大多是《求闻史纪》(9.5) 及以后，
   TH06 时点 124 张卡合计只有 27 条可见陈述。这是 THBWiki 的记述结构决定的，不是解析丢失。
   补偿手段就是 `voice` 字段 + 对话库——游戏对话是 TH06–TH20 唯一的一手来源。
2. 旧作 TH01–05 未入库（按你的要求，正作从红魔乡起）。
3. 小数作（萃梦想/绯想天/…）未单独入库，但它们出现在角色/地点的 `games` 与 `since` 映射里。
4. 《东方求闻史纪》等书籍的**正文**已由本地模型抽取进 `extra_facts`（不是逐句照抄，是结构化陈述 + 证据链）；
   漫画走 VLM 转写，生僻字偶有错（鳖/鹫 之类），已用 9b 复核压掉大部分。
5. 对话 `events` 里的 `[[链接]]` 未转纯文本；说话人里少数字符带注音括号（如「小野塚（zhǒng）小町」），
   `name_plain` 已去括号。

## 八、下一步（等你给本地资料）

`corpus/local/` 目录已就绪：放进去 → `local_ingest.py` → `build_db.py`，
立刻进 `local_docs` 表并可全文检索。支持的格式和 YAML 头约定见 `corpus/local/README.md`。
需要 Word/PDF 的话告我一声，我加转换器。

## 九、本地模型抽取（v0.4，2026-12-05）

外部出版物 txt（`D:\BaiduNetdiskDownload\东方Project官方出版物整合`，原地索引）→ 本地 Ollama 抽陈述 → `extra_facts` 表。

- 模型：`qwen3.5:4b`。同块实测 9b 169 s / 1191 tok，4b 13.7 s / 201 tok（8 GB 显存上 9b 基本跑在 CPU，慢 12 倍）。
- 分块 1200 字，JSON Schema 约束，断点续跑。全量 1,209 块（tier1 193 / tier2 995 / tier3 19），约 45 分钟。
- 优先级按用户要求：**tier1 设定集**（求闻史纪/人妖名鉴/求闻口授/幻存神签/记忆中的幻想乡）> **tier2 小说与访谈**（香霖堂/儚月抄/文果真报/外来韦编）> **tier3 漫画**（最低，AI 认不准画面）。
- 五道校验（`m6_merge.py`）：主语名归一（别名/简称/去注音）→ 名字必须在该块出现 → 证据须为原文子串（`ev_ok`）→ 名字与证据距离 >320 字判张冠李戴 → 亲属/式神类词必须在证据里出现；另过滤弹幕/BOSS/符卡/字体等游戏机制与元信息。
- 结果：1,209 块产出 973 条候选，清洗后 **740 条入库，覆盖 112 个主体**（设定集 312 / 小说访谈 432 / 漫画 9），证据可回原文 539 条。
- 用法：`query.py card <角色>` 末尾自动带「设定集补遗」；`query.py facts <关键词>`；`query.py find <词>` 同时命中全文与抽取陈述。

已知残留噪声：极少数「是某人的式神/亲属」类关系句仍可能挂错主语（740 条里目前只发现 1 条），
因为同一场景里两人同时出现、且原文代词指代。需要的话可加一遍 9b 复核（慢 12 倍，只跑 tier1）。

漫画类（茨歌仙/铃奈庵/醉蝶华/三月精/智灵奇传）当时判为无 OCR、无法入库，
后改用本地多模态模型解决，见「十、漫画 OCR」。

## 十、漫画 OCR 与全书入库（v0.5，2026-12-06）

漫画/扫图在外部资料目录里是 rar/zip，共 **360 个压缩包、8,012 页**（日文原版目录已排除）。

**Why not Tesseract**：`C:\Program Files\Tesseract-OCR` 只有 eng+osd，补装 `tessdata_fast` 的
`chi_sim`(2.4 MB)/`chi_sim_vert`(1.9 MB) 后实测——竖排手写体气泡在 psm3/psm6、`chi_sim_vert` psm5、
放大 2× + autocontrast + unsharp、整页旋转 90° 全部是乱码，最多捞出「还给我买错东西」一句。0.5 s/页，但没用。

**最终方案**：本地 `qwen3.5` 本身就是多模态（HF `config.json` 带 `image_token_id`，`/api/chat` 直接收
`images:[base64]`）。缩到 1000px 宽、temperature 0、`num_predict 420`，**2.7 s/页**，
输出接近逐句可读（「算是个野生的大鹫对吧？」这类手写气泡也能读，只有生僻字会错）。

- `m8_vlm_ocr.py`：先 `tar -tf` 列清单再决定解压；临时目录走 `D:\TOUHOU_CORPUS_TMP`，**每个包处理完即删**
  （第一次跑把 9.3 GB 解压物留在 C 盘，触发 `WinError 112 磁盘空间不足`，这是修法）；key=`sha1(arc#relpath)`，断点续跑。
- 结果：**7,465 页、692,835 字、19,878 s（5.5 小时）**，131 页无字（扉页/整页画）。
  按系列：茨歌仙 154,871 / 三月精 147,741 / 铃奈庵 136,671 / 醉蝶华 95,731 / 儚月抄 93,212 / 智灵奇传 55,920。
- `m9_manga_docs.py`：按「压缩包 = 一话/一卷」拼成 337 篇文档 → `external-manga.jsonl`。
  系列名从**完整路径**里认，因为不少包被放在「第X话」「新」这类章节目录下，只用父目录名会把 79 篇全标成「新」。
- 再抽一遍 tier3：782 chunk → **750 条事实**（第一遍只有 555 条，因为当时名册缺漫画角色，
  模型拿不到「华扇/小铃/美宵」这些名字，抽出来也无主语可挂）。

**名册扩容（关键修复）**：名册 178 条里原本只有 124 条能出卡——初登场写在书名（茨歌仙/人妖名鉴/求闻史纪）
而非游戏名下的角色被判 `debut=None` 直接丢掉。现在 `m2_cards.py` 会用 `source_ordinal()` 回退到 `BOOK_ORD`，
**卡 124 → 139**，新增茨木华扇、本居小铃、稗田阿求、奥野田美宵、绵月丰姬等。
`m6_merge.py` 的 `canon()` 同步加了「短名是长名后缀且唯一」的匹配（华扇 → 茨木华扇），否则这些事实全被判「主语无法解析」。

**现在库里的抽取陈述（全部经 9b 复核）**

| 来源 | 条数 |
|---|---|
| tier1 设定集 | 308 |
| tier2 小说/访谈 | 423 |
| tier3 漫画 | 577 |
| **合计** | **1,308 条 / 132 个主体** |

复核结论：**支持 1,191 / 不支持 71 / 无关 43 / 未判 3**。
`query.py card` 的补遗段只显示「支持」「无关」两档（后者排后），「不支持」默认隐藏——
那 71 条基本是主语串台（`八云蓝是博丽灵梦最忠实的式神`、`古明地觉有一个名为古明地觉的妹妹`）。

**重建顺序（踩过的坑）**：`build_db.py` 会 `os.remove(DB)` 整库重建，`extra_facts` 一起消失。
正确顺序 `build_db.py → m6_merge.py → apply_verdicts.py`；复核结论的持久真源是 `verify.jsonl`，
由 `apply_verdicts.py` 回写（同一陈述多次复核取最差判定）。

## 十一、语义索引（v0.6，2026-12-06）

**为什么单独一个库**：`build_db.py` 会 `os.remove(DB)` 整库重建，向量表放进去会被冲掉，
所以向量存 `corpus/data/vectors.db`（只追加、按 kind+ref 去重，重建主库不影响它）。

**模型**：`bge-m3`（Ollama 官方库，1024 维，中文表现好）。请求走 `/api/embed`，32 条/批。
**成本**：零。26,279 条全量 **669 秒**（39–47 条/s），占用 122 MB；查询 0.9 秒（numpy 点积，向量入库前已 L2 归一化）。

**五类向量**

| kind | 条数 | 内容 | 典型问法 |
|---|---|---|---|
| `card` | 139 | 角色摘要（种族/职业/能力/描述/前 4 条设定） | 「红魔馆的女仆长是谁」 |
| `loc` | 92 | 地点摘要（分类/所在/关联） | 「永远亭在哪里」 |
| `fact` | 1,308 | 抽取陈述（带主语，含 tier） | 「茨木童子的手臂被封印」 |
| `line` | 22,663 | 台词（中文，缺中文用日文；<4 字跳过） | 「关于月亮的台词」 |
| `doc` | 2,077 | 出版物原文切块（1200 字/块，120 重叠） | 「晒黑的琪露诺」 |

**实测效果**（都是真跑出来的）
- `红魔馆的女仆长` → 十六夜咲夜 0.703，红美铃 0.664，蕾米莉亚 0.647
- `茨木童子的手臂被封印` → 华扇「将鬼之臂藏于神社并以此支配自身一切」0.598
- `晒黑的琪露诺` → 三月精单行本 2 卷后记 ZUN「本卷中会出现晒黑了的琪露诺」0.680
- `永远亭的主人是谁` → 蓬莱山辉夜 0.437（合理但不惊艳，bge-m3 对「主人」这类关系词不敏感）

**管线**：`python corpus/scripts/m10_embed.py build [--kind card] [--limit N]`（断点续跑）→
`python corpus/scripts/m10_embed.py query "..." -k 8 [--kind loc]`，或统一入口 `query.py sem`。

**边界**
- 只有 139 张卡有 `card` 向量；库里 178 名册里剩下的 39 个（旧作/未登场/无条目）没有。
- `line` 是「一句一条」，短句（「嗯」「？」）语义弱，检索靠上下文才有效，所以 <4 字直接跳过。
- `doc` 按字符硬切，会切断句子；命中后建议回 `query.py find` 看完整上下文。
- 漫画转写有 OCR 错字（生僻字），语义检索对此不敏感，但精确关键词检索（`find`）会漏。
