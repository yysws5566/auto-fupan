# -*- coding: utf-8 -*-
"""零依赖读 .xlsx：只用标准库解析 OOXML。

为什么不用 openpyxl：同事机器不一定装了，主路径不能因为缺库就断。
用法：
    from xlsx_read import read_xlsx
    headers, rows = read_xlsx("表.xlsx")          # rows: [ {列名: 值} ]
    headers, rows = read_xlsx("表.xlsx", sheet=1) # 第二个页签
"""
import datetime
import re
import zipfile
from xml.etree import ElementTree as ET

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
DATE_FMT_IDS = {14, 15, 16, 17, 18, 19, 20, 21, 22, 45, 46, 47}


def _tag(name):
    return f"{{{MAIN}}}{name}"


def _col_index(ref):
    """'BC12' → 列下标（0 起）。"""
    m = re.match(r"([A-Z]+)", ref or "")
    if not m:
        return 0
    n = 0
    for ch in m.group(1):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _serial_to_dt(num):
    """Excel 序列号 → 日期字符串（1900 基准，含闰年 bug 修正）。"""
    try:
        base = datetime.datetime(1899, 12, 30)
        dt = base + datetime.timedelta(days=float(num))
    except Exception:
        return num
    if dt.hour or dt.minute or dt.second:
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    return dt.strftime("%Y-%m-%d")


def _date_styles(z):
    """哪些单元格样式是日期格式。"""
    if "xl/styles.xml" not in z.namelist():
        return set()
    root = ET.fromstring(z.read("xl/styles.xml"))
    custom = {}
    for nf in root.iter(_tag("numFmt")):
        try:
            custom[int(nf.get("numFmtId"))] = nf.get("formatCode") or ""
        except (TypeError, ValueError):
            pass
    styles = set()
    cell_xfs = root.find(_tag("cellXfs"))
    if cell_xfs is None:
        return styles
    for i, xf in enumerate(cell_xfs.findall(_tag("xf"))):
        try:
            nid = int(xf.get("numFmtId") or 0)
        except ValueError:
            continue
        code = custom.get(nid, "")
        if nid in DATE_FMT_IDS or re.search(r"[yYdD]", code):
            styles.add(i)
    return styles


def _shared_strings(z):
    if "xl/sharedStrings.xml" not in z.namelist():
        return []
    root = ET.fromstring(z.read("xl/sharedStrings.xml"))
    out = []
    for si in root.findall(_tag("si")):
        out.append("".join(t.text or "" for t in si.iter(_tag("t"))))
    return out


def _sheet_path(z, sheet):
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rel_map = {r.get("Id"): r.get("Target") for r in rels}
    sheets = []
    for sh in wb.iter(_tag("sheet")):
        rid = sh.get(f"{{{REL}}}id")
        sheets.append((sh.get("name"), rel_map.get(rid, "")))
    if not sheets:
        raise SystemExit("这个 xlsx 里没有工作表")
    idx = sheet if isinstance(sheet, int) else 0
    if isinstance(sheet, str):
        for i, (nm, _) in enumerate(sheets):
            if nm == sheet:
                idx = i
                break
    if idx >= len(sheets):
        raise SystemExit(f"页签只有 {len(sheets)} 个：{[s[0] for s in sheets]}")
    target = sheets[idx][1]
    target = target.lstrip("/")
    if not target.startswith("xl/"):
        target = "xl/" + target
    return sheets[idx][0], target


def read_xlsx(path, sheet=0):
    """返回 (表头列表, 行字典列表)。表头取第一个非空行。"""
    z = zipfile.ZipFile(path)
    shared = _shared_strings(z)
    date_styles = _date_styles(z)
    sheet_name, sheet_path = _sheet_path(z, sheet)
    root = ET.fromstring(z.read(sheet_path))

    grid = []
    for row in root.iter(_tag("row")):
        cells = {}
        for c in row.findall(_tag("c")):
            ref = c.get("r")
            t = c.get("t")
            s = c.get("s")
            v = c.find(_tag("v"))
            if t == "s" and v is not None and v.text is not None:
                try:
                    val = shared[int(v.text)]
                except (ValueError, IndexError):
                    val = v.text
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter(_tag("t")))
            elif v is not None and v.text is not None:
                txt = v.text
                try:
                    num = float(txt)
                except ValueError:
                    val = txt
                else:
                    if s is not None:
                        try:
                            is_date = int(s) in date_styles
                        except ValueError:
                            is_date = False
                        val = _serial_to_dt(num) if is_date else num
                    else:
                        val = num
            else:
                val = None
            if val is None or val == "":
                continue
            cells[_col_index(ref)] = val
        if cells:
            grid.append(cells)

    if not grid:
        raise SystemExit("这个页签是空的")

    width = max(max(c.keys()) for c in grid) + 1
    header_row = grid[0]
    headers = []
    for i in range(width):
        v = header_row.get(i)
        headers.append(str(v).strip() if v is not None else f"列{i + 1}")

    rows = []
    for cells in grid[1:]:
        item = {}
        for i, name in enumerate(headers):
            if not name:
                continue
            v = cells.get(i)
            if v is not None:
                item[name] = v
        if item:
            rows.append(item)
    return headers, rows


def list_sheets(path):
    z = zipfile.ZipFile(path)
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    return [sh.get("name") for sh in wb.iter(_tag("sheet"))]


if __name__ == "__main__":
    import sys
    p = sys.argv[1]
    names = list_sheets(p)
    print("页签：", names)
    h, r = read_xlsx(p, 0)
    print(f"首个页签 {len(h)} 列 {len(r)} 行")
    print("列名：", h[:12])
    if r:
        print("首行：", {k: r[0][k] for k in list(r[0])[:6]})
