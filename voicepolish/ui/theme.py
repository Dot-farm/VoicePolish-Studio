BG, PANEL, RAISED, LINE = "#101216", "#171a20", "#20242c", "#2c313b"
TEXT, MUTED, ACCENT, ENH, WARN = "#e6e8ec", "#8b93a1", "#4cc2ff", "#5ee0a0", "#ffb454"

QSS = f"""
QWidget {{ background:{BG}; color:{TEXT}; font-family:"Segoe UI","Inter",sans-serif; font-size:13px; }}
QFrame#card, QFrame#card QWidget {{ background:{PANEL}; }}
QFrame#card {{ border:1px solid {LINE}; border-radius:10px; }}
QListWidget#nav {{ background:{PANEL}; border:none; border-right:1px solid {LINE}; padding:8px; }}
QListWidget#nav::item {{ padding:12px 14px; border-radius:8px; color:{MUTED}; }}
QListWidget#nav::item:selected {{ background:{RAISED}; color:{TEXT}; border-left:3px solid {ACCENT}; }}
QListWidget {{ background:{PANEL}; border:1px solid {LINE}; border-radius:8px; outline:none; }}
QListWidget::item {{ padding:8px; }}
QListWidget::item:selected {{ background:{RAISED}; color:{TEXT}; }}
QPushButton {{ background:{RAISED}; border:1px solid {LINE}; border-radius:7px; padding:7px 14px; }}
QPushButton:hover {{ border-color:{ACCENT}; }}
QPushButton:disabled {{ color:#555c68; border-color:{LINE}; }}
QPushButton:checked {{ background:{ACCENT}; color:#06121a; }}
QPushButton#primary {{ background:{ACCENT}; color:#06121a; font-weight:600; border:none; }}
QPushButton#primary:disabled {{ background:#27424f; color:#6d7f8a; }}
QComboBox, QLineEdit, QDoubleSpinBox {{ background:{RAISED}; border:1px solid {LINE}; border-radius:6px; padding:5px; }}
QSlider::groove:horizontal {{ height:4px; background:{LINE}; border-radius:2px; }}
QSlider::sub-page:horizontal {{ background:{ACCENT}; border-radius:2px; }}
QSlider::handle:horizontal {{ background:{TEXT}; width:14px; margin:-5px 0; border-radius:7px; }}
QProgressBar {{ background:{RAISED}; border:none; border-radius:4px; height:8px; text-align:center; }}
QProgressBar::chunk {{ background:{ACCENT}; border-radius:4px; }}
QTableWidget {{ background:{PANEL}; gridline-color:{LINE}; border:1px solid {LINE}; }}
QHeaderView::section {{ background:{RAISED}; border:none; padding:6px; }}
QScrollBar:horizontal {{ height:10px; background:{PANEL}; }}
QScrollBar::handle:horizontal {{ background:{LINE}; border-radius:5px; min-width:30px; }}
QScrollArea {{ border:none; }}
QFrame#card QPushButton, QFrame#card QComboBox, QFrame#card QLineEdit {{ background:{RAISED}; }}
QFrame#card QPushButton#primary {{ background:{ACCENT}; color:#06121a; }}
QFrame#card QPushButton#primary:disabled {{ background:#27424f; color:#8ea3ae; }}
QFrame#card QSlider::sub-page:horizontal {{ background:{ACCENT}; }}
QLabel#h1 {{ font-size:24px; font-weight:700; }}
QLabel#h2 {{ font-size:15px; font-weight:600; }}
QLabel#muted {{ color:{MUTED}; }}
"""
