# Project Report Outline

## Title
Comparing BFS, Dijkstra and A* for Shortest-Path Search in a Dynamic Game World, Including Unreachable Goals

## Abstract
A 2D game simulation in which three agents, each driven by BFS, Dijkstra or A*, navigate the same grid world at the same time. The world changes while they move: boulders walk randomly, a gate opens and closes, and mud makes terrain cost uneven. Agents re-plan when their route is blocked. Several scenarios have no route at all, to measure how each algorithm behaves when a goal is unreachable. Each round produces a comparison of success, arrival time, nodes explored, search time, re-plans and correctness of the "no path" verdict.

## Objectives
1. Model the game map as a weighted grid graph.
2. Implement BFS, Dijkstra and A* and compare them under identical dynamic conditions.
3. Handle moving obstacles through re-planning, and handle missing routes through wait-and-retry with a patience limit.
4. Evaluate unreachable-goal cases against an independent ground-truth check.
5. Report a comparison after every round and over many rounds.

## Methodology
Cells are vertices, 4-neighbour links are edges, mud cells cost 3 and others cost 1. All agents share one deterministic world (seeded), advanced one tick at a time. Per tick: the world moves, each agent verifies its remaining route, re-plans if blocked, waits and retries every 3 ticks if no route exists, and gives up after 30 ticks. Ground truth for "does a route exist at tick 0" comes from a flood fill that is separate from the three algorithms.

## Scenarios
Solvable, Goal sealed, Start trapped, Moving gate, Random mix (see README).

## Evaluation metrics
Result (reached / no path / timeout), arrival ticks, steps, terrain cost, re-plans, searches, nodes explored, search time, first-search nodes, verdict correctness, wins per session.

## Results
Run `python -m analysis.benchmark --rounds 50` and insert the generated tables and charts from `results/`. Report the Python version, machine, number of rounds and settings. Do not quote numbers that you have not run yourself.

## Discussion points
- When a route exists, A* explores far fewer nodes than BFS/Dijkstra; Dijkstra and A* find lower-cost routes than BFS once mud exists.
- When no route exists, all three exhaust the reachable region, so node counts tie and A*'s heuristic gives no advantage.
- Moving obstacles make re-planning cost the dominant factor: total nodes over a round, not one search, is what matters.

## Limitations and future work
4-direction movement, random-walk obstacles, full re-search on every re-plan. Future work: D* Lite or LPA* for incremental repair, diagonal moves, obstacles that chase agents, larger maps.
