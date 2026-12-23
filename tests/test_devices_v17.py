"""Editable networks, IMEI 2, the Reserved tab, dates starting at today, tablets & laptops.

Run locally:  python tests/test_devices_v17.py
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

from PySide6.QtCore import QDate, QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox  # noqa: E402

from zaf_inventory.paths import db_path  # noqa: E402

QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
app = QApplication([])

# an older database (before these fields) upgrades and keeps its phones
old = sqlite3.connect(db_path())
old.executescript("""
    CREATE TABLE devices (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, updated_at TEXT,
        sku TEXT, brand TEXT, model TEXT, imei TEXT, network TEXT, quantity INTEGER, status TEXT,
        category TEXT NOT NULL DEFAULT 'working', sold_at TEXT);
    INSERT INTO devices (sku, brand, model, imei, network, quantity, status, category)
    VALUES ('WP-00001', 'Apple', 'iPhone 11', '356938035643809', 'EE', 1, 'In Stock', 'working');
""")
old.commit()
old.close()
from zaf_inventory.db import Database  # noqa: E402
db = Database(db_path())
old_phone = db.list_devices("working")[0]
assert old_phone["device_type"] == "Phone" and old_phone["model"] == "iPhone 11"

from zaf_inventory.dialogs import ItemDialog, SettingsDialog  # noqa: E402

# ------------------------------------------------------------------ tablets & laptops
dlg = ItemDialog(db, "devices", category="working")
f = dlg.form
assert f.value_of("device_type") == "Phone"
assert not f.widgets["cellular"].isVisibleTo(dlg) and f.widgets["imei"].isVisibleTo(dlg)
assert f.widgets["serial"].isVisibleTo(dlg)
f.widgets["device_type"].setCurrentText("Tablet")
assert f.widgets["cellular"].isVisibleTo(dlg), "tablets can be cellular"
for key in ("imei", "imei2", "network"):
    assert not f.widgets[key].isVisibleTo(dlg), f"{key} hidden on a Wi-Fi tablet"
    assert not f.labels[key].isVisibleTo(dlg)
assert f.widgets["serial"].isVisibleTo(dlg)
assert "Working Tablet" in dlg.header.text()
f.widgets["cellular"].setChecked(True)
assert f.widgets["imei"].isVisibleTo(dlg) and f.widgets["dual_sim"].isVisibleTo(dlg)
assert not f.widgets["imei2"].isVisibleTo(dlg), "IMEI 2 waits for the Dual SIM box"
f.widgets["dual_sim"].setChecked(True)
assert f.widgets["imei2"].isVisibleTo(dlg)
f.widgets["cellular"].setChecked(False)
f.widgets["brand"].setEditText("Apple")
f.widgets["model"].setEditText("iPad Air")
f.widgets["serial"].setText("DMPX1234")
dlg._save(close=True)
ipad = db.get("devices", dlg.last_added)
assert ipad["device_type"] == "Tablet" and ipad["cellular"] == 0 and ipad["serial"] == "DMPX1234"

lap = ItemDialog(db, "devices", category="faulty")
lap.form.widgets["device_type"].setCurrentText("Laptop")
assert "Faulty Laptop" in lap.header.text()
assert not lap.form.widgets["imei"].isVisibleTo(lap)

# ------------------------------------------------------------------ dual SIM: IMEI 2
dual = ItemDialog(db, "devices", category="working")
dual.form.widgets["brand"].setEditText("Samsung")
dual.form.widgets["model"].setEditText("S23")
dual.form.widgets["imei"].setText("490154203237518")
dual.form.widgets["dual_sim"].setChecked(True)
dual.form.widgets["imei2"].setText("356938035643809")     # already on the iPhone 11
msgs = dual._check_imei_live()
assert any("Same IMEI 2 already on WP-00001" in m for m in msgs), msgs
dual.form.widgets["imei2"].setText("490154203237518")
assert any("are the same" in m for m in dual._check_imei_live())
dual.form.widgets["imei2"].setText("353918053567828")
assert dual._check_imei_live() == []
dual._save(close=True)
s23 = dual.last_added
assert [d["id"] for d in db.find_imei("35391805 3567828")] == [s23], "IMEI 2 is searched"
assert any(r["id"] == s23 for r in db.global_search("353918053567828"))

# ------------------------------------------------------------------ editable networks
assert "EE" in db.get_list("networks") and "Unlocked" in db.get_list("networks")
net = ItemDialog(db, "devices", record=db.get("devices", s23))
net.form.widgets["network"].setEditText("Lebara")
net._save(close=True)
assert db.get("devices", s23)["network"] == "Lebara"
assert "Lebara" in db.get_list("networks"), "a new network joins the list"
st = SettingsDialog(db)
box = st.list_edits["networks"]
assert "Lebara" in box.toPlainText()
box.setPlainText("Unlocked\nEE\nVodafone UK\nLebara")
st._save()
assert db.get_list("networks") == ["Unlocked", "EE", "Vodafone UK", "Lebara"]
again = ItemDialog(db, "devices", category="working")
items = [again.form.widgets["network"].itemText(i)
         for i in range(again.form.widgets["network"].count())]
assert "Vodafone UK" in items

# ------------------------------------------------------------------ reserved section
from zaf_inventory.views import InventoryTab  # noqa: E402
working = InventoryTab(db, "working")
reserved = InventoryTab(db, "reserved")
assert reserved.model.rowCount() == 0
working.select_id(s23)
QInputDialog.getText = staticmethod(lambda *a, **k: ("Dave - £20 deposit", True))
working.reserve()
working.refresh()
reserved.refresh()
assert s23 not in [r["id"] for r in working.model.rows], "reserved phones leave Working"
row = next(r for r in reserved.model.rows if r["id"] == s23)
assert row["reserved_for"] == "Dave - £20 deposit" and row["section"] == "Working"
cols = [c[0] for c in reserved.cfg["columns"]]
assert cols[:3] == ["sku", "section", "reserved_for"]
reserved.select_id(s23)
reserved.move()                     # still reserved, now on the faulty side
assert db.get("devices", s23)["status"] == "Reserved"
assert db.get("devices", s23)["category"] == "faulty"
reserved.refresh()
reserved.select_id(s23)
reserved.unreserve()
d = db.get("devices", s23)
assert d["status"] == "Awaiting Repair" and not d["reserved_for"]
# adding from the Reserved tab makes a reserved device
add = ItemDialog(db, "devices", category="reserved")
assert add.form.value_of("status") == "Reserved" and "Reserved Phone" in add.header.text()

# ------------------------------------------------------------------ dates start at today
from zaf_inventory.widgets import BLANK_DATE, DateEdit  # noqa: E402
de = DateEdit()
de.resize(160, 30)
de.show()
app.processEvents()
assert de.is_blank() and de.date() == BLANK_DATE
QTest.mouseMove(de, QPoint(150, 15))                     # tap the drop-down arrow
QTest.mouseClick(de, Qt.LeftButton, Qt.NoModifier, QPoint(150, 15))
app.processEvents()
assert de.date() == QDate.currentDate(), "opening a blank date starts at today"
assert de.calendarWidget().selectedDate() == QDate.currentDate()
de.calendarWidget().window().hide()
QApplication.sendEvent(de, QKeyEvent(QEvent.KeyPress, Qt.Key_Delete, Qt.NoModifier))
assert de.is_blank(), "Delete clears it"
QApplication.sendEvent(de, QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier))
assert de.date().year() == QDate.currentDate().year(), "arrow keys start from today too"
form_date = ItemDialog(db, "devices", category="working").form.widgets["listed_at"]
assert isinstance(form_date, DateEdit) and form_date.is_blank()

# ------------------------------------------------------------------ the window
from zaf_inventory.main_window import MainWindow  # noqa: E402
win = MainWindow(db)
names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
assert names[1:5] == ["Working Phones", "Faulty / Repairs", "Reserved", "Parts"], names
win.jump_to("working", s23)        # not reserved any more: opens on its own tab
db.reserve_device(s23)
win.jump_to("faulty", s23)
assert win.tabs.currentWidget() is win.inv["reserved"]
win.close()
print("networks / IMEI 2 / reserved / dates / tablets test passed")

from qt_cleanup import finish  # noqa: E402
finish()
