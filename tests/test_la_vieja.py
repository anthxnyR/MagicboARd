from games.la_vieja import LaVieja
from magicboard import Board, SimPiece, grid
from tests.test_core import SilentAudio

STEP = 25  # frames entre jugadas


class Scripted(LaVieja):
    def __init__(self, actions):
        self.actions, self.n, self.states = actions, 0, []

    def update(self, dt):
        if self.n % STEP == 0:
            index = self.n // STEP
            if index:
                self.states.append((list(self.moves), self.line, len(self.pending)))
            if index == len(self.actions):
                return self.board.quit()
            self.actions[index]()
        self.n += 1


def play(*steps):
    """Cada paso es (figura, casilla), o "limpiar"."""
    board = Board.simulated(headless=True, audio=SilentAudio())
    cells = grid(board.area, 3, 3)
    pieces = board.source.pieces
    colors = {"circulo": "rojo", "cuadrado": "azul", "triangulo": "naranja"}

    def action(step):
        if step == "limpiar":
            return pieces.clear
        kind, cell = step
        return lambda: pieces.append(SimPiece(kind, colors[kind], *cells[cell].center))

    game = Scripted([action(s) for s in steps])
    board.run(game)
    return game.states, [name for name in board.audio.played]


O, X = "circulo", "cuadrado"


def test_win_and_restart():
    states, sounds = play((O, 0), (X, 3), (O, 1), (X, 4), (O, 2), "limpiar", (X, 8))
    assert states[4][0] == [0, 0, 0, 1, 1, None, None, None, None]
    assert states[4][1] == (0, 1, 2)
    assert sounds == ["victory.mp3"]
    assert states[5] == ([None] * 9, None, 0)
    assert states[6][0][8] == 0  # la nueva partida la empieza la otra figura


def test_draw_has_no_line():
    order = [(O, 0), (X, 1), (O, 2), (X, 4), (O, 3), (X, 5), (O, 7), (X, 6), (O, 8)]
    states, sounds = play(*order)
    assert None not in states[-1][0] and states[-1][1] is None and sounds == []


def test_out_of_turn_piece_waits_for_its_turn():
    states, sounds = play((O, 0), (O, 4), (X, 8))
    assert states[1] == ([0] + [None] * 8, None, 1)
    assert states[2] == ([0, None, None, None, 0, None, None, None, 1], None, 0)
    assert sounds == []


def test_third_shape_is_rejected():
    states, _ = play((O, 0), (X, 1), ("triangulo", 4))
    assert states[-1] == ([0, 1] + [None] * 7, None, 1)
