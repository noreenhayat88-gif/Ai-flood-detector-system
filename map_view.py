from PySide6.QtWidgets import QWidget
from PySide6.QtGui import (QPainter, QColor, QFont, QFontMetricsF, QPen,
                           QPainterPath, QPolygonF)
from PySide6.QtCore import QRectF, Qt, QPointF, Signal

import flood_planner as fp
import navigation as nav

ROAD = QColor("#f2ede0")
GROUND = QColor("#c7ddad")
BUILDING = QColor("#c97b63")
BRIDGE = QColor("#8a6b45")
DEEP = QColor("#0d1f5c")
HAZARD = QColor("#8c1f1f")
SEARCHED = QColor(255, 204, 26, 100)

# one colour + line weight per algorithm, so the five routes can be told apart
ALGO_STYLE = {"BFS": ("#2f6fdb", 9.0), "DFS": ("#8e44ad", 7.5), "UCS": ("#1f9d55", 6.0),
              "Greedy": ("#e0a100", 4.5), "A*": ("#d9411e", 3.0)}


def water_colour(depth):
    """Light blue for shallow water, darker blue as it gets deeper."""
    t = min(depth / fp.BLOCK_DEPTH, 1.0)
    return QColor(int(170 - 130 * t), int(210 - 120 * t), int(245 - 85 * t))


class MapView(QWidget):
    routeChanged = Signal()          # tells the window "the route was recomputed"

    def __init__(self, town):
        super().__init__()
        self.town = town
        self.level = 1.5
        self.mode = "resident"       # "resident" or "rescue"
        self.me = (6, 0)             # resident position (row, col)
        self.victim = (14, 24)       # rescue: victim position
        self.best = None             # resident: result of nav.best_shelter
        self.results = {}            # rescue: {algorithm name: plan result}
        self.closed = set()          # shelters marked full by hand
        self.blocked = set()         # roads blocked by the rescue team
        self.mobility = "Pedestrian"
        self.sos_cell = None
        self.tool = "victim"         # rescue click tool: "victim" or "block"
        self.algo = "A*"
        self.show_all = True
        self.show_search = False
        self.setMinimumSize(300, 200)
        self.refresh()

    # ---------- state setters (each one recomputes and redraws) ----------
    def set_level(self, level):
        self.level = level
        self.refresh()

    def set_mobility(self, name):
        self.mobility = name
        self.refresh()

    def set_mode(self, mode):
        self.mode = mode
        self.refresh()

    def set_me(self, cell):
        self.me = cell
        if self.sos_cell:
            self.sos_cell = self.victim = cell
        self.refresh()

    def set_tool(self, tool):
        self.tool = tool

    def set_algo(self, name):
        self.algo = name
        self.refresh()

    def set_show_all(self, on):
        self.show_all = on
        self.refresh()

    def set_show_search(self, on):
        self.show_search = on
        self.refresh()

    def toggle_closed(self, short):
        """Mark a shelter full by hand, or open it again."""
        self.closed ^= {short}
        self.refresh()

    def set_sos(self, on):
        self.sos_cell = self.me if on else None
        if on:
            self.victim = self.me
        self.refresh()

    def clear_all(self):
        """Reset: no blocked roads, no hand-closed shelters, no SOS."""
        self.blocked.clear()
        self.closed.clear()
        self.sos_cell = None
        self.refresh()

    # ---------- the engine call ----------
    def refresh(self):
        """Recompute with the engine, then redraw."""
        grid = nav.mobility_grid(self.town, self.level, self.mobility, self.blocked)
        if self.mode == "rescue":
            self.results = {name: nav.plan_to(self.town, grid, name, nav.BASE, self.victim)
                            for name in fp.ALGORITHMS}
        else:
            self.best = nav.best_shelter(self.town, grid, self.me, self.level, self.closed)
        self.routeChanged.emit()
        self.update()

    # ---------- mouse ----------
    def geometry_cells(self):
        cell = min(self.width() / fp.COLS, self.height() / fp.ROWS)
        x0 = (self.width() - cell * fp.COLS) / 2
        y0 = (self.height() - cell * fp.ROWS) / 2
        return cell, x0, y0

    def mousePressEvent(self, event):
        cell, x0, y0 = self.geometry_cells()
        col = int((event.position().x() - x0) // cell)
        row = int((event.position().y() - y0) // cell)
        if not (0 <= row < fp.ROWS and 0 <= col < fp.COLS):
            return
        if self.mode == "rescue":
            if self.tool == "victim":
                self.victim = (row, col)
            elif not self.town.building[row][col]:
                self.blocked ^= {(row, col)}          # add if missing, remove if present
        else:
            self.me = (row, col)
            if self.sos_cell:
                self.sos_cell = self.victim = self.me
        self.refresh()

    # ---------- drawing helpers ----------
    def draw_label(self, p, text, cx, cy, size, bold=True):
        """A small white box with text, centred on pixel (cx, cy)."""
        font = QFont("Segoe UI", size)
        font.setBold(bold)
        p.setFont(font)
        fm = QFontMetricsF(font)
        w = fm.horizontalAdvance(text) + 10
        h = fm.height() + 4
        box = QRectF(cx - w / 2, cy - h / 2, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawRoundedRect(box, 4, 4)
        p.setPen(QColor("#33414d"))
        p.drawText(box, Qt.AlignCenter, text)

    def side_label(self, p, text, col, cx, cy, cell):
        """Label on the side of the marker that has room."""
        side = 1 if col < fp.COLS / 2 else -1
        self.draw_label(p, text, cx + side * cell * 3.4, cy, max(7, int(cell * 0.3)))

    def draw_labels(self, p, x0, y0, cell):
        def px(col, row):
            return x0 + (col + 0.5) * cell, y0 + (row + 0.5) * cell

        size = max(7, int(cell * 0.32))
        for text, col, row in (("WEST BANK", 4.5, 1.5), ("EAST BANK", 23.5, 1.5)):
            self.draw_label(p, text, *px(col, row), size + 1)
        for row, name in nav.BRIDGE_NAMES.items():
            self.draw_label(p, name.upper(), *px(fp.RIVER_COL, int(row) - 1), size)
        for name, col, row in nav.STREETS:
            self.draw_label(p, name, *px(col, row), size - 1, bold=False)
        self.draw_label(p, "RIVER", *px(fp.RIVER_COL, 10), size + 2)

    def draw_building_art(self, p, x0, y0, cell):
        """Small, calm shop / house / office pictures on some buildings. Drawing only."""
        if cell < 14:
            return
        s = 0.8                                       # pictures use 80% of the square
        pad = cell * (1 - s) / 2
        u = cell * s                                  # size of the picture area
        p.setPen(Qt.NoPen)
        for r in range(fp.ROWS):
            for c in range(fp.COLS):
                if not self.town.building[r][c] or (r, c) in self.blocked:
                    continue
                kind = (r * 7 + c * 3) % 6            # fixed pattern, never changes
                if kind in (4, 5):                    # about 1 in 3: plain wall, no picture
                    continue
                x, y = x0 + c * cell + pad, y0 + r * cell + pad
                # soft darker base so the wall does not look flat
                p.setBrush(QColor(150, 78, 60, 110))
                p.drawRect(QRectF(x0 + c * cell, y0 + r * cell + cell * 0.82, cell, cell * 0.18))
                if kind in (0, 3):                    # shop: teal awning, window, door
                    n = 4
                    w = u * 0.76 / n
                    for i in range(n):
                        p.setBrush(QColor("#f8f4ec") if i % 2 else QColor("#1f8a8a"))
                        p.drawRect(QRectF(x + u * 0.12 + i * w, y + u * 0.14, w, u * 0.24))
                    p.setBrush(QColor("#a8d8f0"))
                    p.drawRect(QRectF(x + u * 0.18, y + u * 0.46, u * 0.34, u * 0.30))
                    p.setBrush(QColor("#4a2a20"))
                    p.drawRect(QRectF(x + u * 0.60, y + u * 0.46, u * 0.22, u * 0.40))
                elif kind == 1:                       # house: roof, wall, door
                    p.setBrush(QColor("#5b4a8a"))
                    p.drawPolygon(QPolygonF([QPointF(x + u * 0.50, y + u * 0.10),
                                             QPointF(x + u * 0.90, y + u * 0.46),
                                             QPointF(x + u * 0.10, y + u * 0.46)]))
                    p.setBrush(QColor("#f1dfc2"))
                    p.drawRect(QRectF(x + u * 0.20, y + u * 0.46, u * 0.60, u * 0.40))
                    p.setBrush(QColor("#4a2a20"))
                    p.drawRect(QRectF(x + u * 0.43, y + u * 0.60, u * 0.14, u * 0.26))
                else:                                 # office block: lit windows
                    p.setBrush(QColor("#fde68a"))
                    for i in range(2):
                        for j in range(3):
                            p.drawRect(QRectF(x + u * (0.22 + i * 0.33),
                                              y + u * (0.14 + j * 0.25),
                                              u * 0.22, u * 0.16))

    def draw_path(self, p, path, colour, width, x0, y0, cell, outline=False):
        qp = QPainterPath()
        for i, (r, c) in enumerate(path):
            pt = QPointF(x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell)
            if i == 0:
                qp.moveTo(pt)
            else:
                qp.lineTo(pt)
        p.setBrush(Qt.NoBrush)
        if outline:
            p.setPen(QPen(QColor(255, 255, 255, 210), width + cell * 0.14,
                          Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(qp)
        p.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(qp)

    def draw_route(self, p, x0, y0, cell):
        if self.mode == "rescue":
            if not self.results:
                return
            if self.show_all:
                # widest first, so the narrower lines stay visible on top
                routes = [(r["path"], ALGO_STYLE[n][0], ALGO_STYLE[n][1])
                          for n, r in self.results.items() if r["path"]]
            else:
                r = self.results[self.algo]
                routes = [(r["path"], ALGO_STYLE[self.algo][0], 3.5)] if r["path"] else []
            for k, (path, colour, w) in enumerate(routes):
                self.draw_path(p, path, colour, cell * w / 20, x0, y0, cell, outline=(k == 0))
        elif self.best:
            self.draw_path(p, self.best["path"], "#d9411e", cell * 0.18, x0, y0, cell, outline=True)

    def draw_markers(self, p, x0, y0, cell):
        font = QFont("Segoe UI", max(7, int(cell * 0.34)))
        font.setBold(True)

        for short, name, (r, c) in nav.SHELTERS:
            full = nav.shelter_full(short, self.level, self.closed)
            cx, cy = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
            p.setPen(QPen(QColor("#1b1b1b"), 1.5))
            p.setBrush(QColor("#b3261e") if full else QColor("#e8a317"))
            p.drawEllipse(QPointF(cx, cy), cell * 0.55, cell * 0.55)
            p.setPen(QColor("white") if full else QColor("black"))
            p.setFont(font)
            p.drawText(QRectF(cx - cell, cy - cell, 2 * cell, 2 * cell), Qt.AlignCenter, short[-1])

        if self.mode == "rescue":
            # rescue base: blue square with a white cross
            r, c = nav.BASE
            cx, cy = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
            box = QRectF(cx - cell * 0.55, cy - cell * 0.55, cell * 1.1, cell * 1.1)
            p.setPen(QPen(QColor("#1b1b1b"), 1.5))
            p.setBrush(QColor("#2f6fdb"))
            p.drawRect(box)
            p.setPen(QColor("white"))
            p.setFont(font)
            p.drawText(box, Qt.AlignCenter, "+")
            self.side_label(p, "RESCUE BASE", c, cx, cy, cell)
            # victim: warning triangle
            r, c = self.victim
            cx, cy = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
            tri = QPolygonF([QPointF(cx, cy - cell * 0.8), QPointF(cx + cell * 0.7, cy + cell * 0.55),
                             QPointF(cx - cell * 0.7, cy + cell * 0.55)])
            p.setPen(QPen(QColor("#1b1b1b"), 1.5))
            p.setBrush(QColor("#ff7a55"))
            p.drawPolygon(tri)
            p.setPen(QColor("black"))
            p.setFont(font)
            p.drawText(QRectF(cx - cell, cy - cell * 0.6, 2 * cell, 1.6 * cell), Qt.AlignCenter, "!")
            self.side_label(p, "VICTIM", c, cx, cy, cell)
        else:
            r, c = self.me
            cx, cy = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
            p.setPen(QPen(QColor("#1b1b1b"), 1.5))
            p.setBrush(QColor("#1f9d55"))
            p.drawEllipse(QPointF(cx, cy), cell * 0.5, cell * 0.5)
            self.side_label(p, "YOU ARE HERE", c, cx, cy, cell)

        if self.sos_cell:
            r, c = self.sos_cell
            cx, cy = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#b3261e"), 3))
            p.drawEllipse(QPointF(cx, cy), cell * 1.0, cell * 1.0)
            self.draw_label(p, "SOS", cx, cy - cell * 1.6, max(7, int(cell * 0.3)))

    # ---------- the paint ----------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cell, x0, y0 = self.geometry_cells()

        for r in range(fp.ROWS):
            for c in range(fp.COLS):
                depth = self.town.depth(r, c, self.level)
                on_land = abs(c - fp.RIVER_COL) > 4
                if (r, c) in self.blocked:
                    colour = HAZARD
                elif self.town.building[r][c]:
                    colour = BUILDING
                elif depth >= fp.BLOCK_DEPTH:
                    colour = DEEP
                elif depth > 0:
                    colour = water_colour(depth)
                elif r in fp.BRIDGES and not on_land:
                    colour = BRIDGE
                elif on_land and (r % 4 == 0 or c % 4 == 0):
                    colour = ROAD
                else:
                    colour = GROUND
                p.fillRect(QRectF(x0 + c * cell, y0 + r * cell, cell, cell), colour)

        self.draw_building_art(p, x0, y0, cell)

        # rescue: tint every square the chosen algorithm looked at
        if self.mode == "rescue" and self.show_search and self.results:
            for r, c in self.results[self.algo]["order"]:
                p.fillRect(QRectF(x0 + c * cell, y0 + r * cell, cell, cell), SEARCHED)

        # white X on blocked roads
        p.setPen(QPen(QColor("white"), 2))
        for r, c in self.blocked:
            a = cell * 0.25
            cx, cy = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
            p.drawLine(QPointF(cx - a, cy - a), QPointF(cx + a, cy + a))
            p.drawLine(QPointF(cx - a, cy + a), QPointF(cx + a, cy - a))

        self.draw_route(p, x0, y0, cell)
        self.draw_markers(p, x0, y0, cell)
        self.draw_labels(p, x0, y0, cell)