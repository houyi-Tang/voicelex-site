---
title: VoiceLex Dictionary Data / 词典数据
---

VoiceLex bundles an English–Chinese dictionary derived from the **FreeDict English-Chinese dictionary (`eng-zho`), edition 2025.11.23**, maintained by Karl Bartel / FreeDict. Its content comes from **Wiktionary** contributors, processed through **DBnary** and **WikDict**.

The derived database is licensed under the **[Creative Commons Attribution-ShareAlike 3.0 Unported](https://creativecommons.org/licenses/by-sa/3.0/)** license, the same as its source. This license applies only to the dictionary data, not to the VoiceLex app's code.

VoiceLex 内置的英汉词典源自 **FreeDict 英汉词典（2025.11.23 版）**，内容来自 Wiktionary 的众多编者，经 DBnary、WikDict 处理。派生数据库沿用 **CC BY-SA 3.0** 许可；该许可只适用于词典数据，不适用于 VoiceLex 的程序代码。

## Download / 下载

This is the exact database shipped inside the app, freely available here under CC BY-SA 3.0.

| File | Notes |
|---|---|
| [VoiceLexDictionary.sqlite3](VoiceLexDictionary.sqlite3) | 7.3 MB, SQLite. SHA-256 `5edbe48f67024bffe0027e613a9e9d73c742cbb909ff5b8095f785724f6f1f5e` |
| [LICENSE-CC-BY-SA-3.0.txt](LICENSE-CC-BY-SA-3.0.txt) | Full license text |
| [importer/import_dictionary.py](importer/import_dictionary.py) | Deterministic importer (Python standard library only) |
| [importer/source_manifest.json](importer/source_manifest.json) | Pinned source URL and checksums |
| [importer/](importer/) | How to rebuild the database from the source |

Source archive: <https://download.freedict.org/dictionaries/eng-zho/2025.11.23/freedict-eng-zho-2025.11.23.src.tar.xz>

## Changes from the source / 相对原始数据的改动

- Duplicate part-of-speech entries are merged by normalized headword, keeping source order.
- 20 source senses with an empty Chinese translation are omitted.
- Within a headword, common senses are placed before proper-noun senses (stable order otherwise).
- Regular inflected forms and a small table of irregular forms are added so inflected words resolve to their headword.
- When displaying Chinese glosses, the app converts Traditional characters to Simplified and removes the duplicates this creates. The database file itself is unchanged.

- 按规范化词头合并重复词性条目，保持原顺序。
- 去掉 20 条没有中文翻译的义项。
- 同一词条内常用义项排在专有名词义项之前。
- 增加规则变形和少量不规则变形，使变形词能查到原词。
- App 显示中文释义时把繁体转换为简体并去除转换后产生的重复；数据库文件本身未改动。
