# -*- coding: utf-8 -*-
"""pyramid.json → Excel（.xlsx），只用标准库，不装 openpyxl 也能出。

用法：
    python scripts/render_xlsx.py data/pyramid.json -o 复盘.xlsx

页签按金字塔排：金字塔总览（塔尖+六层论点）→ 分对象 → 趋势 → 问题与动作 → 数据源（含口径）→ 字段聚焦。
有 openpyxl 时行为一致（本文件不走 openpyxl，避免缺库机器跑不动）。
"""
import json
import sys
import re
import datetime
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape

# ---------- 样式索引（对应 styles.xml 里的 cellXfs 顺序） ----------
S_DEFAULT, S_TITLE, S_SUB, S_HEAD, S_TEXT, S_NUM, S_PCT, S_NUM_RED, S_NOTE, S_HEAD_L = range(10)

THIN = dict(style="thin", color="FFD5DBE3")


def col_letter(n):
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def disp_width(v):
    s = str(v)
    w = 0
    for ch in s:
        w += 2 if ord(ch) > 127 else 1
    return w


class Sheet:
    def __init__(self, name, freeze=True, autofilter=False):
        self.name = name
        self.rows = []          # list[list[tuple(value, style)]]
        self.widths = {}
        self.freeze = freeze
        self.autofilter = autofilter

    def add(self, values, styles=None):
        cells = []
        for i, v in enumerate(values):
            st = styles[i] if isinstance(styles, (list, tuple)) else (styles if styles is not None else S_TEXT)
            if isinstance(v, tuple) and len(v) == 2 and isinstance(v[1], int):
                v, st = v          # 单元格自带样式：(值, 样式)
            cells.append((v, st))
            if v is not None and self.widths.get(i, 0) < disp_width(v):
                self.widths[i] = min(42, disp_width(v) + 2)
        self.rows.append(cells)

    def xml(self, idx):
        out = []
        max_col = max([len(r) for r in self.rows] + [1])
        max_row = len(self.rows)
        if self.freeze:
            out.append('<sheetViews><sheetView workbookViewId="0">'
                       '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
                       '</sheetView></sheetViews>')
        else:
            out.append('<sheetViews><sheetView workbookViewId="0"/></sheetViews>')
        out.append('<sheetFormatPr defaultRowHeight="18"/>')
        cols = []
        for i in range(max_col):
            w = max(10, self.widths.get(i, 12))
            cols.append(f'<col min="{i+1}" max="{i+1}" width="{w}" customWidth="1"/>')
        out.append("<cols>" + "".join(cols) + "</cols>")
        out.append("<sheetData>")
        for ri, row in enumerate(self.rows, start=1):
            h = ' ht="26" customHeight="1"' if ri == 1 else ""
            cells = []
            for ci, (v, st) in enumerate(row, start=1):
                ref = f"{col_letter(ci)}{ri}"
                if v is None or v == "":
                    if st == S_TEXT:
                        cells.append(f'<c r="{ref}" s="{S_TEXT}"/>')
                        continue
                    cells.append(f'<c r="{ref}" s="{st}"/>')
                    continue
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    cells.append(f'<c r="{ref}" s="{st}"><v>{v}</v></c>')
                else:
                    cells.append(f'<c r="{ref}" s="{st}" t="inlineStr"><is><t xml:space="preserve">'
                                 f'{escape(str(v))}</t></is></c>')
            out.append(f'<row r="{ri}"{h}>' + "".join(cells) + "</row>")
        out.append("</sheetData>")
        if self.autofilter and max_row > 1:
            out.append(f'<autoFilter ref="A1:{col_letter(max_col)}{max_row}"/>')
        out.append('<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>')
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                + "".join(out) + "</worksheet>")


def styles_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<numFmts count="3">'
            '<numFmt numFmtId="164" formatCode="#,##0.00"/>'
            '<numFmt numFmtId="165" formatCode="0.0%"/>'
            '<numFmt numFmtId="166" formatCode="#,##0"/>'
            '</numFmts>'
            '<fonts count="6">'
            '<font><sz val="10"/><name val="微软雅黑"/></font>'                                  # 0 默认
            '<font><b/><sz val="15"/><color rgb="FFFFFFFF"/><name val="微软雅黑"/></font>'        # 1 标题
            '<font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="微软雅黑"/></font>'        # 2 表头
            '<font><b/><sz val="11"/><name val="微软雅黑"/></font>'                               # 3 小节
            '<font><sz val="9"/><color rgb="FF7A8699"/><name val="微软雅黑"/></font>'             # 4 注释
            '<font><sz val="10"/><color rgb="FFC0392B"/><name val="微软雅黑"/></font>'            # 5 红字
            '</fonts>'
            '<fills count="4">'
            '<fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FF1F3A5F"/><bgColor indexed="64"/></patternFill></fill>'
            '<fill><patternFill patternType="solid"><fgColor rgb="FFF4F6FA"/><bgColor indexed="64"/></patternFill></fill>'
            '</fills>'
            '<borders count="2">'
            '<border><left/><right/><top/><bottom/><diagonal/></border>'
            '<border><left style="thin"><color rgb="FFD5DBE3"/></left>'
            '<right style="thin"><color rgb="FFD5DBE3"/></right>'
            '<top style="thin"><color rgb="FFD5DBE3"/></top>'
            '<bottom style="thin"><color rgb="FFD5DBE3"/></bottom><diagonal/></border>'
            '</borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="10">'
            '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1">'
            '<alignment horizontal="left" vertical="center"/></xf>'
            '<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
            '<alignment horizontal="center" vertical="center" wrapText="1"/></xf>'
            '<xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
            '<alignment horizontal="center" vertical="center"/></xf>'
            '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1">'
            '<alignment horizontal="left" vertical="center" wrapText="1"/></xf>'
            '<xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1">'
            '<alignment horizontal="right" vertical="center"/></xf>'
            '<xf numFmtId="165" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1">'
            '<alignment horizontal="right" vertical="center"/></xf>'
            '<xf numFmtId="164" fontId="5" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyFont="1" applyBorder="1" applyAlignment="1">'
            '<alignment horizontal="right" vertical="center"/></xf>'
            '<xf numFmtId="0" fontId="4" fillId="0" borderId="0" xfId="0" applyFont="1" applyAlignment="1">'
            '<alignment horizontal="left" vertical="center" wrapText="1"/></xf>'
            '<xf numFmtId="0" fontId="3" fillId="3" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
            '<alignment horizontal="left" vertical="center" wrapText="1"/></xf>'
            '</cellXfs>'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
            '</styleSheet>')


def build(rec, out_path):
    import os
    d = os.path.dirname(os.path.abspath(out_path))
    if d:
        os.makedirs(d, exist_ok=True)
    meta = rec.get("meta", {})
    ov = rec.get("overall", {})
    kpis = rec.get("kpis") or []
    objs = rec.get("objects") or []
    trend = rec.get("trend") or []
    probs = rec.get("problems") or []
    acts = rec.get("actions") or []
    missing = rec.get("missing") or []
    unit = "元" if (ov.get("unit") == "money") else ("%" if ov.get("unit") == "rate" else "")
    base_label = meta.get("baseline_label") or "基期"
    metric = ov.get("metric_label") or meta.get("metric_label") or ov.get("metric") or meta.get("metric") or "指标"
    subject = meta.get("subject") or "诊断对象"

    def num(v, st=S_NUM):
        if v is None:
            return ("—", S_TEXT)
        return (round(float(v), 4), st)

    # ---- 1 金字塔总览：先给答案，再给六层论点 ----
    pyr = rec.get("pyramid") or {}
    s1 = Sheet("金字塔总览", freeze=False)
    s1.add([f"{subject} · {metric} 复盘"], [S_TITLE])
    s1.add([])
    s1.add([pyr.get("apex", {}).get("conclusion") or rec.get("one_line") or ""], [S_NOTE])
    s1.add([])
    s1.add(["层级", "这层看什么", "论点（带数字）"], [S_HEAD, S_HEAD, S_HEAD])
    for ly in pyr.get("layers") or []:
        s1.add([ly.get("name"), ly.get("note"), ly.get("verdict")], [S_TEXT, S_NOTE, S_TEXT])
    s1.add([])
    s1.add(["指标", "本期", base_label, "变化"], [S_HEAD, S_HEAD, S_HEAD, S_HEAD])
    s1.add([f"{metric}{('（'+unit+'）') if unit else ''}", num(ov.get("value")), num(ov.get("base")),
            num(ov.get("delta"), S_PCT)], [S_TEXT, S_NUM, S_NUM, S_PCT])
    if kpis:
        s1.add([])
        s1.add(["底层 KPI", "本期", base_label, "变化"], [S_HEAD, S_HEAD, S_HEAD, S_HEAD])
        for k in kpis:
            s1.add([k.get("name"), num(k.get("value")), num(k.get("base")), num(k.get("delta"), S_PCT)],
                   [S_TEXT, S_NUM, S_NUM, S_PCT])
    if missing:
        s1.add([])
        s1.add(["没算出来的"], [S_HEAD_L])
        for m in missing:
            s1.add([m], [S_NOTE])
    s1.add([])
    s1.add([f"生成 {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')} · 数据源 {meta.get('source') or '—'} · "
            f"{meta.get('rows') or '—'} 行"], [S_NOTE])

    # ---- 2 分对象 ----
    s2 = Sheet("分对象", autofilter=True)
    s2.add(["对象", f"{metric}{('（'+unit+'）') if unit else ''}", base_label, "变化", "占整体", "异常金额", "占异常", "标记"],
           [S_HEAD, S_HEAD, S_HEAD, S_HEAD, S_HEAD, S_HEAD, S_HEAD, S_HEAD])
    for o in objs:
        tag = "新户" if o.get("is_new") else ("停投" if o.get("is_stopped") else ("重点" if (o.get("excess") or 0) > 0 else ""))
        exc_style = S_NUM_RED if (o.get("excess") or 0) > 0 else S_NUM
        s2.add([o.get("name"), num(o.get("value")), num(o.get("base")), num(o.get("delta"), S_PCT),
                num(o.get("share"), S_PCT), num(o.get("excess"), exc_style),
                num(o.get("excess_share"), S_PCT), tag],
               [S_TEXT, S_NUM, S_NUM, S_PCT, S_PCT, exc_style, S_PCT, S_TEXT])

    # ---- 3 趋势 ----
    s3 = Sheet("趋势", autofilter=True)
    s3.add(["期间", f"{metric}", "环比", "较基期"], [S_HEAD, S_HEAD, S_HEAD, S_HEAD])
    prev_v = None
    first_v = (trend[0].get("value") if trend else None)
    for t in trend:
        v = t.get("value")
        mom = (v / prev_v - 1) if (v and prev_v) else None
        vs_base = (v / first_v - 1) if (v and first_v) else None
        s3.add([t.get("period") or t.get("label"), num(v), num(mom, S_PCT), num(vs_base, S_PCT)],
               [S_TEXT, S_NUM, S_PCT, S_PCT])
        if v:
            prev_v = v

    # ---- 4 问题与动作 ----
    s4 = Sheet("问题与动作", autofilter=True)
    s4.add(["类型", "级别", "对象", "内容", "证据 / 依据"], [S_HEAD, S_HEAD, S_HEAD, S_HEAD, S_HEAD])
    for p in probs:
        s4.add(["问题", p.get("level"), p.get("object"), p.get("title"),
                "；".join(p.get("evidence") or [])], [S_TEXT, S_TEXT, S_TEXT, S_TEXT, S_TEXT])
    for a in acts:
        s4.add(["动作", a.get("level"), a.get("object"), a.get("text"), a.get("basis") or ""],
               [S_TEXT, S_TEXT, S_TEXT, S_TEXT, S_TEXT])

    # ---- 5 数据源 ----
    s5 = Sheet("数据源", freeze=False)
    s5.add(["项", "值"], [S_HEAD, S_HEAD])
    for k, v in [("来源", meta.get("source")), ("证据锚点", meta.get("anchor")),
                 ("行数", meta.get("rows")), ("对象数", len(objs)), ("期间数", len(trend)),
                 ("基期口径", base_label), ("指标", metric), ("生成时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))]:
        s5.add([k, "" if v is None else v], [S_TEXT, S_TEXT if not isinstance(v, (int, float)) else S_NUM])
    s5.add([])
    for c in (pyr.get("calibers") or []):
        s5.add(["口径声明", c], [S_NOTE, S_TEXT])

    # ---- 字段聚焦（降噪）----
    foc = rec.get("focus") or {}
    if foc.get("fields"):
        s6 = Sheet("字段聚焦", autofilter=True)
        vcn = {"target": "目标指标", "signal": "有效信号", "weak": "仅参考", "redundant": "重复列",
               "noise": "噪声", "drop_sparse": "缺值过多", "drop_constant": "常量"}
        s6.add(["字段（原名）", "覆盖", "与指标相关 r", "区分对象 eta2", "判定", "依据"],
               [S_HEAD] * 6)
        for f in foc["fields"]:
            s6.add([f["display"], f["coverage"], f.get("r"), f.get("eta2"),
                    vcn.get(f["verdict"], f["verdict"]), f["why"]],
                   [S_TEXT, S_PCT, S_NUM if f.get("r") is not None else S_TEXT,
                    S_NUM if f.get("eta2") is not None else S_TEXT, S_TEXT, S_NOTE])
        s6.add([])
        c = foc.get("counts") or {}
        used_n = (c.get("target") or 0) + (c.get("signal") or 0)
        s6.add([f"共 {len(foc['fields'])} 个数值字段，纳入 {used_n} 个，排除 "
                f"{(c.get('noise') or 0) + (c.get('redundant') or 0) + (c.get('drop_sparse') or 0) + (c.get('drop_constant') or 0)} 个；列名保持原样不改名。"],
               [S_NOTE])
        s6.add(["判定口径", "r = 与目标指标的相关系数；eta2 = 该字段能多大程度区分对象（0~1）。用置换检验：打乱 200 次，真实关系明显强过打乱结果才算有效信号，否则当噪声。"] ,
               [S_TEXT, S_NOTE])
        sheets = [s1, s2, s3, s4, s5, s6]
    else:
        sheets = [s1, s2, s3, s4, s5]

    # ---- 打包 ----
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          + "".join(f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" '
                    f'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                    for i in range(len(sheets)))
          + '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          + "".join(f'<sheet name="{escape(s.name)}" sheetId="{i+1}" r:id="rId{i+1}"/>' for i, s in enumerate(sheets))
          + '</sheets></workbook>')
    wbrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              + "".join(f'<Relationship Id="rId{i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i+1}.xml"/>' for i in range(len(sheets)))
              + f'<Relationship Id="rId{len(sheets)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
              + '</Relationships>')

    with ZipFile(out_path, "w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wbrels)
        z.writestr("xl/styles.xml", styles_xml())
        for i, s in enumerate(sheets):
            z.writestr(f"xl/worksheets/sheet{i+1}.xml", s.xml(i))
    return out_path


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    src = args[0]
    out = "复盘.xlsx"
    if "-o" in args:
        out = args[args.index("-o") + 1]
    with open(src, encoding="utf-8") as f:
        rec = json.load(f)
    build(rec, out)
    print(f"Excel 已生成：{out}")
    has_foc = bool(rec.get("focus"))
    print(f"  {6 if has_foc else 5} 个页签：金字塔总览 / 分对象（{len(rec.get('objects') or [])} 行）/ 趋势（{len(rec.get('trend') or [])} 期）"
          f" / 问题与动作 / 数据源（含口径）" + (" / 字段聚焦" if has_foc else ""))


if __name__ == "__main__":
    main()
