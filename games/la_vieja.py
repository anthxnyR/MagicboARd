"""La Vieja: tres en línea con piezas físicas.

La primera figura que se coloca es la del jugador 1 y la primera distinta, la del
jugador 2. Una casilla en rojo indica una pieza que no vale o fuera de turno.
Al terminar, se retiran todas las piezas para jugar otra vez.
"""
from __future__ import annotations

from pathlib import Path

from magicboard import Game, SimPiece, grid, launch

ROOT = Path(__file__).resolve().parent.parent
LINES = [
    (0, 1, 2), (3, 4, 5), (6, 7, 8),
    (0, 3, 6), (1, 4, 7), (2, 5, 8),
    (0, 4, 8), (2, 4, 6),
]
WHITE, RED = (255, 255, 255), (0, 0, 255)
PLAYER_COLORS = [(0, 255, 0), (255, 255, 0)]


# Empiezan fuera de la mesa: arrástralas con el clic derecho.
SIM_PIECES = [
    SimPiece(kind, color, x + 90 * (i % 2), 320 + 100 * (i // 2))
    for kind, color, x in (("circulo", "rojo", 60), ("cuadrado", "azul", 1130))
    for i in range(5)
]


class LaVieja(Game):
    sim_pieces = SIM_PIECES
    track_pieces = True

    def on_start(self):
        self.cells = grid(self.board.area, 3, 3)
        self.pieces = {}  # id -> pieza que está ahora sobre la mesa
        self.reset()

    def reset(self):
        self.moves = [None] * 9  # número de jugador en cada casilla
        self.kinds = []  # figura de cada jugador
        self.turn = 0
        self.line = None
        self.pending = []  # piezas colocadas que aún no cuentan

    @property
    def finished(self):
        return self.line is not None or None not in self.moves

    def on_piece_placed(self, piece):
        self.pieces[piece.id] = piece
        cell = self.cell_of(piece)
        if self.finished or cell is None:
            return
        if self.moves[cell] is not None and self.kind(piece) == self.kinds[self.moves[cell]]:
            return  # devolvieron una pieza a su casilla
        self.pending.append(piece)
        self.play_pending()

    def on_piece_removed(self, piece):
        self.pieces.pop(piece.id, None)
        self.pending = [p for p in self.pending if p.id != piece.id]
        if self.finished and not self.pieces:
            self.reset()

    def play_pending(self):
        """Acepta jugadas mientras haya alguna válida para el turno actual."""
        while not self.finished:
            piece = next((p for p in self.pending if self.is_valid(p)), None)
            if piece is None:
                return
            self.pending.remove(piece)
            if len(self.kinds) == self.turn:
                self.kinds.append(self.kind(piece))
            self.moves[self.cell_of(piece)] = self.turn
            self.line = next(
                (n for n in LINES if all(self.moves[i] == self.turn for i in n)), None
            )
            self.turn = 1 - self.turn
        self.pending = []
        if self.line:
            self.board.play(ROOT / "sounds/victory.mp3")

    def is_valid(self, piece):
        if self.moves[self.cell_of(piece)] is not None:
            return False
        if len(self.kinds) > self.turn:
            return self.kind(piece) == self.kinds[self.turn]
        return self.kind(piece) not in self.kinds

    def cell_of(self, piece):
        return next((i for i, cell in enumerate(self.cells) if cell.contains(piece)), None)

    @staticmethod
    def kind(piece):
        return "cuadrado" if piece.kind == "rectangulo" else piece.kind

    def draw(self, canvas):
        for cell in self.cells:
            canvas.rect(cell, WHITE, 2)
        for cell, player in zip(self.cells, self.moves):
            if player is not None:
                canvas.rect(inset(cell, 10), PLAYER_COLORS[player], 4)
        for piece in self.pending:
            canvas.rect(inset(self.cells[self.cell_of(piece)], 18), RED, 4)
        if self.line:
            start, end = self.cells[self.line[0]], self.cells[self.line[2]]
            canvas.line(start.center, end.center, WHITE, 8)
        elif not self.finished:
            canvas.rect(inset(self.board.area, -8), PLAYER_COLORS[self.turn], 5)


def inset(rect, margin):
    return type(rect)(rect.x0 + margin, rect.y0 + margin, rect.x1 - margin, rect.y1 - margin)


if __name__ == "__main__":
    launch(LaVieja(), ROOT / "config/ultima_configuracion_coordenadas.json", __doc__)
