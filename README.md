# auto-fupan · 自动复盘

[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.9%2B-3776AB.svg)](#三步上手)
[![deps](https://img.shields.io/badge/dependencies-0-success.svg)](#三步上手)
[![tests](https://github.com/yysws5566/auto-fupan/actions/workflows/ci.yml/badge.svg)](https://github.com/yysws5566/auto-fupan/actions/workflows/ci.yml)

<p align="center">
  <img src="docs/banner.png" alt="auto-fupan · 丢一张杂乱数据表，出一份结论先行的复盘" width="100%">
</p>

<p align="center">
  <video src="https://github.com/yysws5566/auto-fupan/raw/main/docs/demo.mp4" controls muted playsinline width="100%"></video>
  <br>
  <sub>用仓库自带的 demo 数据真跑录制，30 秒 · <a href="https://github.com/yysws5566/auto-fupan/blob/main/docs/demo.mp4">视频打不开就点这里</a></sub>
</p>

> 给一份杂乱的数据表，出一套「**结论先行、层层有数**」的复盘：一句话结论 → 六层论点 → 数据明细，默认表格（xlsx），可选 HTML / 长图 / Word / PPT。
> Feed it a messy spreadsheet, get a pyramid-structured retrospective: conclusion first, every claim backed by numbers.

![hero](docs/hero.png)

> 上图是 demo 数据真跑出来的复盘长图头部（完整长图见 [`demo/out/shop-fupan.png`](demo/out/shop-fupan.png)，由本仓库管线现场生成，非手工制作）。

## 为什么是它

- **主指标自动选**：不告诉你「看哪个数」的复盘都是耍流氓——eta² 效应量×6 + 覆盖率×4 统计定分，选错率高的关键词表只在平局区当裁判，依据写进报告
- **自动降噪**：相关性 + 置换检验筛掉没信号的字段，杂表进来不迷路
- **金字塔结构**：塔尖一句话结论、六层论点（总量/结构/趋势/降噪/问题/动作）、塔基口径，每个论点句四种载体唯一源
- **五载体一次出**：xlsx（默认）/ HTML / 长图 PNG / Word / PPT，一源多渲染
- **零第三方依赖**：纯 Python 标准库（OOXML 自己写），解压即用、离线可跑；`--redact` 一键代号化脱敏版

## 什么数据能跑

只要表里有「**对象、时间、数字**」：投放账户、门店流水、SKU 销量、供应商交期、项目进度、区域业绩、运维监控——不绑定行业，不绑定后台，不联网。

## 三步上手

```bash
# 1 装：解压即可，Python 3.9+，零第三方依赖（长图另需 Chrome）
# 2 跑：
python scripts/run.py 你的数据.xlsx                    # 默认出 xlsx 复盘表
python scripts/run.py 你的数据.xlsx --formats xlsx,html,png,docx,pptx
# 3 看：输出和源表同目录（撞名自动加 _复盘 后缀），结论在第一行

# 想先看效果：demo 数据 + 产物都在 demo/ 里，四域示例（门店/供应商/运维/宽表）
```

对象列/时间列/主指标都可以不给（自动识别，依据写进报告），也可以 `--object-col` `--metric` 手动钉死。大表 >5000 行自动采样 5000（固定种子，写进口径）。

## 合规与免责

- `demo/` 全部数据由固定种子程序生成，**纯属虚构**，不对应任何真实账户或主体
- 复盘结论是统计描述，**不构成投资或经营建议**；责任边界见 [`DISCLAIMER.md`](DISCLAIMER.md)（现状提供、零责任）
- 本地运行、不联网、不上传数据

## 姊妹项目

[browser-farm](https://github.com/yysws5566/browser-farm) · [beat-cut](https://github.com/yysws5566/beat-cut) · [adflow](https://github.com/yysws5566/adflow) · [agent-skills-zh](https://github.com/yysws5566/agent-skills-zh)
