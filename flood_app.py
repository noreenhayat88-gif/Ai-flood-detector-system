import sys
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout,
                               QVBoxLayout, QPushButton, QLabel, QFrame,
                               QStackedWidget, QButtonGroup)
from PySide6.QtCore import Qt

SCREENS = ["In the flood", "Rescue team", "Forecast", "Route plan"]

STYLE = """
QWidget#root { background: #0f1720; }
QLabel { color: #e5ecf2; }
QLabel#title { font-size: 22px; font-weight: bold; }
QLabel#subtitle { color: #8a97a3; font-size: 12px; }
QFrame#mapBox, QFrame#panel {
    background: #17212c; border: 1px solid #263445; border-radius: 12px;
}
QPushButton {
    background: #1d2a38; color: #e5ecf2; border: 1px solid #263445;
    border-radius: 8px; padding: 8px 14px;
}
QPushButton:hover { background: #26384a; }
QPushButton:checked { background: #0b5cad; border-color: #0b5cad; font-weight: bold; }
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Flood Safe Route Planner")
        self.resize(1280, 760)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        outer.addLayout(self.build_header())

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self.build_map_area(), 3)    # map gets 3 parts of the width
        body.addWidget(self.build_side_panel(), 2)  # panel gets 2 parts
        outer.addLayout(body, 1)

        self.show_screen(0)

    def build_header(self):
        row = QHBoxLayout()
        text = QVBoxLayout()
        title = QLabel("Flood Safe Route Planner")
        title.setObjectName("title")
        sub = QLabel("Example town. Choose your screen at the top right.")
        sub.setObjectName("subtitle")
        text.addWidget(title)
        text.addWidget(sub)
        row.addLayout(text)
        row.addStretch()

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)          # only one button highlighted
        for i, name in enumerate(SCREENS):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, n=i: self.show_screen(n))
            self.group.addButton(btn, i)
            row.addWidget(btn)
        return row

    def build_map_area(self):
        box = QFrame()
        box.setObjectName("mapBox")
        lay = QVBoxLayout(box)
        note = QLabel("Map goes here (Phase 4)")
        note.setAlignment(Qt.AlignCenter)
        lay.addWidget(note)
        return box

    def build_side_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        lay = QVBoxLayout(panel)
        self.stack = QStackedWidget()          # shows one page at a time
        for name in SCREENS:
            page = QLabel(f"{name} panel")
            page.setAlignment(Qt.AlignCenter)
            self.stack.addWidget(page)
        lay.addWidget(self.stack)
        return panel

    def show_screen(self, index):
        self.stack.setCurrentIndex(index)
        self.group.button(index).setChecked(True)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())