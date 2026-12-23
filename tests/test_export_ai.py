"""Export everything to one .xlsx for Copilot / Excel.

Run locally:  python tests/test_export_ai.py
"""
import os
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ZAF_DATA_DIR"] = tempfile.mkdtemp(prefix="zaf-test-")
out = Path(tempfile.mkdtemp(prefix="zaf-xlsx-"))

from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402

from zaf_inventory import export_ai  # noqa: E402
from zaf_inventory.db import Database  # noqa: E402
from zaf_inventory.paths import db_path  # noqa: E402

QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
errors = []
QMessageBox.critical = staticmethod(lambda p, t, m, *a, **k: errors.append(m))
app = QApplication([])
db = Database(db_path())

# a bit of everything
w = db.insert("devices", {"category": "working", "brand": "Apple", "model": "iPhone 12",
                          "imei": "356938035643809", "quantity": 1, "status": "In Stock",
                          "purchase_price": 150, "repair_cost": 30, "list_price": 260})
f = db.insert("devices", {"category": "faulty", "brand": "Samsung", "model": "S21 <Ultra> & co",
                          "quantity": 1, "status": "Awaiting Repair", "purchase_price": 40,
                          "faults": "No power\x01"})
s = db.insert("devices", {"category": "working", "brand": "Google", "model": "Pixel 7",
                          "quantity": 1, "status": "In Stock", "purchase_price": 100})
db.record_sale("device", s, {"sku": "WP-3", "title": "Pixel 7", "brand": "Google",
                             "sale_price": 180, "fees": 20, "postage_cost": 4,
                             "cost_basis": 100, "quantity": 1, "status": "Completed",
                             "sale_date": "2026-12-01"})
p = db.insert("parts", {"part_type": "Screen", "quantity": 4, "unit_cost": 12.5,
                        "status": "In Stock"})
db.add_note("device", f, "Board swap needed, café £ test")
db.set_test(w, "power_on", "Pass")
db.set_test(w, "custom:Face ID", "Fail", "Fails at night")
lot = db.save_joblot({"name": "Bought lot", "total_cost": 90})
db.add_to_joblot(lot, [("devices", f), ("parts", p)])
sell = db.save_sell_lot({"name": "Faulty bundle", "list_price": 80})
db.add_to_sell_lot(sell, [("devices", f)])

sheets = {sh["title"]: sh for sh in export_ai.build_sheets(db)}
assert list(sheets) == ["About", "Summary", "Devices", "Parts", "Sales", "Job Lots Bought",
                        "Job Lot Items", "Lots To Sell", "Lot To Sell Items", "Test Results"]


def col(sheet, name):
    i = sheet["header"].index(name)
    return [r[i] for r in sheet["rows"]]


dev = sheets["Devices"]
assert col(dev, "Section") == ["Working", "Faulty", "Sold"]
assert col(dev, "Total Cost")[0] == 180 and col(dev, "Est. Profit")[0] == 80
assert col(dev, "Job Lot (bought)")[1] == "Bought lot"
assert col(dev, "Selling In Lot")[1] == "Faulty bundle"
assert "Face ID (Fails at night)" in col(dev, "Failed Tests")[0]
assert "Board swap" in col(dev, "Notes")[1]
assert col(sheets["Parts"], "Job Lot (bought)")[0] == "Bought lot"
assert col(sheets["Sales"], "Profit") == [56] and col(sheets["Sales"], "Counted") == ["Yes"]
assert col(sheets["Job Lot Items"], "Lot") == ["Bought lot", "Bought lot"]
assert col(sheets["Lots To Sell"], "Profit Basis") == ["Estimate"]
assert sorted(col(sheets["Test Results"], "Result")) == ["Fail", "Pass"]
summ = dict(sheets["Summary"]["rows"])
assert summ["Total profit from sales"] == 56 and summ["Working phones in stock"] == 1

# through the window's File menu, saved as a real .xlsx
from zaf_inventory.main_window import MainWindow  # noqa: E402
win = MainWindow(db)
assert win.a_export_ai in win.menuBar().actions()[0].menu().actions()
target = out / "data"          # no extension typed: .xlsx is added
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(target), ""))
win.export_for_ai()
assert not errors, errors
xlsx = out / "data.xlsx"
with zipfile.ZipFile(xlsx) as z:
    assert z.testzip() is None
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    book = ET.fromstring(z.read("xl/workbook.xml"))
    names = [e.get("name") for e in book.find("m:sheets", ns)]
    assert names == list(sheets), names
    for i in range(len(names)):        # every sheet is well-formed XML
        ET.fromstring(z.read(f"xl/worksheets/sheet{i + 1}.xml"))
    devxml = z.read("xl/worksheets/sheet3.xml").decode()
    assert "S21 &lt;Ultra&gt; &amp; co" in devxml and "\x01" not in devxml
    assert "café £ test" in devxml
win.close()

try:   # a full check with openpyxl when it's installed (not needed by the app)
    import openpyxl
    wb = openpyxl.load_workbook(xlsx)
    assert wb.sheetnames == list(sheets)
    assert wb["Devices"]["A1"].value == "ID" and wb["Sales"].max_row == 2
    print("  (openpyxl opened it too)")
except ImportError:
    pass
print("export for Copilot test passed")

from qt_cleanup import finish  # noqa: E402
finish()
