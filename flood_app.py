"""
Flood Safe Route Planner - the user interface (UI / UX)
=======================================================
This file only draws the screens and reacts to clicks. The thinking happens in:
    flood_planner.py   the town and the five search algorithms
    navigation.py      distance, travel time, mobility, shelters, directions, export

Four screens share one labelled map, one water level and one set of blocked roads:

  1. Person in flood -> click where you are (or pick a landmark) and get ONE safe
                        route, distance and travel time, shelter fill levels, a
                        forecast line and an EMERGENCY button.
  2. Rescue team     -> see SOS requests, mark blocked roads and compare all five
                        algorithms from the rescue base.
  3. Forecast        -> choose the expected rain and see the next 12 hours.
  4. Route plan      -> step-by-step directions and a button that saves the whole
                        emergency packet to a .txt file for offline use.

A dark strip at the very bottom shows the water depth and whether a square can be
crossed, for whatever square the cursor is on.

Needs:  pip install matplotlib      (numpy comes with it)
Run:    python flood_app.py         (keep all three .py files in the same folder)

This program cannot place a phone call. The emergency screen shows numbers to dial.
"""
import textwrap

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Polygon, Rectangle
from matplotlib.widgets import Button, CheckButtons, RadioButtons, Slider

import flood_planner as fp          # the search engine
import navigation as nav            # distance, ETA, mobility, shelters, directions, export

plt.rcParams["toolbar"] = "None"    # hide the zoom/pan toolbar so clicks always mean "pick a spot"

ROWS, COLS = fp.ROWS, fp.COLS
RIVER_X = fp.RIVER_COL
SHELTERS, BASE = nav.SHELTERS, nav.BASE

RAIN_LABELS = ["Light rain: +0.10 m per hour", "Moderate rain: +0.25 m per hour", "Heavy rain: +0.50 m per hour"]
HINT = "Click the map to set where you are. Move the cursor over any square to inspect it."

# ---- Colours ----------------------------------------------------------------
PAGE = "#eef3f7"
GROUND = (0.78, 0.87, 0.68)          # grass and empty plots
ROAD = (0.95, 0.93, 0.88)
BRIDGE_DECK = (0.54, 0.42, 0.27)
DEEP = (0.05, 0.12, 0.38)
HAZARD = (0.55, 0.12, 0.12)
ROOFS = ["#c97b63", "#d4a373", "#b5838d", "#8d99ae"]
GOOD, WARN, BAD, BLUE, GREY = "#17794a", "#c77d00", "#b3261e", "#0b5cad", "#8a97a3"
ROUTE = "#d9411e"
STATUS_COL = {"dry": GOOD, "wet": "#e0a100", "deep": BAD, "none": GREY}
# One colour (and line width) per algorithm, so the five routes can be told apart
ALGO_STYLE = {"BFS": ("#2f6fdb", 9.0), "DFS": ("#8e44ad", 7.5), "UCS": ("#1f9d55", 6.0),
              "Greedy": ("#e0a100", 4.5), "A*": (ROUTE, 3.0)}
SEARCHED = (1.0, 0.80, 0.10, 0.40)   # RGBA tint for squares the search looked at


def water_colour(depth):
    """Light blue for shallow water, darker blue as it gets deeper."""
    t = min(depth / fp.BLOCK_DEPTH, 1.0)
    return (0.67 - 0.51 * t, 0.82 - 0.47 * t, 0.96 - 0.33 * t)


def wrap(text, width=48):
    return "\n".join(textwrap.fill(p, width) if p else "" for p in text.split("\n"))


def style_box(ax):
    ax.set_facecolor("white")
    for spine in ax.spines.values():
        spine.set_color("#d3dce4")


def banner_for(status, mobility):
    """Banner text, colour and advice for the resident, depending on how they travel."""
    if status == "none":
        return "NO SAFE ROUTE", BAD, ""
    if mobility == "Boat":
        return "CLEAR ROUTE FOR BOAT", GOOD, ("Keep life jackets on. The red line follows the water. "
                                              "Carry the boat over the dry parts.")
    if status == "dry":
        return "SAFE: DRY ROUTE", GOOD, "Follow the red line to the shelter. The road is dry right now."
    if status == "wet":
        return "CAUTION: WATER ON ROUTE", WARN, ("Follow the red line and stay on the marked road. "
                                                 "Go slowly, with others if you can.")
    return "DANGER: DEEP WATER ON ROUTE", BAD, ("Part of this route is too deep. Go only if you cannot wait "
                                                "for rescue, and not alone. Otherwise stay high and press EMERGENCY.")


class FloodApp:
    def __init__(self):
        self.town = fp.Town()
        self.level = 1.5                     # water level in metres
        self.mode = "resident"               # "resident", "rescue", "forecast" or "plan"
        self.mobility = "Pedestrian"         # Pedestrian, 4x4 or Boat
        self.tool = "Set victim location"    # what a map click does in rescue mode
        self.algo = "A*"
        self.rain = "Moderate"               # expected rain for the forecast
        self.show_all = True                 # rescue: draw all five routes
        self.show_search = False             # rescue: shade the squares the search looked at
        self.me = (6, 0)                     # resident's position (row, col)
        self.victim = (14, 24)               # victim's position (rescue mode)
        self.sos = False                     # has the resident pressed the emergency button?
        self.sos_cell = None
        self.blocked = set()                 # roads marked blocked by the rescue team
        self.closed = set()                  # shelters marked full by hand
        self.last_via = None                 # to tell the resident when the route changes
        self.export_msg = ""
        self.hover = None
        self.cur_grid = None
        self.playing = False
        self.timer = None
        self.dynamic = []                    # things redrawn on every refresh
        self.build_window()
        self.set_mode("resident")

    # ------------------------------------------------------------------
    # Window layout
    # ------------------------------------------------------------------
    def build_window(self):
        self.fig = plt.figure(figsize=(13, 7.4))
        try:
            self.fig.canvas.manager.set_window_title("Flood Safe Route Planner")
        except Exception:
            pass
        self.fig.patch.set_facecolor(PAGE)
        self.fig.text(0.02, 0.94, "Flood Safe Route Planner", fontsize=20, weight="bold", color="#14202b")
        self.fig.text(0.02, 0.905, "Example town. Choose your screen at the top right.",
                      fontsize=10, color="#566676")
        fig = self.fig

        # The map: terrain image + searched-squares tint + static art
        self.map_ax = fig.add_axes([0.02, 0.095, 0.62, 0.789])       # same shape as the 29 x 21 grid
        extent = (-0.5, COLS - 0.5, ROWS - 0.5, -0.5)
        self.image = self.map_ax.imshow(np.ones((ROWS, COLS, 3)), interpolation="nearest", extent=extent, zorder=0)
        self.search_img = self.map_ax.imshow(np.zeros((ROWS, COLS, 4)), interpolation="nearest",
                                             extent=extent, zorder=1)
        self.map_ax.set_xlim(-0.5, COLS - 0.5)
        self.map_ax.set_ylim(ROWS - 0.5, -0.5)
        self.map_ax.set_aspect("equal", adjustable="box")
        self.map_ax.tick_params(which="both", length=0, labelbottom=False, labelleft=False)
        for spine in self.map_ax.spines.values():
            spine.set_color("#9fb0bf")
        self.draw_buildings()
        self.draw_static_labels()
        self.legend_ax = fig.add_axes([0.02, 0.048, 0.62, 0.04])

        # Live inspector strip: fixed along the bottom border
        self.strip_ax = fig.add_axes([0.0, 0.0, 1.0, 0.034])
        self.strip_ax.set_facecolor("#14202b")
        self.strip_ax.set_xticks([])
        self.strip_ax.set_yticks([])
        for spine in self.strip_ax.spines.values():
            spine.set_visible(False)
        self.strip_text = self.strip_ax.text(0.015, 0.5, HINT, transform=self.strip_ax.transAxes, va="center",
                                             fontsize=9.5, color="#e5ecf2", family="DejaVu Sans Mono")

        # Screen buttons
        self.role_buttons = {}
        for key, text, x in (("resident", "In the flood", 0.66), ("rescue", "Rescue team", 0.7425),
                             ("forecast", "Forecast", 0.825), ("plan", "Route plan", 0.9075)):
            btn = Button(fig.add_axes([x, 0.89, 0.0625, 0.06]), text)
            btn.label.set_fontsize(8)
            btn.on_clicked(lambda e, k=key: self.set_mode(k))
            self.role_buttons[key] = btn

        # Water controls (shared)
        self.slider = Slider(fig.add_axes([0.75, 0.835, 0.17, 0.03]), "Water level", fp.LEVEL_MIN, fp.LEVEL_MAX,
                             valinit=self.level, valstep=fp.LEVEL_STEP, valfmt="%.2f m", color=BLUE)
        self.slider.on_changed(self.on_level)
        self.ax_play = fig.add_axes([0.66, 0.77, 0.14, 0.05])
        self.ax_reset = fig.add_axes([0.82, 0.77, 0.15, 0.05])
        self.btn_play = Button(self.ax_play, "Start flood", color="#dfe8f2", hovercolor="#c9d9ea")
        self.btn_reset = Button(self.ax_reset, "Reset", color="#dfe8f2", hovercolor="#c9d9ea")
        self.btn_play.on_clicked(self.toggle_play)
        self.btn_reset.on_clicked(self.reset)

        # Mobility selector, right beneath the water controls
        self.lbl_mob = fig.text(0.66, 0.742, "Travel by:", fontsize=8.5, color="#566676")
        self.mob_buttons = {}
        for i, name in enumerate(nav.MOBILITY):
            btn = Button(fig.add_axes([0.66 + i * 0.1075, 0.69, 0.1, 0.045]), name)
            btn.label.set_fontsize(9)
            btn.on_clicked(lambda e, n=name: self.set_mobility(n))
            self.mob_buttons[name] = btn

        # Quick-select landmarks
        self.lbl_land = fig.text(0.66, 0.657, "Jump to a landmark:", fontsize=8.5, color="#566676")
        self.land_buttons = {}
        for i, name in enumerate(nav.PRESETS):
            btn = Button(fig.add_axes([0.66 + i * 0.0775, 0.605, 0.07, 0.045]), name,
                         color="#e9eff5", hovercolor="#cfdcea")
            btn.label.set_fontsize(7.5)
            btn.on_clicked(lambda e, n=name: self.jump_to(n))
            self.land_buttons[name] = btn

        # Person-in-flood: shelter gauges and the emergency button
        self.ax_gauge = fig.add_axes([0.66, 0.485, 0.31, 0.09])
        self.ax_sos = fig.add_axes([0.66, 0.425, 0.31, 0.05])
        self.btn_sos = Button(self.ax_sos, "EMERGENCY: I NEED HELP", color=BAD, hovercolor="#8f1d17")
        self.btn_sos.label.set_color("white")
        self.btn_sos.label.set_weight("bold")
        self.btn_sos.label.set_fontsize(11)
        self.btn_sos.on_clicked(self.toggle_sos)

        # Rescue-only controls
        self.ax_tool = fig.add_axes([0.66, 0.575, 0.31, 0.085])
        self.ax_tool.set_title("When I click the map:", fontsize=9, loc="left", color="#566676")
        self.radio_tool = RadioButtons(self.ax_tool, ["Set victim location", "Block / unblock a road"],
                                       activecolor=BLUE)
        self.radio_tool.on_clicked(lambda label: setattr(self, "tool", label))
        self.ax_algo = fig.add_axes([0.66, 0.385, 0.14, 0.17])
        self.ax_algo.set_title("Algorithm:", fontsize=9, loc="left", color="#566676")
        self.radio_algo = RadioButtons(self.ax_algo, list(fp.ALGORITHMS), active=4, activecolor=BLUE)
        self.radio_algo.on_clicked(self.on_algo)
        self.ax_all = fig.add_axes([0.82, 0.47, 0.15, 0.08])
        self.chk_all = CheckButtons(self.ax_all, ["All 5 routes"], [self.show_all])
        self.chk_all.on_clicked(self.on_show_all)
        self.ax_search = fig.add_axes([0.82, 0.385, 0.15, 0.08])
        self.chk_search = CheckButtons(self.ax_search, ["Searched squares"], [self.show_search])
        self.chk_search.on_clicked(self.on_show_search)

        # Forecast-only controls: rain choice + water-level chart
        self.ax_rain = fig.add_axes([0.66, 0.67, 0.31, 0.10])
        self.ax_rain.set_title("Expected rain (how fast the water rises):", fontsize=9, loc="left", color="#566676")
        self.radio_rain = RadioButtons(self.ax_rain, RAIN_LABELS, active=1, activecolor=BLUE)
        self.radio_rain.on_clicked(self.on_rain)
        self.ax_fc = fig.add_axes([0.72, 0.40, 0.24, 0.23])

        # Route-plan-only control: export
        self.ax_export = fig.add_axes([0.66, 0.05, 0.31, 0.05])
        self.btn_export = Button(self.ax_export, "Export emergency packet (.txt)", color=BLUE, hovercolor="#084a8e")
        self.btn_export.label.set_color("white")
        self.btn_export.label.set_weight("bold")
        self.btn_export.on_clicked(self.export)

        for ax in (self.ax_tool, self.ax_algo, self.ax_all, self.ax_search, self.ax_rain, self.ax_fc, self.ax_gauge):
            style_box(ax)
        for widget in (self.radio_tool, self.radio_algo, self.chk_all, self.chk_search, self.radio_rain):
            for label in widget.labels:
                label.set_fontsize(10)

        # Information panel
        self.info_ax = fig.add_axes([0.66, 0.05, 0.31, 0.35])

        # Which controls each screen shows
        mob = [b.ax for b in self.mob_buttons.values()]
        land = [b.ax for b in self.land_buttons.values()]
        self.groups = {
            "resident": mob + land + [self.ax_gauge, self.ax_sos, self.ax_play, self.ax_reset],
            "rescue": mob + [self.ax_tool, self.ax_algo, self.ax_all, self.ax_search, self.ax_play, self.ax_reset],
            "forecast": [self.ax_rain, self.ax_fc],
            "plan": mob + land + [self.ax_export, self.ax_play, self.ax_reset],
        }
        self.every_control = set(mob + land + [self.ax_gauge, self.ax_sos, self.ax_tool, self.ax_algo, self.ax_all,
                                               self.ax_search, self.ax_rain, self.ax_fc, self.ax_export,
                                               self.ax_play, self.ax_reset])
        self.info_boxes = {"resident": [0.66, 0.05, 0.31, 0.355], "rescue": [0.66, 0.05, 0.31, 0.31],
                           "forecast": [0.66, 0.05, 0.31, 0.28], "plan": [0.66, 0.11, 0.31, 0.465]}

        fig.canvas.mpl_connect("button_press_event", self.on_click)
        fig.canvas.mpl_connect("motion_notify_event", self.on_motion)

    def draw_buildings(self):
        """Buildings never change, so draw them once as small coloured roofs."""
        for r in range(ROWS):
            for c in range(COLS):
                if self.town.building[r][c]:
                    roof = ROOFS[(r * 7 + c * 3) % len(ROOFS)]
                    self.map_ax.add_patch(Rectangle((c - 0.43, r - 0.43), 0.86, 0.86, fc=roof, ec="#5a4a42",
                                                    lw=0.6, zorder=2))

    def draw_static_labels(self):
        """Labels that never change: river, banks, bridges, streets, compass."""
        ax = self.map_ax
        ax.text(RIVER_X, 10, "RIVER", rotation=90, ha="center", va="center", fontsize=14, weight="bold",
                color="white", zorder=4, bbox=dict(boxstyle="round,pad=0.25", fc="#0b2a5a", ec="none", alpha=0.75))
        for text, x, y in (("WEST BANK", 4.5, 1.5), ("EAST BANK", 23.5, 1.5)):
            ax.text(x, y, text, ha="center", va="center", fontsize=11, weight="bold", color="#33414d", zorder=4,
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.9))
        for row, name in ((4, "NORTH BRIDGE"), (16, "SOUTH BRIDGE")):
            ax.add_patch(Rectangle((RIVER_X - 4.5, row - 0.5), 9, 1, fill=False, ec=BRIDGE_DECK,
                                   lw=1.8, ls="--", zorder=3))
            ax.text(RIVER_X, row - 0.95, name, ha="center", va="center", fontsize=8, weight="bold",
                    color=BRIDGE_DECK, zorder=4, bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))
        for name, x, y in nav.STREETS:
            ax.text(x, y, name, ha="center", va="center", fontsize=7, color="#33414d", zorder=3,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
        ax.annotate("", xy=(27.4, 17.4), xytext=(27.4, 19.2),
                    arrowprops=dict(arrowstyle="-|>", color="#33414d", lw=2), zorder=4)
        ax.text(27.4, 16.9, "N", ha="center", va="center", fontsize=10, weight="bold", color="#33414d", zorder=4)

    # ------------------------------------------------------------------
    # Small helpers
    # ------------------------------------------------------------------
    def grid(self, level=None):
        return nav.mobility_grid(self.town, self.level if level is None else level, self.mobility, self.blocked)

    def best(self, g, start, use_capacity=True):
        return nav.best_shelter(self.town, g, start, self.level, self.closed, use_capacity)

    def set_strip(self, text):
        self.strip_text.set_text(text)
        self.fig.canvas.draw_idle()

    def inspect(self, r, c):
        """What the bottom strip says about one square."""
        depth = self.town.depth(r, c, self.level)
        in_valley = abs(c - fp.RIVER_COL) <= 4
        if self.town.building[r][c]:
            kind, passable = "Building", "NOT passable (building)"
        elif (r, c) in self.blocked:
            kind, passable = "Blocked road", "NOT passable (blocked by the rescue team)"
        else:
            kind = ("Bridge" if r in fp.BRIDGES else "River") if in_valley else \
                   ("Road" if r % 4 == 0 or c % 4 == 0 else "Open ground")
            if self.cur_grid[r][c] is None:
                passable = f"NOT passable for {self.mobility} (water too deep)"
            else:
                passable = f"Passable by {self.mobility} at {nav.speed_kmh(self.mobility, depth):.1f} km/h"
        return (f"Row {r:>2}, Col {c:>2} | {kind:<12} | Water depth {depth:4.2f} m | {passable} | "
                f"{nav.where((r, c))}")

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def set_mode(self, mode):
        self.mode = mode
        shown = set(self.groups[mode])
        for ax in self.every_control:
            ax.set_visible(ax in shown)
        for text, groups in ((self.lbl_mob, ("resident", "rescue", "plan")),
                             (self.lbl_land, ("resident", "plan"))):
            text.set_visible(mode in groups)
        self.info_ax.set_position(self.info_boxes[mode])
        for key, btn in self.role_buttons.items():
            self.style_button(btn, key == mode)
        self.last_via = None
        self.export_msg = ""
        self.refresh()

    def style_button(self, btn, active):
        colour = BLUE if active else "#dfe8f2"
        btn.color, btn.hovercolor = colour, colour
        btn.ax.set_facecolor(colour)
        btn.label.set_color("white" if active else "#14202b")
        btn.label.set_weight("bold")

    def set_mobility(self, name):
        self.mobility = name
        self.last_via = None
        self.refresh()

    def jump_to(self, name):
        """Quick-select landmark: move the resident marker there and re-plan."""
        self.me = nav.PRESETS[name]
        self.last_via = None
        if self.sos:
            self.sos_cell = self.victim = self.me
        self.refresh()

    def on_level(self, value):
        self.level = float(value)
        self.refresh()

    def on_algo(self, label):
        self.algo = label
        self.refresh()

    def on_rain(self, label):
        self.rain = label.split()[0]
        self.refresh()

    def on_show_all(self, label):
        self.show_all = not self.show_all
        self.refresh()

    def on_show_search(self, label):
        self.show_search = not self.show_search
        self.refresh()

    def toggle_sos(self, event=None):
        """The emergency button: alert the rescue team's map and show the helpline numbers."""
        self.sos = not self.sos
        if self.sos:
            self.sos_cell = self.victim = self.me
        else:
            self.sos_cell = None
        self.btn_sos.label.set_text("Cancel emergency request" if self.sos else "EMERGENCY: I NEED HELP")
        self.refresh()

    def on_click(self, event):
        if event.button != 1:
            return
        if event.inaxes is self.ax_gauge and self.mode == "resident" and event.ydata is not None:
            short = SHELTERS[0 if event.ydata >= 0.5 else 1][0]
            self.closed ^= {short}                           # click a bar to mark that shelter full / open
            self.refresh()
            return
        if event.inaxes is not self.map_ax or event.xdata is None:
            return
        c, r = int(round(event.xdata)), int(round(event.ydata))
        if not (0 <= r < ROWS and 0 <= c < COLS):
            return
        if self.mode in ("resident", "forecast", "plan"):
            self.me = (r, c)
            self.last_via = None
            if self.sos:                                     # keep the SOS pin where the person now is
                self.sos_cell = self.victim = self.me
        elif self.tool == "Set victim location":
            self.victim = (r, c)
        elif not self.town.building[r][c]:
            self.blocked ^= {(r, c)}                         # add if missing, remove if present
        self.refresh()

    def on_motion(self, event):
        """Live inspector: describe the square under the cursor."""
        if event.inaxes is self.map_ax and event.xdata is not None and self.cur_grid is not None:
            c, r = int(round(event.xdata)), int(round(event.ydata))
            if 0 <= r < ROWS and 0 <= c < COLS and (r, c) != self.hover:
                self.hover = (r, c)
                self.set_strip(self.inspect(r, c))
        elif self.hover is not None and event.inaxes is not self.map_ax:
            self.hover = None
            self.set_strip(HINT)

    def toggle_play(self, event=None):
        if self.playing:
            self.stop()
            return
        if self.level >= fp.LEVEL_MAX - 1e-9:
            self.slider.set_val(fp.LEVEL_MIN)
        self.playing = True
        self.btn_play.label.set_text("Pause flood")
        self.timer = self.fig.canvas.new_timer(interval=800)     # the water rises every 0.8 s
        self.timer.add_callback(self.tick)
        self.timer.start()
        self.fig.canvas.draw_idle()

    def tick(self):
        nxt = self.level + fp.LEVEL_STEP
        if nxt > fp.LEVEL_MAX + 1e-9:
            self.stop()
        else:
            self.slider.set_val(nxt)         # this calls on_level, which re-plans the route

    def stop(self):
        if self.timer:
            self.timer.stop()
        self.playing = False
        self.btn_play.label.set_text("Start flood")
        self.fig.canvas.draw_idle()

    def reset(self, event=None):
        self.stop()
        self.blocked.clear()
        self.closed.clear()
        self.last_via = None
        if self.sos:
            self.toggle_sos()
        self.slider.set_val(fp.LEVEL_MIN)

    def export(self, event=None):
        """Route plan screen: save the emergency packet as a .txt file."""
        best = self.best(self.cur_grid, self.me) or self.best(self.cur_grid, self.me, use_capacity=False)
        steps = nav.steps_text(self.town, best["path"], self.level, best["shelter"]) if best else []
        rows = nav.forecast_rows(self.town, self.me, self.level, self.rain, self.mobility, self.blocked, self.closed)
        text = nav.build_packet(self.town, self.me, self.level, self.mobility, self.rain, self.closed,
                                best, steps, rows)
        try:
            path = nav.export_packet(text)
            self.export_msg = f"Saved: {path}"
        except OSError as error:
            self.export_msg = f"Could not save the file: {error}"
        self.refresh()

    # ------------------------------------------------------------------
    # Compute + draw
    # ------------------------------------------------------------------
    def refresh(self):
        g = self.grid()
        self.cur_grid = g
        scene = {"resident": self.refresh_resident, "rescue": self.refresh_rescue,
                 "forecast": self.refresh_forecast, "plan": self.refresh_plan}[self.mode](g)
        self.draw_map(scene)
        self.draw_legend()
        if self.mode == "resident":
            self.draw_gauges()
        self.fig.canvas.draw_idle()

    def panel(self, banner, colour):
        """Clear the information panel and draw its coloured banner."""
        ax = self.info_ax
        ax.clear()
        ax.set_xticks([])
        ax.set_yticks([])
        style_box(ax)
        ax.text(0.03, 0.97, banner, transform=ax.transAxes, va="top", fontsize=12, weight="bold", color="white",
                bbox=dict(boxstyle="round,pad=0.4", fc=colour, ec="none"))
        return ax

    def route_scene(self, best):
        return {"routes": [(best["path"], ROUTE, 3.5)] if best else [], "order": best["order"] if best else []}

    # ---- Screen 1: person in the flood ----
    def refresh_resident(self, g):
        best = self.best(g, self.me)
        nearest = self.best(g, self.me, use_capacity=False)      # the closest shelter, full or not
        scene = self.route_scene(best or nearest)
        if self.sos:
            self.show_emergency()
            return scene
        if best is None and nearest is not None:                 # every reachable shelter is full
            ax = self.panel("ALL SHELTERS ARE FULL", WARN)
            ax.text(0.03, 0.82, wrap(f"{nearest['shelter']} is the closest, but it is full. Go there and ask "
                                     "the staff, or press EMERGENCY for help. You can also click a gauge to "
                                     "mark a shelter open again.", 50), transform=ax.transAxes, va="top",
                    fontsize=9.5, linespacing=1.45)
            return scene
        if best is None:
            ax = self.panel("NO SAFE ROUTE", BAD)
            ax.text(0.03, 0.82, wrap("Water or blocked roads cut you off from every shelter. Go to the highest "
                                     "floor or the roof, signal for help, and press the red EMERGENCY button. "
                                     "You can also lower the water, change how you travel, or click a "
                                     "different spot.", 50), transform=ax.transAxes, va="top", fontsize=9.5,
                    linespacing=1.45)
            return scene
        if best["steps"] == 0:
            ax = self.panel("YOU ARE AT A SHELTER", GOOD)
            ax.text(0.03, 0.82, wrap(f"You are at {best['shelter']}. Stay here."), transform=ax.transAxes,
                    va="top", fontsize=10)
            return scene
        m = nav.route_metrics(self.town, best["path"], self.level, self.mobility)
        status = nav.route_status(m, self.mobility)
        banner, colour, advice = banner_for(status, self.mobility)
        rows = nav.forecast_rows(self.town, self.me, self.level, self.rain, self.mobility, self.blocked, self.closed)
        outlook, _ = nav.outlook(rows, self.mobility)
        via = nav.via(best["path"])
        notes = []
        if nearest and nearest["short"] != best["short"]:
            notes.append(f"{nearest['short']} is full, so you are sent to {best['short']}.")
        if self.last_via not in (None, via):
            notes.append(f"ROUTE CHANGED: the safest crossing is now {via}.")
        self.last_via = via
        ax = self.panel(banner, colour)
        ax.text(0.03, 0.835, f"Total Distance: {m['meters']:,.0f} meters | Estimated Time: {m['minutes']:.1f} mins",
                transform=ax.transAxes, va="top", fontsize=8.8, weight="bold")
        body = (f"Go to: {best['shelter']}\n"
                f"Water on route: up to {m['max_depth']:.1f} m. Crossing: {via}\n"
                f"Forecast: route {outlook}.\n"
                + ("\n".join(notes) + "\n" if notes else "") + advice)
        ax.text(0.03, 0.75, wrap(body, 58), transform=ax.transAxes, va="top", fontsize=8.4, linespacing=1.35)
        return scene

    def show_emergency(self):
        """What the person sees after pressing EMERGENCY: location, numbers, message, advice."""
        ax = self.panel("EMERGENCY: HELP REQUESTED", BAD)
        t = dict(transform=ax.transAxes, va="top")
        r, c = self.me
        ax.text(0.03, 0.85, wrap("Your location is now on the rescue team's map. This app cannot place a call, so "
                                 "dial a number on your phone.", 56), fontsize=8, linespacing=1.35, **t)
        ax.text(0.03, 0.71, "CALL NOW", fontsize=8.5, weight="bold", color=BAD, **t)
        for i, (number, text) in enumerate(nav.EMERGENCY_NUMBERS):
            y = 0.645 - i * 0.065
            ax.text(0.03, y, number, fontsize=9.5, weight="bold", family="DejaVu Sans Mono", **t)
            ax.text(0.40, y, text, fontsize=8, **t)
        message = (f"FLOOD EMERGENCY. I need rescue. Location: {nav.where(self.me)} "
                   f"(map square row {r}, column {c}). Water around me: {self.town.depth(r, c, self.level):.1f} m.")
        ax.text(0.03, 0.305, "MESSAGE TO SEND (SMS or WhatsApp)", fontsize=8.5, weight="bold", color=BAD, **t)
        ax.text(0.03, 0.245, wrap(message, 62), fontsize=7.3, linespacing=1.3,
                bbox=dict(boxstyle="round,pad=0.3", fc="#f4f6f8", ec="#d3dce4"), **t)

    # ---- Screen 2: rescue team ----
    def refresh_rescue(self, g):
        """The rescue team compares all five algorithms from the base to the victim."""
        results = {name: nav.plan_to(self.town, g, name, BASE, self.victim) for name in fp.ALGORITHMS}
        chosen = results[self.algo]
        found = [r["cost"] for r in results.values() if r["path"]]
        safest = min(found) if found else None
        if self.show_all:                    # widest line first, so the narrower ones stay visible on top
            routes = [(r["path"], ALGO_STYLE[n][0], ALGO_STYLE[n][1]) for n, r in results.items() if r["path"]]
        else:
            routes = [(chosen["path"], ALGO_STYLE[self.algo][0], 3.5)] if chosen["path"] else []
        scene = {"routes": routes, "order": chosen["order"]}
        sos_here = self.sos_cell is not None and self.sos_cell == self.victim
        if chosen["path"] is None:
            ax = self.panel("SOS RECEIVED: NO ROUTE" if sos_here else "NO ROUTE TO VICTIM", BAD)
            ax.text(0.03, 0.80, wrap(
                f"Water or blocked roads cut the base off from the victim at {self.victim} for a {self.mobility}. "
                "Remove a blocked road, lower the water, change the vehicle, or pick a spot next to a road.", 50),
                transform=ax.transAxes, va="top", fontsize=9.5, linespacing=1.5)
            return scene
        ax = self.panel("SOS RECEIVED: ROUTE FOUND" if sos_here else "ROUTE FOUND", BAD if sos_here else GOOD)
        m = nav.route_metrics(self.town, chosen["path"], self.level, self.mobility)
        details = [f"Victim at {self.victim}  Blocked roads: {len(self.blocked)}",
                   f"{self.algo}: {m['meters']:,} m, about {m['minutes']:.0f} min by {self.mobility}",
                   f"Squares searched: {chosen['explored']}",
                   f"River crossing: {nav.via(chosen['path'])}"]
        mono = dict(transform=ax.transAxes, va="top", fontsize=8.5, family="DejaVu Sans Mono")
        for i, line in enumerate(details):
            ax.text(0.03, 0.80 - i * 0.066, line, **mono)
        ax.text(0.03, 0.47, "Algorithm  Steps  Cost  Searched", weight="bold", color="#566676", **mono)
        for i, (name, r) in enumerate(results.items()):
            y = 0.47 - (i + 1) * 0.07
            if r["path"]:
                tag = "  safest" if abs(r["cost"] - safest) < 1e-6 else ""
                row = f"{name:<9}{r['steps']:>6}{r['cost']:>8.1f}{r['explored']:>9}{tag}"
            else:
                row = f"{name:<9}  no route"
            ax.add_patch(Rectangle((0.03, y - 0.055), 0.025, 0.05, transform=ax.transAxes,
                                   fc=ALGO_STYLE[name][0], ec="none"))
            ax.text(0.075, y, row, weight="bold" if name == self.algo else "normal", **mono)
        return scene

    # ---- Screen 3: forecast ----
    def refresh_forecast(self, g):
        """Water level over the next 12 hours and what it does to your route."""
        best = self.best(g, self.me)
        scene = self.route_scene(best)
        rows = nav.forecast_rows(self.town, self.me, self.level, self.rain, self.mobility, self.blocked, self.closed)
        outlook, change = nav.outlook(rows, self.mobility)
        colour = STATUS_COL[change["status"]] if change else STATUS_COL[rows[0]["status"]]

        ax = self.ax_fc                                            # the chart
        ax.clear()
        style_box(ax)
        for r in rows:                                             # background = state of YOUR route that hour
            ax.axvspan(r["h"] - 0.5, r["h"] + 0.5, color=STATUS_COL[r["status"]], alpha=0.22, lw=0)
        ax.plot([r["h"] for r in rows], [r["level"] for r in rows], color=BLUE, lw=2.5, marker="o", ms=3.5)
        for row, name in nav.BRIDGE_NAMES.items():
            deck = fp.BRIDGES[int(row)]
            ax.axhline(deck, color="#8a6a45", ls="--", lw=1)
            ax.text(nav.HOURS + 0.4, deck + 0.08, f"{name} deck", ha="right", fontsize=7, color="#6b4f30")
        ax.set_xlim(-0.5, nav.HOURS + 0.5)
        ax.set_ylim(0, max(6.0, max(r["level"] for r in rows) + 0.4))
        ax.set_xlabel("Hours from now", fontsize=8)
        ax.set_ylabel("Water level (m)", fontsize=8)
        ax.tick_params(labelsize=8)
        ax.set_title("Predicted water level", fontsize=9, loc="left", color="#566676")

        s0 = nav.status_text(rows[0]["status"], self.mobility).upper()
        banner = (f"ROUTE {s0} FOR {nav.HOURS} H" if change is None
                  else f"{nav.status_text(change['status'], self.mobility).upper()} IN {change['h']} H")
        panel = self.panel(banner, colour)
        lines = [f"Rain: {self.rain} (+{nav.RAIN[self.rain]:.2f} m per hour)",
                 f"Water now {self.level:.2f} m, in 6 h {rows[6]['level']:.2f} m, in 12 h {rows[12]['level']:.2f} m",
                 nav.bridge_line(self.level, self.rain, "4", "North Bridge"),
                 nav.bridge_line(self.level, self.rain, "16", "South Bridge"),
                 f"Your route is {outlook}.", nav.crossing_change(rows)]
        panel.text(0.03, 0.78, wrap("\n".join(l for l in lines if l), 54), transform=panel.transAxes,
                   va="top", fontsize=8.3, linespacing=1.4)
        panel.text(0.03, 0.03, "Chart background: green = dry, yellow = wet, red = deep, grey = cut off.",
                   transform=panel.transAxes, va="bottom", fontsize=7, color="#566676")
        return scene

    # ---- Screen 4: route plan (manifest) ----
    def refresh_plan(self, g):
        best = self.best(g, self.me)
        full_note = ""
        if best is None:
            best = self.best(g, self.me, use_capacity=False)
            full_note = "All reachable shelters are full. This is the route to the closest one."
        scene = self.route_scene(best)
        if best is None:
            ax = self.panel("NO ROUTE TO ANY SHELTER", BAD)
            ax.text(0.03, 0.90, wrap("Water or blocked roads cut you off. Press EMERGENCY on the first screen "
                                     "and go to the highest floor.", 50), transform=ax.transAxes, va="top",
                    fontsize=9.5)
            return scene
        m = nav.route_metrics(self.town, best["path"], self.level, self.mobility)
        status = nav.route_status(m, self.mobility)
        banner, colour, _ = banner_for(status, self.mobility)
        steps = nav.steps_text(self.town, best["path"], self.level, best["shelter"])
        ax = self.panel("ROUTE PLAN: " + banner.split(":")[0].split(" FOR ")[0], colour)
        shown = steps if len(steps) <= 8 else steps[:7] + [f"... {len(steps) - 8} more in the exported file"] + steps[-1:]
        listing = "\n".join(wrap(f"{i}. {s}", 62) for i, s in enumerate(shown, 1))
        text = (f"From: {nav.where(self.me)}\nTo: {best['shelter']}\nTravel by: {self.mobility}\n"
                f"Total Distance: {m['meters']:,.0f} meters | Estimated Time: {m['minutes']:.1f} mins\n"
                f"Deepest water: {m['max_depth']:.1f} m\n\nSTEP BY STEP\n{listing}")
        ax.text(0.03, 0.88, text, transform=ax.transAxes, va="top", fontsize=8.2, linespacing=1.4)   # one block, so lines never overlap
        footer = full_note + ("\n" if full_note and self.export_msg else "") + self.export_msg
        if footer:
            ax.text(0.03, 0.02, wrap(footer, 66), transform=ax.transAxes, va="bottom", fontsize=7,
                    color=GOOD if self.export_msg.startswith("Saved") else BAD)
        return scene

    # ---- Drawing ----
    def draw_gauges(self):
        """Live shelter capacity bars. Click a bar to mark that shelter full (or open again)."""
        ax = self.ax_gauge
        ax.clear()
        style_box(ax)
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_title("Shelter capacity (click a bar to mark it full)", fontsize=8, loc="left", color="#566676")
        for i, (short, name, _) in enumerate(SHELTERS):
            y0 = 0.55 - i * 0.5
            pct = nav.shelter_percent(short, self.level, self.closed)
            colour = GOOD if pct < 70 else (WARN if pct < 95 else BAD)
            ax.text(0.02, y0 + 0.17, short, va="center", fontsize=9, weight="bold")
            ax.add_patch(Rectangle((0.25, y0), 0.50, 0.35, fc="#e6ebf0", ec="#c8d2da"))
            ax.add_patch(Rectangle((0.25, y0), 0.50 * pct / 100, 0.35, fc=colour, ec="none"))
            ax.text(0.78, y0 + 0.17, "FULL" if pct >= 100 else f"{pct}% full", va="center", fontsize=9,
                    weight="bold", color=colour)

    def draw_map(self, scene):
        # 1. Colour every cell for the current water level
        img = np.zeros((ROWS, COLS, 3))
        for r in range(ROWS):
            for c in range(COLS):
                depth = self.town.depth(r, c, self.level)
                on_land = abs(c - fp.RIVER_COL) > 4
                if (r, c) in self.blocked:
                    img[r, c] = HAZARD
                elif self.town.building[r][c]:
                    img[r, c] = GROUND
                elif depth >= fp.BLOCK_DEPTH:
                    img[r, c] = DEEP
                elif depth > 0:
                    img[r, c] = water_colour(depth)
                elif r in fp.BRIDGES and not on_land:
                    img[r, c] = BRIDGE_DECK
                elif on_land and (r % 4 == 0 or c % 4 == 0):
                    img[r, c] = ROAD
                else:
                    img[r, c] = GROUND
        self.image.set_data(img)

        # 2. Tint the squares the search looked at (rescue screen, if switched on)
        tint = np.zeros((ROWS, COLS, 4))
        if self.show_search and self.mode == "rescue":
            for r, c in scene["order"]:
                tint[r, c] = SEARCHED
        self.search_img.set_data(tint)

        # 3. Remove last refresh's routes and icons, then draw the new ones
        for artist in self.dynamic:
            artist.remove()
        self.dynamic = []
        ax = self.map_ax

        def add(*artists):
            self.dynamic.extend(artists)

        if self.blocked:
            ys, xs = zip(*self.blocked)
            add(*ax.plot(xs, ys, "x", color="white", markersize=9, mew=2, zorder=5))
        for k, (path, colour, width) in enumerate(scene["routes"]):
            ys, xs = zip(*path)
            if k == 0:                                           # one white outline under the first route
                add(*ax.plot(xs, ys, color="white", lw=width + 4, alpha=0.85, solid_capstyle="round", zorder=5))
            add(*ax.plot(xs, ys, color=colour, lw=width, solid_capstyle="round", zorder=5.1 + k * 0.01))

        def label(cell, text):
            r, c = cell
            right = c < COLS / 2
            add(ax.text(c + (1.0 if right else -1.0), r, text, ha="left" if right else "right", va="center",
                        fontsize=8, weight="bold", zorder=8,
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#333", lw=0.6, alpha=0.95)))

        def house(cell, colour, letter, text):
            r, c = cell
            s = 0.62
            pts = [(c, r - 0.95 * s), (c + s, r - 0.05 * s), (c + 0.7 * s, r - 0.05 * s), (c + 0.7 * s, r + 0.85 * s),
                   (c - 0.7 * s, r + 0.85 * s), (c - 0.7 * s, r - 0.05 * s), (c - s, r - 0.05 * s)]
            patch = Polygon(pts, closed=True, fc=colour, ec="#1b1b1b", lw=1.5, zorder=6)
            ax.add_patch(patch)
            add(patch)
            if letter:
                add(ax.text(c, r + 0.4 * s, letter, ha="center", va="center", fontsize=8, weight="bold",
                            color="white" if colour == BAD else "black", zorder=7))
            label(cell, text)

        for short, name, cell in SHELTERS:                       # shelters turn red when full
            full = nav.shelter_full(short, self.level, self.closed)
            house(cell, BAD if full else "#e8a317", short[-1], f"{short}\n{name}" + ("\nFULL" if full else ""))
        if self.mode == "rescue":
            r, c = BASE                                          # rescue base: blue square with a white cross
            box = Rectangle((c - 0.55, r - 0.55), 1.1, 1.1, fc="#2f6fdb", ec="#1b1b1b", lw=1.5, zorder=6)
            ax.add_patch(box)
            add(box)
            add(ax.text(c, r + 0.03, "+", ha="center", va="center", fontsize=15, weight="bold",
                        color="white", zorder=7))
            label(BASE, "RESCUE BASE")
            r, c = self.victim                                   # victim: warning triangle
            tri = Polygon([(c, r - 0.75), (c + 0.7, r + 0.55), (c - 0.7, r + 0.55)], closed=True,
                          fc="#ff7a55", ec="#1b1b1b", lw=1.5, zorder=6)
            ax.add_patch(tri)
            add(tri)
            add(ax.text(c, r + 0.2, "!", ha="center", va="center", fontsize=9, weight="bold", zorder=7))
            label(self.victim, "VICTIM")
        else:
            house(self.me, "#1f9d55", "", "YOU ARE HERE")
        if self.sos_cell:                                        # SOS pin, seen on every screen
            r, c = self.sos_cell
            add(*ax.plot([c], [r], "o", ms=34, mfc="none", mec=BAD, mew=3, zorder=6.5))
            add(ax.text(c, r - 1.3, "SOS", ha="center", va="center", fontsize=9, weight="bold", color="white",
                        zorder=9, bbox=dict(boxstyle="round,pad=0.25", fc=BAD, ec="none")))

        for name, btn in self.mob_buttons.items():               # highlight the chosen way of travelling
            self.style_button(btn, name == self.mobility)

    def draw_legend(self):
        ax = self.legend_ax
        ax.clear()
        ax.axis("off")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        items = [(ROAD, "Road"), (ROOFS[0], "Building"), (water_colour(0.6), "Shallow water"),
                 (DEEP, "Deep water (blocked)"), (BRIDGE_DECK, "Bridge"), (HAZARD, "Blocked road")]
        if self.show_search and self.mode == "rescue":
            items.append((SEARCHED[:3], "Searched"))
        x = 0.0
        for colour, text in items:
            ax.add_patch(Rectangle((x, 0.25), 0.02, 0.5, fc=colour, ec="#8a97a3", lw=0.6))
            ax.text(x + 0.027, 0.5, text, va="center", fontsize=8, color="#33414d")
            x += 0.027 + 0.0085 * len(text) + 0.025


if __name__ == "__main__":
    app = FloodApp()
    plt.show()
