# 本地资料接入口

把你自己手上的东方资料放进这个目录，然后运行：

```bash
python corpus/scripts/local_ingest.py
python corpus/scripts/build_db.py
```

## 放什么

支持直接读取：`.md` `.txt` `.json` `.jsonl` `.csv` `.tsv`
（Word/PDF 先转成 md/txt 再放，或告诉我，我加转换器）

推荐目录结构（可以自由，脚本会递归扫）：

```
corpus/local/
├── 设定/                 ← 你自己的设定集、二创设定、时间线笔记
├── 台词/                 ← 自录台词、同人剧本
├── 地图/                 ← 地点描述、幻想乡地理
├── 规则/                 ← 小镇规则、经济系统、事件表
└── 其他/
```

## 入库后的样子

- 每条文件 → 一条记录：`{source, title, ext, chars, sha1, text}`
- 写进 `corpus/data/local.jsonl`（幂等：同一文件内容不变不会重复入库）
- 再跑 `build_db.py` 会进 `local_docs` 表，可按关键词检索

## 标注约定（可选但推荐）

文件首行可以写 YAML 头，脚本会解析 `title` / `kind` / `work` / `tags`：

```
---
title: 红魔乡小镇事件表
kind: 规则
work: 6
tags: 红魔乡, 开局, 经济
---
正文……
```

没有头也能入库，只是少了元数据。
