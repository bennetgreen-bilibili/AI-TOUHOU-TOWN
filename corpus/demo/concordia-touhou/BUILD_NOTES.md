# BUILD_NOTES — 打包与冒烟

> 只记录「怎么打、怎么验、哪里会踩坑」。玩法说明见 [README.md](README.md)。

## 当前产物（v0.32.0）

| 项 | 值 |
|---|---|
| 产物 | `dist/幻想乡日常.exe` |
| 大小 | 29,337,020 字节（约 29.3 MB，含 pygame） |
| 构建 | PyInstaller 6.22.3 / Python 3.14.3 / pygame-ce 2.5.8 |
| 模式 | `--onefile --console --runtime-tmpdir .` |
| 打包内容 | `run_play.py`、`playdata_world.json`、`sidequest/templates.json`（nature.py 由 model.py 自动导入，无需单独声明） |

`dist/API配置.txt` 只在缺失时复制，升级不会覆盖；`dist/run_play.ini` 同理。

## 打包

双击 `play/build_exe.bat`，或手动：

```bat
cd /d "corpus\demo\concordia-touhou\play"
python -m PyInstaller --noconfirm --clean --onefile --console --runtime-tmpdir . ^
  --name "幻想乡日常" --paths . --hidden-import pygame ^
  --distpath ../dist --workpath ../build --specpath ../build ^
  --add-data "C:\...\playdata_world.json;." ^
  --add-data "C:\...\sidequest\templates.json;sidequest" run_play.py
```

## 四类坑（都踩过）

1. **`%TEMP%` 不可写**：onefile 默认解压到 `%TEMP%`，部分机器报 `Could not create temporary directory!`。
   `--runtime-tmpdir .` 改为解压到 exe 同目录；代价是 exe 所在目录必须可写。
2. **`--add-data` 的相对路径**：有 `--specpath ../build` 时，相对路径会按 spec 目录解析，报
   `Unable to find ...\build\playdata_world.json`。一律写绝对路径。
3. **旧构建缓存**：改代码后不 `--clean` 可能打进旧 `templates.json`；打包前 `--noconfirm --clean`。
4. **在 MSYS bash 里直接跑 exe**：偶发 PyInstaller bootloader 报错（`strut_traceback` 之类）；
   冒烟改在 cmd 或 Python `subprocess` 里跑。`PLAY_SAVE_DIR` 也要给 Windows 路径，不能给 `/c/...`。

## 冒烟

```bat
rem 1) 无模型、纯规则跑一轮
dist\幻想乡日常.exe --no-ai --plain --as 博丽灵梦 --turns 1

rem 2) 战斗链路（脚本里写 /battle 夜巡的加练 再 /quit）
dist\幻想乡日常.exe --no-ai --plain --as 博丽灵梦 --script smoke-battle.txt

rem 3) 只验弹幕窗（会真开窗，Esc/关窗退出）
dist\幻想乡日常.exe --battle-window spec.json result.json
```

源码侧完整门禁：

```bat
python play\tools\gate.py
```

v0.32.0 构建后冒烟结果：headless 战斗正常出「【切磋】难度 ★☆☆☆☆ 1/5」与结算
（文钱 +10、好感 +4），退出码 0；`gate.py` 七阶段全绿（60 项测试）。
