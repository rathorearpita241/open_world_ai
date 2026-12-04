"""Open-World AI | Pathfinding Race Lab

BFS, Dijkstra and A* race across the SAME dynamic world (moving boulders, mud, a moving gate).
Some rounds have NO route at all, so you can see how each algorithm handles an impossible goal.
After EVERY round a full comparison of the three algorithms is shown, printed to the console,
and appended to results/race_log.csv.

Run:      python main.py
Headless: python main.py --headless --rounds 10 --scenario "Goal sealed"
"""
from __future__ import annotations
import argparse
import random
import sys

from algorithms.pathfinding import ALGORITHM_NAMES
from game.world import World, SCENARIOS, SCENARIO_INFO, MUD_COST
from game.simulation import Race, RESULT_LABEL
from analysis import report

COLS, ROWS, CELL = 32, 24, 24
MAP_W, MAP_H = COLS * CELL, ROWS * CELL
TOP, BOTTOM, PANEL = 52, 60, 404
WIDTH, HEIGHT = MAP_W + PANEL, TOP + MAP_H + BOTTOM
START, GOAL = (2, 2), (COLS - 3, ROWS - 3)
FPS = 60
SPEEDS = {'SLOW': 4, 'MED': 8, 'FAST': 20}

BG = (20, 25, 34); PANEL_BG = (29, 36, 48); GRID = (46, 58, 66); LINE = (66, 77, 94)
WHITE = (236, 241, 247); MUTED = (158, 173, 190); GREEN = (75, 198, 130)
YELLOW = (255, 205, 75); RED = (238, 91, 97)
AGENT_COLORS = {'BFS': (255, 150, 60), 'Dijkstra': (190, 130, 255), 'A*': (70, 215, 230)}
AGENT_OFFSET = {'BFS': (-5, -4), 'Dijkstra': (5, -4), 'A*': (0, 5)}
STATUS_COLORS = {'reached': GREEN, 'no_path': RED, 'timeout': YELLOW, 'waiting': YELLOW, 'moving': MUTED}


class Button:
    def __init__(self, rect, label, action):
        self.rect, self.label, self.action = rect, label, action


class App:
    def __init__(self, scenario='Solvable', seed=None):
        import pygame
        self.pg = pygame
        pygame.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption('Open-World AI | Pathfinding Race Lab')
        self.clock = pygame.time.Clock()
        self._fonts = {}
        self.scenario = scenario
        self.start, self.goal = START, GOAL   # chosen by the player; kept across new rounds
        self.place = 'goal'                   # what a plain left-click places: 'goal' or 'start'
        self.base_seed = seed if seed is not None else random.randrange(1, 10_000)
        self.round_no = 1                 # the round currently being played
        self.map_no = 0
        self.speed_name = 'MED'
        self.dynamic, self.edit_mode, self.terrain = True, False, True
        self.running, self.overlay, self.reported = False, False, False
        self.tick_acc = 0.0
        self.session = report.SessionStats(ALGORITHM_NAMES)
        self.last_result = None
        self.status = 'Pick a scenario, then press START (Space).'
        self.buttons: list[Button] = []
        self.new_round(first=True)
        self.build_layout()

    # ------------------------------------------------------------------ fonts
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self._fonts:
            self._fonts[key] = self.pg.font.SysFont('segoeui,helveticaneue,arial,dejavusans,liberationsans', size, bold=bold)
        return self._fonts[key]

    # ------------------------------------------------------------------ game flow
    def new_round(self, first=False):
        self.map_no += 1
        seed = self.base_seed + self.map_no * 101
        self.world = World(COLS, ROWS, self.start, self.goal, self.scenario, seed, terrain=self.terrain)
        self.restart_race(note=None)
        kind = self.world.kind
        if first:
            return
        self.status = (f'New map ({kind}). ' if kind != self.scenario else 'New map. ') + 'Press START (Space).'

    def restart_race(self, note='Replaying the same map from tick 0.'):
        self.world.reset()
        self.race = Race(self.world, dynamic=self.dynamic)
        self.running, self.overlay, self.reported, self.tick_acc = False, False, False, 0.0
        if note:
            self.status = note

    def set_scenario(self, delta):
        i = (SCENARIOS.index(self.scenario) + delta) % len(SCENARIOS)
        self.scenario = SCENARIOS[i]
        self.new_round()

    def toggle_run(self):
        if self.race.finished:
            self.restart_race('Replaying the same map.')
        self.running = not self.running
        if self.running:
            self.overlay = False

    def step_once(self):
        if not self.race.finished:
            self.running = False
            self.race.tick_once()

    def finish_now(self):
        if not self.race.finished:
            self.race.run_to_end()

    def finish_round(self):
        """Called once when every agent is done: build, show, print and log the comparison."""
        res = self.race.result(self.round_no)
        self.last_result, self.reported, self.running, self.overlay = res, True, False, True
        self.session.add(res)
        text = report.format_round(res)
        print(text + '\n')
        try:
            report.append_csv(res)
            report.save_round_text(res)
        except OSError as e:
            print('(could not write results files:', e, ')')
        self.round_no += 1
        win = res.rows[0]
        self.status = (f"Round done. Winner: {win['name']}." if win['reached']
                       else 'Round done. No algorithm reached the goal (see comparison).')

    def place_point(self, which, p):
        """Move the START or the GOAL to cell p and restart the race on the same map."""
        w = self.world
        other = w.goal if which == 'start' else w.start
        if p == other:
            self.status = f'The {which} cannot be on the same cell as the {"goal" if which == "start" else "start"}.'
            return
        if p in w.walls or p in w.gate_cells:
            self.status = 'That is a stone wall or the gate. Pick another cell.'
            return
        new_start, new_goal = (p, w.goal) if which == 'start' else (w.start, p)
        note = f'{which.capitalize()} moved. Race restarted on the same map.'
        if w.kind in ('Goal sealed', 'Start trapped'):
            # these scenarios build their walls around the start/goal, so rebuild them around the new point
            cand = World(COLS, ROWS, new_start, new_goal, self.scenario, w.seed, terrain=w.terrain)
            if new_start in cand.initial_blocked() or new_goal in cand.initial_blocked():
                self.status = 'That spot would be inside the sealing walls. Pick another cell.'
                return
            self.world = cand
            note = f'{which.capitalize()} moved. Walls were rebuilt around it; same seed.'
        else:
            w.clear_for_point(p)          # a tree/boulder under the new point is removed
            w.start, w.goal = new_start, new_goal
        self.start, self.goal = new_start, new_goal
        self.restart_race(note)

    def toggle_place(self):
        self.place = 'start' if self.place == 'goal' else 'goal'
        self.status = f'Left-click now sets the {self.place.upper()}. (Shift+click always sets the start.)'

    def edit_cell(self, p):
        occupied = {a.pos for a in self.race.agents}
        if self.world.toggle(p, occupied):
            self.status = 'Obstacle edited - agents re-plan if their route is affected.'
        else:
            self.status = 'That cell cannot be edited.'

    def toggle_dynamic(self):
        self.dynamic = not self.dynamic
        self.race.dynamic = self.dynamic
        self.status = 'Dynamic obstacles ' + ('ON: boulders move and the gate toggles.' if self.dynamic else 'OFF: the world is frozen.')

    def toggle_edit(self):
        self.edit_mode = not self.edit_mode
        self.status = 'Edit mode ON: left-click toggles obstacles.' if self.edit_mode else f'Edit mode OFF: left-click sets the {self.place}.'

    def toggle_terrain(self):
        self.terrain = not self.terrain
        self.status = 'Mud ' + ('ON' if self.terrain else 'OFF') + ' (applies to the next NEW ROUND).'

    def set_speed(self, name):
        self.speed_name = name

    # ------------------------------------------------------------------ layout
    def build_layout(self):
        pg = self.pg
        x0, w = MAP_W + 18, PANEL - 36
        y = TOP + 34
        self.scn_prev = pg.Rect(x0, y, 34, 32); self.scn_next = pg.Rect(x0 + w - 34, y, 34, 32)
        self.scn_label = pg.Rect(x0 + 40, y, w - 80, 32)
        B = self.buttons
        B += [Button(self.scn_prev, '<', lambda: self.set_scenario(-1)), Button(self.scn_next, '>', lambda: self.set_scenario(1))]
        y += 76
        bw = (w - 3 * 6) // 4
        for i, (label, fn) in enumerate((('START', self.toggle_run), ('STEP', self.step_once),
                                         ('FINISH', self.finish_now), ('RESTART', lambda: self.restart_race()))):
            B.append(Button(pg.Rect(x0 + i * (bw + 6), y, bw, 32), label, fn))
        self.start_btn = B[-4]
        y += 38
        hw = (w - 6) // 2
        B += [Button(pg.Rect(x0, y, hw, 32), 'NEW ROUND  (G)', self.new_round),
              Button(pg.Rect(x0 + hw + 6, y, hw, 32), 'LAST RESULT  (H)', self.show_overlay)]
        y += 38
        self.dyn_btn = Button(pg.Rect(x0, y, hw, 32), '', self.toggle_dynamic)
        self.edit_btn = Button(pg.Rect(x0 + hw + 6, y, hw, 32), '', self.toggle_edit)
        B += [self.dyn_btn, self.edit_btn]
        y += 38
        self.mud_btn = Button(pg.Rect(x0, y, hw, 32), '', self.toggle_terrain)
        self.place_btn = Button(pg.Rect(x0 + hw + 6, y, hw, 32), '', self.toggle_place)
        B += [self.mud_btn, self.place_btn]
        y += 38
        sw = (w - 12) // 3
        self.speed_btns = []
        for i, name in enumerate(SPEEDS):
            b = Button(pg.Rect(x0 + i * (sw + 6), y, sw, 30), name, lambda n=name: self.set_speed(n))
            self.speed_btns.append(b); B.append(b)
        self.cards_y = y + 58

    def show_overlay(self):
        if self.last_result:
            self.overlay = True
        else:
            self.status = 'No finished round yet. Press FINISH to run one instantly.'

    # ------------------------------------------------------------------ input
    def click(self, pos, button):
        if self.overlay:
            self.overlay = False
            return
        x, y = pos
        if x < MAP_W and TOP <= y < TOP + MAP_H:
            p = (x // CELL, (y - TOP) // CELL)
            shift = self.pg.key.get_mods() & self.pg.KMOD_SHIFT
            if button == 3:
                self.edit_cell(p)
            elif button == 1 and shift:
                self.place_point('start', p)
            elif self.edit_mode:
                self.edit_cell(p)
            else:
                self.place_point(self.place, p)
            return
        if button == 1:
            for b in self.buttons:
                if b.rect.collidepoint(pos):
                    b.action()
                    return

    def key(self, k):
        pg = self.pg
        if self.overlay and k in (pg.K_RETURN, pg.K_SPACE, pg.K_KP_ENTER):
            self.overlay = False
            return
        table = {pg.K_SPACE: self.toggle_run, pg.K_n: self.step_once, pg.K_f: self.finish_now,
                 pg.K_r: lambda: self.restart_race(), pg.K_g: self.new_round, pg.K_c: lambda: self.set_scenario(1),
                 pg.K_d: self.toggle_dynamic, pg.K_e: self.toggle_edit, pg.K_t: self.toggle_terrain, pg.K_s: self.toggle_place, pg.K_h: self.show_overlay}
        if k in table:
            table[k]()

    # ------------------------------------------------------------------ update
    def update(self, dt):
        if self.running and not self.race.finished:
            self.tick_acc += dt * SPEEDS[self.speed_name]
            while self.tick_acc >= 1 and not self.race.finished:
                self.tick_acc -= 1
                self.race.tick_once()
        if self.race.finished and not self.reported:
            self.finish_round()

    # ------------------------------------------------------------------ drawing helpers
    def text(self, s, x, y, color=WHITE, size=15, bold=False, right=False, center=False):
        surf = self.font(size, bold).render(str(s), True, color)
        r = surf.get_rect()
        if right: r.topright = (x, y)
        elif center: r.midtop = (x, y)
        else: r.topleft = (x, y)
        self.screen.blit(surf, r)
        return r

    def draw_button(self, b, label=None, active=False):
        pg = self.pg
        pg.draw.rect(self.screen, (61, 88, 120) if active else (43, 53, 68), b.rect, border_radius=7)
        pg.draw.rect(self.screen, (92, 126, 165) if active else (72, 92, 118), b.rect, 1, border_radius=7)
        surf = self.font(14, True).render(label or b.label, True, WHITE)
        self.screen.blit(surf, surf.get_rect(center=b.rect.center))

    @staticmethod
    def wrap(text, limit):
        lines, line = [], ''
        for word in text.split():
            if len(line) + len(word) + 1 > limit:
                lines.append(line); line = word
            else:
                line = (line + ' ' + word).strip()
        if line: lines.append(line)
        return lines

    @staticmethod
    def center_of(cell, off=(0, 0)):
        return (cell[0] * CELL + CELL // 2 + off[0], TOP + cell[1] * CELL + CELL // 2 + off[1])

    # ------------------------------------------------------------------ drawing
    def draw(self):
        pg, scr, w = self.pg, self.screen, self.world
        scr.fill(BG)
        pg.draw.rect(scr, PANEL_BG, (0, 0, WIDTH, TOP))
        self.text('PATHFINDING RACE LAB', 18, 12, WHITE, 22, True)
        self.text('BFS  vs  Dijkstra  vs  A*   on a world that moves', 330, 19, MUTED, 15)
        self.text(f'Round {self.round_no}', WIDTH - 18, 17, YELLOW, 18, True, right=True)
        # terrain
        for y in range(ROWS):
            for x in range(COLS):
                r = pg.Rect(x * CELL, TOP + y * CELL, CELL, CELL)
                pg.draw.rect(scr, (32, 52, 48) if (x + y) % 2 else (35, 57, 51), r)
                if (x, y) in w.mud:
                    pg.draw.rect(scr, (92, 72, 52), r.inflate(-2, -2), border_radius=6)
                    pg.draw.circle(scr, (112, 90, 64), r.center, 3)
                pg.draw.rect(scr, GRID, r, 1)
        # walls, trees, boulders, gate
        for (x, y) in w.static:
            r = pg.Rect(x * CELL + 2, TOP + y * CELL + 2, CELL - 4, CELL - 4)
            if (x, y) in w.walls:
                pg.draw.rect(scr, (112, 118, 128), r, border_radius=3)
                pg.draw.rect(scr, (78, 84, 94), r, 2, border_radius=3)
            else:
                pg.draw.rect(scr, (101, 83, 65), r, border_radius=4)
                pg.draw.circle(scr, (64, 118, 82), r.center, CELL // 2 - 3)
        for c in w.movers.values():
            r = pg.Rect(c[0] * CELL + 3, TOP + c[1] * CELL + 3, CELL - 6, CELL - 6)
            pg.draw.rect(scr, (222, 84, 64), r, border_radius=9)
            pg.draw.rect(scr, (255, 170, 140), r, 2, border_radius=9)
            pg.draw.circle(scr, (255, 214, 190), (r.centerx - 3, r.centery - 3), 2)
        for c in w.gate_cells:
            r = pg.Rect(c[0] * CELL + 1, TOP + c[1] * CELL + 1, CELL - 2, CELL - 2)
            if w.gate_closed:
                pg.draw.rect(scr, (214, 160, 46), r, border_radius=3)
                for k in range(3):
                    pg.draw.line(scr, (80, 56, 10), (r.left + 3, r.top + 5 + k * 7), (r.right - 3, r.top + 5 + k * 7), 2)
            else:
                pg.draw.rect(scr, GREEN, r, 2, border_radius=3)
        # planned routes
        for a in self.race.agents:
            pts = [self.center_of(c, AGENT_OFFSET[a.name]) for c in ([a.pos] + a.path[a.idx:])] if a.path else []
            if len(pts) > 1:
                pg.draw.lines(scr, AGENT_COLORS[a.name], False, pts, 2)
        # start / goal
        for cell, col, lab in ((w.start, GREEN, 'S'), (w.goal, YELLOW, 'G')):
            c = self.center_of(cell)
            pg.draw.circle(scr, col, c, CELL // 2 - 2)
            t = self.font(14, True).render(lab, True, (20, 30, 35))
            scr.blit(t, t.get_rect(center=c))
        # agents
        for a in self.race.agents:
            c = self.center_of(a.pos, AGENT_OFFSET[a.name])
            pg.draw.circle(scr, (245, 246, 250), c, 7)
            pg.draw.circle(scr, AGENT_COLORS[a.name], c, 5)
            if a.status == 'no_path':
                pg.draw.line(scr, RED, (c[0] - 6, c[1] - 6), (c[0] + 6, c[1] + 6), 3)
                pg.draw.line(scr, RED, (c[0] - 6, c[1] + 6), (c[0] + 6, c[1] - 6), 3)
            elif a.status == 'reached':
                pg.draw.circle(scr, GREEN, c, 9, 2)
            elif a.status == 'waiting':
                pg.draw.circle(scr, YELLOW, c, 9, 1)
        self.draw_panel()
        self.draw_bottom()
        if self.overlay and self.last_result:
            self.draw_overlay()
        pg.display.flip()

    def draw_panel(self):
        pg, scr = self.pg, self.screen
        sx = MAP_W
        pg.draw.rect(scr, PANEL_BG, (sx, TOP, PANEL, HEIGHT - TOP))
        x0, w = sx + 18, PANEL - 36
        self.text('SCENARIO', x0, TOP + 12, MUTED, 13, True)
        for b in (self.buttons[0], self.buttons[1]):
            self.draw_button(b)
        pg.draw.rect(scr, (24, 30, 41), self.scn_label, border_radius=7)
        self.text(self.scenario, self.scn_label.centerx, self.scn_label.y + 7, YELLOW, 16, True, center=True)
        info = SCENARIO_INFO[self.scenario]
        if self.scenario == 'Random mix':
            info = f'This round: {self.world.kind}. ' + SCENARIO_INFO[self.world.kind]
        for i, line in enumerate(self.wrap(info, 52)[:2]):
            self.text(line, x0, self.scn_label.bottom + 6 + i * 16, MUTED, 13)
        self.draw_button(self.start_btn, 'PAUSE' if self.running else ('REPLAY' if self.race.finished else 'START'), self.running)
        for b in self.buttons[2:]:
            if b in (self.start_btn, self.dyn_btn, self.edit_btn, self.mud_btn, self.place_btn) or b in self.speed_btns:
                continue
            self.draw_button(b)
        self.draw_button(self.dyn_btn, 'DYNAMIC: ' + ('ON' if self.dynamic else 'OFF') + ' (D)', self.dynamic)
        self.draw_button(self.edit_btn, 'EDIT: ' + ('ON' if self.edit_mode else 'OFF') + ' (E)', self.edit_mode)
        self.draw_button(self.place_btn, 'CLICK SETS: ' + self.place.upper() + ' (S)', True)
        self.draw_button(self.mud_btn, 'MUD: ' + ('ON' if self.terrain else 'OFF') + ' (T)', self.terrain)
        for b in self.speed_btns:
            self.draw_button(b, active=(b.label == self.speed_name))
        # live comparison cards
        y = self.cards_y
        self.text(f'LIVE COMPARISON   tick {self.race.tick}', x0, y - 22, WHITE, 14, True)
        for a in self.race.agents:
            card = pg.Rect(x0, y, w, 58)
            pg.draw.rect(scr, (36, 45, 60), card, border_radius=8)
            pg.draw.rect(scr, AGENT_COLORS[a.name], (card.x, card.y, 6, card.h), border_top_left_radius=8, border_bottom_left_radius=8)
            self.text(a.name, card.x + 16, card.y + 4, WHITE, 16, True)
            st = RESULT_LABEL[a.status]
            if a.status == 'waiting':
                st += f' ({a.wait}/{self.race.patience})'
            self.text(st, card.right - 12, card.y + 5, STATUS_COLORS[a.status], 14, True, right=True)
            self.text(f'Steps {a.steps}   Cost {a.travel_cost:.0f}   Replans {a.replans}   Searches {a.searches}',
                      card.x + 16, card.y + 24, MUTED, 13)
            self.text(f'Nodes {a.nodes}   Search time {a.time_ms:.2f} ms', card.x + 16, card.y + 40, MUTED, 13)
            y += 64
        # session totals
        y += 2
        pg.draw.line(scr, LINE, (x0, y), (x0 + w, y), 1)
        y += 8
        self.text(f'SESSION  ({self.session.rounds} round{"s" if self.session.rounds != 1 else ""} played)', x0, y, WHITE, 14, True)
        y += 22
        self.text('Algorithm      Wins    Reached    Avg nodes', x0, y, MUTED, 12)
        y += 17
        for r in self.session.summary_rows():
            self.text(r['name'], x0, y, AGENT_COLORS[r['name']], 13, True)
            self.text(str(r['wins']), x0 + 112, y, WHITE, 13)
            self.text(f"{r['reached']}/{r['rounds']}", x0 + 168, y, WHITE, 13)
            self.text(f"{r['avg_nodes']:.0f}", x0 + 258, y, WHITE, 13)
            y += 18

    def draw_bottom(self):
        pg, scr = self.pg, self.screen
        y0 = TOP + MAP_H
        pg.draw.rect(scr, (24, 30, 41), (0, y0, MAP_W, BOTTOM))
        self.text(self.status, 12, y0 + 5, YELLOW if 'No algorithm' in self.status else WHITE, 14)
        self.text('Space start/pause · N step · F finish · R replay · G new round · C scenario · D dynamic · E edit · T mud · H result',
                  12, y0 + 25, MUTED, 12)
        self.text('Click map: set GOAL (or START, press S) · Shift+click: set START · Right-click: add/remove obstacle',
                  12, y0 + 41, MUTED, 12)

    def draw_overlay(self):
        pg, scr = self.pg, self.screen
        res = self.last_result
        dim = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA); dim.fill((8, 11, 16, 200)); scr.blit(dim, (0, 0))
        box = pg.Rect(40, 36, WIDTH - 80, HEIGHT - 72)
        pg.draw.rect(scr, (27, 34, 46), box, border_radius=12)
        pg.draw.rect(scr, (92, 126, 165), box, 2, border_radius=12)
        x, y = box.x + 24, box.y + 16
        kind = res.scenario + (f' -> {res.kind}' if res.kind != res.scenario else '')
        self.text(f'ROUND {res.round_no} COMPARISON', x, y, WHITE, 24, True)
        self.text(f'{kind}   |   seed {res.seed}   |   {res.ticks} ticks   |   dynamic obstacles {"ON" if res.dynamic else "OFF"}',
                  box.right - 24, y + 8, MUTED, 14, right=True)
        y += 38
        gt_col = GREEN if res.ground_truth else RED
        self.text('Ground truth: ' + report.ground_truth_text(res), x, y, gt_col, 16, True)
        y += 32
        cols = [('#', 'rank', 0), ('Algorithm', 'name', 34), ('Result', 'result', 136), ('Ticks', 'ticks', 236),
                ('Steps', 'steps', 300), ('Cost', 'travel_cost', 362), ('Replans', 'replans', 422),
                ('Searches', 'searches', 505), ('Nodes', 'nodes', 598), ('Time ms', 'time_ms', 676),
                ('1st-search nodes', 'first_nodes', 760), ('Verdict', 'verdict', 900)]
        pg.draw.line(scr, LINE, (x, y + 22), (box.right - 24, y + 22), 1)
        for h, _, dx in cols:
            self.text(h, x + dx, y, MUTED, 13, True)
        y += 30
        best = {k: min((r[k] for r in res.rows if r[k] is not None), default=None)
                for k in ('nodes', 'time_ms', 'first_nodes', 'replans', 'searches', 'steps')}
        for r in res.rows:
            row = pg.Rect(x - 8, y - 4, box.w - 32, 34)
            pg.draw.rect(scr, (36, 45, 60) if r['rank'] != 1 else (36, 62, 58), row, border_radius=7)
            pg.draw.rect(scr, AGENT_COLORS[r['name']], (row.x, row.y, 5, row.h), border_radius=3)
            for _, key, dx in cols:
                s = report.cell_text(r, key)
                col = WHITE
                if key == 'name': col = AGENT_COLORS[r['name']]
                elif key == 'result': col = STATUS_COLORS[r['status']]
                elif key == 'verdict': col = GREEN if r['verdict_ok'] else (MUTED if r['verdict_ok'] is None else RED)
                elif key in best and best[key] is not None and r[key] == best[key] and len({q[key] for q in res.rows}) > 1:
                    col = GREEN
                self.text(s, x + dx, y + 4, col, 16, key in ('name', 'result', 'rank'))
            y += 40
        self.text('Green = best value in that column.  Ticks include mud slowdown and waiting.', x, y, MUTED, 12)
        y += 26
        self.text('WHAT HAPPENED', x, y, WHITE, 15, True)
        y += 24
        for s in report.insights(res):
            for i, line in enumerate(self.wrap(s, 130)):
                self.text(('•  ' if i == 0 else '    ') + line, x, y, WHITE, 14)
                y += 19
        y += 10
        pg.draw.line(scr, LINE, (x, y), (box.right - 24, y), 1)
        y += 10
        self.text(f'SESSION TOTALS  ({self.session.rounds} round{"s" if self.session.rounds != 1 else ""})', x, y, WHITE, 15, True)
        y += 24
        heads = [('Algorithm', 0), ('Wins', 120), ('Goal reached', 190), ('Avg nodes / round', 310),
                 ('Avg search ms', 470), ('Correct verdicts', 610), ('No-path verdicts correct', 770)]
        for h, dx in heads:
            self.text(h, x + dx, y, MUTED, 13, True)
        y += 20
        for r in self.session.summary_rows():
            vals = [r['name'], r['wins'], f"{r['reached']}/{r['rounds']}", f"{r['avg_nodes']:.0f}", f"{r['avg_ms']:.3f}",
                    f"{r['correct']}/{r['judged']}", f"{r['nopath_ok']}/{r['nopath_n']}"]
            for (h, dx), v in zip(heads, vals):
                self.text(v, x + dx, y, AGENT_COLORS[r['name']] if dx == 0 else WHITE, 15, dx == 0)
            y += 22
        self.text('Click or press Enter to close   ·   G: new round   ·   Space: replay this map   ·   saved to results/race_log.csv',
                  box.centerx, box.bottom - 28, MUTED, 13, center=True)

    # ------------------------------------------------------------------ main loop
    def run(self):
        pg = self.pg
        while True:
            dt = min(self.clock.tick(FPS) / 1000, 0.05)
            for e in pg.event.get():
                if e.type == pg.QUIT:
                    pg.quit(); sys.exit()
                elif e.type == pg.MOUSEBUTTONDOWN:
                    self.click(e.pos, e.button)
                elif e.type == pg.KEYDOWN:
                    if e.key == pg.K_ESCAPE:
                        pg.quit(); sys.exit()
                    self.key(e.key)
            self.update(dt)
            self.draw()


def main(argv=None):
    p = argparse.ArgumentParser(description='Pathfinding race: BFS vs Dijkstra vs A* on a dynamic world.')
    p.add_argument('--scenario', default='Solvable', choices=SCENARIOS)
    p.add_argument('--seed', type=int, default=None, help='fix the random seed for repeatable maps')
    p.add_argument('--headless', action='store_true', help='no window: simulate rounds and print the comparisons')
    p.add_argument('--rounds', type=int, default=5, help='rounds to simulate in --headless mode')
    a = p.parse_args(argv)
    if a.headless:
        from analysis.benchmark import run_benchmark
        run_benchmark(a.rounds, None if a.scenario == 'Random mix' else [a.scenario], True, 0.17,
                      a.seed or 1, verbose=True)
        return
    App(a.scenario, a.seed).run()


if __name__ == '__main__':
    main()
