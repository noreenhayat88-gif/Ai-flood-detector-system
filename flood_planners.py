import heapq
import sys
import time
from collections import deque

# ----------------------------------------------------------------------------
# 1. THE TOWN (2D arrays)
# ----------------------------------------------------------------------------
ROWS, COLS = 21, 29
START = (6, 0)          # (row, col) stranded person, west bank
GOAL = (12, 28)         # safe shelter on high ground, east bank
RIVER_COL = 14
BRIDGES = {4: 3.0, 16: 4.0}   # bridge row -> bridge height (higher = floods later)
BLOCK_DEPTH = 2.0             # water this deep (or more) cannot be crossed
LEVEL_MIN, LEVEL_MAX, LEVEL_STEP = 0.5, 5.75, 0.25
SEED = 7