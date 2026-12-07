# 幻想乡日常 · AI TOUHOU TOWN

> 东方 Project 语料库驱动的自由文字游戏：玩家扮演角色自由行动，AI 当主持人判定，
> 程序守世界规则，139 个 NPC 按日程自己过日子。
>
> 当前基线 **v0.31**（2026-12-08）。v1–v27 的完整迭代记录见
> [`docs/CHANGELOG.md`](../../../docs/CHANGELOG.md)。

## 这是什么

- **语料库**（[`corpus/`](../../)）：TH06–TH20 共 15 部正作、139 张角色卡、23,148 句中日对照台词、
  5,040 条舞台事件、1,308 条带证据的设定陈述、26,279 条语义向量。见 [`CORPUS.md`](../../CORPUS.md)。
- **文字游戏**（本目录 `play/`）：ERA 风终端界面。世界 44 个地点 / 104 个子区域 / 230 个物体 /
  139 个人物 / 2,230 对关系；日程、门禁、约定、事件、传闻、串门都是代码推演，AI 只在
  「判定玩家行动、写对话、破例」时出现。另有 480×640 实时弹幕窗：`/battle` 进支线，
  路人也会在交互模式里拦你（6% 随机遭遇）。

## 快速开始

```bash
cd corpus/demo/concordia-touhou

python play/run_play.py --fake      # 假模型：0 调用，验证流程
python play/run_play.py --no-ai     # 纯规则：0 调用，仍然能玩
python play/run_play.py             # 默认本机 Ollama（qwen35-4b-abliterated）
python play/run_play.py --model deepseek-chat \
    --oai-base https://api.deepseek.com/v1 --oai-key sk-xxx   # 外接大模型
```

配 API 的两种方式（二选一）：

```ini
# 方式一：dist/API配置.txt 或 run_play.ini（键名中英文都行）
PLAY_MODEL=deepseek-chat
PLAY_OAI_BASE=https://api.deepseek.com/v1
PLAY_OAI_KEY=sk-换成你自己的
PLAY_LOCAL_MODEL=qwen35-4b-abliterated:latest
```

```text
# 方式二：进游戏后
/api
```

打包：双击 `play/build_exe.bat`，产物 `dist/幻想乡日常.exe`（约 9.7 MB，需 Python 3.12 + pyinstaller）。
战斗窗需要 `pygame-ce`（`pip install pygame-ce`）；没有 pygame 时，其余玩法不受影响。

## 一回合发生什么

1. 拼状态卡（时间、数值、在场人物与好感、附近物体、最近事实、当前目标）。
2. **1 次模型调用**：主持人返回 `{"narration", "minutes", "changes[]"}`。
3. 程序在**世界副本**上试跑 `changes`，收集被打回的原因（够不着 / 物体不存在 / 门没开）。
4. 有打回且来源是 AI → 把原因塞回 prompt 重问一次；再不行只落地合法部分。
5. `world.advance(minutes)`：每 15 分钟一格推演 NPC 日程、门禁、事件、关系、传闻。
6. 重画界面，进入下一回合。

程序只守**四条不变量**：物体必须存在 / 够不着不能动（同地点会自动走过去）/ 时间只进不退 /
数值有上下限。能不能做成、花多久、对方什么反应，由主持人写。

## 设计要点

- **三层分工**：确定性状态机（日程/移动/门禁/关系/事件）→ 词条库（动作、0 调用）→ AI（判定/对话/破例）。
- **确定性**：固定 `seed` 时世界推演逐字节一致，A/B 与回归才有意义。
- **拒答兜底**：API 大模型 → 本地消融模型 → 中性化重写 → 规则/模板兜底，链路每一级都记日志。
- **存档**：`play/saves/`（自动档上限 100 + 手动档），`/save`、`/load`、`/autosave`。
- **默认本地模型**：不配 API 时全链路走本机 Ollama，0 成本；云端只在需要时用。

## 常用命令

```text
/api            设置模型（名称/地址/密钥）与本地兜底，写进配置文件
/save [名字]    手动存档
/load [序号]    列出/读取存档
/autosave       查看自动存档
/battle [支线]  打一场弹幕支线（不带名字挑当前地点的一场）
/status         当前状态
/look           看看周围
/info [名字]    角色资料（身份/能力/符卡/关系）
/rel            关系表
/as 名字        换扮演角色
/help           帮助
/quit           退出（会存一次）
```

## 目录

```text
play/
  run_play.py     主循环、指令、重问、存档
  world.py        门面：状态、存取（schema v1）、核心规则入口
  core/           解耦模块：clock/actor/travel/object/schedule/relation/view/rule
  gm.py           主持人：prompt、一次调用、JSON 抽取、拒答识别、规则兜底
  ui.py           终端界面（中文双宽）
  combat/         实时弹幕：engine（逻辑）/ window（pygame）/ launch（起窗）
  sidequest/      支线模板 templates.json + model.py（校验/打包/结算）
  make_world.py   由地图/日程/关系数据生成 playdata_world.json
  test_play.py    历史自检（211 项，0 调用）
  tests/          test_legacy（34 项包装）+ test_tracing + test_save_schema
                  + test_combat + test_combat_window（共 53 项）
  tools/          gate / runner / golden / validate / ui_snapshot
  phrases.json    动作词条库（575 条）
```

## 文档索引

| 文档 | 内容 |
|---|---|
| [`docs/STATUS.md`](../../../docs/STATUS.md) | 当前进度与下一步（每次会话先读） |
| [`docs/ROADMAP.md`](../../../docs/ROADMAP.md) | 里程碑 M1–M5 |
| [`docs/BACKLOG.md`](../../../docs/BACKLOG.md) | 需求池与优先级 |
| [`docs/DECISIONS.md`](../../../docs/DECISIONS.md) | 架构与产品决策（ADR） |
| [`docs/CHANGELOG.md`](../../../docs/CHANGELOG.md) | v1–v27 历史原文 |
| [`docs/IMPROVE-PLAN.md`](../../../docs/IMPROVE-PLAN.md) | 流程改进方案 |
| [`CORPUS.md`](../../CORPUS.md) | 语料库结构、管线、边界 |

## 已知限制（v0.31）

- `world.py` 已拆成 `core/` 8 个模块（机械搬运，行为零变化）；exe 在 B4 后重新打包。
- 存档有 `schema_version=1` 与迁移入口；旧 v0 存档仍可直接读。
- UI 已有 3 地点 × 3 宽度快照门禁，但配色/小屏仍未做响应式。
- 无主线：玩家自由行动；战斗与支线已接（5 条模板），但模板数量、难度分层和 AI 组装仍待补（B-002/B-014/B-015）。
- 弹幕窗固定 480×640；没有做分辨率/手柄适配，失败惩罚故意很轻。
- 真机验证依赖模型调用；已有 `--trace` / `--replay` 与 7 天黄金基线。
