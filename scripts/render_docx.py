# -*- coding: utf-8 -*-
"""pyramid.json → Word（.docx），只用标准库手写 OOXML。

用法：
    python scripts/render_docx.py data/pyramid.json -o 复盘.docx

版式：A4 横向，标题 + 一句话结论 + 金字塔导读 + 分节（总数据/字段聚焦/分对象/趋势/问题/动作/数据源）。
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ooxml import diag_view, pack_zip, xesc

FONT = "Microsoft YaHei"
C_DARK = "0F172A"
C_MUTED = "64748B"
C_LINE = "D8DEE9"
C_BAD = "B42318"
C_HEAD_BG = "0F172A"
C_ZEBRA = "F6F8FB"
C_NOTE_BG = "F1F5F9"

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def run(text, sz=20, bold=False, color=None, font=FONT):
    """一个文字 run。sz 单位是半磅（20 = 10pt）。"""
    rpr = f'<w:rFonts w:ascii="{font}" w:eastAsia="{font}" w:hAnsi="{font}"/>'
    if bold:
        rpr += "<w:b/>"
    if color:
        rpr += f'<w:color w:val="{color}"/>'
    rpr += f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>'
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{xesc(text)}</w:t></w:r>'


def para(runs, align=None, space_before=0, space_after=80, shd=None, ind=0, line=264):
    ppr = f'<w:spacing w:before="{space_before}" w:after="{space_after}" w:line="{line}" w:lineRule="auto"/>'
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    if ind:
        ppr += f'<w:ind w:left="{ind}"/>'
    if shd:
        ppr += f'<w:shd w:val="clear" w:color="auto" w:fill="{shd}"/>'
    body = "".join(runs) if isinstance(runs, (list, tuple)) else runs
    return f"<w:p><w:pPr>{ppr}</w:pPr>{body}</w:p>"


def cell(text, width, bold=False, color=None, bg=None, sz=18, align="left"):
    tcpr = f'<w:tcW w:w="{width}" w:type="dxa"/><w:vAlign w:val="center"/>'
    if bg:
        tcpr += f'<w:shd w:val="clear" w:color="auto" w:fill="{bg}"/>'
    p = f'<w:p><w:pPr><w:spacing w:before="40" w:after="40"/><w:jc w:val="{align}"/></w:pPr>{run(text, sz=sz, bold=bold, color=color)}</w:p>'
    return f"<w:tc><w:tcPr>{tcpr}</w:tcPr>{p}</w:tc>"


def table(headers, rows, widths):
    """headers: [str]；rows: [[(text,bold,color)]]"""
    borders = "".join(
        f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="{C_LINE}"/>'
        for s in ("top", "left", "bottom", "right", "insideH", "insideV")
    )
    xml = [f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/>'
           f'<w:tblBorders>{borders}</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr>']
    xml.append("<w:tblGrid>" + "".join(f'<w:gridCol w:w="{w}"/>' for w in widths) + "</w:tblGrid>")
    # 表头
    xml.append('<w:tr><w:trPr><w:tblHeader/></w:trPr>')
    for h, w in zip(headers, widths):
        xml.append(cell(h, w, bold=True, color="FFFFFF", bg=C_HEAD_BG, sz=17))
    xml.append("</w:tr>")
    # 数据行
    for i, r in enumerate(rows):
        xml.append("<w:tr>")
        bg = C_ZEBRA if i % 2 else None
        for j, (txt, bold, color) in enumerate(r):
            xml.append(cell(txt, widths[j], bold=bold, color=color, bg=bg, sz=17,
                            align="left" if j == 0 else "right"))
        xml.append("</w:tr>")
    xml.append("</w:tbl>")
    return "".join(xml)


def h1(text):
    return para([run(text, sz=26, bold=True, color=C_DARK)], space_before=240, space_after=120)


def build(D, out_path):
    v = diag_view(D)
    d = os.path.dirname(os.path.abspath(out_path))
    if d:
        os.makedirs(d, exist_ok=True)

    body = []

    # ---- 标题区 ----
    body.append(para([run(v["title"], sz=40, bold=True, color=C_DARK)], space_after=60))
    sub = f'{v["source"]}　·　生成时间 {v["generated_at"]}'
    body.append(para([run(sub, sz=17, color=C_MUTED)], space_after=140))

    if v["one_line"]:
        body.append(para([run("结论：", sz=21, bold=True, color=C_DARK),
                          run(v["one_line"], sz=21, color=C_DARK)],
                         shd=C_NOTE_BG, space_before=60, space_after=200))

    # ---- 金字塔导读：六层论点一张表 ----
    pyr = D.get("pyramid") or {}
    if pyr.get("layers"):
        body.append(h1("金字塔导读"))
        lrows = []
        for ly in pyr["layers"]:
            dim = "" if ly.get("has_data") else "（缺数据）"
            lrows.append([(ly["name"], True, None), (ly["note"], False, C_MUTED),
                          (ly["verdict"] + dim, False, None)])
        body.append(table(["层级", "这层看什么", "论点（带数字）"], lrows, [1500, 3300, 8000]))
        body.append(para([run("", sz=10)], space_after=60))

    # ---- 一、总数据 ----
    body.append(h1("一、总数据"))
    rows = []
    for k in v["kpis"]:
        delta_color = None
        if k["delta_raw"] is not None:
            bad = (k["delta_raw"] > 0) if v["direction"] == "lower_better" else (k["delta_raw"] < 0)
            delta_color = C_BAD if bad else None
        rows.append([(k["label"], False, None), (k["value"], True, None),
                     (k["base"], False, C_MUTED), (k["delta"], False, delta_color)])
    if rows:
        body.append(table(["指标", "本期", v["base_label"], "变化"], rows, [4200, 3400, 3400, 3400]))
    body.append(para([run("", sz=10)], space_after=60))

    # ---- 二、分对象 ----
    # ---- 二、字段聚焦（降噪）----
    foc = D.get("focus") or {}
    if foc.get("fields"):
        body.append(h1("二、字段聚焦（降噪）"))
        vcn = {"target": "目标指标", "signal": "有效信号", "weak": "仅参考", "redundant": "重复列",
               "noise": "噪声", "drop_sparse": "缺值过多", "drop_constant": "常量"}
        c = foc.get("counts") or {}
        used_n = (c.get("target") or 0) + (c.get("signal") or 0)
        skip_n = (c.get("noise") or 0) + (c.get("redundant") or 0) + (c.get("drop_sparse") or 0) + (c.get("drop_constant") or 0)
        body.append(para([run(f"数据里有 {len(foc['fields'])} 个数值字段，按「{foc.get('metric_display') or ''}」"
                              f"筛出 {used_n} 个有效字段、排除 {skip_n} 个无关或重复字段。列名保持原样，不做改名。",
                              sz=18, color=C_MUTED)], space_after=100))
        frows = []
        for f in foc["fields"]:
            r_txt = "—" if f.get("r") is None else f"{f['r']:+.2f}"
            e_txt = "—" if f.get("eta2") is None else f"{f['eta2']:.2f}"
            frows.append([(f["display"], False, None), (r_txt, True, None), (e_txt, True, None),
                          (vcn.get(f["verdict"], f["verdict"]), False, None)])
        body.append(table(["字段（原名）", "与指标 r", "区分对象 eta²", "判定"], frows, [5200, 2600, 3000, 2600]))
        body.append(para([run("r = 与目标指标的相关系数；eta² = 该字段能多大程度区分对象。判定用置换检验：打乱 200 次，"
                              "真实关系明显强过打乱结果才算有效信号，否则当噪声。", sz=15, color=C_MUTED)],
                         space_before=60, space_after=120))

    body.append(h1("三、分对象"))
    body.append(para([run(f'共 {v["n_objects"]} 个对象，按超额金额降序；超额 = 该对象按整体 {v["base_label"]} 水平应有的值 − 实际值。',
                          sz=17, color=C_MUTED)], space_after=100))
    orows = []
    for o in v["objects"]:
        dc = C_BAD if (o["delta_raw"] is not None and (
            (o["delta_raw"] > 0 and v["direction"] == "lower_better") or
            (o["delta_raw"] < 0 and v["direction"] == "higher_better"))) else None
        ec = C_BAD if (o["excess_raw"] or 0) > 0 else None
        orows.append([(o["name"], False, None), (o["value"], False, None), (o["base"], False, C_MUTED),
                      (o["delta"], False, dc), (o["share"], False, None),
                      (o["excess"], (o["excess_raw"] or 0) > 0, ec),
                      (o["exc_share"], False, None), (o["tag"], False, None)])
    body.append(table(["对象", "本期", v["base_label"], "变化", "占整体", "超额", "占异常", "标记"],
                      orows, [2500, 1750, 1750, 1400, 1300, 1750, 1300, 1200]))
    body.append(para([run("", sz=10)], space_after=60))

    # ---- 三、趋势 ----
    if v["trend"]:
        body.append(h1("四、趋势"))
        trows = [[(t["period"], False, None), (t["value"], False, None),
                  (t["mom"], False, None), (t["vs_base"], False, None)] for t in v["trend"]]
        body.append(table(["期间", v["metric"], "环比", f'较{v["base_label"]}'], trows,
                          [3600, 3800, 3500, 3500]))

    # ---- 四、问题 ----
    if v["problems"]:
        body.append(h1("五、问题"))
        for p in v["problems"]:
            head = f'[{p["level"]}] {p["object"]}　{p["title"]}'
            body.append(para([run(head, sz=19, bold=True, color=C_BAD)], space_before=80, space_after=40))
            if p["evidence"]:
                body.append(para([run(p["evidence"], sz=17, color=C_MUTED)], ind=240, space_after=80))

    # ---- 五、动作 ----
    if v["actions"]:
        body.append(h1("六、解决方法"))
        for a in v["actions"]:
            head = f'[{a["level"]}] {a["object"]}　{a["title"]}'
            body.append(para([run(head, sz=19, bold=True, color=C_DARK)], space_before=80, space_after=40))
            if a["detail"]:
                body.append(para([run(a["detail"], sz=17, color=C_MUTED)], ind=240, space_after=80))

    # ---- 六、待核实 ----
    if v["missing"]:
        body.append(h1("七、待核实"))
        for miss in v["missing"]:
            body.append(para([run(f"· {miss}", sz=17, color=C_MUTED)], space_after=40))

    # ---- 数据源 ----
    body.append(para([run("数据源与说明", sz=19, bold=True, color=C_DARK)], space_before=280, space_after=60))
    src_lines = [
        f'来源：{v["source"] or "—"}',
        f'证据锚点：{v["anchor"] or "—"}',
        f'数据量：{v["rows"] or "—"}　对象：{v["n_objects"]}　期间：{v["periods"][0] if v["periods"] else "—"} ~ {v["periods"][-1] if v["periods"] else "—"}',
        f'对比口径：{v["base_label"]}（因而不是"同比"或"环比"的固定说法）',
        '口径：超额 = 该对象按整体基期水平折算的应得值 − 实际值；排序按超额金额降序。',
        '说明：本报告由脚本按数据表自动生成，结论供参考，最终判断以业务口径为准。',
    ]
    for line in src_lines:
        body.append(para([run(line, sz=16, color=C_MUTED)], space_after=30))
    for c in (pyr.get("calibers") or []):
        body.append(para([run("· " + c, sz=16, color=C_MUTED)], space_after=30))

    document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f'<w:document {W_NS}><w:body>{"".join(body)}'
                f'<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>'
                f'<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/>'
                f'</w:sectPr></w:body></w:document>')

    styles = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
              f'<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              f'<w:docDefaults><w:rPrDefault><w:rPr>'
              f'<w:rFonts w:ascii="{FONT}" w:eastAsia="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>'
              f'<w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:rPrDefault>'
              f'<w:pPrDefault><w:pPr><w:spacing w:after="80" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault>'
              f'</w:docDefaults>'
              f'<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>'
              f'</w:styles>')

    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                     '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
                     '</Types>')

    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')

    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '</Relationships>')

    pack_zip(out_path, {
        "[Content_Types].xml": content_types,
        "_rels/.rels": rels,
        "word/document.xml": document,
        "word/styles.xml": styles,
        "word/_rels/document.xml.rels": doc_rels,
    })

    return {
        "path": out_path,
        "objects": len(v["objects"]),
        "problems": len(v["problems"]),
        "actions": len(v["actions"]),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("diag")
    ap.add_argument("-o", "--out", default="复盘.docx")
    args = ap.parse_args()
    D = json.load(open(args.diag, encoding="utf-8"))
    info = build(D, args.out)
    print(f'Word 已生成：{info["path"]}')
    print(f'  对象 {info["objects"]} 个 · 问题 {info["problems"]} 条 · 动作 {info["actions"]} 条')


if __name__ == "__main__":
    main()
