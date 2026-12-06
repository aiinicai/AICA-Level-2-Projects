import sys
import requests
from datetime import datetime
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTextEdit, QGroupBox, QComboBox, QMessageBox,
    QFrame, QGridLayout, QProgressBar
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QPalette

class FetchThread(QThread):
    finished = pyqtSignal(dict)
    def __init__(self, symbol):
        super().__init__()
        self.symbol = symbol

    def run(self):
        self.finished.emit(self.fetch_data(self.symbol))

    def fetch_data(self, symbol):
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json",
            "Referer": "https://www.nseindia.com/"
        }
        session = requests.Session()
        session.headers.update(headers)
        try:
            session.get("https://www.nseindia.com", timeout=10)
            import time
            time.sleep(0.8)

            # Indices
            resp = session.get("https://www.nseindia.com/api/allIndices", timeout=12)
            if resp.status_code != 200:
                return {"success": False, "error": "NSE blocked request"}
            data = resp.json()
            spot = vix = None
            for item in data.get("data", []):
                if item.get("index") == "INDIA VIX":
                    vix = float(item.get("last", 0))
                if symbol == "NIFTY" and item.get("index") == "NIFTY 50":
                    spot = float(item.get("last", 0))
                elif symbol == "BANKNIFTY" and item.get("index") == "NIFTY BANK":
                    spot = float(item.get("last", 0))
                elif symbol == "SENSEX" and item.get("index") == "SENSEX":
                    spot = float(item.get("last", 0))

            # Option chain (works better for NIFTY/BANKNIFTY)
            chain_symbol = "NIFTY" if symbol == "NIFTY" else "BANKNIFTY" if symbol == "BANKNIFTY" else "SENSEX"
            oc = session.get(f"https://www.nseindia.com/api/option-chain-indices?symbol={chain_symbol}", timeout=15)
            pcr = 1.1
            atm_iv = vix or 15
            call_chg = put_chg = 0
            if oc.status_code == 200 and oc.text.strip():
                try:
                    oc_data = oc.json()
                    rows = oc_data.get("records", {}).get("data", [])
                    ce_oi = pe_oi = ce_ch = pe_ch = 0
                    for r in rows:
                        ce = r.get("CE") or {}
                        pe = r.get("PE") or {}
                        ce_oi += ce.get("openInterest", 0)
                        pe_oi += pe.get("openInterest", 0)
                        ce_ch += ce.get("changeinOpenInterest", 0)
                        pe_ch += pe.get("changeinOpenInterest", 0)
                    pcr = pe_oi / ce_oi if ce_oi else 1.1
                    call_chg, put_chg = int(ce_ch), int(pe_ch)
                except:
                    pass

            return {
                "success": True,
                "symbol": symbol,
                "spot": round(spot or 0, 2),
                "vix": round(vix or 14, 1),
                "pcr": round(pcr, 2),
                "atm_iv": round(atm_iv, 1),
                "call_oi_chg": call_chg,
                "put_oi_chg": put_chg,
                "time": datetime.now().strftime("%H:%M:%S")
            }
        except Exception as e:
            return {"success": False, "error": str(e)}


class FlashyApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NiftyThetaAI • Multi Index Dashboard")
        self.setMinimumSize(900, 700)
        self.setStyleSheet("""
            QMainWindow { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #0f172a, stop:1 #1e293b); }
            QLabel { color: #e2e8f0; }
            QPushButton { 
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #06b6d4, stop:1 #3b82f6);
                color: white; border-radius: 8px; padding: 10px 16px; font-weight: bold; font-size: 13px;
            }
            QPushButton:hover { background: #0891b2; }
            QPushButton:disabled { background: #475569; }
            QGroupBox { 
                color: #38bdf8; font-weight: bold; border: 1px solid #334155; border-radius: 10px; 
                margin-top: 10px; padding-top: 10px; background: rgba(15,23,42,0.7);
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
            QTextEdit { background: #0f172a; color: #a5f3fc; border: 1px solid #334155; border-radius: 8px; padding: 8px; }
            QComboBox { background: #1e293b; color: white; border: 1px solid #475569; border-radius: 6px; padding: 6px; }
        """)
        self.init_ui()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 16, 20, 16)

        # Header
        header = QLabel("⚡ NIFTYTHETAAI")
        header.setFont(QFont("Segoe UI", 26, QFont.Weight.Bold))
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.setStyleSheet("color: #22d3ee; letter-spacing: 2px;")
        layout.addWidget(header)

        sub = QLabel("Multi-Index Regime Analyzer  •  Nifty • BankNifty • Sensex")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setStyleSheet("color: #94a3b8; font-size: 13px;")
        layout.addWidget(sub)

        # Controls
        ctrl = QHBoxLayout()
        self.symbol_combo = QComboBox()
        self.symbol_combo.addItems(["NIFTY", "BANKNIFTY", "SENSEX"])
        self.symbol_combo.setFixedWidth(160)
        ctrl.addWidget(QLabel("Index:"))
        ctrl.addWidget(self.symbol_combo)
        ctrl.addStretch()

        self.fetch_btn = QPushButton("🔄  Fetch Live Data")
        self.fetch_btn.clicked.connect(self.start_fetch)
        ctrl.addWidget(self.fetch_btn)
        layout.addLayout(ctrl)

        self.status = QLabel("Ready • Select index and fetch")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("color: #fbbf24; font-size: 12px;")
        layout.addWidget(self.status)

        # Metrics cards
        cards = QHBoxLayout()
        self.spot_card = self.make_card("SPOT", "—")
        self.vix_card = self.make_card("VIX", "—")
        self.pcr_card = self.make_card("PCR", "—")
        self.iv_card = self.make_card("ATM IV", "—")
        for c in [self.spot_card, self.vix_card, self.pcr_card, self.iv_card]:
            cards.addWidget(c)
        layout.addLayout(cards)

        # Analyze
        self.analyze_btn = QPushButton("⚡  Analyze Regime")
        self.analyze_btn.setStyleSheet("""
            QPushButton { 
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:1 #34d399);
                font-size: 15px; padding: 12px;
            }
            QPushButton:hover { background: #059669; }
        """)
        self.analyze_btn.clicked.connect(self.analyze)
        layout.addWidget(self.analyze_btn)

        # Result
        result_box = QGroupBox("SIMPLE RESULT")
        r_layout = QVBoxLayout()
        self.result = QTextEdit()
        self.result.setReadOnly(True)
        self.result.setMinimumHeight(220)
        r_layout.addWidget(self.result)
        result_box.setLayout(r_layout)
        layout.addWidget(result_box)

        footer = QLabel("Educational tool only  •  Not investment advice  •  Data from NSE")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setStyleSheet("color: #64748b; font-size: 10px;")
        layout.addWidget(footer)

    def make_card(self, title, value):
        frame = QFrame()
        frame.setStyleSheet("""
            QFrame { background: #1e293b; border-radius: 10px; border: 1px solid #334155; }
        """)
        v = QVBoxLayout(frame)
        t = QLabel(title)
        t.setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: bold;")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        val = QLabel(value)
        val.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        val.setStyleSheet("color: #22d3ee;")
        val.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
        v.addWidget(val)
        frame.value_label = val
        return frame

    def start_fetch(self):
        self.fetch_btn.setEnabled(False)
        self.status.setText("Fetching from NSE...")
        symbol = self.symbol_combo.currentText()
        self.thread = FetchThread(symbol)
        self.thread.finished.connect(self.on_fetched)
        self.thread.start()

    def on_fetched(self, data):
        self.fetch_btn.setEnabled(True)
        if data.get("success"):
            self.current = data
            self.spot_card.value_label.setText(str(data["spot"]))
            self.vix_card.value_label.setText(str(data["vix"]))
            self.pcr_card.value_label.setText(str(data["pcr"]))
            self.iv_card.value_label.setText(str(data["atm_iv"]))
            self.status.setText(f"Updated {data['time']} • {data['symbol']}")
        else:
            self.status.setText("Fetch failed")
            QMessageBox.warning(self, "Error", data.get("error", "Could not fetch data"))

    def analyze(self):
        if not hasattr(self, "current"):
            QMessageBox.information(self, "Info", "Fetch data first")
            return
        d = self.current
        vix = d["vix"]
        pcr = d["pcr"]
        score = 50
        if vix < 13: score += 25
        elif vix > 17: score -= 20
        if 1.05 <= pcr <= 1.35: score += 20
        elif pcr < 0.9 or pcr > 1.5: score -= 15
        range_prob = max(25, min(85, score))

        if range_prob >= 65:
            regime = "RANGE-BOUND SETUP"
            color = "#34d399"
            advice = "Good day to sell options"
            reason = f"Low VIX ({vix}) + balanced PCR ({pcr}) → time decay friendly"
        elif range_prob >= 48:
            regime = "MIXED / CAUTIOUS"
            color = "#fbbf24"
            advice = "Small size only"
            reason = "Average conditions. Prefer reduced position."
        else:
            regime = "AVOID SHORT PREMIUM"
            color = "#f87171"
            advice = "Stay out of short options"
            reason = f"High volatility risk (VIX {vix})"

        html = f"""
        <div style='font-family:Segoe UI; font-size:14px;'>
            <p style='font-size:18px; color:{color}; font-weight:bold;'>{regime}</p>
            <p><b>Range probability:</b> {range_prob}%</p>
            <p><b>Advice:</b> {advice}</p>
            <p><b>Reason:</b> {reason}</p>
            <p><b>Index:</b> {d['symbol']} @ {d['spot']}</p>
            <hr style='border:1px solid #334155;'>
            <p style='color:#94a3b8;'>Watch: VIX spike or PCR extreme → exit or reduce</p>
        </div>
        """
        self.result.setHtml(html)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = FlashyApp()
    window.show()
    sys.exit(app.exec())
