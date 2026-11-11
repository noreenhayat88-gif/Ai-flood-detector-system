"""
navigation.py - distance, travel time, shelters, step-by-step directions, export
===============================================================================
This file holds the "practical navigation" logic. It has NO drawing code, so it
can be tested without a window. flood_app.py (the interface) calls these
functions, and these functions call the search engine in flood_planner.py.

What is in here:
  1. Town data           names of shelters, streets, bridges, landmarks, emergency numbers
  2. Mobility            Pedestrian / 4x4 / Boat: which squares each can cross, and how fast
  3. Distance and ETA    each grid step = 50 m, speed depends on water depth
  4. Shelter capacity    how full each shelter is, and when it is "full" (re-routing)
  5. Step-by-step turns  the route written as directions
  6. Forecast            re-plan the route for each of the next 12 hours
  7. Export              save the emergency packet as a .txt file
"""
import datetime
import os

import flood_planner as fp

# ----------------------------------------------------------------------------
# 1. TOWN DATA (an example town, not a real one)
# ----------------------------------------------------------------------------
SHELTERS = [("Shelter A", "Govt School", (12, 28)),
            ("Shelter B", "Community Hall", (4, 28))]
BASE = (16, 0)                                        # rescue base, west bank
BRIDGE_NAMES = {"4": "North Bridge", "16": "South Bridge"}
STREETS = [("Station Rd", 4.5, 8), ("Market Rd", 4.5, 12),
           ("Hospital Rd", 23.5, 8), ("Canal Rd", 23.5, 16)]
# Quick-select landmarks: name -> (row, column)
PRESETS = {"Station Rd": (8, 4), "Market Rd": (12, 4), "Hospital Rd": (8, 24), "Rescue Base": BASE}

# Karachi Police emergency directory. Numbers can differ by district.
EMERGENCY_NUMBERS = [("1122", "Rescue 1122 (Sindh Emergency Service)"),
                     ("115", "Edhi ambulance"),
                     ("15", "Police"),
                     ("051-111-157-157", "NDMA disaster helpline"),
                     ("16", "Fire brigade (Karachi)")]

# ----------------------------------------------------------------------------
# 2. MOBILITY: how you travel
# ----------------------------------------------------------------------------
CELL_METERS = 50          # each grid step is 50 metres in the real world

# Speeds in km/h. "shallow" = water under 0.3 m, "deep" = 0.3 m or more.
# Pedestrian dry (5) and shallow (2.5) come from the project brief. Every other
# number is an example assumption, so change them here if your teacher gives others.
# danger_depth = water this deep (or more) is shown as DANGER for that vehicle.
MOBILITY = {
    "Pedestrian": {"dry": 5.0, "shallow": 2.5, "deep": 1.5, "danger_depth": 1.0},
    "4x4":        {"dry": 30.0, "shallow": 20.0, "deep": 8.0, "danger_depth": 0.45},
    "Boat":       {"dry": 3.0, "shallow": 4.0, "deep": 12.0, "danger_depth": None},
}
MAX_DEPTH_4X4 = 0.6       # a 4x4 cannot cross water this deep


def mobility_grid(town, level, mobility, blocked=()):
    """Cost grid for one way of travelling. None = that vehicle cannot enter the square.

    Pedestrian : the normal rules from flood_planner.py (walls blocked, 2 m or deeper blocked).
    4x4        : like Pedestrian, but water 0.6 m or deeper is blocked.
    Boat       : water is easy (cost 1) at any depth, dry land is slow (cost 3, the boat is carried).
    Every cost stays 1 or more, so the A* distance guess is still correct.
    """
    g = town.cost_grid(level)
    for r in range(fp.ROWS):
        for c in range(fp.COLS):
            if town.building[r][c]:
                continue
            depth = town.depth(r, c, level)
            if mobility == "4x4" and depth >= MAX_DEPTH_4X4:
                g[r][c] = None
            elif mobility == "Boat":
                g[r][c] = 1.0 if depth >= 0.3 else (2.0 if depth > 0 else 3.0)
    for r, c in blocked:                                   # roads the rescue team marked as blocked
        g[r][c] = None
    return g


# ----------------------------------------------------------------------------
# 3. DISTANCE AND ETA
# ----------------------------------------------------------------------------
def depth_class(depth):
    return "dry" if depth <= 0 else ("shallow" if depth < 0.3 else "deep")


def speed_kmh(mobility, depth):
    return MOBILITY[mobility][depth_class(depth)]


def route_metrics(town, path, level, mobility):
    """Distance (m), travel time (minutes) and deepest water for a route."""
    if not path:
        return None
    meters, hours, deepest = 0, 0.0, 0.0
    for r, c in path[1:]:                                  # every step into a new square
        depth = town.depth(r, c, level)
        deepest = max(deepest, depth)
        meters += CELL_METERS
        hours += (CELL_METERS / 1000.0) / speed_kmh(mobility, depth)
    return {"steps": len(path) - 1, "meters": meters, "minutes": hours * 60, "max_depth": deepest}


def route_status(metrics, mobility):
    """'none', 'dry', 'wet' or 'deep' (deep = dangerous for this way of travelling)."""
    if metrics is None:
        return "none"
    depth, danger = metrics["max_depth"], MOBILITY[mobility]["danger_depth"]
    if depth <= 0:
        return "dry"
    if danger is not None and depth >= danger:
        return "deep"
    return "dry" if mobility == "Boat" else "wet"          # water is normal for a boat


def status_text(status, mobility):
    if mobility == "Boat" and status == "dry":
        return "clear"
    return {"dry": "dry", "wet": "wet, use caution", "deep": "deep water", "none": "cut off"}[status]


def via(path):
    row = fp.crossing_row(path)
    if row == "-":
        return "none needed (same bank)"
    return BRIDGE_NAMES.get(row, "the river shallows")


def where(cell):
    """Plain-words location, for messages."""
    r, c = cell
    street = min(STREETS, key=lambda s: (s[1] - c) ** 2 + (s[2] - r) ** 2)[0]
    if abs(c - fp.RIVER_COL) <= 4:
        return f"River area, close to {street}"
    return f"{'West' if c < fp.RIVER_COL else 'East'} bank, near {street}"


# ----------------------------------------------------------------------------
# 4. SHELTER CAPACITY
# ----------------------------------------------------------------------------
# (percent full when the water is 1.5 m, extra percent gained per extra metre of water)
SHELTER_FILL = {"Shelter A": (85, 15), "Shelter B": (40, 8)}


def shelter_percent(short, level, closed=()):
    """How full a shelter is (5 to 100). 'closed' holds shelters marked full by hand."""
    if short in closed:
        return 100
    base, rate = SHELTER_FILL[short]
    return max(5, min(100, round(base + rate * (level - 1.5))))


def shelter_full(short, level, closed=()):
    return shelter_percent(short, level, closed) >= 100


def plan_to(town, g, algo, start, goal):
    """Run one search. A building can be a start or a goal, because people are inside."""
    gr, gc = goal
    old = g[gr][gc]
    if town.building[gr][gc]:
        g[gr][gc] = 1.0
    res = fp.plan(g, algo, start, goal)
    g[gr][gc] = old
    return res


def best_shelter(town, g, start, level, closed=(), use_capacity=True):
    """A* to every shelter, keep the cheapest. Full shelters are skipped (this is the re-routing)."""
    best = None
    for short, name, cell in SHELTERS:
        if use_capacity and shelter_full(short, level, closed):
            continue
        res = plan_to(town, g, "A*", start, cell)
        if res["path"] and (best is None or res["cost"] < best["cost"]):
            best, best["shelter"], best["short"] = res, f"{short} ({name})", short
    return best


# ----------------------------------------------------------------------------
# 5. STEP-BY-STEP DIRECTIONS
# ----------------------------------------------------------------------------
HEADINGS = {(-1, 0): "North", (0, 1): "East", (1, 0): "South", (0, -1): "West"}


def turn_word(prev, new):
    x1, y1, x2, y2 = prev[1], -prev[0], new[1], -new[0]    # the map's rows grow downwards
    cross = x1 * y2 - y1 * x2
    return "Turn left, go" if cross > 0 else ("Turn right, go" if cross < 0 else "Turn around, go")


def steps_text(town, path, level, shelter_name):
    """The route as a list of directions. Straight stretches are joined together."""
    if not path or len(path) < 2:
        return []
    segs = []
    for a, b in zip(path, path[1:]):
        heading = (b[0] - a[0], b[1] - a[1])
        depth = town.depth(b[0], b[1], level)
        on_bridge = b[0] in fp.BRIDGES and abs(b[1] - fp.RIVER_COL) <= 4
        if segs and segs[-1]["h"] == heading:
            seg = segs[-1]
            seg["n"] += 1
            seg["depth"] = max(seg["depth"], depth)
            if on_bridge:
                seg["bridge"] = BRIDGE_NAMES.get(str(b[0]))
        else:
            segs.append({"h": heading, "n": 1, "depth": depth,
                         "bridge": BRIDGE_NAMES.get(str(b[0])) if on_bridge else None})
    lines, prev = [], None
    for seg in segs:
        verb = "Go" if prev is None else turn_word(prev, seg["h"])
        blocks = "block" if seg["n"] == 1 else "blocks"
        text = f"{verb} {HEADINGS[seg['h']]} {seg['n']} {blocks} ({seg['n'] * CELL_METERS} m)"
        notes = []
        if seg["depth"] > 0:
            notes.append(f"water up to {max(seg['depth'], 0.1):.1f} m")
        if seg["bridge"]:
            notes.append(seg["bridge"])
        lines.append(text + (" | " + ", ".join(notes) if notes else ""))
        prev = seg["h"]
    lines.append(f"Arrive at {shelter_name}")
    return lines


# ----------------------------------------------------------------------------
# 6. FORECAST: re-plan the route for each future water level
# ----------------------------------------------------------------------------
RAIN = {"Light": 0.10, "Moderate": 0.25, "Heavy": 0.50}      # water rise in metres per hour
HOURS = 12                                                    # how far ahead we look


def forecast_rows(town, start, level, rain, mobility, blocked=(), closed=()):
    rows = []
    for h in range(HOURS + 1):
        lvl = min(7.0, level + RAIN[rain] * h)
        best = best_shelter(town, mobility_grid(town, lvl, mobility, blocked), start, lvl, closed)
        m = route_metrics(town, best["path"], lvl, mobility) if best else None
        rows.append({"h": h, "level": lvl, "status": route_status(m, mobility),
                     "via": via(best["path"]) if best else None,
                     "shelter": best["short"] if best else None,
                     "minutes": m["minutes"] if m else None})
    return rows


def outlook(rows, mobility):
    """Short sentence about how the route changes, plus the first hour it changes."""
    s0 = rows[0]["status"]
    change = next((r for r in rows if r["status"] != s0), None)
    if change is None:
        return f"stays {status_text(s0, mobility)} for the next {HOURS} hours", None
    return (f"{status_text(s0, mobility)} now, then {status_text(change['status'], mobility)} "
            f"in {change['h']} h"), change


def crossing_change(rows):
    if rows[0]["status"] == "none":
        return ""
    change = next((r for r in rows if r["status"] != "none" and r["via"] != rows[0]["via"]), None)
    return f"Best river crossing changes to {change['via']} in {change['h']} h." if change else ""


def bridge_line(level, rain, row, name):
    deck = fp.BRIDGES[int(row)]
    if level > deck:
        return f"{name}: already under water"
    hours = (deck - level) / RAIN[rain]
    if hours > HOURS:
        return f"{name}: stays above water for {HOURS} h"
    return f"{name}: under water in about {hours:.0f} h"


# ----------------------------------------------------------------------------
# 7. EXPORT: the offline emergency packet
# ----------------------------------------------------------------------------
def build_packet(town, me, level, mobility, rain, closed, best, steps, rows):
    """The whole plan as plain text, to read with no phone signal or computer."""
    m = route_metrics(town, best["path"], level, mobility) if best else None
    r, c = me
    out = ["FLOOD EMERGENCY PACKET (offline copy)", "=" * 42,
           f"Created:      {datetime.datetime.now():%Y-%m-%d %H:%M}",
           f"Your spot:    {where(me)} (map row {r}, column {c})",
           f"Water level:  {level:.2f} m   |   Travel by: {mobility}", "", "SHELTERS"]
    for short, name, _ in SHELTERS:
        pct = shelter_percent(short, level, closed)
        out.append(f"  {short} ({name}): {'FULL' if pct >= 100 else f'{pct}% full'}")
    out += ["", "YOUR ROUTE"]
    if best is None or m is None:
        out.append("  No route to an open shelter. Go to the highest floor and call for rescue.")
    else:
        out += [f"  Go to: {best['shelter']}",
                f"  Total Distance: {m['meters']:,.0f} meters | Estimated Time: {m['minutes']:.1f} mins",
                f"  Deepest water on route: {m['max_depth']:.1f} m", "", "STEP BY STEP"]
        out += [f"  {i}. {line}" for i, line in enumerate(steps, 1)]
    out += ["", f"FORECAST ({rain.lower()} rain, +{RAIN[rain]:.2f} m per hour)", "  Hour | Water level | Route"]
    for row in rows[::2]:
        out.append(f"  {row['h']:>4} | {row['level']:>8.2f} m | {status_text(row['status'], mobility)}")
    out += ["", "CALL NOW (numbers can differ by district)"]
    out += [f"  {number:<16}{label}" for number, label in EMERGENCY_NUMBERS]
    out += ["", "MESSAGE TO SEND (SMS or WhatsApp)",
            f"  FLOOD EMERGENCY. I need rescue. Location: {where(me)} (map square row {r}, column {c}). "
            f"Water around me: {town.depth(r, c, level):.1f} m.",
            "", "WHILE YOU WAIT",
            "  Go to the highest floor. Stay away from floodwater and electric wires. Keep your phone charged.", ""]
    return "\n".join(out)


def export_packet(text, folder=None, filename="flood_emergency_packet.txt"):
    """Write the packet to a .txt file and return its full path."""
    path = os.path.join(folder or os.getcwd(), filename)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return os.path.abspath(path)
