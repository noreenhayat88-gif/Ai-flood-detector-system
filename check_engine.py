
import flood_planner as fp
import navigation as nav

town = fp.Town()
grid = town.cost_grid(3.0)
res = fp.plan(grid, "A*")
print("cost:", res["cost"], "| squares searched:", res["explored"])
print("shelters:", nav.SHELTERS)