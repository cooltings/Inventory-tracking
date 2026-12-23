"""Export everything for Copilot / ChatGPT / Excel: one .xlsx with a sheet per area.

No Qt and no extra libraries: an .xlsx is a zip of a few XML files, written here.
"""
import datetime as dt
import io
import re
import zipfile
from xml.sax.saxutils import escape

from . import __version__
from .checklist import CUSTOM_PREFIX, LABELS, summarise, summary_text
from .db import (DISCARDED, EXCLUDED_SALE_STATUSES, OUT_OF_STOCK, SCRAPPED, WRITTEN_OFF,
                 device_title, num, part_sold_out, part_title)
from .fields import DEVICE_FIELDS, PART_FIELDS, SALE_FIELDS

# what each sheet is for, so an AI (or a person) knows how to use it
SHEETS_ABOUT = [
    ("Summary", "Headline totals", "Quick overview of stock, money tied up and profit"),
    ("Devices", "Device inventory, purchase & repair costs, selling prices",
     "Every phone ever added (in stock, sold, written off). Total Cost = Purchase Price + "
     "Repair Cost. Est. Profit = List Price - Total Cost (before fees)."),
    ("Parts", "Parts inventory", "Every part with stock, unit cost and stock value; use it to "
     "spot valuable and slow / uneconomical parts"),
    ("Sales", "Completed sales", "Every sale with price, fees, postage, cost and actual profit. "
     "Rows with Counted = No (returned / refunded / cancelled) are left out of profit totals. "
     "Type 'adjustment' rows are lump-sum past sales."),
    ("Job Lots Bought", "Job-lot allocations", "Lots bought for one price, with what's sold "
     "and the profit / loss so far"),
    ("Job Lot Items", "Job-lot allocations", "How each lot's price is shared across its "
     "phones / parts (Cost / Unit) and each item's profit / loss"),
    ("Lots To Sell", "Selling prices", "Your own job lots listed for sale, with fees and "
     "estimated (or actual) profit"),
    ("Lot To Sell Items", "Selling prices", "Each item's share of a selling lot"),
    ("Test Results", "Test reports", "Every test result (Pass / Fail / N/A) per phone, to "
     "assess faults and condition"),
]

ASK = ("Suggested questions: Which faulty phones are worth repairing? Which items have been in "
       "stock longest? What's my profit by brand and month? Which parts are worth the most / "
       "least? Are my list prices realistic compared with what similar phones sold for? "
       "Which job lots made or lost money?")


def _num_or_text(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, (int, float)):
        return round(v, 2) if isinstance(v, float) else v
    return str(v)


def _sheet(title, header, rows):
    return {"title": title, "header": header,
            "rows": [[_num_or_text(v) for v in r] for r in rows]}


def _notes(db, entity):
    out = {}
    for n in db.conn.execute("SELECT entity_id, body FROM notes WHERE entity=? ORDER BY id",
                             (entity,)):
        out.setdefault(n["entity_id"], []).append(n["body"])
    return {k: " | ".join(v) for k, v in out.items()}


def _days(start, end):
    try:
        a = dt.date.fromisoformat(str(start)[:10])
        b = dt.date.fromisoformat(str(end)[:10])
        return max(0, (b - a).days)
    except ValueError:
        return None


def build_sheets(db):
    today = dt.date.today().isoformat()
    lots = db.joblot_pl_map()
    selling = {r["uid"]: r["name"] for r in db.conn.execute("SELECT uid, name FROM sell_lots")}
    tests = {}
    for t in db.conn.execute("SELECT device_id, test_key, result, note FROM device_tests"):
        tests.setdefault(t["device_id"], {})[t["test_key"]] = dict(t)

    def label(key):
        return LABELS.get(key) or key.replace(CUSTOM_PREFIX, "")

    # ---------------------------------------------------------------- devices
    dev_fields = list(DEVICE_FIELDS)
    head = ["ID", "Section"] + [f.label for f in dev_fields] + [
        "Title", "Total Cost", "Est. Profit", "Days In Stock", "Job Lot (bought)", "Lot P/L",
        "Selling In Lot", "Tests", "Failed Tests", "Notes"]
    notes = _notes(db, "device")
    rows = []
    devices = [dict(r) for r in db.conn.execute("SELECT * FROM devices ORDER BY id")]
    for d in devices:
        cost = num(d.get("purchase_price")) + num(d.get("repair_cost"))
        status = d.get("status") or ""
        section = ("Sold" if status == "Sold" else status if status in OUT_OF_STOCK + (SCRAPPED,)
                   else "Reserved" if status == "Reserved"
                   else "Working" if d.get("category") == "working" else "Faulty")
        end = d.get("sold_at") or today
        lot = lots.get(("devices", d["id"]))
        res = tests.get(d["id"], {})
        failed = "; ".join(label(k) + (f" ({r['note']})" if r.get("note") else "")
                           for k, r in res.items() if r.get("result") == "Fail")
        rows.append([d["id"], section] + [d.get(f.key) for f in dev_fields] + [
            device_title(d), round(cost, 2),
            round(num(d.get("list_price")) - cost, 2) if d.get("list_price") else None,
            _days(d.get("purchase_date") or d.get("created_at"), end),
            lot[0] if lot else "", lot[1] if lot else None,
            selling.get(d.get("sell_lot_uid"), ""), summary_text(summarise(res)), failed,
            notes.get(d["id"], "")])
    devices_sheet = _sheet("Devices", head, rows)

    # ---------------------------------------------------------------- parts
    head = ["ID"] + [f.label for f in PART_FIELDS] + [
        "Title", "Stock Value", "Job Lot (bought)", "Lot P/L", "Selling In Lot", "Units Sold",
        "Sales Revenue", "Sales Profit", "Notes"]
    notes = _notes(db, "part")
    sold = {r["item_id"]: dict(r) for r in db.conn.execute(
        f"""SELECT item_id, SUM(COALESCE(quantity,1)) n, SUM(sale_price) revenue,
                   SUM(profit) profit FROM sales WHERE item_kind='part' AND COALESCE(status,'')
                   NOT IN ({','.join('?' * len(EXCLUDED_SALE_STATUSES))}) GROUP BY item_id""",
        tuple(EXCLUDED_SALE_STATUSES))}
    rows = []
    parts = [dict(r) for r in db.conn.execute("SELECT * FROM parts ORDER BY id")]
    for p in parts:
        lot = lots.get(("parts", p["id"]))
        s = sold.get(p["id"], {})
        rows.append([p["id"]] + [p.get(f.key) for f in PART_FIELDS] + [
            part_title(p), round(num(p.get("quantity")) * num(p.get("unit_cost")), 2),
            lot[0] if lot else "", lot[1] if lot else None,
            selling.get(p.get("sell_lot_uid"), ""), s.get("n") or 0, s.get("revenue") or 0,
            s.get("profit") or 0, notes.get(p["id"], "")])
    parts_sheet = _sheet("Parts", head, rows)

    # ---------------------------------------------------------------- sales
    head = ["ID", "Type", "Item ID"] + [f.label for f in SALE_FIELDS] + [
        "Profit", "Margin %", "Days To Sell", "Counted", "Selling Lot", "Notes"]
    notes = _notes(db, "sale")
    rows = []
    sale_rows = db.list_sales()
    for s in sale_rows:
        rows.append([s["id"], s.get("item_kind") or "", s.get("item_id")]
                    + [s.get(f.key) for f in SALE_FIELDS]
                    + [s.get("profit"), s.get("margin"), s.get("days_to_sell"),
                       not s.get("excluded"), selling.get(s.get("sell_lot_uid"), ""),
                       notes.get(s["id"], "")])
    sales_sheet = _sheet("Sales", head, rows)

    # ---------------------------------------------------------------- job lots bought
    lot_rows, item_rows = [], []
    for lot in db.joblots():
        rep = db.joblot_report(lot["id"])
        t = rep["totals"]
        lot_rows.append([lot["id"], lot["name"], lot.get("purchase_date"), lot.get("source"),
                         t["paid"], lot.get("split"), t["units"], t["sold_units"], t["repairs"],
                         round(t["net_sales"], 2), t["pl_so_far"], t["pl_potential"]])
        for i in rep["items"]:
            item_rows.append([lot["name"], i["sku"], i["title"], i["where"], i["units"],
                              i["unit_cost"], i["repairs"], i["cost"], i["sold_units"],
                              i["net_sales"], i["pl"], "Estimate" if i["estimated"] else
                              "No list price" if i["unpriced"] else "Actual"])
    bought = _sheet("Job Lots Bought", ["ID", "Name", "Bought On", "Bought From", "Total Paid",
                                        "Split", "Units", "Units Sold", "Repairs",
                                        "Net Sales", "P/L So Far", "P/L If Rest Sell"], lot_rows)
    bought_items = _sheet("Job Lot Items", ["Lot", "SKU", "Item", "Where", "Units", "Cost / Unit",
                                            "Repairs / Unit", "Total Cost", "Units Sold",
                                            "Net Sales", "P/L", "P/L Basis"], item_rows)

    # ---------------------------------------------------------------- lots to sell
    lot_rows, item_rows = [], []
    for lot in db.sell_lots():
        rep = db.sell_lot_report(lot["id"])
        t = rep["totals"]
        lot_rows.append([lot["id"], lot["name"], lot.get("status"), lot.get("platform"),
                         t["price"], t["postage_charged"], t["fees"], t["postage_cost"],
                         t["other_costs"], t["cost"], t["profit"],
                         "Actual" if rep["sold"] else "Estimate", t.get("break_even"),
                         t.get("individual"), t["count"], lot.get("sold_date")])
        for i in rep["items"]:
            item_rows.append([lot["name"], i["sku"], i["title"], i["where"], i["qty"], i["cost"],
                              i["price"], i["fees"], i["profit"]])
    to_sell = _sheet("Lots To Sell", ["ID", "Name", "Status", "Platform", "Price",
                                      "P&P Charged", "Fees", "Postage Cost", "Other Costs",
                                      "Items Cost", "Profit", "Profit Basis", "Break-even Price",
                                      "Profit If Sold One By One", "Items", "Sold On"], lot_rows)
    to_sell_items = _sheet("Lot To Sell Items", ["Lot", "SKU", "Item", "From", "Qty", "Cost",
                                                 "Share Of Price", "Fees", "Profit"], item_rows)

    # ---------------------------------------------------------------- tests
    by_id = {d["id"]: d for d in devices}
    rows = []
    for t in db.conn.execute("SELECT * FROM device_tests ORDER BY device_id, id"):
        d = by_id.get(t["device_id"], {})
        rows.append([t["device_id"], d.get("sku"), device_title(d) if d else "",
                     d.get("imei"), label(t["test_key"]), t["result"], t["note"],
                     t["updated_at"]])
    tests_sheet = _sheet("Test Results", ["Device ID", "SKU", "Device", "IMEI", "Test", "Result",
                                          "Note", "Tested"], rows)

    # ---------------------------------------------------------------- summary
    stock = [d for d in devices if (d.get("status") or "") not in ("Sold",) + OUT_OF_STOCK]
    losses = db.discarded_losses()
    in_stock = [p for p in parts if p.get("status") not in OUT_OF_STOCK and num(p.get("quantity")) > 0]
    counted = [s for s in sale_rows if not s.get("excluded")]
    cur = db.setting("currency") or ""
    summary = _sheet("Summary", ["Measure", "Value"], [
        ["Exported", dt.datetime.now().strftime("%Y-%m-%d %H:%M")],
        ["Currency", cur],
        ["Working phones in stock", sum(1 for d in stock if d.get("category") == "working")],
        ["Faulty phones in stock", sum(1 for d in stock if d.get("category") != "working")],
        ["Cost of phones in stock (purchase + repairs)",
         round(sum(num(d.get("purchase_price")) + num(d.get("repair_cost")) for d in stock), 2)],
        ["List value of phones in stock", round(sum(num(d.get("list_price")) for d in stock), 2)],
        ["Part lines / units in stock", f"{len(in_stock)} / {int(sum(num(p.get('quantity')) for p in in_stock))}"],
        ["Parts stock value", round(sum(num(p.get("quantity")) * num(p.get("unit_cost"))
                                        for p in in_stock), 2)],
        ["Sold out part lines (Sold Parts)", sum(1 for p in parts if part_sold_out(p))],
        ["Sales counted", len(counted)],
        ["Revenue (sale prices)", round(sum(num(s.get("sale_price")) for s in counted), 2)],
        ["Total profit from sales", round(sum(num(s.get("profit")) for s in counted), 2)],
        ["Discarded stock (loss)", losses["cost"]],
        ["Total profit after discarded losses",
         round(sum(num(s.get("profit")) for s in counted) - losses["cost"], 2)],
        ["Fee settings", f"{db.setting('fee_percent')}% + {cur}{db.setting('fee_fixed')}"],
    ])
    about = _sheet("About", ["Sheet", "Data", "Purpose / how to read it"],
                   [list(a) for a in SHEETS_ABOUT] + [
                       ["", "", ""],
                       ["Tip", "Using with Copilot / ChatGPT", "Upload this file and ask "
                        "questions about it. " + ASK],
                       ["", "Made by", f"Zaf Inventory {__version__}"]])
    return [about, summary, devices_sheet, parts_sheet, sales_sheet, bought, bought_items,
              to_sell, to_sell_items, tests_sheet]


# ---------------------------------------------------------------- minimal .xlsx writer
def _col(n):
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _cell(ref, v, style=0):
    st = f' s="{style}"' if style else ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return f'<c r="{ref}"{st}><v>{v}</v></c>'
    text = escape(_BAD.sub("", str(v)))
    if text == "":
        return ""
    return f'<c r="{ref}" t="inlineStr"{st}><is><t xml:space="preserve">{text}</t></is></c>'


def _sheet_xml(sheet):
    rows = [sheet["header"]] + sheet["rows"]
    widths = [min(60, max(8, max((len(str(r[i])) if i < len(r) else 0) for r in rows[:500]) + 2))
              for i in range(len(sheet["header"]))]
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>'
                   for i, w in enumerate(widths))
    body = []
    for n, r in enumerate(rows, start=1):
        cells = "".join(_cell(f"{_col(i)}{n}", v, 1 if n == 1 else 0) for i, v in enumerate(r))
        body.append(f'<row r="{n}">{cells}</row>')
    last = f"{_col(len(sheet['header']) - 1)}{max(1, len(rows))}"
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
            'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
            f'<cols>{cols}</cols><sheetData>{"".join(body)}</sheetData>'
            f'<autoFilter ref="A1:{last}"/></worksheet>')


def to_xlsx(sheets) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" '
                             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(len(sheets)))
                   + '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        names = "".join(f'<sheet name="{escape(s["title"][:31])}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                        for i, s in enumerate(sheets))
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   f'<sheets>{names}</sheets></workbook>')
        rels = "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                       for i in range(len(sheets)))
        rels += (f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/'
                 'officeDocument/2006/relationships/styles" Target="styles.xml"/>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'{rels}</Relationships>')
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill>'
                   '<fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                   '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                   '</styleSheet>')
        for i, s in enumerate(sheets):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", _sheet_xml(s))
    return buf.getvalue()


def export_bytes(db) -> bytes:
    return to_xlsx(build_sheets(db))
