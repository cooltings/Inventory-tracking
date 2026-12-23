"""1.8.0: Scrapped for Parts / Written Off / Discarded, Sold Parts, Sat Nav, Dual SIM, updates.

Run locally:  python tests/test_v18.py
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["ZAF_DATA_DIR"] = tempfile.mkdtemp(prefix="zaf-test-")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from zaf_inventory.paths import db_path  # noqa: E402

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
app = QApplication([])

# an older database with a written-off phone: it becomes Scrapped for Parts
old = sqlite3.connect(db_path())
old.executescript("""
    CREATE TABLE devices (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, updated_at TEXT,
        sku TEXT, brand TEXT, model TEXT, imei TEXT, imei2 TEXT, quantity INTEGER, status TEXT,
        purchase_price REAL, category TEXT NOT NULL DEFAULT 'working', sold_at TEXT);
    INSERT INTO devices (sku, brand, model, quantity, status, purchase_price, category, updated_at)
    VALUES ('FD-00001', 'Apple', 'iPhone 8', 1, 'Written Off', 20, 'faulty', '2026-11-01T10:00:00');
    INSERT INTO devices (sku, brand, model, imei, imei2, quantity, status, purchase_price, category)
    VALUES ('WP-00002', 'Samsung', 'S21', '490154203237518', '353918053567828', 1, 'In Stock', 100, 'working');
""")
old.commit()
old.close()
from zaf_inventory.db import Database  # noqa: E402
from zaf_inventory.fields import DEVICE_TYPES, DISCARDED, SCRAPPED, WRITTEN_OFF  # noqa: E402
db = Database(db_path())
scrapped = db.get("devices", 1)
assert scrapped["status"] == SCRAPPED, scrapped
assert any("Scrapped for Parts" in n["body"] for n in db.notes("device", 1))
s = db.stats()
assert s["faulty"]["n"] == 1 and s["faulty"]["cost"] == 20, "scrapped still counts as stock"

# reopening doesn't migrate again: a new Written Off stays Written Off
db.write_off("devices", 1, "cracked board", WRITTEN_OFF)
db.close()
db = Database(db_path())
assert db.get("devices", 1)["status"] == WRITTEN_OFF
s = db.stats()
assert s["faulty"]["n"] == 0 and s["written_off"]["cost"] == 20
assert s["all"]["losses"] == 0

# discarded: out of stock and its cost comes off profit
db.write_off("devices", 2, "", DISCARDED)
d = db.get("devices", 2)
assert d["status"] == DISCARDED and d["discarded_at"], d
s = db.stats()
assert s["working"]["n"] == 0
assert s["discarded"]["cost"] == 100 and s["all"]["losses"] == 100 and s["all"]["profit"] == -100
assert s["month"]["losses"] == 100
db.update("devices", 2, {"status": "In Stock"})
assert db.get("devices", 2)["discarded_at"] is None, "un-discarding clears the date"
assert db.stats()["all"]["profit"] == 0

# ------------------------------------------------------------------ dual SIM + sat nav
assert "Sat Nav" in DEVICE_TYPES
from zaf_inventory.dialogs import ItemDialog  # noqa: E402
dlg = ItemDialog(db, "devices", record=db.get("devices", 2))
f = dlg.form
assert f.value_of("dual_sim") == 1, "an IMEI 2 saved before 1.8 ticks Dual SIM"
assert f.widgets["imei2"].isVisibleTo(dlg)
f.widgets["dual_sim"].setChecked(False)
assert not f.widgets["imei2"].isVisibleTo(dlg)
dlg._save(close=True)
assert not db.get("devices", 2)["imei2"], "unticking Dual SIM drops IMEI 2"

nav = ItemDialog(db, "devices", category="working")
f = nav.form
f.widgets["device_type"].setCurrentText("Sat Nav")
for key in ("imei", "imei2", "dual_sim", "network"):
    assert not f.widgets[key].isVisibleTo(nav), key
assert f.widgets["serial"].isVisibleTo(nav) and "Working Sat Nav" in nav.header.text()
f.widgets["brand"].setEditText("TomTom")
f.widgets["model"].setEditText("GO 520")
nav._save(close=True)
assert db.get("devices", nav.last_added)["device_type"] == "Sat Nav"

# ------------------------------------------------------------------ Sold Parts
p1 = db.insert("parts", {"part_type": "Battery", "brand": "Apple", "quantity": 2, "unit_cost": 5,
                         "status": "In Stock"})
p2 = db.insert("parts", {"part_type": "Screen / LCD", "quantity": 1, "unit_cost": 30,
                         "status": "In Stock"})
db.record_sale("part", p2, {"sale_price": 50, "quantity": 1, "sale_date": "2026-12-01",
                            "platform": "eBay", "status": "Completed"})
assert db.get("parts", p2)["quantity"] == 0
assert [p["id"] for p in db.list_parts(sold=False)] == [p1]
assert [p["id"] for p in db.list_parts(sold=True)] == [p2]
assert any(r["where"] == "sold_parts" for r in db.global_search("Screen"))

from zaf_inventory.main_window import MainWindow  # noqa: E402
win = MainWindow(db)
names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
assert names[4:7] == ["Parts", "Sold Parts", "Sold"], names
win.jump_to("parts", p2)
assert win.tabs.currentWidget() is win.inv["sold_parts"]
assert not win.a_add.isEnabled() and not win.a_sell.isEnabled()
assert "sold out" in win.inv["sold_parts"].summary.text()
db.update("parts", p2, {"quantity": 3})          # restocked: back to Parts
win.refresh_all()
assert win.inv["sold_parts"].model.rows == []
win.jump_to("parts", p2)
assert win.tabs.currentWidget() is win.inv["parts"]

# the write-off dialog offers all three for devices, two for parts
from zaf_inventory.views import WriteOffDialog  # noqa: E402
wd = WriteOffDialog([SCRAPPED, WRITTEN_OFF, DISCARDED], 1)
wd.buttons[2][0].setChecked(True)
wd.reason.setText("bin")
assert wd.result_values() == (DISCARDED, "bin")

# xlsx export has the losses
from zaf_inventory import export_ai  # noqa: E402
export_ai.export_bytes(db)

# ------------------------------------------------------------------ updates
from zaf_inventory import updater  # noqa: E402
assert updater.is_newer("v1.8.1", "1.8.0") and updater.is_newer("v2.0.0", "1.9.9")
assert not updater.is_newer("v1.8.0", "1.8.0") and not updater.is_newer("v1.7.0", "1.8.0")
assert not updater.installed_windows()
calls = []
win.updater.offer = lambda rel: calls.append(rel["tag"])
win.updater._on_checked({"tag": "v99.0.0", "url": "", "notes": "", "assets": {}}, None, True)
assert calls == ["v99.0.0"]
db.set_setting("update_skipped", "v99.0.0")
win.updater._on_checked({"tag": "v99.0.0", "url": "", "notes": "", "assets": {}}, None, True)
assert calls == ["v99.0.0"], "a skipped version doesn't ask again on start"
win.updater._on_checked({"tag": "v1.0.0", "url": "", "notes": "", "assets": {}}, None, True)
win.updater._on_checked(None, OSError("offline"), True)   # quiet: no message box
assert calls == ["v99.0.0"]
win.close()
print("v1.8 test passed")

from qt_cleanup import finish  # noqa: E402
finish()
