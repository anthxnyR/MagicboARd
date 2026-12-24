"""Clasificación: separar las piezas en dos grupos, por figura o por color.

En la pantalla de opciones se elige, tocando, qué clasificar y con qué piezas:
virtuales (se arrastran con el dedo) o físicas.

Teclas: v = verificar, h = mostrar u ocultar los óvalos.
"""
from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from magicboard import BGR, COLORS, Button, Game, Rect, SimPiece, launch

ROOT = Path(__file__).resolve().parent.parent
KINDS = ["circulo", "cuadrado", "triangulo", "estrella"]
MIN_PIECES, MAX_PIECES = 5, 12
RADIUS = 30
MARK_TIME = 2.0
WIN_TIME = 5.0
WHITE, GREEN, RED = (255, 255, 255), (0, 200, 0), (0, 0, 255)


@dataclass(eq=False)
class Figure:
    kind: str
    color: str
    x: float
    y: float


@dataclass
class Oval:
    x: float
    y: float
    a: float
    b: float

    def contains(self, item):
        return ((item.x - self.x) / self.a) ** 2 + ((item.y - self.y) / self.b) ** 2 <= 1


def find_mistakes(items, ovals, value):
    """Piezas mal clasificadas. `value(item)` es lo que se compara: figura o color.

    Si alguna está fuera de los óvalos, solo se señalan esas. Si no, en cada óvalo
    sobran las que no son del grupo mayoritario.
    """
    outside = [i for i in items if not any(o.contains(i) for o in ovals)]
    if outside:
        return outside
    groups = [[i for i in items if o.contains(i)] for o in ovals]
    counts = [Counter(map(value, group)) for group in groups]
    # Primero el óvalo con el grupo más claro; el otro evita ese valor si hay empate.
    order = sorted(range(len(ovals)), key=lambda n: -_lead(counts[n]))
    taken, mistakes = set(), []
    for n in order:
        if not counts[n]:
            continue
        winner = max(counts[n], key=lambda v: (counts[n][v], v not in taken))
        taken.add(winner)
        mistakes += [i for i in groups[n] if value(i) != winner]
    return mistakes


def _lead(count):
    top = [n for _, n in count.most_common(2)] + [0, 0]
    return top[0] - top[1]


# Para el modo de piezas físicas: empiezan fuera de la mesa.
SIM_PIECES = [
    SimPiece("cuadrado", "rojo", 60, 320), SimPiece("circulo", "rojo", 150, 320),
    SimPiece("cuadrado", "verde", 60, 420), SimPiece("circulo", "azul", 150, 420),
    SimPiece("cuadrado", "azul", 60, 520), SimPiece("circulo", "verde", 150, 520),
]


class Clasificacion(Game):
    sim_pieces = SIM_PIECES

    def on_start(self):
        self.track_pieces = False
        self.playing = False
        self.by = "figuras"
        self.physical = False
        self.count = MIN_PIECES
        self.pieces = {}  # piezas físicas, por id
        self.figures = []  # figuras virtuales
        self.held = {}  # id del toque -> (figura, dx, dy)
        self.marks = {}  # pieza -> segundos que le quedan a la equis
        self.show_ovals = True
        self.win_left = 0.0

        area = self.board.area
        self.ovals = [
            Oval(area.x0 + area.width * f, area.center[1], area.width * 0.24, area.height * 0.49)
            for f in (0.25, 0.75)
        ]
        left, right = area.center[0] - 225, area.center[0] + 25
        top = area.y0 + 60

        def button(x, y, label, width=200):
            return Button(Rect(x, y, x + width, y + 70), label)

        self.buttons = {
            "figuras": button(left, top, "Figuras"),
            "colores": button(left, top + 90, "Colores"),
            "virtuales": button(right, top, "Virtuales"),
            "fisicas": button(right, top + 90, "Fisicas"),
            "menos": button(left, top + 230, "-", 80),
            "mas": button(right + 120, top + 230, "+", 80),
            "jugar": button(left + 125, top + 330, "Jugar"),
        }

    # --- Opciones -------------------------------------------------------------

    def choose(self, option):
        if option in ("figuras", "colores"):
            self.by = option
        elif option in ("virtuales", "fisicas"):
            self.physical = option == "fisicas"
        elif option == "jugar":
            self.playing = True
            self.track_pieces = self.physical
            if not self.physical:
                self.figures = self.create_figures()
        elif not self.physical:
            step = 1 if option == "mas" else -1
            self.count = min(MAX_PIECES, max(MIN_PIECES, self.count + step))

    def create_figures(self):
        """Figuras de dos grupos, con al menos una de cada uno, sin solaparse."""
        by_kind = self.by == "figuras"
        groups = random.sample(KINDS if by_kind else list(COLORS), 2)
        values = groups + random.choices(groups, k=self.count - 2)
        area, figures = self.board.area, []
        for value in values:
            kind = value if by_kind else random.choice(KINDS)
            color = random.choice(list(COLORS)) if by_kind else value
            while True:
                figure = Figure(
                    kind, color,
                    random.uniform(area.x0 + RADIUS, area.x1 - RADIUS),
                    random.uniform(area.y0 + RADIUS, area.y1 - RADIUS),
                )
                if not overlaps(figure, figures):
                    break
            figures.append(figure)
        return figures

    # --- Eventos --------------------------------------------------------------

    def on_touch_down(self, touch):
        if not self.playing:
            option = next((n for n, b in self.buttons.items() if b.contains(touch)), None)
            if option:
                self.choose(option)
            return
        self.grab(touch)

    def grab(self, touch):
        taken = [figure for figure, _, _ in self.held.values()]
        for figure in self.figures:
            near = math.hypot(figure.x - touch.x, figure.y - touch.y) < RADIUS
            if near and figure not in taken and figure not in self.marks:
                self.held[touch.id] = (figure, figure.x - touch.x, figure.y - touch.y)
                return

    def on_touch_move(self, touch):
        if touch.id not in self.held:
            if self.playing:
                self.grab(touch)  # también vale deslizar el dedo hasta una figura
            return
        figure, dx, dy = self.held[touch.id]
        area = self.board.area
        x = min(area.x1 - RADIUS, max(area.x0 + RADIUS, touch.x + dx))
        y = min(area.y1 - RADIUS, max(area.y0 + RADIUS, touch.y + dy))
        others = [f for f in self.figures if f is not figure]
        if not self.win_left and not overlaps(Figure("", "", x, y), others):
            figure.x, figure.y = x, y

    def on_touch_up(self, touch):
        self.held.pop(touch.id, None)

    def on_piece_placed(self, piece):
        self.pieces[piece.id] = piece

    def on_piece_removed(self, piece):
        self.pieces.pop(piece.id, None)

    def on_key(self, key):
        if key == "h":
            self.show_ovals = not self.show_ovals
        elif key == "v" and self.playing and not self.win_left:
            self.verify()

    def verify(self):
        items = list(self.pieces.values()) if self.physical else self.figures
        if not items:
            return
        mistakes = find_mistakes(items, self.ovals, self.value)
        # Se guarda una copia de la posición: la pieza física puede retirarse.
        self.marks = {item if not self.physical else copy_of(item): MARK_TIME for item in mistakes}
        self.board.play(ROOT / ("sounds/incorrect.mp3" if mistakes else "sounds/victory.mp3"))
        if mistakes:
            self.held = {t: h for t, h in self.held.items() if h[0] not in self.marks}
        else:
            self.win_left = WIN_TIME

    def value(self, item):
        if self.by == "colores":
            return item.color
        return "cuadrado" if item.kind == "rectangulo" else item.kind

    # --- Cada frame -----------------------------------------------------------

    def update(self, dt):
        self.marks = {item: left - dt for item, left in self.marks.items() if left > dt}
        if self.win_left:
            self.win_left = max(0.0, self.win_left - dt)
            if not self.win_left:
                self.board.quit()

    def draw(self, canvas):
        if not self.playing:
            return self.draw_options(canvas)
        if self.show_ovals:
            for oval in self.ovals:
                canvas.ellipse((oval.x, oval.y), (oval.a, oval.b), WHITE, 3)
        for figure in self.figures:
            canvas.shape(figure.kind, figure, RADIUS * 2, BGR[figure.color])
        for item in self.marks:
            d = RADIUS * 1.5
            canvas.line((item.x - d, item.y - d), (item.x + d, item.y + d), RED, 5)
            canvas.line((item.x - d, item.y + d), (item.x + d, item.y - d), RED, 5)

    def draw_options(self, canvas):
        titles = [("Clasificar por", "figuras"), ("Piezas", "virtuales")]
        for title, name in titles:
            rect = self.buttons[name].rect
            canvas.text(title, (rect.center[0], rect.y0 - 25), 0.8)
        chosen = {self.by, "fisicas" if self.physical else "virtuales"}
        for name, button in self.buttons.items():
            if name in ("menos", "mas") and self.physical:
                continue
            button.color = GREEN if name in chosen else WHITE
            button.draw(canvas, filled=name in chosen or name == "jugar")
        if not self.physical:
            middle = self.board.area.center[0]
            y = self.buttons["mas"].rect.center[1]
            canvas.text(f"{self.count} fichas", (middle, y), 1.0)


def overlaps(figure, others):
    return any(math.hypot(figure.x - o.x, figure.y - o.y) < 2 * RADIUS for o in others)


def copy_of(piece):
    return Figure(piece.kind, piece.color, piece.x, piece.y)


if __name__ == "__main__":
    launch(Clasificacion(), ROOT / "config/ultima_configuracion_coordenadas.json", __doc__)
