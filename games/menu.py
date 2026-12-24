"""Menú proyectado: se toca un juego para abrirlo, y al salir de él se vuelve aquí."""
from __future__ import annotations

from copy import copy
from pathlib import Path

from magicboard import Game, Rect, Simulator, board_from_args, grid

from .avatares import Avatares
from .clasificacion import Clasificacion
from .la_vieja import LaVieja
from .manos import Manos
from .memoria import Memoria
from .piano import Piano
from .simon import Simon

ROOT = Path(__file__).resolve().parent.parent
GAMES = {
    "La Vieja": (LaVieja, "tictactoe.png"),
    "Simon Dice": (Simon, "simon.png"),
    "Memoria": (Memoria, "memory.jpg"),
    "Clasificacion": (Clasificacion, "classification.png"),
    "Avatares": (Avatares, "avatar.png"),
    "Manos": (Manos, "handprint.jpg"),
    "Piano": (Piano, "piano.jpg"),
}


class Menu(Game):
    def on_start(self):
        self.choice = None
        self.cells = dict(zip(GAMES, grid(self.board.area, 2, 4, gap=16)))

    def on_touch_down(self, touch):
        self.choice = next((n for n, cell in self.cells.items() if cell.contains(touch)), None)
        if self.choice:
            self.board.quit()

    def draw(self, canvas):
        for name, cell in self.cells.items():
            canvas.rect(cell, (255, 255, 255), 2)
            picture = Rect(cell.x0 + 8, cell.y0 + 8, cell.x1 - 8, cell.y1 - 44)
            canvas.image(ROOT / "images/games" / GAMES[name][1], picture, keep_aspect=True)
            canvas.text(name, (cell.center[0], cell.y1 - 22), 0.65)


def run_menu(board):
    """Muestra el menú hasta que se salga de él con q."""
    with board:
        while not board.closed:
            menu = Menu()
            set_sim_pieces(board, ())
            board.run(menu)
            if not menu.choice:
                return
            game = GAMES[menu.choice][0]()
            set_sim_pieces(board, game.sim_pieces)
            board.run(game)


def set_sim_pieces(board, pieces):
    if isinstance(board.source, Simulator):
        board.source.pieces = [copy(piece) for piece in pieces]
        board.source.pieces_visible = True


def main():
    run_menu(board_from_args(ROOT / "config/ultima_configuracion_coordenadas.json", (), __doc__))
