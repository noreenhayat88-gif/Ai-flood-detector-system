import sys
import flood_planner as fp
import navigation as nav
from map_view import MapView, ALGO_STYLE

from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout,
                               QVBoxLayout, QPushButton, QLabel, QFrame,
                               QStackedWidget, QButtonGroup, QSlider,
                               QRadioButton, QCheckBox, QScrollArea)
from PySide6.QtGui import (QPainter, QColor, QPen, QFont, QLinearGradient,
                           QPainterPath, QPolygonF)
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF, Signal

SCREENS = ["In the flood", "Rescue team", "Forecast", "Route plan"]

# (normal colour, bright colour) for each screen button
SCREEN_COLOURS = [("#17503f", "#1f8a68"),   # In the flood - green
                  ("#18456b", "#2271b3"),   # Rescue team  - blue
                  ("#52407a", "#7656b8"),   # Forecast     - purple
                  ("#6e4a1d", "#b0742a")]   # Route plan   - brown

# (normal colour, bright colour) for the Travel by buttons
MOBILITY_COLOURS = {"Pedestrian": ("#7a4a14", "#d98324"),   # orange
                    "4x4":        ("#1c5a3a", "#2fa36b"),   # green
                    "Boat":       ("#1b4a7a", "#2f86d6")}   # blue

GOOD, WARN, BAD = "#17794a", "#c77d00", "#b3261e"
# brighter versions, for text on the dark background
GOOD_TXT, WARN_TXT, BAD_TXT = "#4ade80", "#fbbf24", "#f87171"

TOOL_HINT = {"victim": "Click anywhere on the map to place the victim.",
             "block": "Click a road square to block it. Click it again to unblock."}

STYLE = """
QWidget#root { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
               stop:0 #0a1022, stop:0.55 #12193a, stop:1 #0b2a3a); }
QLabel { color: #e5ecf2; }
QFrame#mapBox {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 rgba(91, 52, 170, 0.60), stop:1 rgba(30, 24, 82, 0.88));
    border: 1px solid rgba(167, 139, 250, 0.50);
    border-radius: 14px;
}
QFrame#panel {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 rgba(13, 148, 136, 0.42), stop:1 rgba(8, 40, 62, 0.90));
    border: 1px solid rgba(45, 212, 191, 0.50);
    border-radius: 14px;
}
QPushButton {
    background: #1d2a38; color: #e5ecf2; border: 1px solid #263445;
    border-radius: 8px; padding: 6px 16px; min-width: 56px;
}
QPushButton:hover { background: #26384a; }
QPushButton:checked { background: #0b5cad; border-color: #0b5cad; font-weight: bold; }
QPushButton#seg { padding: 8px 10px; min-width: 0px; }
QLabel#banner { color: white; font-size: 15px; font-weight: bold;
                border-radius: 8px; padding: 8px 12px; }
QLabel#details { color: #c9d4de; font-size: 12px; }
QLabel#insight { background: rgba(255,255,255,0.07); border: 1px solid rgba(255,255,255,0.12);
                 border-radius: 8px; padding: 8px 10px; color: #dbe5ee; font-size: 12px; }
QPushButton#sos { background: #b3261e; color: white; font-weight: bold;
                  font-size: 13px; padding: 12px; border: none; border-radius: 10px; }
QPushButton#sos:hover { background: #8f1d17; }
QPushButton#export { background: #0b5cad; color: white; font-weight: bold;
                     font-size: 13px; padding: 12px; border: none; border-radius: 10px; }
QPushButton#export:hover { background: #084a8e; }
QRadioButton, QCheckBox { color: #e5ecf2; font-size: 12px; spacing: 8px; }
QLabel#sosnote { color: #c9d4de; font-size: 11px; }
QLabel#section { color: #8a97a3; font-size: 10px; font-weight: bold; letter-spacing: 1px; }
QLabel#herotitle { background: transparent; color: white; font-size: 18px; font-weight: bold; }
QLabel#herosub { background: transparent; color: rgba(255,255,255,215); font-size: 12px; }
QLabel#cardcap { background: transparent; color: #8a97a3; font-size: 10px; font-weight: bold; }
QLabel#cardval { background: transparent; font-size: 20px; font-weight: bold; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,0.25); border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QLabel#title { font-size: 26px; font-weight: 800; letter-spacing: 0.5px; color: #e8f4ff; }
QLabel#subtitle { color: #7dd3fc; font-size: 12px; letter-spacing: 1px; }
QLabel#live { color: #4ade80; font-size: 11px; font-weight: bold; letter-spacing: 1px; }
QFrame#rule { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
              stop:0 rgba(45,212,191,0.0), stop:0.5 rgba(96,165,250,0.7), stop:1 rgba(167,139,250,0.0));
              max-height: 2px; min-height: 2px; border: none; }
"""


def banner_for(status, mobility):
    """Banner text, colour and advice, depending on how the person travels."""
    if mobility == "Boat":
        return "CLEAR ROUTE FOR BOAT", GOOD, ("Keep life jackets on. The red line follows the water. "
                                              "Carry the boat over the dry parts.")
    if status == "dry":
        return "SAFE: DRY ROUTE", GOOD, "Follow the red line to the shelter. The road is dry right now."
    if status == "wet":
        return "CAUTION: WATER ON ROUTE", WARN, ("Follow the red line and stay on the marked road. "
                                                 "Go slowly, with others if you can.")
    return "DANGER: DEEP WATER ON ROUTE", BAD, "Part of this route is too deep. Stay high and call for help."


def arrow(step):
    """Pick an arrow for one direction line."""
    main = step.split(" | ")[0]
    if main.startswith("Arrive"):
        return "✓"
    for word, sign in (("North", "↑"), ("East", "→"), ("South", "↓"), ("West", "←")):
        if word in main:
            return sign
    return "•"


def scrolled(page):
    """Put a panel page in a scroll area so it can shrink with the window."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setWidget(page)
    return area


class Logo(QWidget):
    """A small water-drop logo with waves. Drawing only."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(52, 52)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # rounded tile
        grad = QLinearGradient(0, 0, 52, 52)
        grad.setColorAt(0, QColor("#2dd4bf"))
        grad.setColorAt(1, QColor("#3b82f6"))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(0, 0, 52, 52), 14, 14)
        # drop
        drop = QPainterPath()
        drop.moveTo(26, 9)
        drop.cubicTo(38, 24, 41, 28, 41, 33)
        drop.cubicTo(41, 40, 34, 44, 26, 44)
        drop.cubicTo(18, 44, 11, 40, 11, 33)
        drop.cubicTo(11, 28, 14, 24, 26, 9)
        p.setBrush(QColor(255, 255, 255, 235))
        p.drawPath(drop)
        # waves inside the drop
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#2563eb"), 2.2, Qt.SolidLine, Qt.RoundCap))
        for y in (31, 37):
            wave = QPainterPath()
            wave.moveTo(16, y)
            wave.cubicTo(20, y - 4, 23, y + 4, 26, y)
            wave.cubicTo(29, y - 4, 32, y + 4, 36, y)
            p.drawPath(wave)


class Gauge(QWidget):
    """A shelter card with a capacity bar. Click it to mark the shelter full / open."""
    clicked = Signal(str)

    def __init__(self, short, name):
        super().__init__()
        self.short, self.name = short, name
        self.pct = 0
        self.setFixedHeight(50)
        self.setCursor(Qt.PointingHandCursor)

    def set_percent(self, pct):
        self.pct = pct
        self.update()

    def mousePressEvent(self, event):
        self.clicked.emit(self.short)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        p.setPen(QPen(QColor("#263445"), 1))
        p.setBrush(QColor("#1d2a38"))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, self.height() - 1), 10, 10)

        colour = QColor(GOOD_TXT) if self.pct < 70 else (QColor(WARN_TXT) if self.pct < 95 else QColor(BAD_TXT))
        bold = QFont("Segoe UI", 10)
        bold.setBold(True)
        p.setFont(bold)
        p.setPen(QColor("#e5ecf2"))
        p.drawText(QRectF(14, 6, 100, 18), Qt.AlignLeft | Qt.AlignVCenter, self.short)
        offset = p.fontMetrics().horizontalAdvance(self.short) + 22
        small = QFont("Segoe UI", 8)
        p.setFont(small)
        p.setPen(QColor("#8a97a3"))
        p.drawText(QRectF(offset, 6, 160, 18), Qt.AlignLeft | Qt.AlignVCenter, self.name)

        p.setFont(bold)
        p.setPen(colour)
        text = "FULL" if self.pct >= 100 else f"{self.pct}% full"
        p.drawText(QRectF(w - 114, 6, 100, 18), Qt.AlignRight | Qt.AlignVCenter, text)

        bar = QRectF(14, 31, w - 28, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a3745"))
        p.drawRoundedRect(bar, 4, 4)
        p.setBrush(colour)
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * self.pct / 100, bar.height()), 4, 4)


class StatCards(QWidget):
    """Three tiles: distance, travel time, deepest water on the route."""

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.vals, self.cards = {}, {}
        for key, caption, accent in (("dist", "DISTANCE", "#3b82f6"),
                                     ("time", "TRAVEL TIME", "#a78bfa"),
                                     ("depth", "DEEPEST WATER", GOOD_TXT)):
            card = QFrame()
            card.setObjectName("card")
            self.style_card(card, accent)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(2)
            cap = QLabel(caption)
            cap.setObjectName("cardcap")
            val = QLabel("-")
            val.setObjectName("cardval")
            cl.addWidget(cap)
            cl.addWidget(val)
            lay.addWidget(card, 1)
            self.vals[key] = val
            self.cards[key] = card

    @staticmethod
    def style_card(card, accent):
        card.setStyleSheet(f"QFrame#card {{ background: #1d2a38; border: 1px solid #263445; "
                           f"border-top: 3px solid {accent}; border-radius: 10px; }}")

    def set_values(self, dist, minutes, depth, status):
        self.vals["dist"].setText(f"{dist:,.0f} m")
        self.vals["time"].setText(f"{minutes:.1f} min")
        self.vals["depth"].setText(f"{depth:.1f} m")
        colour = {"dry": GOOD_TXT, "wet": WARN_TXT}.get(status, BAD_TXT)
        self.vals["depth"].setStyleSheet(f"color: {colour};")
        self.style_card(self.cards["depth"], colour)


class AlgoTable(QWidget):
    """Comparison table for the five algorithms, with a bar for squares searched."""
    ROW = 28

    def __init__(self):
        super().__init__()
        self.results = {}
        self.selected = "A*"
        self.setFixedHeight(28 + 5 * self.ROW + 4)

    def set_data(self, results, selected):
        self.results = results
        self.selected = selected
        self.update()

    def paintEvent(self, event):
        if not self.results:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        small = QFont("Segoe UI", 8)
        normal = QFont("Segoe UI", 10)
        bold = QFont("Segoe UI", 10)
        bold.setBold(True)

        steps_x = w * 0.33
        cost_x = steps_x + 52
        bar_x = steps_x + 120
        bar_right = w - 70

        # header
        p.setFont(small)
        p.setPen(QColor("#8a97a3"))
        p.drawText(QRectF(14, 0, 90, 24), Qt.AlignLeft | Qt.AlignVCenter, "ALGORITHM")
        p.drawText(QRectF(steps_x, 0, 44, 24), Qt.AlignRight | Qt.AlignVCenter, "STEPS")
        p.drawText(QRectF(cost_x, 0, 48, 24), Qt.AlignRight | Qt.AlignVCenter, "COST")
        p.drawText(QRectF(bar_x, 0, w - bar_x, 24), Qt.AlignLeft | Qt.AlignVCenter, "SQUARES SEARCHED")

        found = [r for r in self.results.values() if r["path"]]
        safest = min(r["cost"] for r in found) if found else None
        most = max(r["explored"] for r in self.results.values()) or 1

        for i, (name, r) in enumerate(self.results.items()):
            y = 28 + i * self.ROW
            cy = y + self.ROW / 2
            colour = QColor(ALGO_STYLE[name][0])
            row = QRectF(4, y + 2, w - 8, self.ROW - 4)
            if name == self.selected:
                fill = QColor(colour)
                fill.setAlpha(45)
                edge = QColor(colour)
                edge.setAlpha(190)
                p.setPen(QPen(edge, 1.2))
                p.setBrush(fill)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 10))
            p.drawRoundedRect(row, 8, 8)

            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(14, cy - 5, 10, 10), 3, 3)
            p.setFont(bold if name == self.selected else normal)
            p.setPen(QColor("#e5ecf2"))
            p.drawText(QRectF(32, y, 80, self.ROW), Qt.AlignLeft | Qt.AlignVCenter, name)

            if not r["path"]:
                p.setFont(small)
                p.setPen(QColor("#8a97a3"))
                p.drawText(QRectF(steps_x, y, w - steps_x - 12, self.ROW),
                           Qt.AlignLeft | Qt.AlignVCenter, "no route")
                continue

            p.setFont(normal)
            p.setPen(QColor("#e5ecf2"))
            p.drawText(QRectF(steps_x, y, 44, self.ROW), Qt.AlignRight | Qt.AlignVCenter, str(r["steps"]))
            is_safest = abs(r["cost"] - safest) < 1e-6
            p.setFont(bold if is_safest else normal)
            p.setPen(QColor(GOOD_TXT if is_safest else WARN_TXT))
            p.drawText(QRectF(cost_x, y, 48, self.ROW), Qt.AlignRight | Qt.AlignVCenter, f"{r['cost']:.1f}")

            track = QRectF(bar_x, cy - 4, max(bar_right - bar_x, 10), 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2a3745"))
            p.drawRoundedRect(track, 4, 4)
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(track.x(), track.y(), max(track.width() * r["explored"] / most, 4),
                                     track.height()), 4, 4)
            p.setFont(normal)
            p.setPen(QColor("#e5ecf2"))
            p.drawText(QRectF(bar_right + 6, y, 60, self.ROW), Qt.AlignRight | Qt.AlignVCenter,
                       str(r["explored"]))


class WaterTimeline(QWidget):
    """A horizontal water bar (0-6 m) with a marker at each bridge deck."""
    TOP = 6.0

    def __init__(self):
        super().__init__()
        self.level = 1.5
        self.setFixedHeight(104)

    def set_level(self, level):
        self.level = level
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        left, right = 14, w - 14

        def x(v):                                  # metres -> pixel
            return left + (min(v, self.TOP) / self.TOP) * (right - left)

        small = QFont("Segoe UI", 8)
        bold = QFont("Segoe UI", 9)
        bold.setBold(True)

        # header row
        p.setFont(small)
        p.setPen(QColor("#8a97a3"))
        p.drawText(QRectF(left, 0, 200, 18), Qt.AlignLeft | Qt.AlignVCenter, "WATER vs BRIDGES")
        big = QFont("Segoe UI", 12)
        big.setBold(True)
        p.setFont(big)
        p.setPen(QColor("#e5ecf2"))
        p.drawText(QRectF(right - 120, 0, 120, 18), Qt.AlignRight | Qt.AlignVCenter, f"{self.level:.2f} m")

        # the bar
        bar_y, bar_h = 50, 14
        track = QRectF(left, bar_y, right - left, bar_h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2a3745"))
        p.drawRoundedRect(track, 7, 7)
        grad = QLinearGradient(left, 0, right, 0)
        grad.setColorAt(0, QColor("#60a5fa"))
        grad.setColorAt(1, QColor("#1d4ed8"))
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(left, bar_y, max(x(self.level) - left, 4), bar_h), 7, 7)

        # scale ends
        p.setFont(small)
        p.setPen(QColor("#6b7885"))
        p.drawText(QRectF(left, bar_y + bar_h + 2, 40, 14), Qt.AlignLeft, "0 m")
        p.drawText(QRectF(right - 40, bar_y + bar_h + 2, 40, 14), Qt.AlignRight, f"{self.TOP:.0f} m")

        # bridge decks: labels alternate above / below so they never overlap
        for i, (row, deck) in enumerate(sorted(fp.BRIDGES.items(), key=lambda kv: kv[1])):
            name = nav.BRIDGE_NAMES.get(str(row), f"Bridge {row}")
            under = self.level > deck
            status = "UNDER WATER" if under else f"{deck - self.level:.2f} m clear"
            tx = x(deck)
            above = (i % 2 == 0)
            p.setPen(QPen(QColor("#c9a36b"), 2))
            if above:
                p.drawLine(QPointF(tx, bar_y - 8), QPointF(tx, bar_y + bar_h + 2))
            else:
                p.drawLine(QPointF(tx, bar_y - 2), QPointF(tx, bar_y + bar_h + 8))
            text = f"{name} ({deck:.1f} m): "
            p.setFont(bold)
            wt = p.fontMetrics().horizontalAdvance(text)
            p.setFont(small)
            ws = p.fontMetrics().horizontalAdvance(status)
            total = wt + ws
            sx = min(max(tx - total / 2, left), right - total)
            ty = bar_y - 26 if above else bar_y + bar_h + 12
            p.setFont(bold)
            p.setPen(QColor("#e5ecf2"))
            p.drawText(QRectF(sx, ty, wt + 4, 16), Qt.AlignLeft | Qt.AlignVCenter, text)
            p.setFont(small)
            p.setPen(QColor(BAD_TXT if under else GOOD_TXT))
            p.drawText(QRectF(sx + wt, ty, ws + 6, 16), Qt.AlignLeft | Qt.AlignVCenter, status)


class ForecastChart(QWidget):
    """Predicted water level for the next 12 hours, coloured by route status."""
    COLS = {"dry": GOOD_TXT, "wet": WARN_TXT, "deep": BAD_TXT, "none": "#8a97a3"}

    def __init__(self):
        super().__init__()
        self.rows = []
        self.setMinimumHeight(200)

    def set_rows(self, rows):
        self.rows = rows
        self.update()

    def paintEvent(self, event):
        if not self.rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left, right, top, bottom = 38, self.width() - 12, 12, self.height() - 28
        hours = nav.HOURS
        ymax = max(6.0, max(r["level"] for r in self.rows) + 0.4)

        def x(h):
            return left + (h + 0.5) / (hours + 1) * (right - left)

        def y(v):
            return bottom - v / ymax * (bottom - top)

        step = (right - left) / (hours + 1)
        for r in self.rows:                               # background = route state that hour
            c = QColor(self.COLS[r["status"]])
            c.setAlpha(55)
            p.fillRect(QRectF(x(r["h"]) - step / 2, top, step, bottom - top), c)

        small = QFont("Segoe UI", 8)
        p.setFont(small)
        for v in range(0, int(ymax) + 1):                 # y axis
            p.setPen(QColor("#6b7885"))
            p.drawText(QRectF(0, y(v) - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{v}")
        for h in range(0, hours + 1, 2):                  # x axis
            p.drawText(QRectF(x(h) - 15, bottom + 4, 30, 16), Qt.AlignCenter, f"{h}")
        p.setPen(QColor("#8a97a3"))
        p.drawText(QRectF(left, bottom + 14, right - left, 14), Qt.AlignCenter, "Hours from now")

        for row, deck in fp.BRIDGES.items():              # bridge deck lines
            p.setPen(QPen(QColor("#c9a36b"), 1.2, Qt.DashLine))
            p.drawLine(QPointF(left, y(deck)), QPointF(right, y(deck)))
            p.setPen(QColor("#c9a36b"))
            name = nav.BRIDGE_NAMES.get(str(row), "Bridge")
            p.drawText(QRectF(right - 130, y(deck) - 15, 128, 14), Qt.AlignRight, f"{name} deck")

        line = QPainterPath()                             # the water line
        for i, r in enumerate(self.rows):
            pt = QPointF(x(r["h"]), y(r["level"]))
            if i == 0:
                line.moveTo(pt)
            else:
                line.lineTo(pt)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#60a5fa"), 2.5))
        p.drawPath(line)
        p.setBrush(QColor("#60a5fa"))
        for r in self.rows:
            p.drawEllipse(QPointF(x(r["h"]), y(r["level"])), 3, 3)


class RoadPicture(QWidget):
    """A simple road from YOU to the shelter. Shows a bridge if the route crosses one."""

    def __init__(self):
        super().__init__()
        self.bridge = None
        self.shelter = "Shelter"
        self.setFixedHeight(130)

    def set_info(self, bridge, shelter):
        self.bridge = bridge
        self.shelter = shelter
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor("#263445"), 1))
        p.setBrush(QColor("#1d2a38"))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 12, 12)

        left, right = 28, w - 28
        road_y, road_h = h * 0.50, 26
        small = QFont("Segoe UI", 8)
        bold = QFont("Segoe UI", 9)
        bold.setBold(True)

        # grass strip behind the road
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2f6b4a"))
        p.drawRect(QRectF(left, road_y - 8, right - left, road_h + 16))

        # road (split in two if there is a bridge in the middle)
        p.setBrush(QColor("#3a4350"))
        if self.bridge:
            rx, rw = w / 2 - 50, 100
            p.setBrush(QColor("#2f6fdb"))                      # river
            p.drawRect(QRectF(rx, road_y - 14, rw, road_h + 28))
            p.setBrush(QColor("#3a4350"))
            p.drawRect(QRectF(left, road_y, rx - left, road_h))
            p.drawRect(QRectF(rx + rw, road_y, right - rx - rw, road_h))
            p.setBrush(QColor("#8a6b45"))                      # bridge deck
            p.drawRect(QRectF(rx - 6, road_y, rw + 12, road_h))
            p.setFont(bold)
            p.setPen(QColor("#e0b878"))
            p.drawText(QRectF(rx - 20, road_y - 34, rw + 40, 16), Qt.AlignCenter, self.bridge)
        else:
            p.drawRect(QRectF(left, road_y, right - left, road_h))

        # dashed centre line
        p.setPen(QPen(QColor("#f5e9a8"), 2, Qt.DashLine))
        p.drawLine(QPointF(left, road_y + road_h / 2), QPointF(right, road_y + road_h / 2))

        # YOU marker (left)
        p.setPen(QPen(QColor("#1b1b1b"), 1.5))
        p.setBrush(QColor("#1f9d55"))
        p.drawEllipse(QPointF(left + 6, road_y + road_h / 2), 9, 9)
        # shelter house (right)
        hx, hy = right - 6, road_y + road_h / 2
        p.setBrush(QColor("#e8a317"))
        p.drawPolygon(QPolygonF([QPointF(hx, hy - 22), QPointF(hx + 16, hy - 6), QPointF(hx - 16, hy - 6)]))
        p.drawRect(QRectF(hx - 12, hy - 6, 24, 18))

        # captions
        p.setFont(small)
        p.setPen(QColor("#c9d4de"))
        p.drawText(QRectF(left - 16, road_y + road_h + 12, 60, 16), Qt.AlignCenter, "YOU")
        p.drawText(QRectF(right - 50, road_y + road_h + 12, 100, 16), Qt.AlignCenter, self.shelter)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Flood Safe Route Planner")
        # size the window to the screen so nothing is cropped
        geo = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1200, int(geo.width() * 0.92)), min(700, int(geo.height() * 0.88)))
        self.move(geo.x() + (geo.width() - self.width()) // 2,
                  geo.y() + (geo.height() - self.height()) // 2)
        self.setMinimumSize(900, 520)
        self.town = fp.Town()
        self.level = 1.5
        self.mobility = "Pedestrian"
        self.rain = "Moderate"
        self.sos = False
        self.export_msg = ""
        self.timer = QTimer(self)
        self.timer.setInterval(800)             # water rises every 0.8 s
        self.timer.timeout.connect(self.tick)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(12)
        outer.addLayout(self.build_header())

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self.build_map_area(), 3)
        body.addWidget(self.build_side_panel(), 2)
        outer.addLayout(body, 1)

        self.map.routeChanged.connect(self.refresh_panel)
        self.show_screen(0)

    def build_header(self):
        wrap = QVBoxLayout()
        wrap.setSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(Logo())

        text = QVBoxLayout()
        text.setSpacing(2)
        title = QLabel("Flood Safe Route Planner")
        title.setObjectName("title")
        sub_row = QHBoxLayout()
        sub_row.setSpacing(10)
        sub = QLabel("AI SEARCH  -  A*  -  UCS  -  BFS  -  DFS  -  GREEDY")
        sub.setObjectName("subtitle")
        live = QLabel("\u25CF  LIVE SIMULATION")
        live.setObjectName("live")
        sub_row.addWidget(sub)
        sub_row.addWidget(live)
        sub_row.addStretch()
        text.addWidget(title)
        text.addLayout(sub_row)
        row.addLayout(text)
        row.addStretch()

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, name in enumerate(SCREENS):
            base, bright = SCREEN_COLOURS[i]
            btn = QPushButton(f"{i + 1}. {name}")
            btn.setCheckable(True)
            btn.setStyleSheet(
                f"QPushButton {{ background: {base}; border: 1px solid {bright}; border-radius: 10px;"
                f" padding: 12px 14px; font-weight: bold; }}"
                f"QPushButton:hover {{ background: {bright}; }}"
                f"QPushButton:checked {{ background: {bright}; border: 2px solid white; }}")
            btn.clicked.connect(lambda checked, n=i: self.show_screen(n))
            self.group.addButton(btn, i)
            row.addWidget(btn)
        wrap.addLayout(row)

        rule = QFrame()
        rule.setObjectName("rule")
        wrap.addWidget(rule)
        return wrap

    def build_map_area(self):
        box = QFrame()
        box.setObjectName("mapBox")
        lay = QVBoxLayout(box)

        row = QHBoxLayout()
        row.addWidget(QLabel("Water level"))
        self.slider = QSlider(Qt.Horizontal)
        # slider only holds whole numbers, so we store the level x 100
        self.slider.setRange(int(fp.LEVEL_MIN * 100), int(fp.LEVEL_MAX * 100))
        self.slider.setSingleStep(int(fp.LEVEL_STEP * 100))
        self.slider.setPageStep(int(fp.LEVEL_STEP * 100))
        self.slider.setValue(150)
        self.slider.valueChanged.connect(self.on_level)
        row.addWidget(self.slider, 1)
        self.level_label = QLabel("1.50 m")
        row.addWidget(self.level_label)
        lay.addLayout(row)

        self.map = MapView(self.town)

        # Travel by (hidden on the Forecast screen)
        self.mob_widget = QWidget()
        mob_row = QHBoxLayout(self.mob_widget)
        mob_row.setContentsMargins(0, 0, 0, 0)
        mob_row.addWidget(QLabel("Travel by:"))
        self.mob_group = QButtonGroup(self)
        for name in nav.MOBILITY:
            base, bright = MOBILITY_COLOURS.get(name, ("#26384a", "#3b5a7a"))
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setChecked(name == self.mobility)
            btn.setStyleSheet(
                f"QPushButton {{ background: {base}; border: 1px solid {bright}; border-radius: 9px;"
                f" padding: 7px 16px; font-weight: bold; }}"
                f"QPushButton:hover {{ background: {bright}; }}"
                f"QPushButton:checked {{ background: {bright}; border: 2px solid white; }}")
            btn.clicked.connect(lambda checked, n=name: self.on_mobility(n))
            self.mob_group.addButton(btn)
            mob_row.addWidget(btn)
        mob_row.addStretch()
        lay.addWidget(self.mob_widget)

        # Landmarks (only on "In the flood" and "Route plan") + flood controls
        ctl = QHBoxLayout()
        self.land_widget = QWidget()
        land_row = QHBoxLayout(self.land_widget)
        land_row.setContentsMargins(0, 0, 0, 0)
        for name, cell in nav.PRESETS.items():
            btn = QPushButton(name)
            btn.clicked.connect(lambda checked, c=cell: self.map.set_me(c))
            land_row.addWidget(btn)
        ctl.addWidget(self.land_widget)
        ctl.addStretch()
        self.play_btn = QPushButton("Start flood")
        self.play_btn.setStyleSheet(
            "QPushButton { background: #1c5a3a; border: 1px solid #2fa36b; border-radius: 9px; font-weight: bold; }"
            "QPushButton:hover { background: #2fa36b; }")
        self.play_btn.clicked.connect(self.toggle_play)
        reset_btn = QPushButton("Reset")
        reset_btn.setStyleSheet(
            "QPushButton { background: #7a2020; border: 1px solid #d94a4a; border-radius: 9px; font-weight: bold; }"
            "QPushButton:hover { background: #d94a4a; }")
        reset_btn.clicked.connect(self.reset)
        ctl.addWidget(self.play_btn)
        ctl.addWidget(reset_btn)
        lay.addLayout(ctl)

        lay.addWidget(self.map, 1)
        return box

    def build_side_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        lay = QVBoxLayout(panel)
        self.stack = QStackedWidget()

        # ---------- page 0: In the flood ----------
        flood = QWidget()
        fl = QVBoxLayout(flood)
        fl.setContentsMargins(4, 4, 4, 4)
        fl.setSpacing(10)

        # status hero card
        self.hero = QFrame()
        self.hero.setObjectName("hero")
        hl = QVBoxLayout(self.hero)
        hl.setContentsMargins(16, 12, 16, 12)
        hl.setSpacing(3)
        self.hero_title = QLabel("")
        self.hero_title.setObjectName("herotitle")
        self.hero_sub = QLabel("")
        self.hero_sub.setObjectName("herosub")
        self.hero_sub.setWordWrap(True)
        hl.addWidget(self.hero_title)
        hl.addWidget(self.hero_sub)
        fl.addWidget(self.hero)

        self.cards = StatCards()
        fl.addWidget(self.cards)

        self.details = QLabel("")
        self.details.setObjectName("details")
        self.details.setTextFormat(Qt.RichText)
        self.details.setWordWrap(True)
        fl.addWidget(self.details)

        self.section = QLabel("SHELTERS   -   click a card to mark it full or open")
        self.section.setObjectName("section")
        fl.addWidget(self.section)

        self.gauge_box = QWidget()
        gl = QVBoxLayout(self.gauge_box)
        gl.setContentsMargins(0, 0, 0, 0)
        gl.setSpacing(8)
        self.gauges = {}
        for short, name, _ in nav.SHELTERS:
            g = Gauge(short, name)
            g.clicked.connect(self.map.toggle_closed)
            self.gauges[short] = g
            gl.addWidget(g)
        fl.addWidget(self.gauge_box)

        self.timeline = WaterTimeline()
        fl.addWidget(self.timeline)

        fl.addStretch()

        self.sos_btn = QPushButton("EMERGENCY: I NEED HELP")
        self.sos_btn.setObjectName("sos")
        self.sos_btn.clicked.connect(self.toggle_sos)
        fl.addWidget(self.sos_btn)
        self.stack.addWidget(scrolled(flood))

        # ---------- page 1: Rescue team ----------
        rescue = QWidget()
        rl = QVBoxLayout(rescue)
        rl.setContentsMargins(4, 4, 4, 4)
        rl.setSpacing(6)

        self.r_hero = QFrame()
        self.r_hero.setObjectName("rhero")
        rhl = QVBoxLayout(self.r_hero)
        rhl.setContentsMargins(16, 12, 16, 12)
        rhl.setSpacing(3)
        self.r_title = QLabel("")
        self.r_title.setObjectName("herotitle")
        self.r_sub = QLabel("")
        self.r_sub.setObjectName("herosub")
        self.r_sub.setWordWrap(True)
        rhl.addWidget(self.r_title)
        rhl.addWidget(self.r_sub)
        rl.addWidget(self.r_hero)

        self.r_cards = StatCards()
        rl.addWidget(self.r_cards)

        cap = QLabel("WHEN I CLICK THE MAP")
        cap.setObjectName("section")
        rl.addWidget(cap)
        tool_row = QHBoxLayout()
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        for key, text in (("victim", "Set victim location"), ("block", "Block / unblock a road")):
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setChecked(key == "victim")
            b.clicked.connect(lambda checked, k=key: self.on_tool(k))
            self.tool_group.addButton(b)
            tool_row.addWidget(b)
        rl.addLayout(tool_row)
        self.r_hint = QLabel(TOOL_HINT["victim"])
        self.r_hint.setObjectName("sosnote")
        self.r_hint.setWordWrap(True)
        rl.addWidget(self.r_hint)

        cap2 = QLabel("ALGORITHM")
        cap2.setObjectName("section")
        rl.addWidget(cap2)
        algo_row = QHBoxLayout()
        algo_row.setSpacing(6)
        self.algo_group = QButtonGroup(self)
        self.algo_group.setExclusive(True)
        for name in fp.ALGORITHMS:
            colour = ALGO_STYLE[name][0]
            b = QPushButton(name)
            b.setCheckable(True)
            b.setChecked(name == "A*")
            b.setStyleSheet(
                f"QPushButton {{ padding: 6px 4px; min-width: 0px; border-bottom: 3px solid {colour}; }}"
                f"QPushButton:checked {{ background: {colour}; border-color: {colour}; color: white; }}")
            b.clicked.connect(lambda checked, n=name: self.map.set_algo(n))
            self.algo_group.addButton(b)
            algo_row.addWidget(b)
        rl.addLayout(algo_row)

        chk_row = QHBoxLayout()
        self.chk_all = QCheckBox("All 5 routes")
        self.chk_all.setChecked(True)
        self.chk_all.toggled.connect(self.map.set_show_all)
        self.chk_search = QCheckBox("Searched squares")
        self.chk_search.toggled.connect(self.map.set_show_search)
        chk_row.addWidget(self.chk_all)
        chk_row.addWidget(self.chk_search)
        chk_row.addStretch()
        rl.addLayout(chk_row)

        self.r_insight = QLabel("")
        self.r_insight.setObjectName("insight")
        self.r_insight.setTextFormat(Qt.RichText)
        self.r_insight.setWordWrap(True)
        rl.addWidget(self.r_insight)

        self.r_table = AlgoTable()
        rl.addWidget(self.r_table)
        note = QLabel("Green cost = safest route. Bars show how many squares each algorithm searched.")
        note.setObjectName("sosnote")
        note.setWordWrap(True)
        rl.addWidget(note)

        self.r_info = QLabel("")
        self.r_info.setObjectName("details")
        self.r_info.setWordWrap(True)
        rl.addWidget(self.r_info)
        rl.addStretch()
        self.stack.addWidget(scrolled(rescue))

        # ---------- page 2: Forecast ----------
        fc = QWidget()
        fcl = QVBoxLayout(fc)
        self.f_banner = QLabel("")
        self.f_banner.setObjectName("banner")
        fcl.addWidget(self.f_banner)
        ftip = QLabel("Expected rain (how fast the water rises):")
        ftip.setObjectName("sosnote")
        fcl.addWidget(ftip)
        self.rain_group = QButtonGroup(self)
        for name, rate in nav.RAIN.items():
            rb = QRadioButton(f"{name} rain: +{rate:.2f} m per hour")
            rb.setChecked(name == self.rain)
            rb.clicked.connect(lambda checked, n=name: self.on_rain(n))
            self.rain_group.addButton(rb)
            fcl.addWidget(rb)
        self.chart = ForecastChart()
        fcl.addWidget(self.chart, 1)
        self.f_info = QLabel("")
        self.f_info.setObjectName("details")
        self.f_info.setWordWrap(True)
        fcl.addWidget(self.f_info)
        self.stack.addWidget(scrolled(fc))

        # ---------- page 3: Route plan ----------
        plan = QWidget()
        pl = QVBoxLayout(plan)
        pl.setSpacing(8)
        self.p_banner = QLabel("")
        self.p_banner.setObjectName("banner")
        pl.addWidget(self.p_banner)
        self.p_cards = StatCards()
        pl.addWidget(self.p_cards)
        self.p_info = QLabel("")
        self.p_info.setObjectName("details")
        self.p_info.setTextFormat(Qt.RichText)
        self.p_info.setWordWrap(True)
        self.p_info.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        pl.addWidget(self.p_info)
        self.p_road = RoadPicture()
        pl.addWidget(self.p_road)
        pl.addStretch()
        self.p_msg = QLabel("")
        self.p_msg.setObjectName("sosnote")
        self.p_msg.setWordWrap(True)
        pl.addWidget(self.p_msg)
        export_btn = QPushButton("Export emergency packet (.txt)")
        export_btn.setObjectName("export")
        export_btn.clicked.connect(self.export_packet)
        pl.addWidget(export_btn)
        self.stack.addWidget(scrolled(plan))

        lay.addWidget(self.stack)
        return panel

    # ---------- screen switching ----------
    def show_screen(self, index):
        self.stack.setCurrentIndex(index)
        self.group.button(index).setChecked(True)
        self.mob_widget.setVisible(index != 2)
        self.land_widget.setVisible(index in (0, 3))
        self.export_msg = ""
        self.p_msg.setText("")
        self.map.set_mode("rescue" if index == 1 else "resident")   # also recomputes + updates panel

    def refresh_panel(self):
        index = self.stack.currentIndex()
        if index == 0:
            self.update_flood_panel()
        elif index == 1:
            self.update_rescue_panel()
        elif index == 2:
            self.update_forecast_panel()
        elif index == 3:
            self.update_plan_panel()

    # ---------- controls ----------
    def on_level(self, value):
        self.level = value / 100          # back to metres
        self.level_label.setText(f"{self.level:.2f} m")
        self.map.set_level(self.level)    # recomputes, then refreshes whichever panel is showing

    def on_mobility(self, name):
        self.mobility = name
        self.map.set_mobility(name)

    def on_rain(self, name):
        self.rain = name
        self.update_forecast_panel()

    def on_tool(self, key):
        self.map.set_tool(key)
        self.r_hint.setText(TOOL_HINT[key])

    def toggle_play(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play_btn.setText("Start flood")
            return
        if self.slider.value() >= self.slider.maximum():
            self.slider.setValue(self.slider.minimum())
        self.timer.start()
        self.play_btn.setText("Pause flood")

    def tick(self):
        step = int(fp.LEVEL_STEP * 100)
        if self.slider.value() + step > self.slider.maximum():
            self.timer.stop()
            self.play_btn.setText("Start flood")
        else:
            self.slider.setValue(self.slider.value() + step)

    def reset(self):
        self.timer.stop()
        self.play_btn.setText("Start flood")
        self.slider.setValue(int(fp.LEVEL_MIN * 100))
        self.sos = False
        self.sos_btn.setText("EMERGENCY: I NEED HELP")
        self.map.clear_all()

    def toggle_sos(self):
        self.sos = not self.sos
        self.sos_btn.setText("Cancel emergency request" if self.sos else "EMERGENCY: I NEED HELP")
        self.map.set_sos(self.sos)

    # ---------- hero cards ----------
    def style_hero(self, frame, colour):
        light = QColor(colour).lighter(125).name()
        frame.setStyleSheet(
            f"QFrame#{frame.objectName()} {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
            f"stop:0 {colour}, stop:1 {light}); border-radius: 12px; }}")

    def set_hero(self, title, sub, colour):
        self.style_hero(self.hero, colour)
        self.hero_title.setText(title)
        self.hero_sub.setText(sub)
        self.hero_sub.setVisible(bool(sub))

    # ---------- panel: In the flood ----------
    def show_normal_parts(self, on):
        for w in (self.section, self.gauge_box, self.timeline):
            w.setVisible(on)

    def show_emergency(self):
        r, c = self.map.me
        depth = self.town.depth(r, c, self.level)
        numbers = "".join(f"<tr><td><b>{num}</b></td><td>&nbsp;&nbsp;{label}</td></tr>"
                          for num, label in nav.EMERGENCY_NUMBERS)
        message = (f"FLOOD EMERGENCY. I need rescue. Location: {nav.where(self.map.me)} "
                   f"(map square row {r}, column {c}). Water around me: {depth:.1f} m.")
        self.set_hero("EMERGENCY: HELP REQUESTED",
                      "Your location is on the rescue team's map. This app cannot place a call, "
                      "so dial a number on your phone.", BAD)
        self.details.setText(
            "<b style='color:#f87171'>CALL NOW</b>"
            f"<table cellspacing='3'>{numbers}</table><br>"
            "<b style='color:#f87171'>MESSAGE TO SEND (SMS or WhatsApp)</b><br>"
            f"<table width='100%' cellpadding='8' bgcolor='#1d2a38'><tr><td>{message}</td></tr></table>")
        self.details.show()

    def update_flood_panel(self):
        self.timeline.set_level(self.level)
        for short, g in self.gauges.items():
            g.set_percent(nav.shelter_percent(short, self.level, self.map.closed))
        if self.sos:
            self.cards.hide()
            self.show_normal_parts(False)
            self.show_emergency()
            return
        self.show_normal_parts(True)
        best = self.map.best
        if best is None:
            self.cards.hide()
            self.set_hero("NO SAFE ROUTE",
                          "Water or full shelters cut you off. Go to the highest floor and call for rescue.",
                          BAD)
            self.details.hide()
            return
        if best["steps"] == 0:
            self.cards.hide()
            self.set_hero("YOU ARE AT A SHELTER", f"You are at {best['shelter']}. Stay here.", GOOD)
            self.details.hide()
            return
        m = nav.route_metrics(self.town, best["path"], self.level, self.mobility)
        status = nav.route_status(m, self.mobility)
        text, colour, advice = banner_for(status, self.mobility)
        self.set_hero(text, f"Go to {best['shelter']}  -  crossing: {nav.via(best['path'])}", colour)
        self.cards.show()
        self.cards.set_values(m["meters"], m["minutes"], m["max_depth"], status)
        home = self.home_note(self.map.me, "You are")
        self.details.setText((home + "<br><br>" if home else "") + advice)
        self.details.show()

    def home_note(self, cell, who):
        """Short message when a person is inside a building (at home): the route starts by walking out."""
        r, c = cell
        if not self.town.building[r][c]:
            return ""
        return (f"{who} inside a building (at home). The route starts by leaving the building "
                f"through the nearest street.")

    # ---------- panel: Rescue team ----------
    def update_rescue_panel(self):
        res = self.map.results
        if not res:
            return
        algo = self.map.algo
        chosen = res[algo]
        sos_here = self.map.sos_cell is not None and self.map.sos_cell == self.map.victim
        self.r_table.set_data(res, algo)

        vr, vc = self.map.victim
        where = f"Victim at row {vr}, col {vc}  -  blocked roads: {len(self.map.blocked)}"
        home = self.home_note(self.map.victim, "The victim is")

        # insight: safest route with the fewest squares searched
        found = [(n, x) for n, x in res.items() if x["path"]]
        if found:
            low = min(x["cost"] for _, x in found)
            safest = [(n, x) for n, x in found if abs(x["cost"] - low) < 1e-6]
            # fewest squares searched wins; on a tie prefer the algorithm that is GUARANTEED to find
            # the safest route (A* and UCS), then BFS, and Greedy / DFS last
            trust = {"A*": 0, "UCS": 1, "BFS": 2, "Greedy": 3, "DFS": 4}
            best_name, best_res = min(safest, key=lambda t: (t[1]["explored"], trust.get(t[0], 9)))
            self.r_insight.setText(
                f"<b>Best choice: {best_name}</b><br>"
                f"Safest cost {low:.1f}, {best_res['explored']} squares searched.")
            self.r_insight.show()
        else:
            self.r_insight.hide()

        if chosen["path"] is None:
            self.r_cards.hide()
            self.style_hero(self.r_hero, BAD)
            self.r_title.setText("SOS RECEIVED: NO ROUTE" if sos_here else "NO ROUTE TO VICTIM")
            self.r_sub.setText(where)
            self.r_info.setText((home + "\n" if home else "") +
                                f"Water or blocked roads cut the base off from the victim for a "
                                f"{self.mobility}. Remove a blocked road, lower the water, change the "
                                f"vehicle, or pick a spot next to a road.")
            return

        m = nav.route_metrics(self.town, chosen["path"], self.level, self.mobility)
        status = nav.route_status(m, self.mobility)
        self.style_hero(self.r_hero, BAD if sos_here else GOOD)
        self.r_title.setText("SOS RECEIVED: ROUTE FOUND" if sos_here else "ROUTE FOUND")
        self.r_sub.setText(where)
        self.r_cards.show()
        self.r_cards.set_values(m["meters"], m["minutes"], m["max_depth"], status)
        self.r_info.setText((home + "\n" if home else "") +
                            f"{algo} route by {self.mobility}  -  river crossing: "
                            f"{nav.via(chosen['path'])}  -  {chosen['explored']} squares searched")

    # ---------- panel: Forecast ----------
    def update_forecast_panel(self):
        rows = nav.forecast_rows(self.town, self.map.me, self.level, self.rain,
                                 self.mobility, self.map.blocked, self.map.closed)
        self.chart.set_rows(rows)
        outlook, change = nav.outlook(rows, self.mobility)
        status = change["status"] if change else rows[0]["status"]
        colour = {"dry": GOOD, "wet": WARN, "deep": BAD}.get(status, "#5b6672")
        if change is None:
            title = f"ROUTE {nav.status_text(rows[0]['status'], self.mobility).upper()} FOR {nav.HOURS} H"
        else:
            title = f"{nav.status_text(change['status'], self.mobility).upper()} IN {change['h']} H"
        self.f_banner.setText(title)
        self.f_banner.setStyleSheet(f"background: {colour};")
        lines = [f"Rain: {self.rain} (+{nav.RAIN[self.rain]:.2f} m per hour)",
                 f"Water now {self.level:.2f} m, in 6 h {rows[6]['level']:.2f} m, "
                 f"in 12 h {rows[12]['level']:.2f} m"]
        for row, name in nav.BRIDGE_NAMES.items():
            lines.append(nav.bridge_line(self.level, self.rain, row, name))
        if outlook.startswith("stays"):
            lines.append(f"Your route {outlook}.")
        else:
            lines.append(f"Your route is {outlook}.")
        extra = nav.crossing_change(rows)
        if extra:
            lines.append(extra)
        self.f_info.setText("<br>".join(lines))

    # ---------- panel: Route plan ----------
    def plan_route(self):
        """Best open shelter, or (if all are full) the closest one, plus a note."""
        best = self.map.best
        note = ""
        if best is None:
            grid = nav.mobility_grid(self.town, self.level, self.mobility, self.map.blocked)
            best = nav.best_shelter(self.town, grid, self.map.me, self.level, self.map.closed,
                                    use_capacity=False)
            if best:
                note = "All reachable shelters are full. This is the route to the closest one."
        return best, note

    def update_plan_panel(self):
        best, note = self.plan_route()
        if best is None:
            self.p_cards.hide()
            self.p_road.hide()
            self.p_banner.setText("NO ROUTE TO ANY SHELTER")
            self.p_banner.setStyleSheet(f"background: {BAD};")
            self.p_info.setText("Water or blocked roads cut you off. Press EMERGENCY on the first "
                                "screen and go to the highest floor.")
            self.p_msg.setText(self.export_msg)
            return
        m = nav.route_metrics(self.town, best["path"], self.level, self.mobility)
        status = nav.route_status(m, self.mobility)
        banner, colour, _ = banner_for(status, self.mobility)
        self.p_banner.setText("ROUTE PLAN: " + banner.split(":")[0].split(" FOR ")[0])
        self.p_banner.setStyleSheet(f"background: {colour};")
        steps = nav.steps_text(self.town, best["path"], self.level, best["shelter"])
        if len(steps) > 8:
            shown = steps[:7] + [f"... {len(steps) - 8} more in the exported file"] + steps[-1:]
        else:
            shown = steps
        self.p_cards.show()
        self.p_cards.set_values(m["meters"], m["minutes"], m["max_depth"], status)
        crossing = nav.via(best["path"])
        self.p_road.show()
        self.p_road.set_info(crossing if "Bridge" in crossing else None, best["short"])
        items = "".join(
            f"<tr><td style='color:#4ade80; font-size:16px'>{arrow(s)}&nbsp;&nbsp;</td>"
            f"<td>{s}</td></tr>" for s in shown)
        self.p_info.setText(
            f"<b>From:</b> {nav.where(self.map.me)}<br>"
            f"<b>To:</b> {best['shelter']}<br>"
            f"<b>Travel by:</b> {self.mobility}<br><br>"
            f"<b style='color:#8a97a3'>STEP BY STEP</b>"
            f"<table cellspacing='5'>{items}</table>")
        text = note + ("\n" if note and self.export_msg else "") + self.export_msg
        self.p_msg.setText(text)
        ok = self.export_msg.startswith("Saved")
        self.p_msg.setStyleSheet(f"color: {GOOD_TXT if ok else (BAD_TXT if self.export_msg else '#c9d4de')};")

    def export_packet(self):
        """Save the whole plan as a .txt file for offline use (Person 3's export code)."""
        best, _ = self.plan_route()
        steps = nav.steps_text(self.town, best["path"], self.level, best["shelter"]) if best else []
        rows = nav.forecast_rows(self.town, self.map.me, self.level, self.rain, self.mobility,
                                 self.map.blocked, self.map.closed)
        text = nav.build_packet(self.town, self.map.me, self.level, self.mobility, self.rain,
                                self.map.closed, best, steps, rows)
        try:
            self.export_msg = f"Saved: {nav.export_packet(text)}"
        except OSError as error:
            self.export_msg = f"Could not save the file: {error}"
        self.update_plan_panel()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())