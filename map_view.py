
from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter, QColor
from PySide6.QtCore import QRectF

import flood_planner as fp

ROAD = QColor("#f2ede0")
GROUND = QColor("#c7ddad")
BUILDING = QColor("#c97b63")
RIVER = QColor("#4a7fc0")
BRIDGE = QColor("#8a6b45")


class MapView(QWidget):
    def __init__(self, town):
        super().__init__()
        self.town = town
        self.setMinimumSize(400, 300)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # size of one square, so the whole grid fits the widget
        cell = min(self.width() / fp.COLS, self.height() / fp.ROWS)
        # shift so the grid sits in the middle
        x0 = (self.width() - cell * fp.COLS) / 2
        y0 = (self.height() - cell * fp.ROWS) / 2

        for r in range(fp.ROWS):
            for c in range(fp.COLS):
                in_valley = abs(c - fp.RIVER_COL) <= 4
                if self.town.building[r][c]:
                    colour = BUILDING
                elif in_valley and r in fp.BRIDGES:
                    colour = BRIDGE
                elif in_valley:
                    colour = RIVER
                elif r % 4 == 0 or c % 4 == 0:
                    colour = ROAD
                else:
                    colour = GROUND
                p.fillRect(QRectF(x0 + c * cell, y0 + r * cell, cell, cell), colour)