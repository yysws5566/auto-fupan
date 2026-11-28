# -*- coding: utf-8 -*-
"""pyramid.json → PowerPoint（.pptx），只用标准库手写 OOXML。

用法：
    python scripts/render_pptx.py data/pyramid.json -o 复盘.pptx [--headline-mode brief]

封面 / 金字塔导读 / 总数据 / 字段聚焦 / 分对象 / 趋势 / 问题 / 动作+数据源。
16:9，一页一论点；论点句统一取 pyramid.json（四个载体同一份），不在这里另算。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ooxml import diag_view, pack_zip, xesc

FONT = "Microsoft YaHei"
C_TITLE = "0F172A"
C_BODY = "334155"
C_MUTED = "64748B"
C_BAD = "B42318"
C_HEAD = "0F172A"
C_ZEBRA = "F6F8FB"
C_ACCENT = "1D4ED8"

SW, SH = 12192000, 6858000
M = 685800                     # 左右边距
CW = SW - 2 * M                # 内容宽

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')

_sid = [1]


def nid():
    _sid[0] += 1
    return _sid[0]


def textbox(x, y, w, h, paras, anchor="t", wrap="square"):
    """paras: [{runs:[{t,sz,b,color}], align}]"""
    body = []
    for p in paras:
        algn = p.get("align", "l")
        runs = []
        for r in p.get("runs", []):
            sz = int(r.get("sz", 18) * 100)
            rpr = f'lang="zh-CN" altLang="en-US" sz="{sz}"'
            if r.get("b"):
                rpr += ' b="1"'
            fill = ""
            if r.get("color"):
                fill = f'<a:solidFill><a:srgbClr val="{r["color"]}"/></a:solidFill>'
            runs.append(
                f'<a:r><a:rPr {rpr}>{fill}<a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/></a:rPr>'
                f'<a:t>{xesc(r.get("t", ""))}</a:t></a:r>'
            )
        spc = p.get("space_before")
        ppr = f'<a:pPr algn="{algn}">'
        ppr += '<a:buNone/>'
        if spc:
            ppr += f'<a:spcBef><a:spcPts val="{int(spc*100)}"/></a:spcBef>'
        ppr += "</a:pPr>"
        body.append(f"<a:p>{ppr}{''.join(runs)}</a:p>")

    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{nid()}" name="TextBox {nid()}"/>'
            f'<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="{wrap}" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{anchor}">'
            f'<a:normAutofit/></a:bodyPr><a:lstStyle/>{"".join(body)}</p:txBody></p:sp>')


def rect(x, y, w, h, fill):
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{nid()}" name="Rect {nid()}"/>'
            f'<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>')


def table(x, y, w, col_ws, headers, rows, row_h=340000, head_h=380000, sz=12):
    """rows: [[{t,b,color,align}]]"""
    total = sum(col_ws)
    scale = w / total
    cols = [max(1, int(c * scale)) for c in col_ws]

    grid = "".join(f'<a:gridCol w="{c}"/>' for c in cols)

    def tc(txt, bold=False, color=None, bg=None, align="l"):
        fill = f'<a:solidFill><a:srgbClr val="{bg}"/></a:solidFill>' if bg else "<a:noFill/>"
        rpr = f'lang="zh-CN" altLang="en-US" sz="{sz*100}"' + (' b="1"' if bold else "")
        colr = f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>' if color else ""
        return (f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/>'
                f'<a:p><a:pPr algn="{align}"/><a:r><a:rPr {rpr}>{colr}'
                f'<a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/></a:rPr>'
                f'<a:t>{xesc(txt)}</a:t></a:r></a:p></a:txBody>'
                f'<a:tcPr marL="68580" marR="68580" marT="27432" marB="27432" anchor="ctr">'
                f'{fill}<a:lnB w="6350"><a:solidFill><a:srgbClr val="D8DEE9"/></a:solidFill></a:lnB>'
                f'</a:tcPr></a:tc>')

    trs = ['<a:tr h="%d">' % head_h]
    for h in headers:
        trs.append(tc(h, bold=True, color="FFFFFF", bg=C_HEAD))
    trs.append("</a:tr>")

    for i, r in enumerate(rows):
        bg = C_ZEBRA if i % 2 else None
        trs.append('<a:tr h="%d">' % row_h)
        for j, cellv in enumerate(r):
            if isinstance(cellv, dict):
                trs.append(tc(cellv.get("t", ""), cellv.get("b", False), cellv.get("color"), bg,
                              cellv.get("align", "l" if j == 0 else "r")))
            else:
                trs.append(tc(str(cellv), False, None, bg, "l" if j == 0 else "r"))
        trs.append("</a:tr>")

    h = head_h + row_h * len(rows)
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="{nid()}" name="Table {nid()}"/>'
            f'<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/>'
            f'</p:nvGraphicFramePr><p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">'
            f'<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>{grid}</a:tblGrid>'
            f'{"".join(trs)}</a:tbl></a:graphicData></a:graphic></p:graphicFrame>'), h


def slide(shapes_xml):
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<p:sld {NS}><p:cSld><p:spTree>'
            f'<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            f'<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{shapes_xml}</p:spTree></p:cSld>'
            f'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')


def fmt_num(x):
    """正文里嵌数字用：金额按万，其它按千分位。"""
    if x is None:
        return "—"
    if abs(x) >= 10000:
        return f"{x / 10000:,.1f}万"
    return f"{x:,.0f}"


def page_head(kicker, headline, sub=""):
    """每页统一结构：栏目名（小）+ 论点句（大，本页要说明什么）+ 口径（灰）。"""
    out = rect(M, 400000, CW, 12000, C_TITLE)
    out += textbox(M, 460000, CW, 300000,
                   [{"runs": [{"t": kicker, "sz": 11, "b": True, "color": C_ACCENT} ]}])
    hl_sz = 22 if len(headline) <= 32 else (20 if len(headline) <= 46 else 18)
    out += textbox(M, 760000, CW, 720000,
                   [{"runs": [{"t": headline, "sz": hl_sz, "b": True, "color": C_TITLE}]}])
    if sub:
        out += textbox(M, 1480000, CW, 320000,
                       [{"runs": [{"t": sub, "sz": 11, "color": C_MUTED}]}])
    return out


def chunks(items, per):
    """按每页容量切页；内容多就多页，不设总页数上限。"""
    if not items:
        return [[]]
    return [items[i:i + per] for i in range(0, len(items), per)]


def build(D, out_path, headline_mode="full"):
    brief = (headline_mode == "brief")
    v = diag_view(D)
    d = os.path.dirname(os.path.abspath(out_path))
    if d:
        os.makedirs(d, exist_ok=True)

    slides = []
    foc = D.get("focus") or {}
    pyr = D.get("pyramid") or {}

    def layer_verdict(lid):
        """论点句唯一来源是 pyramid.json，这里只取不算。"""
        for ly in (pyr.get("layers") or []):
            if ly.get("id") == lid:
                return ly.get("verdict") or ""
        return ""

    # 统一算几个反复要用的数
    objs = v["objects"]
    pos_objs = [o for o in objs if (o["excess_raw"] or 0) > 0]
    total_exc = sum((o["excess_raw"] or 0) for o in pos_objs) or 0
    main_kpi = v["kpis"][0] if v["kpis"] else None
    n_prob = len(v["problems"])
    n_act = len(v["actions"])
    n0 = sum(1 for p in v["problems"] if p.get("level") == "P0")
    n1 = sum(1 for p in v["problems"] if p.get("level") == "P1")

    # ---- 1 封面 ----
    s = rect(0, 0, SW, 2100000, C_TITLE)
    s += textbox(M, 780000, CW, 700000,
                 [{"runs": [{"t": v["title"], "sz": 34, "b": True, "color": "FFFFFF"}]}])
    s += textbox(M, 1450000, CW, 400000,
                 [{"runs": [{"t": f'{v["source"]}　·　{v["generated_at"]}', "sz": 13, "color": "CBD5E1"}]}])
    if v["one_line"]:
        s += textbox(M, 2500000, CW, 1400000,
                     [{"runs": [{"t": "结论", "sz": 14, "b": True, "color": C_ACCENT}]},
                      {"runs": [{"t": v["one_line"], "sz": 17, "color": C_TITLE}], "space_before": 8}])
    s += textbox(M, SH - 900000, CW, 500000,
                 [{"runs": [{"t": f'对比口径：{v["base_label"]}　·　数据 {v["rows"] or "—"}　·　对象 {v["n_objects"]}',
                             "sz": 12, "color": C_MUTED}]}])
    slides.append(slide(s))

    # ---- 1.5 金字塔导读：一页看完六层论点（结论先行） ----
    if pyr.get("layers"):
        s = page_head("金字塔导读", v["one_line"] or "结论见上页",
                      "一层一句带数字的论点 · 想深看哪层，后面有对应章节")
        y = 1900000
        for ly in pyr["layers"]:
            dim = "" if ly.get("has_data") else "（缺数据）"
            s += rect(M, y, 80000, 460000, C_ACCENT if ly.get("has_data") else C_MUTED)
            s += textbox(M + 200000, y, 1500000, 380000,
                         [{"runs": [{"t": ly["name"], "sz": 14, "b": True, "color": C_TITLE}]}])
            s += textbox(M + 1800000, y, CW - 1800000, 460000,
                         [{"runs": [{"t": ly["verdict"] + dim, "sz": 12.5, "color": C_BODY}]}])
            y += 560000
        slides.append(slide(s))

    # ---- 2 总数据：论点 + KPI 卡 ----
    if brief:
        dlt = main_kpi["delta_raw"] if main_kpi else None
        word = "提升" if (dlt or 0) > 0 else ("下滑" if (dlt or 0) < 0 else "基本持平")
        head = f'{v["metric"]}较{v["base_label"]}{word}'
        if v["direction"] == "either":
            head += '；方向不明，只陈述不判优劣'
        elif pos_objs:
            head += '；超额集中在少数对象'
        else:
            head += '；未见明显超额'
    else:
        head = layer_verdict("total") or f'{v["metric"]} 汇总'

    s = page_head("总数据", head, f'指标 {v["metric"]}　·　对比 {v["base_label"]}　·　数据 {v["rows"] or "—"} 行 / {v["n_objects"]} 个对象')
    n = max(1, len(v["kpis"]))
    gap = 160000
    card_w = min(int((CW - gap * (n - 1)) / n), int(CW / 3))
    for i, k in enumerate(v["kpis"]):
        x = M + i * (card_w + gap)
        s += rect(x, 1980000, card_w, 1320000, "F1F5F9")
        s += textbox(x + 160000, 2090000, card_w - 320000, 360000,
                     [{"runs": [{"t": k["label"], "sz": 12, "color": C_MUTED}]}])
        s += textbox(x + 160000, 2430000, card_w - 320000, 480000,
                     [{"runs": [{"t": k["value"], "sz": 22, "b": True, "color": C_TITLE}]}])
        s += textbox(x + 160000, 2900000, card_w - 320000, 320000,
                     [{"runs": [{"t": f'{v["base_label"]} {k["base"]}　{k["delta"]}', "sz": 11, "color": C_MUTED}]}])
    ox = M + n * (card_w + gap)
    if ox < SW - M - 400000:
        span = f'{v["periods"][0]} ~ {v["periods"][-1]}' if v["periods"] else "—"
        ov = [{"runs": [{"t": "数据概览", "sz": 12, "b": True, "color": C_ACCENT}]}]
        for line in (f'数据量　{v["rows"] or "—"} 行',
                     f'对象　　{v["n_objects"]} 个',
                     f'期间　　{span}',
                     f'对比　　{v["base_label"]}'):
            ov.append({"runs": [{"t": line, "sz": 12, "color": C_BODY}], "space_before": 6})
        s += textbox(ox, 1980000, SW - M - ox, 1320000, ov)

    if v["trend"]:
        recent = v["trend"][-3:]
        txt = "　".join(f'{t["period"]} {t["value"]}（环比 {t["mom"]}）' for t in recent)
        s += textbox(M, 3560000, CW, 700000,
                     [{"runs": [{"t": "最近三期", "sz": 12, "b": True, "color": C_ACCENT} ]},
                      {"runs": [{"t": txt, "sz": 13, "color": C_BODY}], "space_before": 6}])
    if v["problems"]:
        s += textbox(M, 4420000, CW, 340000,
                     [{"runs": [{"t": "主要问题", "sz": 12, "b": True, "color": C_ACCENT}]}])
        y = 4760000
        for p in v["problems"][:3]:
            s += textbox(M, y, CW, 320000,
                         [{"runs": [{"t": f'[{p["level"]}] ', "sz": 12, "b": True, "color": C_BAD},
                                    {"t": f'{p["object"]}　{p["title"]}', "sz": 12, "color": C_BODY}]}])
            y += 380000
    slides.append(slide(s))

    # ---- 3 字段聚焦：论点 + 全字段表（有内容就出，页数按字段数走）----
    if foc.get("fields"):
        vcn = {"target": "目标指标", "signal": "有效信号", "weak": "仅参考", "redundant": "重复列",
               "noise": "噪声", "drop_sparse": "缺值过多", "drop_constant": "常量"}
        c = foc.get("counts") or {}
        used_n = (c.get("target") or 0) + (c.get("signal") or 0)
        skip_n = sum((c.get(k) or 0) for k in ("noise", "redundant", "drop_sparse", "drop_constant"))
        keep_names = [f["display"] for f in foc["fields"] if f["verdict"] in ("target", "signal")]
        nm = "、".join(keep_names[:3]) + ("…" if len(keep_names) > 3 else "")
        weak_n = c.get("weak") or 0
        if brief:
            head = f'多数字段与「{foc.get("metric_display", "")}」无关，只保留少数有效信号'
            if weak_n:
                head += '，其余仅作参考'
        else:
            head = layer_verdict("focus") or f'{len(foc["fields"])} 个字段筛出 {used_n} 个有效'
        frows_all = []
        for f in foc["fields"]:
            r_txt = "—" if f.get("r") is None else f"{f['r']:+.2f}"
            e_txt = "—" if f.get("eta2") is None else f"{f['eta2']:.2f}"
            frows_all.append([{"t": f["display"]}, {"t": f"{f['coverage']:.0%}"}, {"t": r_txt},
                              {"t": e_txt}, {"t": vcn.get(f["verdict"], f["verdict"])}])
        for pi, part in enumerate(chunks(frows_all, 12)):
            kick = "字段聚焦（降噪）" if pi == 0 else f"字段聚焦（续 {pi + 1}）"
            s = page_head(kick, head if pi == 0 else f'按「{foc.get("metric_display", "")}」筛出的全部字段',
                          '列名保持原样，不改名、不合并　·　r = 与目标指标相关系数　·　eta² = 区分对象能力　·　置换检验（打乱 200 次）')
            t, th = table(M, 1900000, CW, [4200, 1300, 2000, 1900, 2000],
                          ["字段（原名）", "覆盖", "与指标 r", "eta²", "判定"], part)
            s += t
            slides.append(slide(s))

    # ---- 4 分对象：论点 + 全对象表（每页 11 行，超了就续页）----
    if objs:
        if pos_objs:
            if brief:
                head = '超额集中在少数对象，头部对象占大头'
            else:
                head = layer_verdict("objects") or f'{v["n_objects"]} 个对象'
        else:
            head = '各对象基本均衡，未见明显超额' if brief else (layer_verdict("objects") or f'{v["n_objects"]} 个对象均未超出应得水平')
        for pi, part in enumerate(chunks(objs, 11)):
            kick = "分对象" if pi == 0 else f"分对象（续 {pi + 1}）"
            s = page_head(kick, head if pi == 0 else f'其余 {v["n_objects"] - 11 * pi} 个对象',
                          f'按超额降序　·　超额 = 按整体 {v["base_label"]} 水平的应得值 − 实际值　·　共 {v["n_objects"]} 个')
            rows = []
            for o in part:
                dc = C_BAD if (o["delta_raw"] is not None and (
                    (o["delta_raw"] > 0 and v["direction"] == "lower_better") or
                    (o["delta_raw"] < 0 and v["direction"] == "higher_better"))) else C_BODY
                ec = C_BAD if (o["excess_raw"] or 0) > 0 else C_BODY
                rows.append([
                    {"t": o["name"]}, {"t": o["value"]}, {"t": o["base"], "color": C_MUTED},
                    {"t": o["delta"], "color": dc},
                    {"t": o["excess"], "b": (o["excess_raw"] or 0) > 0, "color": ec},
                    {"t": o["exc_share"]},
                ])
            t, th = table(M, 1900000, CW, [2800, 1900, 1900, 1600, 1900, 1500],
                          ["对象", "本期", v["base_label"], "变化", "超额", "占异常"], rows)
            s += t
            slides.append(slide(s))

    # ---- 5 趋势：论点 + 全期间表 ----
    if v["trend"]:
        f0, fl = v["trend"][0], v["trend"][-1]
        if brief:
            vsb = fl["vs_base"]
            dirw = "上行" if vsb.startswith("+") else ("下行" if vsb.startswith("-") else "持平")
            head = f'整体{dirw}，末期为{"高点" if dirw == "上行" else ("低点" if dirw == "下行" else "持平")}'
            last = v["trend"][-1]
            mom = last["mom"]
            if mom and not mom.startswith("—"):
                mw = "回升" if mom.startswith("+") else "回落"
                head += f'；最新一期环比{mw}'
        else:
            head = layer_verdict("trend") or f'{f0["period"]} → {fl["period"]}：{f0["value"]} → {fl["value"]}（{fl["vs_base"]}）'
        trs = [[t["period"], t["value"], t["mom"], t["vs_base"]] for t in v["trend"]]
        for pi, part in enumerate(chunks(trs, 14)):
            kick = "趋势" if pi == 0 else f"趋势（续 {pi + 1}）"
            s = page_head(kick, head if pi == 0 else f'{v["metric"]} 后续期间',
                          f'{v["metric"]} 按期走势　·　环比与较{v["base_label"]}')
            t, th = table(M, 1900000, CW, [2400, 2600, 2400, 2400],
                          ["期间", v["metric"], "环比", f'较{v["base_label"]}'], part)
            s += t
            slides.append(slide(s))

    # ---- 6 问题：论点 + 全量问题（每页 6 条）----
    if v["problems"]:
        if brief:
            head = '问题按影响分档，P0 优先处理'
            if total_exc:
                head += '，可覆盖大部分缺口'
        else:
            head = layer_verdict("problems") or f'{n_prob} 条问题：P0 {n0} 条、P1 {n1} 条'
        for pi, part in enumerate(chunks(v["problems"], 6)):
            kick = "比对问题" if pi == 0 else f"比对问题（续 {pi + 1}）"
            s = page_head(kick, head if pi == 0 else f'其余问题（{len(v["problems"]) - 6 * pi} 条）',
                          "按影响排序　·　每条都带数字依据")
            y = 1900000
            for p in part:
                s += rect(M, y, 80000, 580000, C_BAD)
                s += textbox(M + 200000, y, CW - 200000, 380000,
                             [{"runs": [{"t": f'[{p["level"]}] {p["object"]}', "sz": 14, "b": True, "color": C_TITLE},
                                        {"t": f'　{p["title"]}', "sz": 14, "color": C_TITLE}]}])
                if p["evidence"]:
                    s += textbox(M + 200000, y + 320000, CW - 200000, 300000,
                                 [{"runs": [{"t": p["evidence"], "sz": 11, "color": C_MUTED}]}])
                y += 700000
            slides.append(slide(s))

    # ---- 7 动作：论点 + 全量动作（每页 5 条）+ 数据源 ----
    if v["actions"]:
        head = ('先做前几个动作即可拿回大部分缺口' if brief
                else (layer_verdict("actions") or f'{n_act} 个动作，按影响从大到小排'))
        for pi, part in enumerate(chunks(v["actions"], 5)):
            kick = "解决方法" if pi == 0 else f"解决方法（续 {pi + 1}）"
            s = page_head(kick, head if pi == 0 else f'其余动作（{len(v["actions"]) - 5 * pi} 个）',
                          "每条动作对应一个问题，带执行口径")
            y = 1900000
            for a in part:
                s += textbox(M, y, CW, 360000,
                             [{"runs": [{"t": f'[{a["level"]}] {a["object"]}', "sz": 14, "b": True, "color": C_TITLE},
                                        {"t": f'　{a["title"]}', "sz": 14, "color": C_BODY}]}])
                if a["detail"]:
                    s += textbox(M + 200000, y + 300000, CW - 200000, 380000,
                                 [{"runs": [{"t": a["detail"], "sz": 10.5, "color": C_MUTED}]}])
                y += 800000
            if pi == len(chunks(v["actions"], 5)) - 1:
                s += textbox(M, SH - 900000, CW, 560000, [
                    {"runs": [{"t": "数据源", "sz": 12, "b": True, "color": C_ACCENT}]},
                    {"runs": [{"t": (v["source"] or "—") + (f'　·　{v["anchor"]}' if v["anchor"] else ""), "sz": 10, "color": C_MUTED}], "space_before": 4},
                    {"runs": [{"t": "本报告由脚本按后台数据自动生成，结论供参考；口径以业务方为准。", "sz": 10, "color": C_MUTED}], "space_before": 2},
                ])
            slides.append(slide(s))

    # ---------- 打包 ----------
    files = {}
    n_slides = len(slides)

    # presentation.xml.rels 里 slide{i} 挂在 rId{i+1}，这里必须对齐，否则整本前移一页
    sld_ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, n_slides + 1))
    presentation = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    f'<p:presentation {NS}>'
                    f'<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                    f'<p:sldIdLst>{sld_ids}</p:sldIdLst>'
                    f'<p:sldSz cx="{SW}" cy="{SH}"/><p:notesSz cx="6858000" cy="9144000"/>'
                    f'</p:presentation>')
    files["ppt/presentation.xml"] = presentation

    rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    for i in range(1, n_slides + 1):
        rels.append(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>')
    rels.append(f'<Relationship Id="rId{n_slides + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>')
    rels.append(f'<Relationship Id="rId{n_slides + 3}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/presProps" Target="presProps.xml"/>')
    rels.append("</Relationships>")
    files["ppt/_rels/presentation.xml.rels"] = "".join(rels)

    files["ppt/presProps.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                                  f'<p:presentationPr {NS}/>')

    # 母版
    master_tree = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                   '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                   '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
    master = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
              f'<p:sldMaster {NS}>'
              f'<p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
              f'<p:spTree>{master_tree}</p:spTree></p:cSld>'
              f'<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
              f'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
              f'<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
              f'</p:sldMaster>')
    files["ppt/slideMasters/slideMaster1.xml"] = master

    files["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>')

    layout = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
              f'<p:sldLayout {NS} type="blank" preserve="1">'
              f'<p:cSld name="Blank"><p:spTree>{master_tree}</p:spTree></p:cSld>'
              f'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    files["ppt/slideLayouts/slideLayout1.xml"] = layout

    files["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>')

    # 主题
    files["ppt/theme/theme1.xml"] = theme_xml()

    # 幻灯片
    for i, sx in enumerate(slides, start=1):
        files[f"ppt/slides/slide{i}.xml"] = sx
        files[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '</Relationships>')

    # 内容类型
    ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
          '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
          '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
          '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
          '<Override PartName="/ppt/presProps.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presProps+xml"/>']
    for i in range(1, n_slides + 1):
        ct.append(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
    ct.append("</Types>")
    files["[Content_Types].xml"] = "".join(ct)

    files["_rels/.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '</Relationships>')

    pack_zip(out_path, files)
    return {"path": out_path, "slides": n_slides}


def theme_xml():
    clr = {
        "dk1": "000000", "lt1": "FFFFFF", "dk2": "0F172A", "lt2": "F1F5F9",
        "accent1": "1D4ED8", "accent2": "0E7490", "accent3": "B45309",
        "accent4": "15803D", "accent5": "7E22CE", "accent6": "B42318",
        "hlink": "1D4ED8", "folHlink": "7E22CE",
    }
    colors = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in clr.items())
    lines = "".join(
        f'<a:ln w="{w}" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
        f'<a:prstDash val="solid"/></a:ln>' for w in (6350, 12700, 19050))
    fills = "".join(
        f'<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' for _ in range(3))
    effects = "".join(
        '<a:effectStyle><a:effectLst/></a:effectStyle>' for _ in range(3))
    bgfills = "".join(
        f'<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' for _ in range(3))
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="metric-diagnosis">'
            f'<a:themeElements>'
            f'<a:clrScheme name="md">{colors}</a:clrScheme>'
            f'<a:fontScheme name="md">'
            f'<a:majorFont><a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/><a:cs typeface=""/></a:majorFont>'
            f'<a:minorFont><a:latin typeface="{FONT}"/><a:ea typeface="{FONT}"/><a:cs typeface=""/></a:minorFont>'
            f'</a:fontScheme>'
            f'<a:fmtScheme name="md">'
            f'<a:fillStyleLst>{fills}</a:fillStyleLst>'
            f'<a:lnStyleLst>{lines}</a:lnStyleLst>'
            f'<a:effectStyleLst>{effects}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{bgfills}</a:bgFillStyleLst>'
            f'</a:fmtScheme>'
            f'</a:themeElements></a:theme>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("diag")
    ap.add_argument("-o", "--out", default="复盘.pptx")
    ap.add_argument("--headline-mode", default="full", choices=["full", "brief"],
                    help="full=论点句带数字（默认）；brief=论点句只给结论，数字留给下面表格")
    args = ap.parse_args()
    D = json.load(open(args.diag, encoding="utf-8"))
    info = build(D, args.out, args.headline_mode)
    print(f'PPT 已生成：{info["path"]}')
    print(f'  {info["slides"]} 页（一页一论点，页数随内容）　论点句：{"结论句" if args.headline_mode == "brief" else "带数字"}')


if __name__ == "__main__":
    main()
