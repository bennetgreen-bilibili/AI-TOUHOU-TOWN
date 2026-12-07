# STATUS — AI TOUHOU TOWN

> 一页说清「做到哪、下一步做什么」。每次会话开始读这一页；结束前更新。
> 最近更新：2026-12-08（B3 解耦与存档版本）

## 一句话

东方 Project 语料库 + 自治小镇模拟 + ERA 风文字游戏（`play/`）。当前目标：把「走一步改一步」改成「批次交付 + 自动门禁」。

## 资产清单（2026-12-08 基线）

| 层 | 规模 | 状态 |
|---|---|---|
| 语料库 `corpus/` | 15 正作、139 角色卡、23,148 句台词、5,040 舞台事件、1,308 条抽取事实、26,279 条向量 | v0.6，脚本可重跑 |
| 小镇模拟 `corpus/demo/` | 三层分工、动作词条 575 条、2,230 对关系、42+17 条事件、7 天模拟日志 | demo 阶段，逻辑已并入 play/ |
| 文字游戏 `play/` | 44 地点 / 104 子区域 / 230 物体 / 139 人物；211 项自检；ERA 风终端界面；exe 已打包 | v27，可玩竖切 |

## 当前批次

**B3 解耦与存档版本**（已完成，2026-12-08）

- [x] `world.py` 拆成 `core/` 8 个 mixin（clock/actor/travel/object/schedule/relation/view/rule）+ `_shared.py`
- [x] `world.py` 1,700+ 行 → 约 160 行门面；外部 API 不变
- [x] 存档 `schema_version=1` + `migrate_save()`：v0 旧档可读，未来版本拒绝
- [x] 门禁全绿：40 项测试 + 黄金基线零 diff + UI 三档零 diff + 假模型/纯规则冒烟
- [x] 修复 `.gitignore` 锚定，`play/tests/_tmp/`、`gate-report.json`、`saves/` 不再入库
- [x] B-021：用拆分后代码重打包 `dist/幻想乡日常.exe`（9.71 MB）并冒烟通过；打包加 `--runtime-tmpdir .`，onefile 解压到 exe 同目录，不再依赖 `%TEMP%`（此前默认 %TEMP% 下会报「Could not create temporary directory!」）

**B2 可测性**（已完成，2026-12-08）

- [x] `play/tools/gate.py` 统一门禁；37 项测试（34 旧自检包装 + 3 trace/replay）
- [x] seed=17 的 7 天黄金基线、3 地点 × 3 宽度 UI 快照、世界数据校验 0 问题
- [x] `--trace/--replay/--seed` 模型调用录制回放

## 已知 P0/P1

| ID | 问题 | 归属 |
|---|---|---|
| B-005 | `test_play.py` 依赖系统临时目录，受限环境直接崩 | B2 已完成 |
| B-006 | 存档无 `schema_version`，世界数据重生成后旧档不可读 | B3 已完成 |
| B-007 | `world.py` 82 KB / 1,700+ 行单类，改动牵全身 | B3 已完成 |
| B-010 | UI 只有一种宽度，80/100/120 下溢出靠手调 | B2 已完成 |
| B-011 | 无固定 seed 的 7 天黄金基线，回归靠肉眼 | B2 已完成 |

## 下一步

1. B-021：用拆分后的代码重打包 `dist/幻想乡日常.exe` 并冒烟。
2. B4：自由玩法（无主线）+ 战斗系统 + 支线模板（AI 组装），见 ROADMAP M4。

## 约定

- 默认用**本地 Ollama**（`qwen3.5` 系列）跑模拟、生成、验证；云端 API 只在需要更强能力或对照测试时用。
- 一批只做 P0/P1；新想法入 BACKLOG，不插队。
