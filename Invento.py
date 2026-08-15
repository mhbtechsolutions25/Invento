# Invento_merged.py
"""
Invento+ — Single-file Billing & Inventory (PyQt6)
This build adds a full Settings tab:
- Store details (name, address, contact, GST no)
- Change password for logged-in user
- Theme (Dark/Light)
- Bill Print Type (A/B/C)
- GST enable + percentage (applied to bills; shown below item table before Grand Total)

Defaults per user request:
1) GST disabled by default
2) GST percentage default 0%
3) Show GST line below item table, before Grand Total

Run:
    python Invento_merged.py

Default : admin
"""

import sys
import os
import sqlite3
import csv
import datetime
import uuid

from PyQt6 import QtWidgets, QtGui, QtCore

# plotting
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

# printing / html invoice
from PyQt6.QtPrintSupport import QPrinter, QPrintDialog
from PyQt6.QtGui import QTextDocument
from PyQt6.QtGui import QPageLayout, QPageSize
import ctypes
import hashlib
import json
import subprocess
import platform
import getpass
from PyQt6.QtGui import QIcon
import webbrowser
MONETAG_DIRECT_LINK = "https://omg10.com/4/11582919"
# === YOUR RAZORPAY KEYS (hardcoded – money comes to you) ===
RAZORPAY_KEY_ID     = "rzp_live_TQ4uDatMYhtPRe"      # ← put your real Key ID
RAZORPAY_KEY_SECRET = "hGPh1kslaTpiEvKuo6P7yS25"       # ← put your real Key Secret



DB_FILE = "invento+.db"
# --- Licensing constants ---
LICENSE_FILENAME = "license.lic"
DEV_UNLOCK_PASSWORD = os.environ.get("INVENTO_DEV_PASS", "Mhb.987654321123") # change this to a strong password only you know


# ============================================================
# AUTO UPDATER (separate class – easy to maintain)
# ============================================================
class AutoUpdater:
    """
    Checks a private GitHub repo for a newer version and can self-update.

    How it works:
    - Looks for a file called "version.txt" in the root of your private repo
      (content example: 1.0.4)
    - Looks for the main script "Invento.py" (or whatever name you set)
    - If remote version > local version → asks user → downloads & replaces
    """

    def __init__(self, parent=None):
        self.parent = parent

        # ========== CONFIGURE THESE ==========
        self.GITHUB_OWNER = "mhbtechsolutions25"  # e.g. "mhbtech"
        self.GITHUB_REPO = "Invento"  # your private repo name
        self.GITHUB_TOKEN = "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"  # Personal Access Token (repo scope)
        self.VERSION_FILE = "version.txt"  # file in repo root that holds version
        self.SCRIPT_NAME = "Invento.py"  # the main file name in the repo
        self.LOCAL_VERSION = "1.0.0"  # current version of this build
        # =====================================

        self.api_base = f"https://api.github.com/repos/{self.GITHUB_OWNER}/{self.GITHUB_REPO}/contents"

    def _headers(self):
        return {
            "Authorization": f"Bearer {self.GITHUB_TOKEN}",
            "Accept": "application/vnd.github.v3.raw",
            "X-GitHub-Api-Version": "2022-11-28"
        }

    def get_remote_version(self) -> str | None:
        """Fetch version.txt from private GitHub repo with better error handling."""
        try:
            import requests

            url = f"https://api.github.com/repos/{self.GITHUB_OWNER}/{self.GITHUB_REPO}/contents/{self.VERSION_FILE}"

            headers = {
                "Authorization": f"Bearer {self.GITHUB_TOKEN}",
                "Accept": "application/vnd.github.v3.raw",
                "X-GitHub-Api-Version": "2022-11-28"
            }

            r = requests.get(url, headers=headers, timeout=15)

            print("=== UPDATER DEBUG ===")
            print("URL     :", url)
            print("Status  :", r.status_code)
            print("Response:", r.text[:300] if r.text else "empty")
            print("=====================")

            if r.status_code == 200:
                return r.text.strip()

            elif r.status_code == 401:
                print("Updater: Authentication failed – check your token")
            elif r.status_code == 404:
                print("Updater: File or repo not found – check owner/repo/version.txt")
            else:
                print(f"Updater: Unexpected status {r.status_code}")

            return None

        except Exception as e:
            print("Updater exception →", e)
            return None

    def is_newer(self, remote: str, local: str) -> bool:
        """Simple version compare (1.0.3 > 1.0.2)."""
        try:
            r = [int(x) for x in remote.split(".")]
            l = [int(x) for x in local.split(".")]
            return r > l
        except Exception:
            return remote != local

    def check_for_updates(self, silent: bool = False) -> bool:
        """
        Returns True if an update was found and user accepted it.
        """
        remote = self.get_remote_version()
        if not remote:
            if not silent:
                QtWidgets.QMessageBox.information(
                    self.parent, "Updater",
                    "Could not check for updates.\n(Check internet / token / repo)"
                )
            return False

        if not self.is_newer(remote, self.LOCAL_VERSION):
            if not silent:
                QtWidgets.QMessageBox.information(
                    self.parent, "Updater",
                    f"You are on the latest version ({self.LOCAL_VERSION})"
                )
            return False

        # New version available
        reply = QtWidgets.QMessageBox.question(
            self.parent,
            "Update Available",
            f"New version available!\n\n"
            f"Current : {self.LOCAL_VERSION}\n"
            f"Latest  : {remote}\n\n"
            f"Do you want to update now?",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
        )

        if reply != QtWidgets.QMessageBox.StandardButton.Yes:
            return False

        return self.perform_update()

    def perform_update(self) -> bool:
        """Download the new script and replace the current file."""
        try:
            import requests
            import sys
            import os
            import shutil

            url = f"{self.api_base}/{self.SCRIPT_NAME}"
            r = requests.get(url, headers=self._headers(), timeout=30)

            if r.status_code != 200:
                QtWidgets.QMessageBox.critical(
                    self.parent, "Update Failed",
                    f"Could not download new version.\nStatus: {r.status_code}"
                )
                return False

            # Path of the currently running script
            current_file = os.path.abspath(sys.argv[0])
            backup_file = current_file + ".bak"

            # Backup old file
            shutil.copy2(current_file, backup_file)

            # Write new code
            with open(current_file, "w", encoding="utf-8") as f:
                f.write(r.text)

            QtWidgets.QMessageBox.information(
                self.parent,
                "Update Successful",
                "Update downloaded successfully!\n\n"
                "The application will now restart."
            )

            # Restart
            os.execv(sys.executable, [sys.executable] + sys.argv)
            return True

        except Exception as e:
            QtWidgets.QMessageBox.critical(
                self.parent, "Update Failed",
                f"Error while updating:\n{str(e)}"
            )
            return False

# --------------------------- Database helpers ---------------------------

def run_query(q, params=(), fetch=False):
    """
    Safe SQLite query helper with a short retry for 'database is locked' errors.
    """
    tries = 0
    while True:
        try:
            conn = sqlite3.connect(DB_FILE, timeout=5)
            conn.execute('PRAGMA busy_timeout = 5000')
            c = conn.cursor()
            c.execute(q, params)
            rows = c.fetchall() if fetch else None
            conn.commit()
            c.close()
            conn.close()
            return rows
        except sqlite3.OperationalError as e:
            msg = str(e).lower()
            if ("locked" in msg or "busy" in msg) and tries < 3:
                tries += 1
                import time
                time.sleep(0.15)
                continue
            else:
                app = QtWidgets.QApplication.instance()
                if app:
                    QtWidgets.QMessageBox.critical(None, "Database Error", str(e))
                    return None
                else:
                    print("Database error:", e)
                    return None
        except Exception as e:
            app = QtWidgets.QApplication.instance()
            if app:
                QtWidgets.QMessageBox.critical(None, "Error", str(e))
            else:
                print("Error:", e)
            return None

def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()

    # USERS
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            full_name TEXT,
            role TEXT,
            active INTEGER DEFAULT 1
        )
    ''')

    # UNIT TYPES
    c.execute('''
        CREATE TABLE IF NOT EXISTS unit_types (
            unit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE
        )
    ''')

    # CATEGORIES
    c.execute('''
        CREATE TABLE IF NOT EXISTS categories (
            category_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE
        )
    ''')

    # default categories
    c.execute("SELECT COUNT(*) FROM categories")
    if c.fetchone()[0] == 0:
        default_cats = ["General", "Beverages", "Snacks", "Grocery"]
        for cat in default_cats:
            try:
                c.execute("INSERT INTO categories (name) VALUES (?)", (cat,))
            except:
                pass

    # PRODUCTS
    c.execute('''
        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            unit_type TEXT,
            category TEXT,
            cost_price REAL DEFAULT 0,
            sell_price REAL DEFAULT 0,
            stock INTEGER DEFAULT 0
        )
    ''')

    # BILLS
    c.execute('''
        CREATE TABLE IF NOT EXISTS bills (
            bill_id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_no TEXT UNIQUE,
            customer_name TEXT,
            customer_phone TEXT,
            date TEXT,
            total REAL,
            payment_mode TEXT
        )
    ''')

    # BILL ITEMS
    c.execute('''
        CREATE TABLE IF NOT EXISTS bill_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id INTEGER,
            product_id INTEGER,
            qty INTEGER,
            price REAL
        )
    ''')

    # LEDGER
    c.execute('''
        CREATE TABLE IF NOT EXISTS ledger (
            ledger_id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            type TEXT,
            amount REAL,
            note TEXT
        )
    ''')

    # SETTINGS
    c.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')

    # default settings
    default_settings = {
        "store_name": "",
        "address": "",
        "contact": "",
        "gst": "",
        "theme": "dark",
        "bill_type": "B",
        # NEW:
        "gst_enabled": "0",
        "gst_percent": "0"
    }
    for key, value in default_settings.items():
        try:
            c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))
        except:
            pass

    # DEFAULT ADMIN
    c.execute("SELECT COUNT(*) FROM users WHERE username='admin'")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT INTO users (username,password,full_name,role) VALUES (?,?,?,?)",
            ("admin", "admin123", "Administrator", "admin")
        )

    # DEFAULT UNITS
    c.execute("SELECT COUNT(*) FROM unit_types")
    if c.fetchone()[0] == 0:
        default_units = ["units", "piece", "box", "bottle", "packet", "kg", "liter"]
        for u in default_units:
            try:
                c.execute("INSERT INTO unit_types (name) VALUES (?)", (u,))
            except:
                pass

    # CUSTOMERS
    c.execute('''
        CREATE TABLE IF NOT EXISTS customers (
            customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            phone TEXT UNIQUE,
            email TEXT,
            address TEXT,
            created_at TEXT,
            last_purchase_at TEXT,
            total_spent REAL DEFAULT 0
        )
    ''')

    # CUSTOMER PURCHASES
    c.execute('''
        CREATE TABLE IF NOT EXISTS customer_purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER,
            bill_id INTEGER
        )
    ''')

    # RETURNS
    c.execute('''
        CREATE TABLE IF NOT EXISTS returns (
            return_id INTEGER PRIMARY KEY AUTOINCREMENT,
            bill_id INTEGER,
            return_no TEXT UNIQUE,
            date TEXT,
            total_refund REAL
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS return_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            return_id INTEGER,
            product_id INTEGER,
            qty INTEGER,
            price REAL
        )
    ''')

    # SAVED BASKETS
    c.execute('''
        CREATE TABLE IF NOT EXISTS saved_baskets (
            basket_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT,
            customer_phone TEXT,
            created_at TEXT,
            expires_at TEXT
        )
    ''')

    c.execute('''
        CREATE TABLE IF NOT EXISTS saved_basket_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            basket_id INTEGER,
            product_id INTEGER,
            qty INTEGER,
            price REAL
        )
    ''')

    conn.commit()
    conn.close()

def migrate_db():
    """Ensure all required columns and accounting tables exist (ledger, products, credits, debits, recurring)."""
    try:
        # =========================================================
        # LEDGER TABLE MIGRATION
        # =========================================================
        cols = run_query("PRAGMA table_info(ledger)", fetch=True)
        col_names = [c[1] for c in cols] if cols else []

        if "party" not in col_names:
            run_query("ALTER TABLE ledger ADD COLUMN party TEXT")
        if "due_date" not in col_names:
            run_query("ALTER TABLE ledger ADD COLUMN due_date TEXT")
        if "status" not in col_names:
            run_query("ALTER TABLE ledger ADD COLUMN status TEXT DEFAULT 'open'")
        if "entry_kind" not in col_names:
            run_query("ALTER TABLE ledger ADD COLUMN entry_kind TEXT")

        # =========================================================
        # PRODUCTS TABLE (SOFT DELETE SUPPORT)
        # =========================================================
        prod_cols = run_query("PRAGMA table_info(products)", fetch=True)
        prod_col_names = [c[1] for c in prod_cols] if prod_cols else []

        if "active" not in prod_col_names:
            run_query("ALTER TABLE products ADD COLUMN active INTEGER DEFAULT 1")

        # =========================================================
        # SETTINGS (GST FLAGS)
        # =========================================================
        run_query("INSERT OR IGNORE INTO settings (key,value) VALUES ('gst_enabled','0')")
        run_query("INSERT OR IGNORE INTO settings (key,value) VALUES ('gst_percent','0')")

        # =========================================================
        # SETTINGS (Subscriptions)
        # =========================================================
        # Subscription + Razorpay defaults
        for k, v in [
            ("subscription_active", "0"),
            ("subscription_plan", ""),
            ("subscription_start", ""),
            ("subscription_end", ""),
            ("last_payment_id", ""),
            ("razorpay_key_id", ""),
            ("razorpay_key_secret", ""),
            ("pending_plan", ""),
            ("pending_order_id", ""),
        ]:
            run_query("INSERT OR IGNORE INTO settings (key,value) VALUES (?,?)", (k, v))
        # =========================================================
        # PENDING CREDITS
        # =========================================================
        run_query("""
            CREATE TABLE IF NOT EXISTS pending_credits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_no TEXT,
                customer_phone TEXT,
                amount REAL,
                date TEXT,
                status TEXT DEFAULT 'pending'
            )
        """)

        # =========================================================
        # PENDING DEBITS
        # =========================================================
        run_query("""
            CREATE TABLE IF NOT EXISTS pending_debits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vendor_name TEXT,
                amount REAL,
                date TEXT,
                status TEXT DEFAULT 'pending'
            )
        """)

        # =========================================================
        # RECURRING ENTRIES
        # =========================================================
        run_query("""
            CREATE TABLE IF NOT EXISTS recurring_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                type TEXT,                 
                amount REAL,
                next_run TEXT,
                frequency TEXT DEFAULT 'monthly',
                active INTEGER DEFAULT 1
            )
        """)

        print("✅ migrate_db(): database schema verified & upgraded successfully.")

        # Optional debug info
        db_info = run_query("PRAGMA database_list", fetch=True)
        if db_info:
            print(f"📁 Active database: {db_info[0][2]}")

    except Exception as e:
        print("⚠️ migrate_db() failed:", e)


def _get_motherboard_id():
    """
    Try several methods to obtain a stable motherboard/board id.
    Returns a short string (or None).
    """
    try:
        system = platform.system().lower()
        if system == "windows":
            # Use wmic if available
            try:
                out = subprocess.check_output(["wmic", "baseboard", "get", "serialnumber"], stderr=subprocess.DEVNULL)
                out = out.decode(errors="ignore").strip().splitlines()
                if len(out) >= 2:
                    serial = out[1].strip()
                    if serial:
                        return serial
            except Exception:
                pass
            # fallback to hostname+mac
        else:
            # Linux (try reading product_uuid or board_serial)
            for path in (
                "/sys/class/dmi/id/board_serial",
                "/sys/class/dmi/id/product_uuid",
                "/sys/class/dmi/id/board_vendor",
            ):
                try:
                    if os.path.exists(path):
                        with open(path, "r", encoding="utf8", errors="ignore") as f:
                            v = f.read().strip()
                            if v:
                                return v
                except Exception:
                    pass
        # last-resort: use MAC + node
        try:
            node = platform.node()
            mac = "%012x" % (uuid.getnode() & 0xFFFFFFFFFFFF)
            return f"{node}-{mac}"
        except Exception:
            return None
    except Exception:
        return None

def _make_license_hash(mb_id: str, shop_name: str, timestamp_iso: str) -> str:
    tohash = f"{mb_id}|{shop_name}|{timestamp_iso}"
    return hashlib.sha256(tohash.encode("utf8")).hexdigest()

def _license_path():
    base = None
    # prefer platform-standard user data dir
    try:
        if sys.platform.startswith("win"):
            base = os.environ.get("APPDATA")
        else:
            base = os.path.expanduser("~/.local/share")
        if base is None:
            base = os.path.dirname(__file__)
    except Exception:
        base = os.path.dirname(__file__)
    d = os.path.join(base, "invento_plus")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, LICENSE_FILENAME)

def write_license_file(mb_id: str, shop_name: str, timestamp_iso: str, target_path=None):
    """Create a license file with readable fields + license hash."""
    license_hash = _make_license_hash(mb_id, shop_name, timestamp_iso)
    payload = {
        "motherboard_id": mb_id,
        "shop_name": shop_name,
        "timestamp": timestamp_iso,
        "license": license_hash,
    }
    path = target_path or os.path.join(os.path.dirname(__file__), LICENSE_FILENAME)
    with open(path, "w", encoding="utf8") as f:
        json.dump(payload, f, indent=2)
    # Also store expected license in DB settings (so it's hard-coded-ish inside app's DB)
    try:
        run_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("license_hash", license_hash))
        run_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("license_created", timestamp_iso))
    except Exception:
        pass
    return path, license_hash

def read_license_file(target_path=None):
    path = target_path or os.path.join(os.path.dirname(__file__), LICENSE_FILENAME)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf8") as f:
            payload = json.load(f)
        return payload
    except Exception:
        return None

def check_license_blocking(parent_window=None):
    """
    Returns (ok:bool, message:str). If ok==False the app should block.
    Logic:
      - Read license file (if missing -> if no existing license_hash in DB -> treat as first-run and create license)
      - If license_hash not in DB (first successful run) write settings and allow
      - On subsequent runs require file to exist and license to match DB
    """
    payload = read_license_file()
    mb_id = _get_motherboard_id() or "unknown-mb"
    shop_name = run_query("SELECT value FROM settings WHERE key='store_name'", fetch=True)
    shop_name = shop_name[0][0] if shop_name and len(shop_name) > 0 else ""
    # get stored expected license
    db_license_row = run_query("SELECT value FROM settings WHERE key='license_hash'", fetch=True)
    db_license = db_license_row[0][0] if db_license_row and len(db_license_row) > 0 else None

    # 1) If license file missing and no db license -> create new license (first-run)
    if payload is None and not db_license:
        ts = datetime.datetime.now().isoformat()
        write_license_file(mb_id, shop_name or "UNNAMED_SHOP", ts)
        return True, "License created (first run)."

    # 2) If file missing but db_license exists -> block
    if payload is None and db_license:
        return False, "License file missing. Application blocked. Contact developer to unlock."

    # 3) File exists: compute/compare
    try:
        file_license = payload.get("license")
        # As extra check, compute expected from local components if shop_name present in file:
        # (This helps detect tampering with file contents)
        expected_local = _make_license_hash(_get_motherboard_id() or payload.get("motherboard_id","unknown"),
                                           payload.get("shop_name", shop_name or "UNNAMED_SHOP"),
                                           payload.get("timestamp", ""))
        # If DB has no license yet -> store this file as canonical (first successful registration)
        if not db_license:
            run_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("license_hash", file_license))
            return True, "License registered."

        # If database license exists, compare
        if file_license == db_license and file_license == expected_local:
            return True, "License OK."
        else:
            return False, "License mismatch (file differs from expected). Application blocked."
    except Exception as e:
        return False, f"License check error: {e}"

def superuser_unlock_dialog(parent=None):
    """
    Prompt developer password to either:
      - Re-register current machine's license from the existing license file, or
      - Allow developer to supply a new license payload (paste JSON)
    """
    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("Developer Unlock")
    v = QtWidgets.QVBoxLayout(dlg)
    v.addWidget(QtWidgets.QLabel("Enter developer password to unlock / re-register:"))
    pwd = QtWidgets.QLineEdit()
    pwd.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
    v.addWidget(pwd)
    btns = QtWidgets.QHBoxLayout()
    ok = QtWidgets.QPushButton("Unlock")
    cancel = QtWidgets.QPushButton("Cancel")
    btns.addWidget(ok); btns.addWidget(cancel)
    v.addLayout(btns)

    result = {"ok": False}
    def on_ok():
        if pwd.text() == DEV_UNLOCK_PASSWORD:
            # if license file exists, register it into DB; otherwise allow reset (clear db license)
            payload = read_license_file()
            if payload:
                run_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("license_hash", payload.get("license")))
                run_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("license_created", payload.get("timestamp", "")))
                QtWidgets.QMessageBox.information(dlg, "Unlocked", "License re-registered from license file.")
            else:
                # clear license to allow re-create
                run_query("DELETE FROM settings WHERE key='license_hash'")
                run_query("DELETE FROM settings WHERE key='license_created'")
                QtWidgets.QMessageBox.information(dlg, "Unlocked", "License cleared. Please generate/register new license.")
            result["ok"] = True
            dlg.accept()
        else:
            QtWidgets.QMessageBox.warning(dlg, "Invalid", "Incorrect developer password.")
    ok.clicked.connect(on_ok)
    cancel.clicked.connect(dlg.reject)

    dlg.exec()
    return result["ok"]


# --------------------------- Stylesheets ---------------------------
LIGHT_STYLE = """
QWidget{
    background: #f6f8fb;
    color: #222;
    font-family: "Segoe UI", Roboto, Arial;
    font-size: 11pt;
}
QPushButton{
    background: #e7f0ff;
    border-radius: 6px;
    padding: 6px;
}
QPushButton:hover{ background: #d0e4ff; }
QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit, QDateEdit{
    background: #fff;
    border: 1px solid #d0d7de;
    padding: 6px;
    border-radius: 6px;
}
QTableWidget{
    background: #ffffff;
    gridline-color: #e6eefc;
}
QHeaderView::section{
    background: #e7f0ff;
    padding: 6px;
    border: 0px;
}
QFrame#card{
    background: #ffffff;
    border-radius: 10px;
    border: 1px solid #e6eefc;
    padding: 12px;
}
QTabWidget::pane { border: 0; }
"""

DARK_STYLE = """
QWidget{
    background: #121417;
    color: #e7eef6;
    font-family: "Segoe UI", Roboto, Arial;
    font-size: 11pt;
}
QPushButton{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #0f4b76, stop:1 #072a49);
    color: #fff;
    border-radius: 6px;
    padding: 6px;
}
QPushButton:hover{ background: #165a90; }
QLineEdit, QComboBox, QSpinBox, QTextEdit, QPlainTextEdit, QDateEdit{
    background: #1b1f23;
    border: 1px solid #2b2f33;
    padding: 6px;
    border-radius: 6px;
    color: #e7eef6;
}
QTableWidget{
    background: #0f1316;
    gridline-color: #1f2a33;
}
QHeaderView::section{
    background: #071a2a;
    padding: 6px;
    border: 0px;
    color: #cfe9ff;
}
QFrame#card{
    background: #111316;
    border-radius: 10px;
    border: 1px solid #1e2a36;
    padding: 12px;
}
QTabWidget::pane { border: 0; }
QTabBar::tab { color: white; }

"""

# --------------------------- Utility dialogs ---------------------------
class InputNumberDialog(QtWidgets.QDialog):
    def __init__(self, parent=None, title="Quantity", label="Enter quantity", default=1, minimum=1):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(QtWidgets.QLabel(label))
        self.spin = QtWidgets.QSpinBox()
        self.spin.setMinimum(minimum)
        self.spin.setMaximum(999999)
        self.spin.setValue(default)
        layout.addWidget(self.spin)
        btns = QtWidgets.QHBoxLayout()
        ok = QtWidgets.QPushButton("OK")
        ok.clicked.connect(self.accept)
        cancel = QtWidgets.QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        layout.addLayout(btns)
        self.setLayout(layout)

    def value(self):
        return self.spin.value()

# --------------------------- Main Window ---------------------------
class BillingMain(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()

        # Try a couple of Windows visual tweaks safely (wrapped so non-Windows won't crash)
        try:
            hwnd = int(self.winId())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(ctypes.c_int(1)), ctypes.sizeof(ctypes.c_int(1))
            )
        except Exception:
            pass

        self.setWindowTitle("Invento")
        self.setWindowIcon(QIcon("invento.ico"))
        self.resize(1150, 720)
        self.current_user = None
        self.theme = self.get_setting("theme", "dark") or "dark"

        # drag state for window moving
        self._drag_active = False
        self._drag_pos = None

        # build UI and apply theme
        self._setup_ui()
        self.apply_theme()
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)

        # Auto-monitor subscription expiry
        self._sub_check_timer = QtCore.QTimer(self)
        self._sub_check_timer.timeout.connect(self._update_subscription_status_label)
        self._sub_check_timer.start(60 * 1000)  # every 1 minute

        # watermark label
        self.watermark = QtWidgets.QLabel("© MHB Tech Solution", self)
        self.watermark.setStyleSheet("""
            color: rgba(180,180,180,140);
            font-size: 9pt;
            font-style: italic;
        """)
        self.watermark.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.watermark.adjustSize()
        self._reposition_watermark()

        self.installEventFilter(self)
        # Auto-updater instance
        self.updater = AutoUpdater(parent=self)

        # Optional: check for updates 3 seconds after startup (silent)
        QtCore.QTimer.singleShot(3000, lambda: self.updater.check_for_updates(silent=True))

    # --------------------- Drag to move ---------------------
    def mousePressEvent(self, event):
        try:
            if event.button() == QtCore.Qt.MouseButton.LeftButton:
                gp = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
                local_pt = self.mapFromGlobal(gp)
                child = self.childAt(local_pt)
                if child is None or child is self.centralWidget():
                    self._drag_active = True
                    self._drag_pos = gp
                    return
        except Exception:
            pass
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        try:
            if self._drag_active and (event.buttons() & QtCore.Qt.MouseButton.LeftButton):
                gp = event.globalPosition().toPoint() if hasattr(event, "globalPosition") else event.globalPos()
                delta = gp - self._drag_pos
                self.move(self.pos() + delta)
                self._drag_pos = gp
                return
        except Exception:
            pass
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        try:
            if event.button() == QtCore.Qt.MouseButton.LeftButton and self._drag_active:
                self._drag_active = False
                return
        except Exception:
            pass
        super().mouseReleaseEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        try:
            self._reposition_watermark()
        except Exception:
            pass

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Type.Resize:
                self._reposition_watermark()
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def _reposition_watermark(self):
        if not hasattr(self, "watermark"):
            return
        self.watermark.adjustSize()
        w = self.watermark.width()
        h = self.watermark.height()
        rect = self.contentsRect()
        x = rect.left() + (rect.width() - w) // 2
        y = rect.bottom() - h - 20
        if x < 10: x = 10
        if y < 10: y = 10
        self.watermark.move(x, y)

    # --------------------- UI setup (stack + pages) ---------------------
    def _setup_ui(self):
        central = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        central.setLayout(h)
        self.setCentralWidget(central)

        # Left nav
        nav_frame = QtWidgets.QFrame()
        nav_frame.setFixedWidth(220)
        nav_v = QtWidgets.QVBoxLayout(nav_frame)
        nav_v.setContentsMargins(10, 10, 10, 10)
        nav_v.setSpacing(8)

        logo = QtWidgets.QLabel()
        pixmap = QtGui.QPixmap("invento.ico").scaled(
            120, 120,
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation
        )
        logo.setPixmap(pixmap)
        logo.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        nav_v.addWidget(logo)

        title_lbl = QtWidgets.QLabel("Invento")
        title_lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        title_lbl.setStyleSheet("font-weight:700; font-size:14pt;")
        nav_v.addWidget(title_lbl)

        nav_v.addSpacing(6)

        self.stack = QtWidgets.QStackedWidget()

        # pages
        self.page_login = QtWidgets.QWidget()
        self.page_dashboard = QtWidgets.QWidget()
        self.page_products = QtWidgets.QWidget()
        self.page_customers = QtWidgets.QWidget()
        self.page_billing = QtWidgets.QWidget()
        self.page_reports = QtWidgets.QWidget()
        self.page_ledger = QtWidgets.QWidget()
        self.page_staff = QtWidgets.QWidget()
        self.page_presets = QtWidgets.QWidget()
        self.page_settings = QtWidgets.QWidget()

        # 🔒 IMPORTANT: navigation functions unchanged (Step 2 will guard them)
        menu_items = [
            ("Dashboard", self.show_dashboard),
            ("Products", self.show_products),
            ("Customers", self.show_customers),
            ("Create Bill", self.show_billing),
            ("Reports", self.show_reports),
            ("Manage Presets", self.show_presets),
            ("Staff", self.show_staff),
            ("Ledger", self.show_ledger),
            ("Settings", self.show_settings),
        ]

        self.nav_buttons = []
        for name, fn in menu_items:
            btn = QtWidgets.QPushButton(name)
            btn.clicked.connect(fn)
            btn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
            nav_v.addWidget(btn)
            self.nav_buttons.append(btn)

        nav_v.addStretch()

        # 🔒 STEP 1 FIX: Disable navigation until login
        for btn in self.nav_buttons:
            btn.setEnabled(False)

        # Theme selector
        theme_h = QtWidgets.QHBoxLayout()
        self.theme_combo = QtWidgets.QComboBox()
        self.theme_combo.addItems(["Material Dark", "Material Light"])
        self.theme_combo.setCurrentIndex(0 if self.theme == "dark" else 1)
        self.theme_combo.currentIndexChanged.connect(self.on_theme_change)
        theme_h.addWidget(self.theme_combo)
        nav_v.addLayout(theme_h)

        h.addWidget(nav_frame)
        h.addWidget(self.stack, 1)

        # build pages
        self._build_login()
        self._build_dashboard()
        self._build_products()
        self._build_customers()
        self._build_billing()
        self._build_reports()
        self._build_ledger()
        self._build_staff()
        self._build_presets()
        self._build_settings()

        # add to stack
        for pg in [
            self.page_login, self.page_dashboard, self.page_products, self.page_customers,
            self.page_billing, self.page_reports, self.page_ledger, self.page_staff,
            self.page_presets, self.page_settings
        ]:
            self.stack.addWidget(pg)

        # 🔒 Always start at login
        self.stack.setCurrentWidget(self.page_login)

    # --------------------- Theme helpers ---------------------
    def on_theme_change(self, idx: int):
        self.theme = "dark" if idx == 0 else "light"
        self.set_setting("theme", self.theme)
        QtCore.QTimer.singleShot(50, self.apply_theme)

    def apply_theme(self):
        if self.theme == "dark":
            self.setStyleSheet(DARK_STYLE)
            if self.theme_combo.currentIndex() != 0:
                self.theme_combo.setCurrentIndex(0)
        else:
            self.setStyleSheet(LIGHT_STYLE)
            if self.theme_combo.currentIndex() != 1:
                self.theme_combo.setCurrentIndex(1)

    def get_setting(self, key, default=""):
        r = run_query("SELECT value FROM settings WHERE key=?", (key,), fetch=True)
        return r[0][0] if r and len(r) > 0 else default

    def set_setting(self, key, value):
        run_query("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (key, str(value)))

    # --------------------- Login ---------------------
    def _build_login(self):
        w = self.page_login
        layout = QtWidgets.QVBoxLayout(w)
        layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        card = QtWidgets.QFrame()
        card.setObjectName("card")
        card.setFixedSize(420, 260)
        card_layout = QtWidgets.QVBoxLayout(card)
        card_layout.setContentsMargins(18, 18, 18, 18)
        card_layout.setSpacing(10)
        title = QtWidgets.QLabel("Sign in to Billing")
        title.setStyleSheet("font-size:14pt; font-weight:700;")
        card_layout.addWidget(title)
        card_layout.addSpacing(6)
        self.login_username = QtWidgets.QLineEdit()
        self.login_username.setPlaceholderText("Username")
        self.login_password = QtWidgets.QLineEdit()
        self.login_password.setPlaceholderText("Password")
        self.login_password.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        card_layout.addWidget(self.login_username)
        card_layout.addWidget(self.login_password)
        self.login_msg = QtWidgets.QLabel("")
        card_layout.addWidget(self.login_msg)
        btn_login = QtWidgets.QPushButton("Login")
        btn_login.clicked.connect(self.do_login)
        card_layout.addWidget(btn_login)
        layout.addWidget(card)
        hint = QtWidgets.QLabel("Default : admin")
        hint.setStyleSheet("color: #888;")
        layout.addWidget(hint)

    def do_login(self):
        username = self.login_username.text().strip()
        password = self.login_password.text().strip()

        if not username or not password:
            QtWidgets.QMessageBox.warning(
                self,
                "Login Failed",
                "Please enter username and password."
            )
            return

        # ✅ CORRECT TABLE: users (not staff)
        row = run_query(
            "SELECT user_id, role FROM users WHERE username=? AND password=? AND active=1",
            (username, password),
            fetch=True
        )

        if not row:
            QtWidgets.QMessageBox.warning(
                self,
                "Login Failed",
                "Invalid username or password."
            )
            return

        # ✅ Set logged-in user
        self.current_user = {
            "id": row[0][0],
            "role": row[0][1]
        }

        # 🔓 Enable navigation
        for btn in self.nav_buttons:
            btn.setEnabled(True)

        # ✅ Switch page ONLY (safe)
        self.stack.setCurrentWidget(self.page_dashboard)

    def require_login(self):
        if not getattr(self, "current_user", None):
            QtWidgets.QMessageBox.warning(
                self,
                "Login Required",
                "Please login to access this section."
            )
            self.stack.setCurrentWidget(self.page_login)
            return False
        return True

    def logout(self):
        # Clear current user
        self.current_user = None

        # 🔒 Disable navigation again
        for btn in self.nav_buttons:
            btn.setEnabled(False)

        # Clear login fields (optional but recommended)
        try:
            self.in_user.clear()
            self.in_pass.clear()
        except Exception:
            pass

        # Go back to login screen
        self.stack.setCurrentWidget(self.page_login)

        QtWidgets.QMessageBox.information(
            self,
            "Logged Out",
            "You have been logged out successfully."
        )

    def keyPressEvent(self, event):
        # Shift + F5 → Developer Subscription Unlock
        if event.key() == QtCore.Qt.Key.Key_F5 and event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier:
            self.dev_subscription_unlock()
        else:
            super().keyPressEvent(event)

    def dev_subscription_unlock(self):
        # Step 1: Ask for developer password
        pwd, ok = QtWidgets.QInputDialog.getText(
            self,
            "Developer Unlock",
            "Enter developer password:",
            QtWidgets.QLineEdit.EchoMode.Password
        )
        if not ok or not pwd:
            return

        if pwd != DEV_UNLOCK_PASSWORD:
            QtWidgets.QMessageBox.warning(self, "Access Denied", "Incorrect developer password.")
            return

        # Step 2: Choose duration
        durations = [
            "1 Month",
            "3 Months",
            "6 Months",
            "1 Year",
            "2 Years",
            "3 Years",
            "4 Years",
            "5 Years",
            "Unlimited"
        ]

        duration, ok = QtWidgets.QInputDialog.getItem(
            self,
            "Unlock Duration",
            "Select subscription duration:",
            durations,
            0,
            False
        )
        if not ok:
            return

        # Step 3: Calculate end date
        now = datetime.datetime.now()
        if duration == "Unlimited":
            end = now + datetime.timedelta(days=365 * 100)  # 100 years = practically unlimited
            plan_name = "unlimited"
        else:
            mapping = {
                "1 Month": 30,
                "3 Months": 90,
                "6 Months": 180,
                "1 Year": 365,
                "2 Years": 730,
                "3 Years": 1095,
                "4 Years": 1460,
                "5 Years": 1825,
            }
            days = mapping.get(duration, 30)
            end = now + datetime.timedelta(days=days)
            plan_name = duration.lower().replace(" ", "_")

        # Activate
        self.set_setting("subscription_active", "1")
        self.set_setting("subscription_plan", plan_name)
        self.set_setting("subscription_start", now.isoformat())
        self.set_setting("subscription_end", end.isoformat())
        self.set_setting("last_payment_id", "DEV_UNLOCK")

        self._update_subscription_status_label()

        QtWidgets.QMessageBox.information(
            self,
            "Unlocked",
            f"Subscription unlocked for: {duration}\n\nValid until: {end.strftime('%d-%b-%Y %H:%M')}"
        )

    # --------------------- Initial Store Setup ---------------------
    def get_store_info(self):
        rows = run_query("SELECT key, value FROM settings WHERE key IN (?,?,?,?)",
                         ("store_name", "address", "contact", "gst"), fetch=True) or []
        info = {"store_name": "", "address": "", "contact": "", "gst": ""}
        for k, v in rows:
            info[k] = v or ""
        return info

    def set_store_info(self, store_name="", address="", contact="", gst=""):
        self.set_setting("store_name", store_name)
        self.set_setting("address", address)
        self.set_setting("contact", contact)
        self.set_setting("gst", gst)

    def prompt_store_setup_if_needed(self):
        info = self.get_store_info()
        if info.get("store_name"):
            return
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Initial Store Setup")
        form = QtWidgets.QFormLayout(dlg)

        inp_name = QtWidgets.QLineEdit()
        inp_name.setPlaceholderText("e.g. MHB Super Market")
        inp_address = QtWidgets.QTextEdit()
        inp_address.setPlaceholderText("Store address")
        inp_address.setFixedHeight(80)
        inp_contact = QtWidgets.QLineEdit()
        inp_contact.setPlaceholderText("Contact number")
        inp_gst = QtWidgets.QLineEdit()
        inp_gst.setPlaceholderText("GST number (optional)")

        form.addRow("Store name:", inp_name)
        form.addRow("Address:", inp_address)
        form.addRow("Contact:", inp_contact)
        form.addRow("GST:", inp_gst)

        btn_h = QtWidgets.QHBoxLayout()
        btn_ok = QtWidgets.QPushButton("Save")
        btn_skip = QtWidgets.QPushButton("Skip")
        btn_h.addWidget(btn_ok)
        btn_h.addWidget(btn_skip)
        form.addRow(btn_h)

        def on_save():
            self.set_store_info(
                store_name=inp_name.text().strip(),
                address=inp_address.toPlainText().strip(),
                contact=inp_contact.text().strip(),
                gst=inp_gst.text().strip()
            )
            QtWidgets.QMessageBox.information(self, "Saved", "Store details saved.")
            dlg.accept()

        btn_ok.clicked.connect(on_save)
        btn_skip.clicked.connect(dlg.reject)
        dlg.exec()

    # --------------------- Dashboard ---------------------
    def _build_dashboard(self):
        w = self.page_dashboard
        layout = QtWidgets.QVBoxLayout(w)
        header = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel("Dashboard")
        lbl.setStyleSheet("font-size:14pt; font-weight:700;")
        header.addWidget(lbl)
        header.addStretch()
        self.dashboard_refresh_btn = QtWidgets.QPushButton("Refresh")
        self.dashboard_refresh_btn.clicked.connect(self.refresh_dashboard)
        header.addWidget(self.dashboard_refresh_btn)
        layout.addLayout(header)

        cards = QtWidgets.QHBoxLayout()
        self.card_sales = QtWidgets.QFrame()
        self.card_sales.setObjectName("card")
        self.card_sales.setFixedHeight(110)
        self.card_sales.setFixedWidth(260)
        cs_l = QtWidgets.QVBoxLayout(self.card_sales)
        self.lbl_sales = QtWidgets.QLabel("Sales (month): ₹0.00")
        self.lbl_sales.setStyleSheet("font-weight:700; font-size:12pt;")
        cs_l.addWidget(self.lbl_sales)
        self.lbl_sales_sub = QtWidgets.QLabel("Total bills: 0")
        cs_l.addWidget(self.lbl_sales_sub)
        cards.addWidget(self.card_sales)

        self.card_profit = QtWidgets.QFrame()
        self.card_profit.setObjectName("card")
        self.card_profit.setFixedHeight(110)
        self.card_profit.setFixedWidth(260)
        cp_l = QtWidgets.QVBoxLayout(self.card_profit)
        self.lbl_profit = QtWidgets.QLabel("Profit: ₹0.00")
        self.lbl_profit.setStyleSheet("font-weight:700; font-size:12pt;")
        cp_l.addWidget(self.lbl_profit)
        self.lbl_profit_sub = QtWidgets.QLabel("Credits / Debits summary")
        cp_l.addWidget(self.lbl_profit_sub)
        cards.addWidget(self.card_profit)

        self.card_top = QtWidgets.QFrame()
        self.card_top.setObjectName("card")
        self.card_top.setFixedHeight(110)
        top_l = QtWidgets.QVBoxLayout(self.card_top)
        self.lbl_top = QtWidgets.QLabel("Top sold: -")
        top_l.addWidget(self.lbl_top)
        cards.addWidget(self.card_top)

        layout.addLayout(cards)

        layout.addSpacing(8)
        layout.addWidget(QtWidgets.QLabel("Low Stock Items (<= 5):"))
        self.low_table = QtWidgets.QTableWidget(0, 2)
        self.low_table.setHorizontalHeaderLabels(["Product", "Stock"])
        self.low_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.low_table)
        layout.addStretch()

    def show_dashboard(self):
        if not self.require_login():
            return

        self.stack.setCurrentWidget(self.page_dashboard)

        # 🟢 SAFE: delayed refresh
        QtCore.QTimer.singleShot(0, self.refresh_dashboard)

    def refresh_dashboard(self):
        now = datetime.datetime.now()
        month_start = now.replace(day=1).strftime("%Y-%m-%d")

        # --- Process recurring entries automatically before totals ---
        try:
            self.process_recurring_entries()
        except Exception as e:
            print("Recurring check skipped:", e)

        # --- Sales and Returns (Net Sales) ---
        total_sales_row = run_query(
            "SELECT IFNULL(SUM(total),0) FROM bills WHERE date >= ?",
            (month_start,), fetch=True
        )
        total_sales = total_sales_row[0][0] if total_sales_row else 0.0

        returns_row = run_query(
            "SELECT IFNULL(SUM(total_refund),0) FROM returns WHERE date >= ?",
            (month_start,), fetch=True
        )
        returns_total = returns_row[0][0] if returns_row else 0.0

        net_sales = total_sales - returns_total

        # --- Bill count ---
        bills_count_row = run_query(
            "SELECT COUNT(*) FROM bills WHERE date >= ?",
            (month_start,), fetch=True
        )
        bills_count = bills_count_row[0][0] if bills_count_row else 0

        # --- Ledger totals ---
        ledger_credit = run_query(
            "SELECT IFNULL(SUM(amount),0) FROM ledger WHERE type='credit' AND date >= ?",
            (month_start,), fetch=True
        )[0][0]

        ledger_debit = run_query(
            "SELECT IFNULL(SUM(amount),0) FROM ledger WHERE type='debit' AND date >= ?",
            (month_start,), fetch=True
        )[0][0]

        # --- Profit Calculation ---
        credits = total_sales + ledger_credit
        debits = ledger_debit
        profit = credits - debits

        # --- Update Labels ---
        self.lbl_sales.setText(f"Sales (month): ₹{net_sales:.2f}")
        self.lbl_sales_sub.setText(f"Total bills: {bills_count}")

        self.lbl_profit.setText(f"Profit: ₹{profit:.2f}")
        self.lbl_profit_sub.setText(f"Credits: ₹{credits:.2f}   Debits: ₹{debits:.2f}")

        # =========================================================
        # ✅ FIXED: Top Selling Products (NO multiplication bug)
        # =========================================================
        since = (now - datetime.timedelta(days=90)).strftime("%Y-%m-%d")

        rows = run_query(
            """
            SELECT
                p.name,
                IFNULL(s.sold_qty, 0) - IFNULL(r.return_qty, 0) AS net_sold
            FROM products p
            LEFT JOIN (
                SELECT
                    bi.product_id,
                    SUM(bi.qty) AS sold_qty
                FROM bill_items bi
                JOIN bills b ON b.bill_id = bi.bill_id
                WHERE b.date >= ?
                GROUP BY bi.product_id
            ) s ON s.product_id = p.product_id
            LEFT JOIN (
                SELECT
                    ri.product_id,
                    SUM(ri.qty) AS return_qty
                FROM return_items ri
                JOIN returns r ON r.return_id = ri.return_id
                WHERE r.date >= ?
                GROUP BY ri.product_id
            ) r ON r.product_id = p.product_id
            WHERE p.active = 1
              AND (IFNULL(s.sold_qty, 0) - IFNULL(r.return_qty, 0)) > 0
            ORDER BY net_sold DESC
            LIMIT 5
            """,
            (since, since),
            fetch=True
        ) or []

        top_text = ", ".join([f"{name} ({int(qty)})" for name, qty in rows]) if rows else "-"
        self.lbl_top.setText(f"Top sold: {top_text}")

        # --- Low Stock Items ---
        lows = run_query(
            "SELECT name, stock FROM products WHERE active=1 AND stock <= ? ORDER BY stock ASC",
            (5,), fetch=True
        ) or []

        self.low_table.setRowCount(0)
        for name, stock in lows:
            rowpos = self.low_table.rowCount()
            self.low_table.insertRow(rowpos)
            self.low_table.setItem(rowpos, 0, QtWidgets.QTableWidgetItem(str(name)))
            self.low_table.setItem(rowpos, 1, QtWidgets.QTableWidgetItem(str(stock)))

    def process_recurring_entries(self):
        """Check for due recurring transactions and post them automatically."""
        today = datetime.date.today()
        rows = run_query("""
            SELECT id, name, type, amount, next_run, frequency 
            FROM recurring_entries 
            WHERE active=1
        """, fetch=True) or []

        for rid, name, typ, amt, next_run, freq in rows:
            try:
                due = datetime.date.fromisoformat(next_run)
            except Exception:
                continue

            if due <= today:
                # --- Post it to ledger ---
                run_query("""
                    INSERT INTO ledger (date, type, amount, note, entry_kind, status)
                    VALUES (?,?,?,?,?,?)
                """, (today.isoformat(), typ, amt, f"Recurring: {name}", "recurring", "closed"))

                # --- Calculate next date (monthly for now) ---
                next_month = (due.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
                run_query("UPDATE recurring_entries SET next_run=? WHERE id=?", (next_month.isoformat(), rid))


    # --------------------- Products ---------------------
    def _build_products(self):
        w = self.page_products
        layout = QtWidgets.QVBoxLayout(w)

        # ---------- Header ----------
        header = QtWidgets.QHBoxLayout()
        header.addWidget(QtWidgets.QLabel("Products / Inventory"))
        header.addStretch()

        btn_add = QtWidgets.QPushButton("Add Product")
        btn_add.clicked.connect(self.add_product_dialog)
        header.addWidget(btn_add)

        btn_import = QtWidgets.QPushButton("Import CSV")
        btn_import.clicked.connect(self.import_products_csv)
        header.addWidget(btn_import)

        btn_restock = QtWidgets.QPushButton("Restock")
        btn_restock.clicked.connect(self.restock_dialog)
        header.addWidget(btn_restock)

        btn_delete = QtWidgets.QPushButton("Delete Product")
        btn_delete.clicked.connect(self.delete_selected_product)
        header.addWidget(btn_delete)

        btn_refresh = QtWidgets.QPushButton("Refresh")
        btn_refresh.clicked.connect(self.refresh_products)
        header.addWidget(btn_refresh)

        layout.addLayout(header)

        # ---------- Table ----------
        self.products_table = QtWidgets.QTableWidget(0, 7)
        self.products_table.setColumnCount(7)
        self.products_table.setHorizontalHeaderLabels(
            ["ID", "Name", "Unit Type", "Category", "Cost", "Sell", "Stock"]
        )
        self.products_table.horizontalHeader().setStretchLastSection(True)
        self.products_table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.products_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.products_table.doubleClicked.connect(self.edit_product_from_table)

        layout.addWidget(self.products_table)
        self.refresh_products()

    def show_products(self):
        if not self.require_login():
            return
        self.stack.setCurrentWidget(self.page_products)
        self.refresh_products()

    def show_customers(self):
        if not self.require_login():
            return
        self.stack.setCurrentWidget(self.page_customers)

    def refresh_products(self):
        # 🔹 ONLY ACTIVE PRODUCTS (deleted ones disappear)
        rows = run_query("""
            SELECT
                product_id,
                name,
                unit_type,
                category,
                cost_price,
                sell_price,
                stock
            FROM products
            WHERE active=1
            ORDER BY name
        """, fetch=True) or []

        self.products_table.setRowCount(0)

        for r in rows:
            rowpos = self.products_table.rowCount()
            self.products_table.insertRow(rowpos)
            for col, val in enumerate(r):
                self.products_table.setItem(rowpos, col, QtWidgets.QTableWidgetItem(str(val)))

    def add_product_dialog(self):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Add Product")
        layout = QtWidgets.QFormLayout(dlg)
        name = QtWidgets.QLineEdit()
        unit = QtWidgets.QComboBox()
        units = run_query("SELECT name FROM unit_types ORDER BY name", fetch=True) or []
        unit.addItems([u[0] for u in units])
        category = QtWidgets.QComboBox()
        cats = run_query("SELECT name FROM categories ORDER BY name", fetch=True) or []
        category.addItems([c[0] for c in cats])
        cost = QtWidgets.QLineEdit()
        sell = QtWidgets.QLineEdit()
        stock = QtWidgets.QSpinBox()
        stock.setMaximum(1_000_000)
        layout.addRow("Name:", name)
        layout.addRow("Unit Type:", unit)
        layout.addRow("Category:", category)
        layout.addRow("Cost Price:", cost)
        layout.addRow("Sell Price:", sell)
        layout.addRow("Stock:", stock)
        btns = QtWidgets.QHBoxLayout()
        ok = QtWidgets.QPushButton("Save")
        cancel = QtWidgets.QPushButton("Cancel")
        ok.clicked.connect(dlg.accept)
        cancel.clicked.connect(dlg.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        layout.addRow(btns)

        if dlg.exec():
            try:
                prod_name = name.text().strip()
                unit_type = unit.currentText().strip()
                cat = category.currentText().strip()
                cp = float(cost.text() or 0)
                sp = float(sell.text() or 0)
                st = int(stock.value())

                existing = run_query(
                    """
                    SELECT product_id, stock 
                    FROM products 
                    WHERE name=? AND unit_type=? AND category=? 
                    AND cost_price=? AND sell_price=?
                    """,
                    (prod_name, unit_type, cat, cp, sp),
                    fetch=True
                )

                if existing:
                    pid = existing[0][0]
                    old_stock = existing[0][1]
                    new_stock = old_stock + st
                    run_query("UPDATE products SET stock=? WHERE product_id=?", (new_stock, pid))
                    QtWidgets.QMessageBox.information(self, "Product", f"Existing product found. Stock updated to {new_stock}.")
                else:
                    run_query(
                        "INSERT INTO products (name,unit_type,category,cost_price,sell_price,stock) VALUES (?,?,?,?,?,?)",
                        (prod_name, unit_type, cat, cp, sp, st)
                    )
                    QtWidgets.QMessageBox.information(self, "Product", "New product added.")
                self.refresh_products()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", str(e))

    def edit_product_from_table(self, index):
        row = index.row()
        pid = int(self.products_table.item(row, 0).text())

        data = run_query(
            "SELECT product_id,name,unit_type,category,cost_price,sell_price,stock FROM products WHERE product_id=?",
            (pid,), fetch=True
        )

        if not data:
            return
        r = data[0]
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Edit Product")
        layout = QtWidgets.QFormLayout(dlg)
        name = QtWidgets.QLineEdit(r[1])
        unit = QtWidgets.QComboBox()
        units = run_query("SELECT name FROM unit_types ORDER BY name", fetch=True) or []
        unit.addItems([u[0] for u in units])
        idx = unit.findText(r[2])
        if idx >= 0:
            unit.setCurrentIndex(idx)
        category = QtWidgets.QComboBox()
        cats = run_query("SELECT name FROM categories ORDER BY name", fetch=True) or []
        category.addItems([c[0] for c in cats])
        cat_idx = category.findText(r[3])
        if cat_idx >= 0:
            category.setCurrentIndex(cat_idx)
        cost = QtWidgets.QLineEdit(str(r[4]))
        sell = QtWidgets.QLineEdit(str(r[5]))
        stock = QtWidgets.QSpinBox()
        stock.setMaximum(1_000_000)
        stock.setValue(int(r[6]))
        layout.addRow("Name:", name)
        layout.addRow("Unit Type:", unit)
        layout.addRow("Category:", category)
        layout.addRow("Cost Price:", cost)
        layout.addRow("Sell Price:", sell)
        layout.addRow("Stock:", stock)

        btns = QtWidgets.QHBoxLayout()
        ok = QtWidgets.QPushButton("Save")
        delete = QtWidgets.QPushButton("Delete")
        cancel = QtWidgets.QPushButton("Cancel")
        ok.clicked.connect(dlg.accept)
        cancel.clicked.connect(dlg.reject)
        delete.clicked.connect(lambda: (self._delete_product_confirm(pid, dlg)))
        btns.addWidget(ok)
        btns.addWidget(delete)
        btns.addWidget(cancel)
        layout.addRow(btns)

        if dlg.exec():
            try:
                run_query(
                    "UPDATE products SET name=?,unit_type=?,category=?,cost_price=?,sell_price=?,stock=? WHERE product_id=?",
                    (
                        name.text().strip(),
                        unit.currentText(),
                        category.currentText(),
                        float(cost.text() or 0),
                        float(sell.text() or 0),
                        int(stock.value()),
                        pid
                    )
                )
                self.refresh_products()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", str(e))

    def delete_selected_product(self):
        row = self.products_table.currentRow()
        if row < 0:
            QtWidgets.QMessageBox.warning(self, "Delete Product", "Select a product first.")
            return

        pid = int(self.products_table.item(row, 0).text())
        name = self.products_table.item(row, 1).text()

        used = run_query("""
            SELECT 1 FROM bill_items WHERE product_id=?
            UNION
            SELECT 1 FROM return_items WHERE product_id=?
            LIMIT 1
        """, (pid, pid), fetch=True)

        if used:
            confirm = QtWidgets.QMessageBox.question(
                self,
                "Disable Product",
                f"'{name}' was used in bills/returns.\n\n"
                "It will be removed from the product list and billing,\n"
                "but kept for reports.\n\n"
                "Delete this product?",
                QtWidgets.QMessageBox.StandardButton.Yes |
                QtWidgets.QMessageBox.StandardButton.No
            )

            if confirm == QtWidgets.QMessageBox.StandardButton.Yes:
                run_query("UPDATE products SET active=0 WHERE product_id=?", (pid,))
        else:
            confirm = QtWidgets.QMessageBox.question(
                self,
                "Delete Product",
                f"Delete '{name}' permanently?",
                QtWidgets.QMessageBox.StandardButton.Yes |
                QtWidgets.QMessageBox.StandardButton.No
            )

            if confirm == QtWidgets.QMessageBox.StandardButton.Yes:
                run_query("DELETE FROM products WHERE product_id=?", (pid,))

        self.refresh_products()

    def import_products_csv(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Select CSV", "", "CSV files (*.csv)")
        if not path:
            return
        try:
            with open(path, newline='', encoding='utf8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        unitval = row.get('unit') or row.get('unit_type') or row.get('Unit') or row.get('Unit Type') or ''
                        prod_name = row.get('name') or row.get('Name') or ''
                        cat = row.get('category') or row.get('Category') or ''
                        cp = float(row.get('cost_price') or row.get('Cost Price') or 0)
                        sp = float(row.get('sell_price') or row.get('Sell Price') or 0)
                        st = int(row.get('stock') or row.get('Stock') or 0)

                        existing = run_query(
                            "SELECT product_id, stock FROM products WHERE name=? AND unit_type=? AND category=? AND cost_price=? AND sell_price=?",
                            (prod_name, unitval, cat, cp, sp),
                            fetch=True
                        )

                        if existing:
                            pid = existing[0][0]
                            old_stock = existing[0][1]
                            new_stock = old_stock + st
                            run_query("UPDATE products SET stock=? WHERE product_id=?", (new_stock, pid))
                        else:
                            run_query('INSERT OR IGNORE INTO products (name,unit_type,category,cost_price,sell_price,stock) VALUES (?,?,?,?,?,?)',
                                      (prod_name, unitval, cat, cp, sp, st))
                    except Exception:
                        pass
            QtWidgets.QMessageBox.information(self, "Import", "Import finished")
            self.refresh_products()
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))

    # --------------------- Restock ---------------------
    def restock_dialog(self):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Restock Inventory")
        layout = QtWidgets.QVBoxLayout(dlg)
        combo = QtWidgets.QComboBox()
        products = run_query("SELECT product_id,name,unit_type,stock FROM products ORDER BY name", fetch=True) or []
        for p in products:
            pid, name, unit, stock = p
            display = f"{pid} — {name} ({unit})"
            combo.addItem(display, userData=(pid, stock))
        layout.addWidget(QtWidgets.QLabel("Select product:"))
        layout.addWidget(combo)
        current_label = QtWidgets.QLabel("Current Stock: -")
        layout.addWidget(current_label)
        qty_spin = QtWidgets.QSpinBox()
        qty_spin.setMinimum(1)
        qty_spin.setMaximum(1000000)
        qty_spin.setValue(1)
        layout.addWidget(QtWidgets.QLabel("Quantity to add:"))
        layout.addWidget(qty_spin)

        def on_selection_change(index):
            data = combo.itemData(index)
            if data:
                pid, stock = data
                current_label.setText(f"Current Stock: {stock}")
            else:
                current_label.setText("Current Stock: -")

        combo.currentIndexChanged.connect(on_selection_change)
        if combo.count() > 0:
            combo.setCurrentIndex(0)
            on_selection_change(0)

        btn_h = QtWidgets.QHBoxLayout()
        btn_ok = QtWidgets.QPushButton("Add Stock")
        btn_cancel = QtWidgets.QPushButton("Cancel")
        btn_h.addWidget(btn_ok)
        btn_h.addWidget(btn_cancel)
        layout.addLayout(btn_h)

        def do_add():
            idx = combo.currentIndex()
            if idx < 0:
                QtWidgets.QMessageBox.warning(self, "Restock", "No product selected")
                return
            data = combo.itemData(idx)
            pid, stock = data
            add_qty = int(qty_spin.value())
            try:
                run_query("UPDATE products SET stock = stock + ? WHERE product_id = ?", (add_qty, pid))
                QtWidgets.QMessageBox.information(self, "Restock", f"Added {add_qty} to product ID {pid}.")
                dlg.accept()
                self.refresh_products()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", str(e))

        btn_ok.clicked.connect(do_add)
        btn_cancel.clicked.connect(lambda: dlg.reject())
        dlg.exec()

    # --------------------- Customers / Staff / Presets (placeholders) ---------------------
    def _build_customers(self):
        w = self.page_customers
        layout = QtWidgets.QVBoxLayout(w)

        # --- Header ---
        header = QtWidgets.QHBoxLayout()
        lbl = QtWidgets.QLabel("Customer Manager")
        lbl.setStyleSheet("font-size:14pt; font-weight:700;")
        header.addWidget(lbl)
        header.addStretch()

        btn_add = QtWidgets.QPushButton("Add")
        btn_edit = QtWidgets.QPushButton("Edit")
        btn_delete = QtWidgets.QPushButton("Delete")
        btn_refresh = QtWidgets.QPushButton("Refresh")

        header.addWidget(btn_add)
        header.addWidget(btn_edit)
        header.addWidget(btn_delete)
        header.addWidget(btn_refresh)
        layout.addLayout(header)

        # --- Table ---
        self.customer_table = QtWidgets.QTableWidget(0, 7)
        self.customer_table.setHorizontalHeaderLabels([
            "ID", "Name", "Phone", "Email", "Address", "Total Spent (₹)", "Last Purchase"
        ])
        self.customer_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.customer_table)

        # --- Summary box below table ---
        self.customer_summary = QtWidgets.QLabel("Select a customer to see purchase summary.")
        self.customer_summary.setStyleSheet("font-size:11pt; margin-top:8px;")
        layout.addWidget(self.customer_summary)

        # --- Connections ---
        btn_add.clicked.connect(self.add_customer_dialog)
        btn_edit.clicked.connect(self.edit_customer_dialog)
        btn_delete.clicked.connect(self.delete_customer)
        btn_refresh.clicked.connect(self.refresh_customers)
        self.customer_table.itemSelectionChanged.connect(self.show_customer_summary)

        self.refresh_customers()

    def refresh_customers(self):
        q = """
        SELECT customer_id, name, phone, email, address,
               ROUND(total_spent,2), IFNULL(last_purchase_at,'-')
        FROM customers ORDER BY name
        """
        rows = run_query(q, fetch=True) or []
        self.customer_table.setRowCount(0)
        for r in rows:
            row = self.customer_table.rowCount()
            self.customer_table.insertRow(row)
            for col, val in enumerate(r):
                self.customer_table.setItem(row, col, QtWidgets.QTableWidgetItem(str(val or "")))

    def show_customer_summary(self):
        row = self.customer_table.currentRow()
        if row < 0:
            self.customer_summary.setText("Select a customer to see purchase summary.")
            return
        cid = int(self.customer_table.item(row, 0).text())
        name = self.customer_table.item(row, 1).text()
        phone = self.customer_table.item(row, 2).text()

        total_row = run_query("SELECT IFNULL(SUM(total),0) FROM bills WHERE customer_phone=?", (phone,), fetch=True)
        total_spent = float(total_row[0][0]) if total_row else 0.0

        last_row = run_query("SELECT MAX(date) FROM bills WHERE customer_phone=?", (phone,), fetch=True)
        last_purchase = last_row[0][0] if last_row and last_row[0][0] else "-"

        self.customer_summary.setText(
            f"<b>{name}</b> ({phone})<br>"
            f"💰 Total spent: ₹{total_spent:.2f}<br>"
            f"🧾 Last purchase: {last_purchase}"
        )

    def add_customer_dialog(self):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Add Customer")
        form = QtWidgets.QFormLayout(dlg)
        name = QtWidgets.QLineEdit();
        phone = QtWidgets.QLineEdit()
        email = QtWidgets.QLineEdit();
        addr = QtWidgets.QPlainTextEdit()
        form.addRow("Name:", name)
        form.addRow("Phone:", phone)
        form.addRow("Email:", email)
        form.addRow("Address:", addr)
        btn = QtWidgets.QPushButton("Save");
        btn.clicked.connect(dlg.accept)
        form.addRow(btn)
        if dlg.exec():
            run_query("INSERT INTO customers (name, phone, email, address, created_at) VALUES (?,?,?,?,DATE('now'))",
                      (name.text(), phone.text(), email.text(), addr.toPlainText()))
            self.refresh_customers()

    def edit_customer_dialog(self):
        row = self.customer_table.currentRow()
        if row < 0:
            QtWidgets.QMessageBox.warning(self, "Select", "Select a customer first.")
            return
        cid = int(self.customer_table.item(row, 0).text())
        data = run_query("SELECT name, phone, email, address FROM customers WHERE customer_id=?", (cid,), fetch=True)
        if not data: return
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Edit Customer")
        form = QtWidgets.QFormLayout(dlg)
        name = QtWidgets.QLineEdit(data[0][0]);
        phone = QtWidgets.QLineEdit(data[0][1])
        email = QtWidgets.QLineEdit(data[0][2]);
        addr = QtWidgets.QPlainTextEdit(data[0][3])
        form.addRow("Name:", name)
        form.addRow("Phone:", phone)
        form.addRow("Email:", email)
        form.addRow("Address:", addr)
        btn = QtWidgets.QPushButton("Update");
        btn.clicked.connect(dlg.accept)
        form.addRow(btn)
        if dlg.exec():
            run_query("UPDATE customers SET name=?, phone=?, email=?, address=? WHERE customer_id=?",
                      (name.text(), phone.text(), email.text(), addr.toPlainText(), cid))
            self.refresh_customers()

    def delete_customer(self):
        row = self.customer_table.currentRow()
        if row < 0: return
        cid = int(self.customer_table.item(row, 0).text())
        if QtWidgets.QMessageBox.question(self, "Delete",
                                          "Delete this customer?") == QtWidgets.QMessageBox.StandardButton.Yes:
            run_query("DELETE FROM customers WHERE customer_id=?", (cid,))
            self.refresh_customers()

    def _build_staff(self):
        w = self.page_staff
        layout = QtWidgets.QVBoxLayout(w)
        lbl = QtWidgets.QLabel("Staff Management")
        lbl.setStyleSheet("font-size:14pt; font-weight:700;")
        layout.addWidget(lbl)

        self.staff_table = QtWidgets.QTableWidget(0, 4)
        self.staff_table.setHorizontalHeaderLabels(["ID", "Name", "Username", "Role"])
        self.staff_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.staff_table)

        btn_h = QtWidgets.QHBoxLayout()
        btn_add = QtWidgets.QPushButton("Add Staff")
        btn_reset = QtWidgets.QPushButton("Reset Password")
        btn_refresh = QtWidgets.QPushButton("Refresh")
        btn_h.addWidget(btn_add);
        btn_h.addWidget(btn_reset);
        btn_h.addWidget(btn_refresh)
        layout.addLayout(btn_h)

        btn_add.clicked.connect(self.add_staff_dialog)
        btn_reset.clicked.connect(self.reset_staff_password)
        btn_refresh.clicked.connect(self.refresh_staff)
        self.refresh_staff()

    def refresh_staff(self):
        rows = run_query("SELECT user_id, full_name, username, role FROM users WHERE username!='admin'",
                         fetch=True) or []
        self.staff_table.setRowCount(0)
        for r in rows:
            row = self.staff_table.rowCount()
            self.staff_table.insertRow(row)
            for col, val in enumerate(r):
                self.staff_table.setItem(row, col, QtWidgets.QTableWidgetItem(str(val or "")))

    def add_staff_dialog(self):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Add Staff")
        form = QtWidgets.QFormLayout(dlg)
        name = QtWidgets.QLineEdit();
        uname = QtWidgets.QLineEdit()
        pwd = QtWidgets.QLineEdit();
        pwd.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        role = QtWidgets.QComboBox();
        role.addItems(["staff", "manager"])
        form.addRow("Full Name:", name)
        form.addRow("Username:", uname)
        form.addRow("Password:", pwd)
        form.addRow("Role:", role)
        btn = QtWidgets.QPushButton("Save");
        btn.clicked.connect(dlg.accept)
        form.addRow(btn)
        if dlg.exec():
            run_query("INSERT INTO users (username,password,full_name,role) VALUES (?,?,?,?)",
                      (uname.text(), pwd.text(), name.text(), role.currentText()))
            self.refresh_staff()

    def reset_staff_password(self):
        row = self.staff_table.currentRow()
        if row < 0: return
        uid = int(self.staff_table.item(row, 0).text())
        run_query("UPDATE users SET password='1234' WHERE user_id=?", (uid,))
        QtWidgets.QMessageBox.information(self, "Staff", "Password reset to 1234.")

        # ------------------- Presets (Units & Categories) -------------------

    def _build_presets(self):
        w = self.page_presets
        layout = QtWidgets.QVBoxLayout(w)

        title = QtWidgets.QLabel("Manage Presets (Units & Categories)")
        title.setStyleSheet("font-size:14pt; font-weight:600; margin-bottom:10px;")
        layout.addWidget(title)

        # -------------------- Unit Types --------------------
        box_units = QtWidgets.QGroupBox("Unit Types")
        u_layout = QtWidgets.QVBoxLayout(box_units)

        self.units_table = QtWidgets.QTableWidget(0, 2)
        self.units_table.setHorizontalHeaderLabels(["ID", "Unit"])
        self.units_table.horizontalHeader().setStretchLastSection(True)
        self.units_table.doubleClicked.connect(self.edit_unit_from_table)
        u_layout.addWidget(self.units_table)

        u_btns = QtWidgets.QHBoxLayout()

        btn_add_unit = QtWidgets.QPushButton("Add Unit")
        btn_add_unit.clicked.connect(self.add_unit_dialog)

        btn_delete_unit = QtWidgets.QPushButton("Delete Unit")
        btn_delete_unit.clicked.connect(self.delete_unit)

        btn_refresh_unit = QtWidgets.QPushButton("Refresh Units")
        btn_refresh_unit.clicked.connect(self.refresh_units)

        u_btns.addWidget(btn_add_unit)
        u_btns.addWidget(btn_delete_unit)
        u_btns.addWidget(btn_refresh_unit)

        u_layout.addLayout(u_btns)
        layout.addWidget(box_units)

        # -------------------- Categories --------------------
        box_cat = QtWidgets.QGroupBox("Categories")
        c_layout = QtWidgets.QVBoxLayout(box_cat)

        self.cat_table = QtWidgets.QTableWidget(0, 2)
        self.cat_table.setHorizontalHeaderLabels(["ID", "Category"])
        self.cat_table.horizontalHeader().setStretchLastSection(True)
        self.cat_table.doubleClicked.connect(self.edit_category_from_table)
        c_layout.addWidget(self.cat_table)

        c_btns = QtWidgets.QHBoxLayout()

        btn_add_cat = QtWidgets.QPushButton("Add Category")
        btn_add_cat.clicked.connect(self.add_category_dialog)

        btn_delete_cat = QtWidgets.QPushButton("Delete Category")
        btn_delete_cat.clicked.connect(self.delete_category)

        btn_refresh_cat = QtWidgets.QPushButton("Refresh Categories")
        btn_refresh_cat.clicked.connect(self.refresh_categories)

        c_btns.addWidget(btn_add_cat)
        c_btns.addWidget(btn_delete_cat)
        c_btns.addWidget(btn_refresh_cat)

        c_layout.addLayout(c_btns)
        layout.addWidget(box_cat)

        self.refresh_units()
        self.refresh_categories()

    def delete_unit(self):
        row = self.units_table.currentRow()
        if row < 0:
            QtWidgets.QMessageBox.warning(self, "Delete Unit", "Select a unit first.")
            return

        uid = int(self.units_table.item(row, 0).text())
        name = self.units_table.item(row, 1).text()

        if QtWidgets.QMessageBox.question(
                self,
                "Confirm Delete",
                f"Delete unit '{name}'?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
        ) == QtWidgets.QMessageBox.StandardButton.Yes:
            run_query("DELETE FROM unit_types WHERE unit_id=?", (uid,))
            self.refresh_units()

    def delete_category(self):
        row = self.cat_table.currentRow()
        if row < 0:
            QtWidgets.QMessageBox.warning(self, "Delete Category", "Select a category first.")
            return

        cid = int(self.cat_table.item(row, 0).text())
        name = self.cat_table.item(row, 1).text()

        if QtWidgets.QMessageBox.question(
                self,
                "Confirm Delete",
                f"Delete category '{name}'?",
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
        ) == QtWidgets.QMessageBox.StandardButton.Yes:
            run_query("DELETE FROM categories WHERE category_id=?", (cid,))
            self.refresh_categories()

    def show_presets(self):
        self.stack.setCurrentWidget(self.page_presets)
        self.refresh_units()
        self.refresh_categories()

    def refresh_units(self):
        rows = run_query("SELECT unit_id, name FROM unit_types ORDER BY name", fetch=True) or []
        self.units_table.setRowCount(0)
        for r in rows:
            row = self.units_table.rowCount()
            self.units_table.insertRow(row)
            self.units_table.setItem(row, 0, QtWidgets.QTableWidgetItem(str(r[0])))
            self.units_table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(r[1])))

    def refresh_categories(self):
        rows = run_query("SELECT category_id, name FROM categories ORDER BY name", fetch=True) or []
        self.cat_table.setRowCount(0)
        for r in rows:
            row = self.cat_table.rowCount()
            self.cat_table.insertRow(row)
            self.cat_table.setItem(row, 0, QtWidgets.QTableWidgetItem(str(r[0])))
            self.cat_table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(r[1])))

    def add_category_dialog(self):
        text, ok = QtWidgets.QInputDialog.getText(self, "Add Category", "Category name:")
        if ok and text.strip():
            try:
                run_query("INSERT INTO categories (name) VALUES (?)", (text.strip(),))
                self.refresh_categories()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", str(e))

    def edit_category_from_table(self, index):
        row = index.row()
        cid = int(self.cat_table.item(row, 0).text())
        current = self.cat_table.item(row, 1).text()
        text, ok = QtWidgets.QInputDialog.getText(self, "Edit Category", "Category name:", text=current)
        if ok and text.strip():
            try:
                run_query("UPDATE categories SET name=? WHERE category_id=?", (text.strip(), cid))
                self.refresh_categories()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "Error", str(e))

    def add_unit_dialog(self):
        text, ok = QtWidgets.QInputDialog.getText(self, 'Add Unit Type', 'Unit name:')
        if ok and text.strip():
            try:
                run_query('INSERT INTO unit_types (name) VALUES (?)', (text.strip(),))
                self.refresh_units()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, 'Error', str(e))

    def edit_unit_from_table(self, index):
        row = index.row()
        uid = int(self.units_table.item(row, 0).text())
        current = self.units_table.item(row, 1).text()
        text, ok = QtWidgets.QInputDialog.getText(self, 'Edit Unit Type', 'Unit name:', text=current)
        if ok and text.strip():
            try:
                run_query('UPDATE unit_types SET name=? WHERE unit_id=?', (text.strip(), uid))
                self.refresh_units()
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, 'Error', str(e))

    # --------------------- Billing ---------------------
    def _build_billing(self):
        w = self.page_billing
        layout = QtWidgets.QVBoxLayout(w)
        header = QtWidgets.QHBoxLayout()
        header.addWidget(QtWidgets.QLabel("Create Bill"))
        header.addStretch()
        btn_refresh = QtWidgets.QPushButton("Refresh Products")
        btn_refresh.clicked.connect(self.search_products)
        header.addWidget(btn_refresh)
        layout.addLayout(header)

        top = QtWidgets.QHBoxLayout()
        self.cust_name = QtWidgets.QLineEdit()
        self.cust_name.setPlaceholderText("Customer Name")
        self.cust_phone = QtWidgets.QLineEdit()
        self.cust_phone.setPlaceholderText("Phone")
        self.pmode = QtWidgets.QComboBox()
        self.pmode.addItems(["Cash", "Card", "UPI", "Credit"])
        top.addWidget(self.cust_name)
        top.addWidget(self.cust_phone)
        top.addWidget(self.pmode)
        layout.addLayout(top)

        main = QtWidgets.QHBoxLayout()

        # Left - Search
        left = QtWidgets.QVBoxLayout()
        left.addWidget(QtWidgets.QLabel("Search Product:"))
        self.bill_search = QtWidgets.QLineEdit()
        self.bill_search.setPlaceholderText("Type product name...")
        self.bill_search.textChanged.connect(self.search_products)
        left.addWidget(self.bill_search)
        self.bill_search_list = QtWidgets.QListWidget()
        self.bill_search_list.itemClicked.connect(self.select_product_from_search)
        left.addWidget(self.bill_search_list)
        main.addLayout(left, 2)

        # Right - Cart Table + Total
        right = QtWidgets.QVBoxLayout()
        right.addWidget(QtWidgets.QLabel("Cart"))

        self.cart_table = QtWidgets.QTableWidget(0, 4)
        self.cart_table.setHorizontalHeaderLabels(["Product", "Units", "SKU", "Price"])
        self.cart_table.horizontalHeader().setStretchLastSection(True)
        self.cart_table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.cart_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.cart_table.setColumnWidth(0, 180)
        self.cart_table.setColumnWidth(1, 60)
        self.cart_table.setColumnWidth(2, 70)
        self.cart_table.doubleClicked.connect(self.edit_cart_item)
        right.addWidget(self.cart_table, 1)

        # Running Total
        self.cart_total_lbl = QtWidgets.QLabel("Total: ₹0.00")
        self.cart_total_lbl.setStyleSheet("font-size: 13pt; font-weight: 700; padding: 6px;")
        right.addWidget(self.cart_total_lbl)

        cart_buttons = QtWidgets.QHBoxLayout()
        btn_clear = QtWidgets.QPushButton("Clear Cart")
        btn_clear.clicked.connect(self.clear_cart)
        btn_remove = QtWidgets.QPushButton("Remove")
        btn_remove.clicked.connect(self.remove_cart_item)
        btn_finalize = QtWidgets.QPushButton("Finalize Bill")
        btn_finalize.clicked.connect(self.finalize_bill)

        cart_buttons.addWidget(btn_clear)
        cart_buttons.addWidget(btn_remove)
        cart_buttons.addWidget(btn_finalize)



        btn_save_basket = QtWidgets.QPushButton("Save Basket (24h)")
        btn_save_basket.clicked.connect(self.save_current_basket)
        btn_load_basket = QtWidgets.QPushButton("Load Basket")
        btn_load_basket.clicked.connect(self.load_basket_dialog)
        btn_return = QtWidgets.QPushButton("Return / Exchange")
        btn_return.clicked.connect(self.open_return_dialog)

        cart_buttons.addWidget(btn_save_basket)
        cart_buttons.addWidget(btn_load_basket)
        cart_buttons.addWidget(btn_return)
        right.addLayout(cart_buttons)

        self.cart_items = []
        main.addLayout(right, 1)
        layout.addLayout(main)

    def show_billing(self):
        if not self.require_login():
            return
        self.stack.setCurrentWidget(self.page_billing)

    def search_products(self):
        text = self.bill_search.text().strip().lower()
        self.bill_search_list.clear()

        if len(text) == 0:
            return

        rows = run_query(
            """
            SELECT product_id, name, unit_type, sell_price
            FROM products
            WHERE active=1
              AND LOWER(name) LIKE ?
            """,
            (f"%{text}%",),
            fetch=True
        ) or []

        for pid, name, unit, sell in rows:
            display = f"{pid} — {name} — ₹{sell:.2f} ({unit})"
            item = QtWidgets.QListWidgetItem(display)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, pid)
            self.bill_search_list.addItem(item)

    def select_product_from_search(self, item):
        pid = item.data(QtCore.Qt.ItemDataRole.UserRole)
        r = run_query(
            "SELECT name, sell_price, stock, unit_type FROM products WHERE product_id=?",
            (pid,), fetch=True
        )
        if not r:
            return
        name, sell, stock, unit = r[0]
        dlg = InputNumberDialog(self, "Quantity", f"Enter quantity for {name}", default=1, minimum=1)
        if dlg.exec():
            qty = dlg.value()
            if stock is not None and isinstance(stock, int) and qty > stock:
                resp = QtWidgets.QMessageBox.question(self, "Stock", f"Only {stock} in stock. Add anyway?")
                if resp != QtWidgets.QMessageBox.StandardButton.Yes:
                    return

            line_total = qty * float(sell)

            self.cart_items.append({
                "product_id": pid,
                "name": name,
                "qty": qty,
                "price": float(sell),
                "unit": unit or ""
            })

            row = self.cart_table.rowCount()
            self.cart_table.insertRow(row)
            self.cart_table.setItem(row, 0, QtWidgets.QTableWidgetItem(name))
            self.cart_table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(qty)))
            self.cart_table.setItem(row, 2, QtWidgets.QTableWidgetItem(str(unit or "")))
            self.cart_table.setItem(row, 3, QtWidgets.QTableWidgetItem(f"₹{line_total:.2f}"))

            self.update_cart_total()

    def remove_cart_item(self):
        row = self.cart_table.currentRow()
        if row >= 0:
            self.cart_table.removeRow(row)
            del self.cart_items[row]
            self.update_cart_total()

    def edit_cart_item(self):
        row = self.cart_table.currentRow()
        if row < 0:
            QtWidgets.QMessageBox.warning(self, "Edit", "Select a product in the cart first.")
            return

        item = self.cart_items[row]
        name = item["name"]
        current_qty = item["qty"]

        dlg = InputNumberDialog(
            self,
            title="Edit Quantity",
            label=f"Change quantity for: {name}",
            default=current_qty,
            minimum=1
        )

        if dlg.exec():
            new_qty = dlg.value()
            item["qty"] = new_qty

            line_total = new_qty * item["price"]
            self.cart_table.setItem(row, 1, QtWidgets.QTableWidgetItem(str(new_qty)))
            self.cart_table.setItem(row, 3, QtWidgets.QTableWidgetItem(f"₹{line_total:.2f}"))

            self.update_cart_total()

    def clear_cart(self):
        if not self.cart_items:
            QtWidgets.QMessageBox.information(self, "Cart", "Cart is already empty.")
            return

        reply = QtWidgets.QMessageBox.question(
            self,
            "Clear Cart",
            "Are you sure you want to clear the entire cart?",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
        )

        if reply == QtWidgets.QMessageBox.StandardButton.Yes:
            self.cart_items = []
            self.cart_table.setRowCount(0)
            self.update_cart_total()

    def update_cart_total(self):
        total = sum(item["qty"] * item["price"] for item in self.cart_items)
        self.cart_total_lbl.setText(f"Total: ₹{total:.2f}")

    # --- Saved baskets / returns minimal stubs (keep buttons functional without crash) ---
    def save_current_basket(self):
        """Save the current cart into a basket (24h validity) — fixed ID linkage."""
        if not self.cart_items:
            QtWidgets.QMessageBox.warning(self, "Basket", "Cart is empty")
            return

        cust_name = self.cust_name.text().strip()
        cust_phone = self.cust_phone.text().strip()
        now = datetime.datetime.now()
        expires = now + datetime.timedelta(hours=24)

        try:
            # --- Use ONE connection so last_insert_rowid() works ---
            conn = sqlite3.connect(DB_FILE)
            cur = conn.cursor()

            cur.execute("""
                INSERT INTO saved_baskets (customer_name, customer_phone, created_at, expires_at)
                VALUES (?,?,?,?)
            """, (cust_name, cust_phone,
                  now.strftime("%Y-%m-%d %H:%M:%S"),
                  expires.strftime("%Y-%m-%d %H:%M:%S")))

            basket_id = cur.lastrowid  # ✅ correct basket ID in same connection

            for it in self.cart_items:
                cur.execute("""
                    INSERT INTO saved_basket_items (basket_id, product_id, qty, price)
                    VALUES (?,?,?,?)
                """, (basket_id, it["product_id"], it["qty"], it["price"]))

            conn.commit()
            conn.close()

            QtWidgets.QMessageBox.information(
                self, "Basket",
                f"Basket saved (ID {basket_id}). Valid for 24 hours."
            )

        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))

    def load_basket_dialog(self):
        """Load a previously saved basket into the cart."""
        self.purge_expired_baskets()

        rows = run_query("""
            SELECT basket_id, customer_name, customer_phone, created_at, expires_at
            FROM saved_baskets ORDER BY basket_id DESC
        """, fetch=True) or []

        if not rows:
            QtWidgets.QMessageBox.information(self, "Basket", "No saved baskets found.")
            return

        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Load Basket")
        v = QtWidgets.QVBoxLayout(dlg)
        table = QtWidgets.QTableWidget(0, 5)
        table.setHorizontalHeaderLabels(["ID", "Customer", "Phone", "Created", "Expires"])
        table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(table)

        for r in rows:
            row = table.rowCount()
            table.insertRow(row)
            for i, val in enumerate(r):
                table.setItem(row, i, QtWidgets.QTableWidgetItem(str(val or "")))

        btns = QtWidgets.QHBoxLayout()
        ok = QtWidgets.QPushButton("Load Selected")
        cancel = QtWidgets.QPushButton("Cancel")
        btns.addWidget(ok)
        btns.addWidget(cancel)
        v.addLayout(btns)

        ok.clicked.connect(dlg.accept)
        cancel.clicked.connect(dlg.reject)

        if not dlg.exec():
            return

        row = table.currentRow()
        if row < 0:
            QtWidgets.QMessageBox.warning(self, "Basket", "Select a basket to load.")
            return

        basket_id = int(table.item(row, 0).text())

        items = run_query("""
            SELECT sbi.product_id, sbi.qty, sbi.price, 
                   COALESCE(p.name, 'Unknown Product') as name,
                   COALESCE(p.unit_type, '') as unit
            FROM saved_basket_items sbi
            LEFT JOIN products p ON p.product_id = sbi.product_id
            WHERE sbi.basket_id=?
        """, (basket_id,), fetch=True) or []

        if not items:
            QtWidgets.QMessageBox.warning(self, "Basket", f"No items found for Basket ID {basket_id}.")
            return

        # Clear current cart
        self.cart_items = []
        self.cart_table.setRowCount(0)

        # Fill cart from basket
        for pid, qty, price, name, unit in items:
            qty = int(qty)
            price = float(price)
            line_total = qty * price

            self.cart_items.append({
                "product_id": pid,
                "name": name,
                "qty": qty,
                "price": price,
                "unit": unit or ""
            })
            r = self.cart_table.rowCount()
            self.cart_table.insertRow(r)
            self.cart_table.setItem(r, 0, QtWidgets.QTableWidgetItem(name))
            self.cart_table.setItem(r, 1, QtWidgets.QTableWidgetItem(str(qty)))
            self.cart_table.setItem(r, 2, QtWidgets.QTableWidgetItem(str(unit or "")))
            self.cart_table.setItem(r, 3, QtWidgets.QTableWidgetItem(f"₹{line_total:.2f}"))

        # Customer details
        self.cust_name.setText(table.item(row, 1).text())
        self.cust_phone.setText(table.item(row, 2).text())

        self.update_cart_total()
        QtWidgets.QMessageBox.information(self, "Basket", "Basket loaded into cart successfully.")

    def update_cart_totals(self):
        """Recalculate totals and update any labels shown on the billing page."""
        subtotal = sum(c["qty"] * c["price"] for c in self.cart_items)
        gst_enabled = self.get_setting("gst_enabled", "0")
        gst_percent = float(self.get_setting("gst_percent", "0") or 0)
        gst = (subtotal * gst_percent / 100.0) if str(gst_enabled) == "1" else 0.0
        grand_total = subtotal + gst
        # Example UI updates (adjust IDs to your widgets):
        try:
            self.label_subtotal.setText(f"₹{subtotal:.2f}")
            self.label_gst.setText(f"₹{gst:.2f}")
            self.label_total.setText(f"₹{grand_total:.2f}")
        except Exception:
            pass

    def purge_expired_baskets(self):
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        run_query("DELETE FROM saved_baskets WHERE expires_at < ?", (now,))
        run_query("""
            DELETE FROM saved_basket_items
            WHERE basket_id NOT IN (SELECT basket_id FROM saved_baskets)
        """)

    def finalize_bill(self):
        """Finalize and save the current bill. Stock updates immediately; credit goes to pending_credits."""
        if not self.cart_items:
            QtWidgets.QMessageBox.warning(self, "Bill", "Cart is empty")
            return

        # --- Subtotal & GST ---
        subtotal = sum(c["qty"] * c["price"] for c in self.cart_items)
        gst_enabled = self.get_setting("gst_enabled", "0")
        try:
            gst_percent = float(self.get_setting("gst_percent", "0") or 0)
        except Exception:
            gst_percent = 0.0

        gst_amount = (subtotal * gst_percent / 100.0) if str(gst_enabled) == "1" and gst_percent > 0 else 0.0
        grand_total = subtotal + gst_amount

        bill_no = f"B{int(datetime.datetime.now().timestamp())}"
        date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        try:
            # --- Insert bill header ---
            run_query(
                "INSERT INTO bills (bill_no, customer_name, customer_phone, date, total, payment_mode) "
                "VALUES (?,?,?,?,?,?)",
                (
                    bill_no,
                    self.cust_name.text().strip(),
                    self.cust_phone.text().strip(),
                    date,
                    grand_total,
                    self.pmode.currentText()
                )
            )

            # Get bill_id
            bid = run_query("SELECT bill_id FROM bills WHERE bill_no=?", (bill_no,), fetch=True)
            bill_id = bid[0][0] if bid else None
            if not bill_id:
                QtWidgets.QMessageBox.critical(self, "Bill", "Failed to create bill record.")
                return

            # --- Insert items & update stock immediately (clamped at 0) ---
            for it in self.cart_items:
                pid = it["product_id"]
                qty = int(it["qty"])
                price = float(it["price"])

                run_query(
                    "INSERT INTO bill_items (bill_id, product_id, qty, price) VALUES (?,?,?,?)",
                    (bill_id, pid, qty, price)
                )

                run_query(
                    """
                    UPDATE products
                    SET stock = CASE
                        WHEN stock - ? < 0 THEN 0
                        ELSE stock - ?
                    END
                    WHERE product_id = ?
                    """,
                    (qty, qty, pid)
                )

            # --- Credit sale: create pending record (no ledger yet) ---
            if self.pmode.currentText().lower() == "credit":
                run_query(
                    "INSERT INTO pending_credits (bill_no, customer_phone, amount, date, status) "
                    "VALUES (?,?,?,?,?)",
                    (bill_no, self.cust_phone.text().strip(), grand_total, date.split()[0], "pending")
                )

            # --- Update or create customer stats ---
            cust_phone = self.cust_phone.text().strip()
            cust_name = self.cust_name.text().strip()
            if cust_phone:
                exists_row = run_query("SELECT COUNT(*) FROM customers WHERE phone=?", (cust_phone,), fetch=True)
                exists = bool(exists_row and exists_row[0][0] > 0)
                if exists:
                    run_query(
                        """
                        UPDATE customers
                        SET total_spent = IFNULL(total_spent, 0) + ?,
                            last_purchase_at = ?
                        WHERE phone = ?
                        """,
                        (grand_total, date.split()[0], cust_phone)
                    )
                else:
                    run_query(
                        """
                        INSERT INTO customers (name, phone, created_at, last_purchase_at, total_spent)
                        VALUES (?,?,?,?,?)
                        """,
                        (cust_name, cust_phone, date.split()[0], date.split()[0], grand_total)
                    )

            # --- Print / preview invoice ---
            self.generate_and_preview_bill(bill_id, subtotal, gst_amount, gst_percent, grand_total)

            # --- Clear UI ---
            self.cart_items = []
            self.cart_table.setRowCount(0)
            self.update_cart_total()
            self.cust_name.clear()
            self.cust_phone.clear()

            # --- Refresh product/search UI so new stock is visible ---
            try:
                self.refresh_products()
            except Exception:
                pass
            try:
                self.search_products()
            except Exception:
                pass

            # --- Success toast ---
            QtWidgets.QMessageBox.information(
                self, "Bill Saved",
                f"Bill {bill_no} saved.\nSubtotal: ₹{subtotal:.2f}"
                + (f"\nGST ({gst_percent:.2f}%): ₹{gst_amount:.2f}" if gst_amount > 0 else "")
                + f"\nGrand Total: ₹{grand_total:.2f}"
                + ("\n\nPayment pending (Credit sale)" if self.pmode.currentText().lower() == "credit" else "")
            )

            # --- Monetag ad (only when not subscribed) ---
            if not self.is_subscribed():
                self.show_monetag_ad()

            # --- Refresh dashboard ---
            try:
                self.refresh_dashboard()
                self.stack.setCurrentWidget(self.page_dashboard)
            except Exception as e:
                print("Dashboard update skipped:", e)

        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))

            # Monetag ad – only when not subscribed
            if not self.is_subscribed():
                self.show_monetag_ad()

            # ✅ Automatically refresh dashboard totals
            try:
                self.refresh_dashboard()
                self.stack.setCurrentWidget(self.page_dashboard)
            except Exception as e:
                print("Dashboard update skipped:", e)


        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Error", str(e))



    def open_return_dialog(self):
        """Return products directly from product list (NO bill required)."""

        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle("Product Return")
        layout = QtWidgets.QFormLayout(dlg)

        product_combo = QtWidgets.QComboBox()
        products = run_query(
            "SELECT product_id, name, unit_type, sell_price, stock FROM products ORDER BY name",
            fetch=True
        ) or []

        if not products:
            QtWidgets.QMessageBox.information(self, "Return", "No products available.")
            return

        for pid, name, unit, price, stock in products:
            product_combo.addItem(
                f"{name} ({unit}) | ₹{price:.2f} | Stock: {stock}",
                userData=(pid, price)
            )

        qty_spin = QtWidgets.QSpinBox()
        qty_spin.setMinimum(1)
        qty_spin.setMaximum(100000)

        layout.addRow("Product:", product_combo)
        layout.addRow("Quantity to return:", qty_spin)

        btns = QtWidgets.QHBoxLayout()
        btn_ok = QtWidgets.QPushButton("Process Return")
        btn_cancel = QtWidgets.QPushButton("Cancel")
        btns.addWidget(btn_ok)
        btns.addWidget(btn_cancel)
        layout.addRow(btns)

        btn_cancel.clicked.connect(dlg.reject)

        def process_return():
            pid, price = product_combo.currentData()
            qty = qty_spin.value()

            refund = qty * price
            today = datetime.date.today().isoformat()
            ret_no = f"R{int(datetime.datetime.now().timestamp())}"

            # ✅ INSERT RETURN (correct)
            run_query(
                """
                INSERT INTO returns (bill_id, return_no, date, total_refund)
                VALUES (?, ?, ?, ?)
                """,
                (None, ret_no, today, refund)
            )

            # ✅ SAFELY GET return_id (important fix)
            rid = run_query(
                "SELECT return_id FROM returns WHERE return_no=?",
                (ret_no,),
                fetch=True
            )[0][0]

            # ✅ INSERT RETURN ITEMS
            run_query(
                """
                INSERT INTO return_items (return_id, product_id, qty, price)
                VALUES (?,?,?,?)
                """,
                (rid, pid, qty, price)
            )

            # ✅ RESTORE STOCK
            run_query(
                "UPDATE products SET stock = stock + ? WHERE product_id=?",
                (qty, pid)
            )

            # ✅ LEDGER ENTRY (refund)
            run_query(
                """
                INSERT INTO ledger (date, type, amount, note, entry_kind, status)
                VALUES (?,?,?,?,?,?)
                """,
                (today, "debit", refund, f"Product return {ret_no}", "refund", "closed")
            )

            QtWidgets.QMessageBox.information(
                self,
                "Return Successful",
                f"Refund ₹{refund:.2f} processed.\nStock updated."
            )

            dlg.accept()

            try:
                self.refresh_products()
                self.refresh_dashboard()
            except Exception:
                pass

        btn_ok.clicked.connect(process_return)
        dlg.exec()

    def _thermal30_html(self, store_name, store_address, store_contact, store_gst,
                        bill_no, cust_name, cust_phone, pmode, items,
                        subtotal, gst_amount, gst_percent, grand_total):
        """
        Clean, readable thermal layout that works for both 30 mm & 58 mm rolls.
        Properly saves to PDF (no letter wrapping) and prints aligned.
        """

        # Detect width based on current bill type
        bill_choice = self.get_setting("bill_type", "")
        width_px = 180 if "30" in bill_choice else 240

        addr = (store_address or "").replace("\n", "<br>")

        # --- Build item rows ---
        rows = ""
        for it in items:
            name, category, unit, qty, price = it
            tot = qty * price
            rows += f"""
            <tr>
                <td colspan='3' style='padding-top:2px;'>{name}</td>
            </tr>
            <tr>
                <td style='text-align:left;'>{qty} x ₹{price:.2f}</td>
                <td></td>
                <td style='text-align:right;'>₹{tot:.2f}</td>
            </tr>
            """

        # --- Build full HTML ---
        html = f"""
        <html>
        <body style="
            font-family: monospace;
            font-size: 12px;
            color: #000;
            background: #fff;
            width: {width_px}px;
            margin: 0 auto;
            padding: 0;
            white-space: pre;          /* ✅ Prevents PDF line breaks */
            word-break: keep-all;      /* ✅ Prevents per-letter wrapping */
        ">
        <div style="
            display: inline-block;
            text-align: left;
            width: 100%;
            white-space: normal;
            word-wrap: break-word;
        ">

            <div style="text-align:center; line-height:1.3;">
                <div style="font-size:14px; font-weight:bold;">{store_name}</div>
                <div>{addr}</div>
                <div>Ph: {store_contact}</div>
                <div>GST: {store_gst or 'N/A'}</div>
            </div>

            <hr style="border:0; border-top:1px dashed #000; margin:4px 0;">

            <div style="font-size:12px;">
                Bill: {bill_no}<br>
                Pay: {pmode}<br>
                Cust: {cust_name or '-'} ({cust_phone or '-'})
            </div>

            <hr style="border:0; border-top:1px dashed #000; margin:4px 0;">

            <table style="width:100%; border-collapse:collapse; font-size:12px;">
                {rows}
            </table>

            <hr style="border:0; border-top:1px dashed #000; margin:4px 0;">

            <div style="font-size:12px;">
                <div>Subtotal:<span style="float:right;">₹{subtotal:.2f}</span></div>
                {"<div>GST (" + str(gst_percent) + "%):<span style='float:right;'>₹" + f"{gst_amount:.2f}</span></div>" if gst_amount > 0 else ""}
                <div style="font-weight:bold; border-top:1px dashed #000; margin-top:4px; padding-top:4px;">
                    Grand Total:<span style="float:right;">₹{grand_total:.2f}</span>
                </div>
            </div>

            <hr style="border:0; border-top:1px dashed #000; margin:6px 0;">

            <div style="text-align:center; font-size:12px;">
                Thank you!<br>Visit Again
            </div>

        </div>
        </body>
        </html>
        """
        return html

    def generate_and_preview_bill(self, bill_id, subtotal, gst_amount, gst_percent, grand_total):
        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QPushButton, QLabel, QScrollArea, QWidget
        from PyQt6.QtCore import Qt
        import webbrowser

        bill = run_query(
            "SELECT bill_no, customer_name, customer_phone, date, total, payment_mode FROM bills WHERE bill_id=?",
            (bill_id,), fetch=True)
        if not bill:
            QtWidgets.QMessageBox.warning(self, "Invoice", "Bill not found.")
            return

        bill_no, cust_name, cust_phone, date_str, total, pmode = bill[0]
        items = run_query("""
            SELECT p.name, p.category, p.unit_type, bi.qty, bi.price
            FROM bill_items bi
            JOIN products p ON p.product_id = bi.product_id
            WHERE bi.bill_id=?
        """, (bill_id,), fetch=True) or []

        store = self.get_store_info()
        store_name = store.get("store_name") or "My Store"
        store_address = store.get("address") or ""
        store_contact = store.get("contact") or ""
        store_gst = store.get("gst") or "N/A"
        now_display = datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S")

        rows_html = ""
        subtotal_calc = 0.0
        for idx, it in enumerate(items, start=1):
            name, cat, unit, qty, price = it
            tot = qty * price
            subtotal_calc += tot
            rows_html += f"""
            <tr>
                <td style='border:1px solid #444;padding:6px'>{idx}</td>
                <td style='border:1px solid #444;padding:6px'>{name}</td>
                <td style='border:1px solid #444;padding:6px'>{cat}</td>
                <td style='border:1px solid #444;padding:6px'>{unit}</td>
                <td style='border:1px solid #444;padding:6px;text-align:right'>{qty}</td>
                <td style='border:1px solid #444;padding:6px;text-align:right'>₹{price:.2f}</td>
                <td style='border:1px solid #444;padding:6px;text-align:right'>₹{tot:.2f}</td>
            </tr>"""

        if abs(subtotal_calc - subtotal) > 0.01:
            subtotal = subtotal_calc

        bill_choice = self.get_setting("bill_type", "A4")
        addr_html = store_address.replace("\n", "<br>")

        # --- Select layout ---
        if bill_choice == "A4":
            html = f"""
            <html><body style="font-family:Arial; font-size:14px; background:white;">
            <div style="text-align:center;">
                <h2>{store_name}</h2>
                <div>{addr_html}</div>
                <div>Contact: {store_contact} | GST: {store_gst}</div>
            </div>
            <hr>
            <b>Bill No:</b> {bill_no} &nbsp; <b>Date:</b> {now_display} &nbsp; <b>Payment:</b> {pmode}<br>
            <b>Customer:</b> {cust_name or '-'} &nbsp; <b>Phone:</b> {cust_phone or '-'}
            <table style="width:100%;border-collapse:collapse;margin-top:15px;">
                <thead>
                    <tr style="background:#f0f0f0;font-weight:bold;">
                        <td style="border:1px solid #444;padding:6px;">#</td>
                        <td style="border:1px solid #444;padding:6px;">Item</td>
                        <td style="border:1px solid #444;padding:6px;">Category</td>
                        <td style="border:1px solid #444;padding:6px;">Unit</td>
                        <td style="border:1px solid #444;padding:6px;text-align:right;">Qty</td>
                        <td style="border:1px solid #444;padding:6px;text-align:right;">Rate</td>
                        <td style="border:1px solid #444;padding:6px;text-align:right;">Total</td>
                    </tr>
                </thead>
                <tbody>{rows_html}</tbody>
            </table>
            <div style="margin-top:15px;text-align:right;font-size:15px;">
                <div>Subtotal: ₹{subtotal:.2f}</div>
                {("<div>GST (" + str(gst_percent) + "%): ₹" + f"{gst_amount:.2f}</div>") if gst_amount > 0 else ""}
                <div style="margin-top:8px;font-weight:bold;">Grand Total: ₹{grand_total:.2f}</div>
            </div>
            <p style="margin-top:20px;text-align:center;">Thank you for shopping!</p>
            </body></html>"""
        else:
            html = self._thermal30_html(store_name, store_address, store_contact, store_gst,
                                        bill_no, cust_name, cust_phone, pmode, items,
                                        subtotal, gst_amount, gst_percent, grand_total)

        # --- Preview dialog ---
        doc = QTextDocument()
        doc.setHtml(html)
        dlg = QDialog(self)
        dlg.setWindowTitle("Invoice Preview")
        dlg.resize(850, 720)
        layout = QVBoxLayout(dlg)
        scroll = QScrollArea()
        container = QWidget()
        inner = QVBoxLayout(container)
        lbl = QLabel()
        lbl.setText(html)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet("background:white; color:black; padding:20px;")
        inner.addWidget(lbl)
        scroll.setWidget(container)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll)

        btn_print = QPushButton("Print")
        btn_save = QPushButton("Save PDF")
        btn_close = QPushButton("Close")

        layout.addWidget(btn_print)
        layout.addWidget(btn_save)
        layout.addWidget(btn_close)

        # --- Print function ---
        # --- Print ---
        def do_print():
            printer = QPrinter()
            bill_choice_local = self.get_setting("bill_type", "A4")

            # 🔸 Auto-detect width from print type
            if "30" in bill_choice_local:
                roll_width = 30.0
            elif "58" in bill_choice_local:
                roll_width = 58.0
            else:
                roll_width = 58.0  # default safe width

            if bill_choice_local == "A4":
                printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
                printer.setPageOrientation(QPageLayout.Orientation.Portrait)
            else:
                custom = QPageSize(QtCore.QSizeF(roll_width, 200.0), QPageSize.Unit.Millimeter)
                printer.setPageSize(custom)
                printer.setPageOrientation(QPageLayout.Orientation.Portrait)

            dlgp = QPrintDialog(printer, self)
            if dlgp.exec():
                doc.print(printer)

        # --- Save as PDF ---
        def do_save():
            invoices_dir = os.path.join(os.getcwd(), "invoices")
            os.makedirs(invoices_dir, exist_ok=True)
            fname = os.path.join(invoices_dir, f"bill_{bill_no}.pdf")

            printer = QPrinter()
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(fname)

            bill_choice_local = self.get_setting("bill_type", "A4")

            # --- Render at normal width to prevent broken letters ---
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            printer.setPageOrientation(QPageLayout.Orientation.Portrait)

            # Print to a temporary full-width PDF first
            doc.print(printer)

            # --- Resize the PDF for thermal roll ---
            try:
                from PyPDF2 import PdfReader, PdfWriter
                from PyPDF2.generic import RectangleObject

                reader = PdfReader(fname)
                writer = PdfWriter()

                roll_width = 58 if "58" in bill_choice_local else (30 if "30" in bill_choice_local else 58)
                roll_height = 200  # mm (auto-scales content)
                width_pts = roll_width * 2.835  # 1 mm = 2.835 PDF points
                height_pts = roll_height * 2.835

                for page in reader.pages:
                    page.scale_to(width_pts, height_pts)
                    page.mediabox = RectangleObject([0, 0, width_pts, height_pts])
                    writer.add_page(page)

                with open(fname, "wb") as f_out:
                    writer.write(f_out)

            except Exception as e:
                print("Thermal resize skipped:", e)

            QtWidgets.QMessageBox.information(self, "Saved", f"Invoice saved:\n{fname}")
            try:
                webbrowser.open(fname)
            except:
                pass

        btn_print.clicked.connect(do_print)
        btn_save.clicked.connect(do_save)
        btn_close.clicked.connect(dlg.close)
        dlg.exec()

    # --------------------- Reports ---------------------
    def _build_reports(self):
        w = self.page_reports
        layout = QtWidgets.QVBoxLayout(w)

        # ---------------- HEADER ----------------
        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("Sales Reports")
        title.setStyleSheet("font-size:14pt; font-weight:700;")
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)

        # ---------------- CONTROLS ----------------
        controls = QtWidgets.QHBoxLayout()

        for label, key in [
            ("Monthly", "month"),
            ("Quarterly", "quarter"),
            ("Half-Year", "half"),
            ("Yearly", "year"),
            ("Custom", "custom")
        ]:
            btn = QtWidgets.QPushButton(label)
            btn.clicked.connect(lambda _, k=key: self.set_quick_range(k))
            controls.addWidget(btn)

        controls.addWidget(QtWidgets.QLabel("From:"))
        self.report_from_date = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.report_from_date.setCalendarPopup(True)
        controls.addWidget(self.report_from_date)

        controls.addWidget(QtWidgets.QLabel("To:"))
        self.report_to_date = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.report_to_date.setCalendarPopup(True)
        controls.addWidget(self.report_to_date)

        controls.addWidget(QtWidgets.QLabel("Category:"))
        self.report_cat = QtWidgets.QComboBox()
        self.report_cat.addItem("All")
        controls.addWidget(self.report_cat)

        controls.addWidget(QtWidgets.QLabel("Product:"))
        self.report_prod = QtWidgets.QComboBox()
        self.report_prod.addItem("All")
        controls.addWidget(self.report_prod)

        # 🔹 UPDATED METRIC LIST (as requested)
        controls.addWidget(QtWidgets.QLabel("Metric:"))
        self.report_metric = QtWidgets.QComboBox()
        self.report_metric.addItems([
            "Sales (Total)",
            "Units Sold",
            "Profit",
            "Return",
            "Customer Units"
        ])
        controls.addWidget(self.report_metric)

        controls.addWidget(QtWidgets.QLabel("Chart:"))
        self.report_chart_type = QtWidgets.QComboBox()
        self.report_chart_type.addItems(["Bar", "Pie", "Line"])
        controls.addWidget(self.report_chart_type)

        self.btn_run_report = QtWidgets.QPushButton("Run")
        self.btn_run_report.clicked.connect(self.run_report)
        controls.addWidget(self.btn_run_report)

        layout.addLayout(controls)

        # ---------------- CHART + TABLE ----------------
        chart_h = QtWidgets.QHBoxLayout()

        self.fig = Figure(figsize=(6, 4))
        self.canvas = FigureCanvas(self.fig)
        chart_h.addWidget(self.canvas, 3)

        right = QtWidgets.QVBoxLayout()
        right.addWidget(QtWidgets.QLabel("Report Details"))

        self.report_list = QtWidgets.QTableWidget(0, 5)
        self.report_list.setHorizontalHeaderLabels(
            ["Name", "Units", "Sales", "Profit", ""]
        )
        self.report_list.horizontalHeader().setStretchLastSection(True)
        right.addWidget(self.report_list)

        chart_h.addLayout(right, 2)
        layout.addLayout(chart_h)

        # Populate dropdowns
        self.populate_report_filters()

    def refresh_reports(self):
        # RETURNS SUMMARY
        r = run_query(
            "SELECT COUNT(*), IFNULL(SUM(total_refund),0) FROM returns",
            fetch=True
        )
        count, amount = r[0] if r else (0, 0)
        self.returns_card.setText(f"Returns: ₹{amount:.2f} ({count})")

        # TOP 10 CUSTOMERS
        rows = run_query("""
            SELECT c.name, c.phone,
                   ROUND(SUM(b.total),2) AS spent,
                   COUNT(b.bill_id) AS bills
            FROM customers c
            JOIN bills b ON b.customer_phone = c.phone
            GROUP BY c.customer_id
            ORDER BY spent DESC
            LIMIT 10
        """, fetch=True) or []

        self.top_customers_table.setRowCount(0)
        for r in rows:
            row = self.top_customers_table.rowCount()
            self.top_customers_table.insertRow(row)
            for col, val in enumerate(r):
                self.top_customers_table.setItem(row, col, QtWidgets.QTableWidgetItem(str(val)))

        # TOP RETURNED PRODUCTS
        rows = run_query("""
            SELECT p.name,
                   SUM(ri.qty) AS qty,
                   ROUND(SUM(ri.qty * ri.price),2) AS refund
            FROM return_items ri
            JOIN products p ON p.product_id = ri.product_id
            GROUP BY p.product_id
            ORDER BY qty DESC
            LIMIT 10
        """, fetch=True) or []

        self.return_products_table.setRowCount(0)
        for r in rows:
            row = self.return_products_table.rowCount()
            self.return_products_table.insertRow(row)
            for col, val in enumerate(r):
                self.return_products_table.setItem(row, col, QtWidgets.QTableWidgetItem(str(val)))

    def show_reports(self):
        if not self.require_login():
            return
        self.stack.setCurrentWidget(self.page_reports)

    def sql_date_from_qdate(self, qdate):
        return qdate.toString("yyyy-MM-dd")

    def populate_report_filters(self):
        cats = run_query(
            "SELECT DISTINCT category FROM products WHERE category IS NOT NULL AND category != '' ORDER BY category",
            fetch=True
        ) or []
        self.report_cat.blockSignals(True)
        self.report_cat.clear()
        self.report_cat.addItem("All")
        for c in cats:
            self.report_cat.addItem(c[0])
        self.report_cat.blockSignals(False)

        prods = run_query("SELECT product_id,name FROM products ORDER BY name", fetch=True) or []
        self.report_prod.blockSignals(True)
        self.report_prod.clear()
        self.report_prod.addItem("All")
        for p in prods:
            self.report_prod.addItem(f"{p[0]} — {p[1]}", userData=p[0])
        self.report_prod.blockSignals(False)

    def set_quick_range(self, kind):
        today = datetime.date.today()
        if kind == "month":
            first = today.replace(day=1); last = today
        elif kind == "quarter":
            q = (today.month - 1) // 3 + 1
            first_month = 3 * (q - 1) + 1
            first = datetime.date(today.year, first_month, 1); last = today
        elif kind == "half":
            first = datetime.date(today.year, 1, 1) if today.month <= 6 else datetime.date(today.year, 7, 1)
            last = today
        elif kind == "year":
            first = datetime.date(today.year, 1, 1); last = today
        else:
            return
        self.report_from_date.setDate(QtCore.QDate(first.year, first.month, first.day))
        self.report_to_date.setDate(QtCore.QDate(last.year, last.month, last.day))

    def run_report(self):
        f_sql = self.sql_date_from_qdate(self.report_from_date.date())
        t_sql = self.sql_date_from_qdate(self.report_to_date.date())

        metric = self.report_metric.currentText()
        chart_type = self.report_chart_type.currentText()

        cat = self.report_cat.currentText()
        prod_id = self.report_prod.currentData()

        self.report_list.setRowCount(0)
        names, values = [], []

        # ======================================================
        # PRODUCT SALES / UNITS / PROFIT
        # ======================================================
        if metric in ("Sales (Total)", "Units Sold", "Profit"):
            where = "DATE(b.date) BETWEEN DATE(?) AND DATE(?)"
            params = [f_sql, t_sql]

            if cat != "All":
                where += " AND p.category = ?"
                params.append(cat)
            if prod_id is not None:
                where += " AND p.product_id = ?"
                params.append(int(prod_id))

            q = f"""
                SELECT p.name,
                       SUM(bi.qty) AS units,
                       SUM(bi.qty * bi.price) AS sales,
                       SUM((bi.price - p.cost_price) * bi.qty) AS profit
                FROM bill_items bi
                JOIN bills b ON b.bill_id = bi.bill_id
                JOIN products p ON p.product_id = bi.product_id
                WHERE {where}
                GROUP BY p.product_id
                ORDER BY sales DESC
            """
            rows = run_query(q, tuple(params), fetch=True) or []

            self.report_list.setHorizontalHeaderLabels(
                ["Product", "Units", "Sales", "Profit"]
            )

            for name, units, sales, profit in rows:
                row = self.report_list.rowCount()
                self.report_list.insertRow(row)
                self.report_list.setItem(row, 0, QtWidgets.QTableWidgetItem(name))
                self.report_list.setItem(row, 1, QtWidgets.QTableWidgetItem(str(units)))
                self.report_list.setItem(row, 2, QtWidgets.QTableWidgetItem(f"₹{sales:.2f}"))
                self.report_list.setItem(row, 3, QtWidgets.QTableWidgetItem(f"₹{profit:.2f}"))

                value = {
                    "Sales (Total)": sales,
                    "Units Sold": units,
                    "Profit": profit
                }[metric]

                names.append(name)
                values.append(value)

        # ======================================================
        # RETURNS (PRODUCT-BASED RETURNS) ✅ FIXED
        # ======================================================
        elif metric == "Return":
            where = "DATE(r.date) BETWEEN DATE(?) AND DATE(?)"
            params = [f_sql, t_sql]

            if cat != "All":
                where += " AND p.category = ?"
                params.append(cat)
            if prod_id is not None:
                where += " AND p.product_id = ?"
                params.append(int(prod_id))

            q = f"""
                SELECT
                    p.name,
                    SUM(ri.qty) AS returned_units,
                    SUM(ri.qty * ri.price) AS return_value
                FROM return_items ri
                JOIN returns r ON r.return_id = ri.return_id
                JOIN products p ON p.product_id = ri.product_id
                WHERE {where}
                GROUP BY p.product_id
                ORDER BY returned_units DESC
            """
            rows = run_query(q, tuple(params), fetch=True) or []

            self.report_list.setHorizontalHeaderLabels(
                ["Product", "Returned Units", "Return Amount"]
            )

            for name, units, amount in rows:
                row = self.report_list.rowCount()
                self.report_list.insertRow(row)
                self.report_list.setItem(row, 0, QtWidgets.QTableWidgetItem(name))
                self.report_list.setItem(row, 1, QtWidgets.QTableWidgetItem(str(units)))
                self.report_list.setItem(row, 2, QtWidgets.QTableWidgetItem(f"₹{amount:.2f}"))

                names.append(name)
                values.append(units)

        # ======================================================
        # CUSTOMER UNITS
        # ======================================================
        elif metric == "Customer Units":
            q = """
                SELECT c.name,
                       SUM(bi.qty) AS units
                FROM customers c
                JOIN bills b ON b.customer_phone = c.phone
                JOIN bill_items bi ON bi.bill_id = b.bill_id
                WHERE DATE(b.date) BETWEEN DATE(?) AND DATE(?)
                GROUP BY c.customer_id
                ORDER BY units DESC
            """
            rows = run_query(q, (f_sql, t_sql), fetch=True) or []

            self.report_list.setHorizontalHeaderLabels(
                ["Customer", "Units Purchased"]
            )

            for name, units in rows:
                row = self.report_list.rowCount()
                self.report_list.insertRow(row)
                self.report_list.setItem(row, 0, QtWidgets.QTableWidgetItem(name))
                self.report_list.setItem(row, 1, QtWidgets.QTableWidgetItem(str(units)))

                names.append(name)
                values.append(units)

        # ======================================================
        # CHART
        # ======================================================
        self.fig.clear()
        ax = self.fig.add_subplot(111)

        if not names:
            ax.text(0.5, 0.5, "No data for selected filters", ha="center", va="center")
        else:
            if chart_type == "Bar":
                ax.bar(names, values)
                ax.set_xticks(range(len(names)))
                ax.set_xticklabels(names, rotation=45, ha="right")
            elif chart_type == "Pie":
                safe = [v if v > 0 else 0 for v in values]
                ax.pie(safe, labels=names, autopct="%1.1f%%")
            elif chart_type == "Line":
                ax.plot(names, values, marker="o")
                ax.set_xticks(range(len(names)))
                ax.set_xticklabels(names, rotation=45, ha="right")

            ax.set_ylabel(metric)

        ax.set_title(metric)
        self.fig.tight_layout()
        self.canvas.draw()

    # -------------------- Ledger --------------------
    def _build_ledger(self):
        w = self.page_ledger
        layout = QtWidgets.QVBoxLayout(w)

        title = QtWidgets.QLabel("Ledger & Pending Transactions")
        title.setStyleSheet("font-size:16pt; font-weight:600; margin-bottom:10px;")
        layout.addWidget(title)

        # --- Add New Entry Section ---
        form = QtWidgets.QHBoxLayout()
        self.ledger_kind = QtWidgets.QComboBox()
        self.ledger_kind.addItems(["Paid", "Received", "Credit", "Debit"])
        self.ledger_party = QtWidgets.QLineEdit();
        self.ledger_party.setPlaceholderText("Party / Customer / Vendor")
        self.ledger_amount = QtWidgets.QLineEdit();
        self.ledger_amount.setPlaceholderText("Amount")
        self.ledger_note = QtWidgets.QLineEdit();
        self.ledger_note.setPlaceholderText("Note")
        add_btn = QtWidgets.QPushButton("Add Entry");
        add_btn.clicked.connect(self.add_ledger_entry)

        form.addWidget(QtWidgets.QLabel("Type:"));
        form.addWidget(self.ledger_kind)
        form.addWidget(QtWidgets.QLabel("Party:"));
        form.addWidget(self.ledger_party)
        form.addWidget(QtWidgets.QLabel("Amount:"));
        form.addWidget(self.ledger_amount)
        form.addWidget(QtWidgets.QLabel("Note:"));
        form.addWidget(self.ledger_note)
        form.addWidget(add_btn)
        layout.addLayout(form)

        # --- Pending Section ---
        layout.addWidget(QtWidgets.QLabel("Pending Credits & Debits"))
        self.pending_table = QtWidgets.QTableWidget(0, 5)
        self.pending_table.setHorizontalHeaderLabels(["ID", "Type", "Party", "Amount", "Date"])
        self.pending_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.pending_table)

        btn_pending = QtWidgets.QHBoxLayout()
        self.btn_mark_done = QtWidgets.QPushButton("Mark Selected as Done")
        self.btn_mark_done.clicked.connect(self.mark_pending_done)
        btn_pending.addWidget(self.btn_mark_done)
        layout.addLayout(btn_pending)

        # --- Ledger Table ---
        layout.addWidget(QtWidgets.QLabel("Ledger History"))
        self.ledger_table = QtWidgets.QTableWidget(0, 6)
        self.ledger_table.setHorizontalHeaderLabels(["ID", "Date", "Type", "Party", "Amount", "Note"])
        self.ledger_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.ledger_table, 1)

        # --- Summary ---
        self.ledger_summary = QtWidgets.QLabel("")
        layout.addWidget(self.ledger_summary)

        # --- Init ---
        self.refresh_ledger()
        self.refresh_pending_ledger()

    def show_ledger(self):
        if not self.require_login():
            return
        self.stack.setCurrentWidget(self.page_ledger)
        self.refresh_ledger()
        self.refresh_pending_ledger()

    def show_staff(self):
        if not self.require_login():
            return
        self.stack.setCurrentWidget(self.page_staff)

    def show_settings(self):
        if not self.require_login():
            return
        self.stack.setCurrentWidget(self.page_settings)

    # ------------------- Add Ledger Entry -------------------
    def add_ledger_entry(self):
        kind = self.ledger_kind.currentText()
        party = self.ledger_party.text().strip()
        note = self.ledger_note.text().strip()
        try:
            amount = float(self.ledger_amount.text())
        except:
            QtWidgets.QMessageBox.warning(self, "Amount", "Enter a valid amount.")
            return

        date = datetime.date.today().strftime("%Y-%m-%d")

        if kind in ["Paid", "Received"]:
            # Immediate entry
            ltype = "credit" if kind == "Received" else "debit"
            run_query("""
                INSERT INTO ledger (date,type,amount,note,party,status,entry_kind)
                VALUES (?,?,?,?,?,?,?)
            """, (date, ltype, amount, note, party, "done", kind))
            QtWidgets.QMessageBox.information(self, "Ledger", f"{kind} entry added to ledger.")
            self.refresh_ledger()
        else:
            # Credit/Debit → goes to pending table
            if kind == "Credit":
                run_query("""
                    INSERT INTO pending_credits (bill_no, customer_phone, amount, date, status)
                    VALUES (?,?,?,?,?)
                """, (note or "Manual credit", party, amount, date, "pending"))
            else:
                run_query("""
                    INSERT INTO pending_debits (vendor_name, amount, date, status)
                    VALUES (?,?,?,?)
                """, (party or "Manual debit", amount, date, "pending"))

            QtWidgets.QMessageBox.information(self, "Ledger", f"{kind} entry added as pending.")
            self.refresh_pending_ledger()

        self.ledger_party.clear()
        self.ledger_amount.clear()
        self.ledger_note.clear()

    # ------------------- Pending Management -------------------
    def refresh_pending_ledger(self):
        """Show all pending credit and debit entries."""
        self.pending_table.setRowCount(0)
        pending_credits = run_query(
            "SELECT id, 'Credit', customer_phone, amount, date FROM pending_credits WHERE status='pending'", fetch=True
        ) or []
        pending_debits = run_query(
            "SELECT id, 'Debit', vendor_name, amount, date FROM pending_debits WHERE status='pending'", fetch=True
        ) or []

        for row_data in pending_credits + pending_debits:
            row = self.pending_table.rowCount()
            self.pending_table.insertRow(row)
            for col, val in enumerate(row_data):
                self.pending_table.setItem(row, col, QtWidgets.QTableWidgetItem(str(val)))

    def mark_pending_done(self):
        """Finalize a pending credit/debit and move it to the main ledger."""
        row = self.pending_table.currentRow()
        if row < 0:
            QtWidgets.QMessageBox.warning(self, "Pending", "Select a pending transaction.")
            return

        pid = int(self.pending_table.item(row, 0).text())
        ptype = self.pending_table.item(row, 1).text()
        party = self.pending_table.item(row, 2).text()
        amount = float(self.pending_table.item(row, 3).text())
        date = self.pending_table.item(row, 4).text()

        if ptype == "Credit":
            note = f"Credit cleared for {party}"
            run_query("""
                INSERT INTO ledger (date, type, amount, note, party, status, entry_kind)
                VALUES (?,?,?,?,?,?,?)
            """, (date, "credit", amount, note, party, "done", "Credit"))
            run_query("UPDATE pending_credits SET status='done' WHERE id=?", (pid,))
        else:
            note = f"Debit cleared for {party}"
            run_query("""
                INSERT INTO ledger (date, type, amount, note, party, status, entry_kind)
                VALUES (?,?,?,?,?,?,?)
            """, (date, "debit", amount, note, party, "done", "Debit"))
            run_query("UPDATE pending_debits SET status='done' WHERE id=?", (pid,))

        QtWidgets.QMessageBox.information(self, "Ledger", f"{ptype} marked as done and added to ledger.")
        self.refresh_pending_ledger()
        self.refresh_ledger()

    # ------------------- Ledger History -------------------
    def refresh_ledger(self):
        """Show all confirmed (done) entries and compute totals."""
        rows = run_query("""
            SELECT ledger_id, date, entry_kind, party, amount, IFNULL(note,'')
            FROM ledger
            WHERE status='done'
            ORDER BY ledger_id DESC
        """, fetch=True) or []

        self.ledger_table.setRowCount(0)
        total_credit = 0.0
        total_debit = 0.0

        for r in rows:
            row = self.ledger_table.rowCount()
            self.ledger_table.insertRow(row)
            for col, val in enumerate(r):
                self.ledger_table.setItem(row, col, QtWidgets.QTableWidgetItem(str(val)))

            if str(r[2]).lower() in ["received", "credit"]:
                total_credit += float(r[4] or 0)
            else:
                total_debit += float(r[4] or 0)

        net_balance = total_credit - total_debit
        self.ledger_summary.setText(
            f"Total Received/Credits: ₹{total_credit:.2f}   |   Total Paid/Debits: ₹{total_debit:.2f}   |   Net: ₹{net_balance:.2f}"
        )

    def edit_ledger_entry(self):
        row = self.ledger_table.currentRow()
        if row < 0:
            return
        lid = int(self.ledger_table.item(row, 0).text())
        QtWidgets.QMessageBox.information(self, "Edit", f"Edit entry {lid} (feature coming soon).")

    def delete_ledger_entry(self):
        row = self.ledger_table.currentRow()
        if row < 0:
            return
        lid = int(self.ledger_table.item(row, 0).text())
        if QtWidgets.QMessageBox.question(self, "Delete",
                                          "Delete this entry?") == QtWidgets.QMessageBox.StandardButton.Yes:
            run_query("DELETE FROM ledger WHERE ledger_id=?", (lid,))
            self.refresh_ledger()

    def show_ledger_reminders(self):
        rows = run_query("""
            SELECT ledger_id,entry_kind,party,amount,due_date
            FROM ledger
            WHERE status='open' AND IFNULL(due_date,'')!=''
        """, fetch=True) or []
        today = datetime.date.today().strftime("%Y-%m-%d")
        due_list = [r for r in rows if (r[4] and r[4] <= today)]
        if due_list:
            QtWidgets.QMessageBox.information(self, "Ledger Reminders",
                                              f"You have {len(due_list)} due credit/debit entries.")

    # --------------------- Settings (NEW) ---------------------
    def _build_settings(self):
        w = self.page_settings
        layout = QtWidgets.QFormLayout(w)
        layout.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignRight)

        # --- Store Details ---
        layout.addRow(QtWidgets.QLabel("<b>Store Details</b>"))
        self.store_name_inp = QtWidgets.QLineEdit(self.get_setting("store_name", ""))
        self.store_addr_inp = QtWidgets.QPlainTextEdit(self.get_setting("address", ""))
        self.store_addr_inp.setFixedHeight(60)
        self.store_contact_inp = QtWidgets.QLineEdit(self.get_setting("contact", ""))
        self.store_gst_inp = QtWidgets.QLineEdit(self.get_setting("gst", ""))

        layout.addRow("Store Name:", self.store_name_inp)
        layout.addRow("Address:", self.store_addr_inp)
        layout.addRow("Contact:", self.store_contact_inp)
        layout.addRow("GST No:", self.store_gst_inp)

        btn_save_store = QtWidgets.QPushButton("Save Store Details")
        btn_save_store.clicked.connect(self.save_store_details)
        layout.addRow("", btn_save_store)

        # --- Theme ---
        layout.addRow(QtWidgets.QLabel("<b>Theme</b>"))
        self.theme_combo2 = QtWidgets.QComboBox()
        self.theme_combo2.addItems(["Material Dark", "Material Light"])
        self.theme_combo2.setCurrentIndex(0 if self.theme == "dark" else 1)
        self.theme_combo2.currentIndexChanged.connect(self.on_theme_change)
        layout.addRow("Theme:", self.theme_combo2)

        # --- Bill Print Type ---
        layout.addRow(QtWidgets.QLabel("<b>Bill Print Type</b>"))
        self.bill_type_combo = QtWidgets.QComboBox()
        self.bill_type_combo.addItems(["A4", "Thermal 30mm Roll"])
        current_bill_type = self.get_setting("bill_type", "A4")
        idx = self.bill_type_combo.findText(current_bill_type)
        self.bill_type_combo.setCurrentIndex(idx if idx >= 0 else 0)
        layout.addRow("Print Type:", self.bill_type_combo)

        # --- GST Settings ---
        layout.addRow(QtWidgets.QLabel("<b>GST Settings</b>"))
        self.gst_enable_chk = QtWidgets.QCheckBox("Enable GST")
        gst_enabled = self.get_setting("gst_enabled", "0") == "1"
        self.gst_enable_chk.setChecked(gst_enabled)
        self.gst_percent_inp = QtWidgets.QLineEdit(self.get_setting("gst_percent", "0"))
        layout.addRow(self.gst_enable_chk)
        layout.addRow("GST %:", self.gst_percent_inp)

        # --- Subscription ---
        layout.addRow(QtWidgets.QLabel("<b>Subscription — Remove Ads</b>"))

        self.sub_status_lbl = QtWidgets.QLabel("Free (ads on every bill)")
        layout.addRow("Status:", self.sub_status_lbl)
        self._update_subscription_status_label()  # set correct text on load

        btn_month = QtWidgets.QPushButton("Subscribe Monthly — ₹300")
        btn_year = QtWidgets.QPushButton("Subscribe Yearly — ₹3000")
        btn_cancel = QtWidgets.QPushButton("Cancel Subscription")

        btn_month.clicked.connect(lambda: self.start_subscription("monthly"))
        btn_year.clicked.connect(lambda: self.start_subscription("yearly"))
        btn_cancel.clicked.connect(self.cancel_subscription)

        layout.addRow(btn_month)
        layout.addRow(btn_year)
        layout.addRow(btn_cancel)

        btn_check_update = QtWidgets.QPushButton("Check for Updates")
        btn_check_update.clicked.connect(lambda: self.updater.check_for_updates(silent=False))
        layout.addRow("", btn_check_update)

        # --- Save All Button ---
        btn_save_all = QtWidgets.QPushButton("Save All Settings")
        btn_save_all.clicked.connect(self.save_all_settings)
        layout.addRow("", btn_save_all)

    def save_store_details(self):
        self.set_store_info(
            store_name=self.store_name_inp.text().strip(),
            address=self.store_addr_inp.toPlainText().strip(),
            contact=self.store_contact_inp.text().strip(),
            gst=self.store_gst_inp.text().strip()
        )
        QtWidgets.QMessageBox.information(self, "Saved", "Store details updated.")

    def save_all_settings(self):
        self.set_store_info(
            store_name=self.store_name_inp.text().strip(),
            address=self.store_addr_inp.toPlainText().strip(),
            contact=self.store_contact_inp.text().strip(),
            gst=self.store_gst_inp.text().strip()
        )
        self.set_setting("theme", "dark" if self.theme_combo2.currentIndex() == 0 else "light")
        self.set_setting("bill_type", self.bill_type_combo.currentText())
        self.set_setting("gst_enabled", "1" if self.gst_enable_chk.isChecked() else "0")
        self.set_setting("gst_percent", self.gst_percent_inp.text().strip() or "0")
        QtWidgets.QMessageBox.information(self, "Settings", "All settings saved successfully.")

    # --------------------- Subscription + Monetag Ads ---------------------
    def is_subscribed(self) -> bool:
        if self.get_setting("subscription_active", "0") != "1":
            return False
        end = self.get_setting("subscription_end", "")
        if not end:
            return False
        try:
            return datetime.datetime.now() < datetime.datetime.fromisoformat(end)
        except Exception:
            return False

    def activate_subscription(self, plan: str, payment_id: str = ""):
        now = datetime.datetime.now()
        days = 30 if plan == "monthly" else 365
        end = now + datetime.timedelta(days=days)

        self.set_setting("subscription_active", "1")
        self.set_setting("subscription_plan", plan)
        self.set_setting("subscription_start", now.isoformat())
        self.set_setting("subscription_end", end.isoformat())
        if payment_id:
            self.set_setting("last_payment_id", payment_id)

        self._update_subscription_status_label()
        QtWidgets.QMessageBox.information(
            self, "Subscription Activated",
            f"{plan.title()} plan activated!\nValid until {end.strftime('%d-%b-%Y %H:%M')}\n\nAds are now disabled."
        )

    def cancel_subscription(self):
        """Immediately stop subscription → ads start again."""
        if not self.is_subscribed():
            QtWidgets.QMessageBox.information(self, "Subscription", "No active subscription to cancel.")
            return

        reply = QtWidgets.QMessageBox.question(
            self, "Cancel Subscription",
            "Are you sure you want to cancel?\n\nAds will start appearing again immediately.",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
        )
        if reply != QtWidgets.QMessageBox.StandardButton.Yes:
            return

        self.set_setting("subscription_active", "0")
        self.set_setting("subscription_plan", "")
        self.set_setting("subscription_end", "")
        self.set_setting("subscription_start", "")
        self.set_setting("pending_plan", "")
        self.set_setting("pending_link_id", "")

        self._update_subscription_status_label()
        QtWidgets.QMessageBox.information(self, "Cancelled",
                                          "Subscription cancelled.\nAds will now appear on every bill.")

    def _update_subscription_status_label(self):
        if not hasattr(self, "sub_status_lbl"):
            return
        if self.is_subscribed():
            end = self.get_setting("subscription_end", "")
            plan = self.get_setting("subscription_plan", "")
            try:
                end_dt = datetime.datetime.fromisoformat(end)
                self.sub_status_lbl.setText(
                    f"ACTIVE until {end_dt.strftime('%d-%b-%Y %H:%M')} ({plan})"
                )
            except Exception:
                self.sub_status_lbl.setText("ACTIVE")
        else:
            self.sub_status_lbl.setText("Free (ads on every bill)")

    def start_subscription(self, plan: str):
        amount_paise = 30000 if plan == "monthly" else 300000

        if "XXXX" in RAZORPAY_KEY_ID:
            QtWidgets.QMessageBox.critical(self, "Razorpay", "Hardcoded keys are still placeholders.")
            return

        try:
            import razorpay
            client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

            payment_link = client.payment_link.create({
                "amount": amount_paise,
                "currency": "INR",
                "accept_partial": False,
                "description": f"Invento+ {plan.title()} Subscription",
                "notify": {"sms": False, "email": False},
                "reminder_enable": False,
                "notes": {"plan": plan, "app": "Invento+"}
            })

            link_id = payment_link["id"]
            short_url = payment_link["short_url"]

            self.set_setting("pending_plan", plan)
            self.set_setting("pending_link_id", link_id)

            webbrowser.open(short_url)

            QtWidgets.QMessageBox.information(
                self, "Complete Payment",
                f"Payment page opened.\n\nPlan: {plan.title()}\nAmount: ₹{amount_paise // 100}\n\n"
                "After successful payment the subscription will activate automatically."
            )

            self._start_payment_polling(link_id, plan)

        except ImportError:
            QtWidgets.QMessageBox.critical(self, "Error", "pip install razorpay")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Razorpay Error", str(e))

    def _start_payment_polling(self, link_id: str, plan: str):
        if hasattr(self, "_payment_timer") and self._payment_timer.isActive():
            self._payment_timer.stop()

        self._payment_timer = QtCore.QTimer(self)
        self._poll_count = 0

        def check_status():
            self._poll_count += 1
            if self._poll_count > 90:  # ~6 minutes
                self._payment_timer.stop()
                return

            try:
                import razorpay
                client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
                link = client.payment_link.fetch(link_id)
                status = link.get("status", "")

                if status == "paid":
                    self._payment_timer.stop()
                    payments = link.get("payments", [])
                    payment_id = payments[0]["payment_id"] if payments else link_id
                    self.activate_subscription(plan, payment_id)
                elif status in ("cancelled", "expired"):
                    self._payment_timer.stop()
            except Exception as e:
                print("Poll error:", e)

        self._payment_timer.timeout.connect(check_status)
        self._payment_timer.start(4000)

    def show_monetag_ad(self):
        try:
            webbrowser.open(MONETAG_DIRECT_LINK)
        except Exception as e:
            print("Monetag ad failed:", e)

    def _change_password(self):
        if not self.current_user:
            QtWidgets.QMessageBox.warning(self, "Account", "Please login to change password.")
            return
        old = self.old_pass.text()
        new = self.new_pass.text()
        cfm = self.cfm_pass.text()
        if not old or not new:
            QtWidgets.QMessageBox.warning(self, "Account", "Enter old and new passwords.")
            return
        if new != cfm:
            QtWidgets.QMessageBox.warning(self, "Account", "New password and confirm do not match.")
            return
        # verify old
        row = run_query("SELECT password FROM users WHERE user_id=?", (self.current_user["user_id"],), fetch=True)
        if not row or row[0][0] != old:
            QtWidgets.QMessageBox.warning(self, "Account", "Old password is incorrect.")
            return
        run_query("UPDATE users SET password=? WHERE user_id=?", (new, self.current_user["user_id"]))
        QtWidgets.QMessageBox.information(self, "Account", "Password updated successfully.")
        self.old_pass.clear(); self.new_pass.clear(); self.cfm_pass.clear()

    def _save_appearance_settings(self):
        sel_theme = "dark" if self.theme_select.currentIndex() == 0 else "light"
        self.set_setting("theme", sel_theme)
        self.theme = sel_theme
        self.apply_theme()
        bill_choice = {0: "A", 1: "B", 2: "C"}[self.bill_type_select.currentIndex()]
        self.set_setting("bill_type", bill_choice)
        QtWidgets.QMessageBox.information(self, "Settings", "Appearance & Bill settings saved.")


    def _save_gst_settings(self):
        self.set_setting("gst_enabled", "1" if self.gst_enable_chk.isChecked() else "0")
        self.set_setting("gst_percent", str(self.gst_percent_inp.value()))
        QtWidgets.QMessageBox.information(self, "Settings", "GST settings saved.")

    # --------------------- Helpers used by login to init (safe stubs) ---------------------
    def purge_expired_baskets(self):
        # If you later implement saved baskets expiry, do it here
        pass

    # --------------------- END BillingMain ---------------------

def main():
    app = QtWidgets.QApplication(sys.argv)
    init_db()
    migrate_db()
    window = BillingMain()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    init_db()
    migrate_db()

    # --- License check BEFORE UI ---
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtGui import QIcon

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon("invento.ico"))   # ✅ set global app icon

    ok, msg = check_license_blocking()
    if not ok:
        # Block now and offer super-user unlock option
        QtWidgets.QMessageBox.critical(None, "License Error", msg)
        if QtWidgets.QMessageBox.question(None, "Unlock", "Do you want to attempt developer unlock?") == QtWidgets.QMessageBox.StandardButton.Yes:
            unlocked = superuser_unlock_dialog(None)
            if not unlocked:
                sys.exit(1)
            # attempt recheck
            ok2, msg2 = check_license_blocking()
            if not ok2:
                QtWidgets.QMessageBox.critical(None, "Still Blocked", msg2)
                sys.exit(1)
        else:
            sys.exit(1)

    # now open main window
    w = BillingMain()
    w.setWindowIcon(QIcon("invento.ico"))   # ✅ also set icon for window title
    w.show()
    sys.exit(app.exec())

