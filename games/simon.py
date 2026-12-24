"""Simón Dice: dos jugadores, uno a cada lado, repiten la secuencia y le agregan un toque.

Cada jugador elige su avatar tocándolo. Los avatares se crean con el juego Avatares.
"""
from __future__ import annotations

import random
from pathlib import Path

from magicboard import BGR, Button, Game, Rect, TouchConfig, grid, launch

ROOT = Path(__file__).resolve().parent.parent
SHAPES = [("corazon", "rojo"), ("estrella", "verde"), ("rombo", "azul"), ("circulo", "amarillo")]
NOTES = ["F", "E", "D", "C"]
SHAPE_SIZE = 95
FLASH_TIME = 0.2
TURN_TIME = 0.5
ERROR_TIME = 2.0
PER_PAGE = 14
WHITE, RED = (255, 255, 255), (0, 0, 255)


class Simon(Game):
    touch_config = TouchConfig(offset_mm=5, band_mm=7)
    folder = ROOT / "avatars"

    def on_start(self):
        area = self.board.area
        self.avatars = {}  # grupo -> archivos
        for path in sorted(self.folder.glob("*_*.png")):
            self.avatars.setdefault(path.stem.rpartition("_")[2], []).append(path)
        self.avatars = {g: paths for g, paths in self.avatars.items() if len(paths) >= 2}
        self.group = next(iter(self.avatars)) if len(self.avatars) == 1 else None
        self.page = 0
        self.players = []  # archivos elegidos: [izquierda, derecha]
        self.playing = False

        self.sequence, self.entered = [], []
        self.turn = 0
        self.flash = None  # (botón, segundos que le quedan)
        self.pause = 0.0  # mientras dura no se aceptan toques
        self.failed = False

        top, bottom = area.y0 + 80, area.y1 - 80
        left = grid(Rect(area.x0 + 15, top, area.x0 + 255, bottom), 2, 2)
        right = grid(Rect(area.x1 - 255, top, area.x1 - 15, bottom), 2, 2)
        # La misma figura queda a la misma distancia del borde en ambos lados.
        self.cells = [
            [left[2 * (i % 2) + i // 2] for i in range(4)],
            [right[2 * (i % 2) + 1 - i // 2] for i in range(4)],
        ]
        x, y = area.center
        self.faces = [Rect(x - 70, y - 150, x + 70, y - 10), Rect(x - 70, y + 10, x + 70, y + 150)]

    # --- Elegir jugadores -----------------------------------------------------

    def options(self):
        """Lo que se puede tocar antes de jugar: [(zona, valor)]."""
        area = self.board.area
        cells = grid(Rect(area.x0, area.y0 + 50, area.x1, area.y1), 3, 5, gap=8)
        if self.group is None:
            return list(zip(cells, sorted(self.avatars)))
        paths = self.avatars[self.group]
        shown = paths[self.page * PER_PAGE : (self.page + 1) * PER_PAGE]
        options = list(zip(cells, shown))
        if len(paths) > PER_PAGE:
            options.append((cells[-1], "mas"))
        return options

    def choose(self, option):
        if self.group is None:
            self.group = option
        elif option == "mas":
            pages = -(-len(self.avatars[self.group]) // PER_PAGE)
            self.page = (self.page + 1) % pages
        elif option in self.players:
            self.players.remove(option)
        else:
            self.players.append(option)
            if len(self.players) == 2:
                self.playing = True
                self.start_round()

    # --- Juego ----------------------------------------------------------------

    def start_round(self):
        self.sequence, self.entered = [], []
        self.turn = random.randrange(2)
        self.failed = False
        self.pause = TURN_TIME

    def on_touch_down(self, touch):
        if not self.avatars:
            self.board.quit()
        elif not self.playing:
            option = next((value for rect, value in self.options() if rect.contains(touch)), None)
            if option is not None:
                self.choose(option)
        elif not self.pause:
            cells = self.cells[self.turn]
            pressed = next((i for i, cell in enumerate(cells) if cell.contains(touch)), None)
            if pressed is not None:
                self.press(pressed)

    def press(self, button):
        self.board.play(ROOT / f"sounds/simon/{NOTES[button]}.mp3")
        self.flash = (button, FLASH_TIME)
        position = len(self.entered)
        if position < len(self.sequence):
            if button != self.sequence[position]:
                self.board.play(ROOT / "sounds/incorrect.mp3")
                self.failed = True
                self.pause = ERROR_TIME
                return
            self.entered.append(button)
        else:  # repitió toda la secuencia: este toque es el nuevo
            self.sequence.append(button)
            self.entered = []
            self.turn = 1 - self.turn
            self.pause = TURN_TIME

    def update(self, dt):
        if self.flash:
            button, left = self.flash
            self.flash = (button, left - dt) if left > dt else None
        if self.pause:
            self.pause = max(0.0, self.pause - dt)
            if not self.pause and self.failed:
                self.start_round()

    # --- Dibujo ---------------------------------------------------------------

    def draw(self, canvas):
        area = self.board.area
        if not self.avatars:
            canvas.text("Primero crea dos avatares", area.center, 1.0)
            canvas.text("Toca para salir", (area.center[0], area.center[1] + 50), 0.7)
        elif not self.playing:
            self.draw_options(canvas)
        else:
            self.draw_game(canvas)

    def draw_options(self, canvas):
        area = self.board.area
        title = "Elige el grupo" if self.group is None else "Elige dos jugadores"
        canvas.text(title, (area.center[0], area.y0 + 25), 0.9)
        for rect, value in self.options():
            if isinstance(value, str):
                Button(rect, "Ver mas" if value == "mas" else value).draw(canvas)
                continue
            chosen = value in self.players
            canvas.rect(rect, (0, 255, 0) if chosen else (110, 110, 110), 5 if chosen else 1)
            picture = Rect(rect.x0 + 6, rect.y0 + 6, rect.x1 - 6, rect.y1 - 28)
            canvas.image(value, picture, keep_aspect=True)
            canvas.text(player_name(value), (rect.center[0], rect.y1 - 14), 0.5, thickness=1)

    def draw_game(self, canvas):
        # Todo mira hacia el jugador de cada lado.
        for side, rotation in enumerate((90, 270)):
            for i, (kind, color) in enumerate(SHAPES):
                lit = self.flash is not None and self.flash[0] == i
                bgr = BGR[color] if lit else tuple(int(c * 0.5) for c in BGR[color])
                center = self.cells[side][i].center
                canvas.shape(kind, center, SHAPE_SIZE, bgr, rotation=rotation)
                if lit:
                    canvas.shape(kind, center, SHAPE_SIZE, WHITE, 4, rotation=rotation)
            active = side == self.turn
            face = self.faces[side]
            canvas.image(self.players[side], face, True, rotation, 1 if active else 0.4)
            if active:
                canvas.rect(face, WHITE, 3)
            if active and self.failed:
                canvas.line((face.x0, face.y0), (face.x1, face.y1), RED, 10)
                canvas.line((face.x0, face.y1), (face.x1, face.y0), RED, 10)


def player_name(path):
    return path.stem.rpartition("_")[0].replace("_", " ").capitalize()


if __name__ == "__main__":
    launch(Simon(), ROOT / "config/ultima_configuracion_coordenadas.json", __doc__)
