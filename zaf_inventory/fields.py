"""Field definitions for every record type.

The database schema, the edit forms, the table columns and CSV import/export are
all driven from these lists, so adding a field here is all that is needed to
add it everywhere (the database migrates itself on next start).
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    # text, multiline, combo (editable w/ suggestions), choice (fixed list),
    # money, int, percent, date, faults, bool (tick box), readonly
    kind: str = "text"
    options: tuple = ()
    suggest: Optional[str] = None  # settings list that feeds suggestions
    column: bool = True  # visible as a table column by default
    required: bool = False
    tip: str = ""


SQL_TYPES = {"money": "REAL", "int": "INTEGER", "percent": "INTEGER", "bool": "INTEGER"}
NUMERIC_KINDS = {"money", "int", "percent"}

# --------------------------------------------------------------------------- lists
GRADES = ("Brand New", "Like New", "A - Excellent", "B - Good", "C - Fair",
          "D - Poor", "For Parts / Not Working")
NETWORKS = ("Unlocked", "EE", "O2", "Vodafone", "Three", "Tesco Mobile",
            "giffgaff", "Sky", "Other / Locked", "Unknown")
# phones always have an IMEI; tablets and laptops only when they take a SIM (Cellular)
PHONE = "Phone"
DEVICE_TYPES = (PHONE, "Tablet", "Laptop", "Sat Nav")
RESERVED = "Reserved"
RAM = ("1GB", "2GB", "3GB", "4GB", "6GB", "8GB", "12GB", "16GB")
STORAGE = ("8GB", "16GB", "32GB", "64GB", "128GB", "256GB", "512GB", "1TB", "2TB")
# Scrapped for parts: still stock, its cost still counts towards stock value.
SCRAPPED = "Scrapped for Parts"
# Written-off items stay on record but are left out of stock counts and values.
WRITTEN_OFF = "Written Off"
# Discarded items are left out of stock and their cost counts as a loss against profit.
DISCARDED = "Discarded"
OUT_OF_STOCK = (WRITTEN_OFF, DISCARDED)
DEVICE_STATUSES = ("In Stock", "Listed", RESERVED, "Awaiting Repair",
                   "In Repair", "On Hold", SCRAPPED, WRITTEN_OFF, DISCARDED)
PART_CONDITIONS = ("New - Genuine", "New - Aftermarket", "Used - Pulled",
                   "Refurbished", "Faulty / Untested")
PART_STATUSES = ("In Stock", "Listed", "Reserved", WRITTEN_OFF, DISCARDED)
SALE_STATUSES = ("Awaiting Payment", "Paid", "Shipped", "Delivered", "Completed",
                 "Returned", "Refunded", "Cancelled")
# sales in these states are left out of revenue / profit totals
EXCLUDED_SALE_STATUSES = ("Returned", "Refunded", "Cancelled")

DEFAULT_LISTS = {
    "brands": ["Apple", "Samsung", "Google", "OnePlus", "Xiaomi", "Huawei",
               "Motorola", "Sony", "Nokia", "Oppo", "Honor", "Nothing", "Realme"],
    "faults": [
        "Cracked screen", "Cracked back glass", "Dead pixels / lines",
        "Screen burn-in", "Touch not working", "Face ID not working",
        "Touch ID / fingerprint faulty", "Battery needs service",
        "Won't charge", "Charging port faulty", "No power / dead", "Boot loop",
        "iCloud / Activation locked", "Google FRP locked", "Network locked",
        "Blacklisted / barred IMEI", "No signal / baseband",
        "Wi-Fi / Bluetooth faulty", "Rear camera faulty", "Front camera faulty",
        "Loudspeaker faulty", "Earpiece faulty", "Microphone faulty",
        "Buttons faulty", "Water damage", "Bent frame / housing damage",
        "True Tone missing", "Non-genuine parts message",
        "Vibration motor faulty", "Software issue",
    ],
    "part_types": ["Screen / LCD", "OLED Display", "Battery", "Charging Port Flex",
                   "Back Glass / Housing", "Rear Camera", "Front Camera",
                   "Loudspeaker", "Earpiece", "Motherboard / Logic Board",
                   "Face ID Module", "Buttons / Flex", "SIM Tray",
                   "Taptic Engine", "Charger / Cable", "Case / Accessory", "Other"],
    "sources": ["eBay", "Facebook Marketplace", "CeX", "Gumtree", "Trade-in",
                "Auction", "Wholesale", "Private sale"],
    "platforms": ["eBay", "Facebook Marketplace", "Back Market", "CeX",
                  "Local / Cash", "Other"],
    "networks": list(NETWORKS),
    "locations": ["Shelf A", "Shelf B", "Drawer 1", "Drawer 2", "Repair bench"],
}

# --------------------------------------------------------------------------- devices
DEVICE_FIELDS = [
    Field("sku", "SKU", "readonly"),
    Field("device_type", "Type", "choice", options=DEVICE_TYPES,
          tip="Phone, tablet, laptop or sat nav. Non-phones only show IMEI when Cellular is ticked"),
    Field("cellular", "Cellular", "bool", column=False,
          tip="Tick for a tablet / laptop / sat nav that takes a SIM (has an IMEI)"),
    Field("brand", "Brand", "combo", suggest="brands", required=True),
    Field("model", "Model", "combo", required=True, tip="e.g. iPhone 12 Pro"),
    Field("model_number", "Model No.", "text", column=False, tip="e.g. A2403 or SM-G991B"),
    Field("storage", "Storage", "combo", options=STORAGE),
    Field("ram", "RAM", "combo", options=RAM, column=False),
    Field("colour", "Colour", "combo"),
    Field("imei", "IMEI", "text", tip="15 digit IMEI (*#06#)"),
    Field("dual_sim", "Dual SIM", "bool", column=False,
          tip="Tick for a dual SIM device to enter its second IMEI"),
    Field("imei2", "IMEI 2", "text", tip="Second IMEI on dual SIM phones (*#06# shows both)"),
    Field("serial", "Serial No.", "text"),
    Field("quantity", "Qty", "int", tip="Number of identical units in this line"),
    Field("network", "Network", "combo", suggest="networks",
          tip="Pick or type a network; new ones are added to the list (Settings > Lists)"),
    Field("grade", "Grade", "choice", options=GRADES),
    Field("battery_health", "Battery %", "percent"),
    Field("battery_cycles", "Battery Cycles", "int", column=False,
          tip="Charge cycle count, 0 if unknown"),
    Field("os_version", "OS Version", "text", column=False, tip="e.g. iOS 17.5 or Android 14"),
    Field("faults", "Faults", "faults"),
    Field("status", "Status", "choice", options=DEVICE_STATUSES),
    Field("reserved_for", "Reserved For", "text", column=False,
          tip="Who it's reserved for / deposit details (status Reserved)"),
    Field("listed_at", "Listed On", "date",
          tip="Filled in automatically the first time the status is set to Listed"),
    Field("location", "Location", "combo", suggest="locations"),
    Field("purchase_date", "Bought On", "date"),
    Field("source", "Bought From", "combo", suggest="sources", column=False),
    Field("purchase_price", "Purchase Price", "money"),
    Field("repair_cost", "Repair Costs", "money"),
    Field("list_price", "List Price", "money"),
    Field("ebay_item_id", "eBay Item No.", "text", column=False),
    Field("accessories", "Accessories", "text", column=False,
          tip="Box, charger, case..."),
    Field("description", "Description", "multiline", column=False,
          tip="Listing description / condition details"),
    Field("cosmetic_notes", "Cosmetic Notes", "multiline", column=False,
          tip="Scratches, dents, marks: shown on the test report"),
]

# --------------------------------------------------------------------------- parts
PART_FIELDS = [
    Field("sku", "SKU", "readonly"),
    Field("part_type", "Part Type", "combo", suggest="part_types", required=True),
    Field("brand", "Brand", "combo", suggest="brands"),
    Field("compatible", "Compatible Models", "text",
          tip="Comma separated, e.g. iPhone 12, iPhone 12 Pro"),
    Field("part_number", "Part No.", "text", column=False),
    Field("imei", "IMEI", "text", tip="For boards / devices that carry an IMEI"),
    Field("serial", "Serial No.", "text"),
    Field("condition", "Condition", "choice", options=PART_CONDITIONS),
    Field("quantity", "Qty", "int"),
    Field("min_qty", "Low Stock At", "int", column=False,
          tip="Highlight when quantity is at or below this"),
    Field("unit_cost", "Unit Cost", "money"),
    Field("list_price", "List Price", "money"),
    Field("status", "Status", "choice", options=PART_STATUSES),
    Field("listed_at", "Listed On", "date",
          tip="Filled in automatically the first time the status is set to Listed"),
    Field("location", "Location", "combo", suggest="locations"),
    Field("source", "Bought From", "combo", suggest="sources", column=False),
    Field("purchase_date", "Bought On", "date", column=False),
    Field("ebay_item_id", "eBay Item No.", "text", column=False),
    Field("description", "Description", "multiline", column=False),
]

# --------------------------------------------------------------------------- sales
SALE_FIELDS = [
    Field("sku", "SKU", "readonly"),
    Field("title", "Item", "text"),
    Field("item_kind", "Type", "readonly"),
    Field("brand", "Brand", "text", column=False),
    Field("model", "Model", "text", column=False),
    Field("imei", "IMEI", "text"),
    Field("serial", "Serial No.", "text"),
    Field("sale_date", "Sold On", "date"),
    Field("platform", "Platform", "combo", suggest="platforms"),
    Field("order_number", "Order No.", "text"),
    Field("buyer", "Buyer", "text"),
    Field("quantity", "Qty", "int"),
    Field("sale_price", "Sale Price", "money"),
    Field("postage_charged", "P&P Charged", "money", column=False),
    Field("fees", "Fees", "money"),
    Field("postage_cost", "Postage Cost", "money"),
    Field("other_costs", "Other Costs", "money", column=False),
    Field("cost_basis", "Item Cost", "money"),
    Field("profit", "Profit", "money"),
    Field("status", "Status", "choice", options=SALE_STATUSES),
    Field("tracking", "Tracking", "text", column=False),
]

TABLE_FIELDS = {"devices": DEVICE_FIELDS, "parts": PART_FIELDS, "sales": SALE_FIELDS}


def field_map(fields):
    return {f.key: f for f in fields}
