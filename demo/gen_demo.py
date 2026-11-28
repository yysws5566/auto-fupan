# -*- coding: utf-8 -*-
"""生成演示数据（全虚构、全代号、固定种子可复现）。

两个业务域（验证通用性，同域跑通两遍只算拟合）：
  demo/shop-flow.xlsx       门店流水：12 个门店 × 6 个月，预埋 2 个下滑门店 + 1 个停投门店
  demo/supplier-leadtime.xlsx 供应商交期：10 个供应商 × 6 个月，预埋 2 个交期恶化供应商

脱敏口径（对外发布的合格线）：
  - 对象名全是代号（门店01 / 供应商A），不含任何真实店名、公司名
  - 数值由 random.Random(固定种子) 生成，不含任何真实业务的一笔真数
  - 列名只用行业通用字段名（销售额/客流/到货天数），不含内部系统字段
"""
import os
import random
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]


def col_letter(n):
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, headers, rows):
    """最小 xlsx 写法：inlineStr + 默认样式，Excel / WPS 直接能开。"""
    body = ["<sheetData>"]
    for ri, row in enumerate([headers] + rows, start=1):
        cells = []
        for ci, v in enumerate(row, start=1):
            ref = f"{col_letter(ci)}{ri}"
            if isinstance(v, (int, float)):
                cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>')
        body.append(f'<row r="{ri}">' + "".join(cells) + "</row>")
    body.append("</sheetData>")
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             + "".join(body) + "</worksheet>")
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
              '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
              '</styleSheet>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
          '<sheet name="data" sheetId="1" r:id="rId1"/></sheets></workbook>')
    wbrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
              '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
              '</Relationships>')
    with ZipFile(path, "w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wbrels)
        z.writestr("xl/styles.xml", styles)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


def gen_shop_flow():
    """门店流水：预埋 门店05 后三月腰斩、门店09 持续偏高、门店12 中途停投。"""
    rnd = random.Random(20260601)
    base = {f"门店{i:02d}": rnd.uniform(18, 32) for i in range(1, 13)}
    base["门店05"] = 30.0
    base["门店09"] = 20.0
    headers = ["门店", "月份", "销售额", "客流", "退货金额", "销售额_副本", "手续费", "备注"]
    rows = []
    for mi, month in enumerate(MONTHS):
        for shop in sorted(base):
            if shop == "门店12" and mi >= 4:
                continue  # 停投：后两月无行
            level = base[shop]
            drift = rnd.uniform(0.96, 1.04)
            if shop == "门店05" and mi >= 3:
                level *= 0.5  # 预埋异常：后三月腰斩
            if shop == "门店09":
                level *= 1.06  # 预埋异常：缓慢走高（成本侧看退货）
            sales = round(level * 10000 * drift, 2)          # 单位：元，量级 18~32 万
            flow = int(level * 10000 * drift / rnd.uniform(180, 260))   # 客流
            refund = round(sales * rnd.uniform(0.005, 0.02), 2)
            rows.append([shop, month, sales, flow, refund, sales,
                         round(sales * 0.006, 2), rnd.choice(["", "补货", "活动", ""])])
    write_xlsx(os.path.join(HERE, "shop-flow.xlsx"), headers, rows)
    return len(rows)


def gen_supplier_leadtime():
    """供应商交期：预埋 供应商C 后四月恶化 +40%、供应商H 一步恶化。"""
    rnd = random.Random(20260702)
    base = {chr(65 + i): rnd.uniform(5, 9) for i in range(10)}
    base["C"] = 6.0
    base["H"] = 7.0
    # 「逾期天数」这个名字方向词判得出（越低越好）；叫「到货天数」会全程「方向不明」
    headers = ["供应商", "月份", "逾期天数", "订单数", "不良率", "运输里程", "评分"]
    rows = []
    for mi, month in enumerate(MONTHS):
        for sup in sorted(base):
            days = base[sup] * rnd.uniform(0.95, 1.05)
            if sup == "C" and mi >= 2:
                days *= 1.13 + 0.09 * (mi - 2)   # 预埋：逐月恶化
            if sup == "H" and mi >= 4:
                days *= 1.4                       # 预埋：突然恶化
            orders = int(rnd.uniform(30, 90))
            rows.append([sup, month, round(days, 1), orders,
                         round(rnd.uniform(0.005, 0.03), 4),
                         int(rnd.uniform(200, 900)),
                         round(rnd.uniform(3.2, 4.9), 1)])
    write_xlsx(os.path.join(HERE, "supplier-leadtime.xlsx"), headers, rows)
    return len(rows)


if __name__ == "__main__":
    n1 = gen_shop_flow()
    n2 = gen_supplier_leadtime()
    print(f"演示数据已生成（虚构代号数据，固定种子可复现）：")
    print(f"  demo/shop-flow.xlsx          {n1} 行 · 门店流水域")
    print(f"  demo/supplier-leadtime.xlsx  {n2} 行 · 供应商交期域")
