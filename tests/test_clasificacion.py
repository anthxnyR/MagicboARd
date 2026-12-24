import math
import random

import pytest

from games.clasificacion import RADIUS, Clasificacion, Figure, Oval, find_mistakes
from magicboard import Board, SimPiece
from tests.test_core import SilentAudio

OVALS = [Oval(100, 100, 90, 90), Oval(300, 100, 90, 90)]


def mistakes(left, right, outside=""):
    """Cada letra es una pieza de ese grupo; devuelve las señaladas."""
    items = [Figure(k, "", 100 + n, 100) for n, k in enumerate(left)]
    items += [Figure(k, "", 300 + n, 100) for n, k in enumerate(right)]
    items += [Figure(k, "", 600, 100) for k in outside]
    return "".join(sorted(i.kind for i in find_mistakes(items, OVALS, lambda i: i.kind)))


@pytest.mark.parametrize("left, right, outside, expected", [
    ("aaa", "bb", "", ""),
    ("aab", "bb", "", "b"),
    ("aaa", "bba", "", "a"),
    ("ab", "bbb", "", "b"),  # empate a la izquierda: el grupo b ya es el de la derecha
    ("aaa", "ab", "", "a"),
    ("aab", "b", "c", "c"),  # primero hay que meterlas todas
    ("aab", "", "", "b"),
])
def test_find_mistakes(left, right, outside, expected):
    assert mistakes(left, right, outside) == expected


class Scripted(Clasificacion):
    def __init__(self, actions, frames, setup=None):
        self.actions, self.frames, self.setup, self.n = actions, frames, setup, 0

    def create_figures(self):
        return self.setup or super().create_figures()

    def update(self, dt):
        super().update(dt)
        if self.n in self.actions:
            self.actions[self.n](self, self.board.source)
        self.n += 1
        if self.n >= self.frames:
            self.board.quit()


def play(actions, frames, setup=None, pieces=()):
    now = iter(range(100_000))
    board = Board.simulated(pieces, headless=True, audio=SilentAudio(), clock=lambda: next(now) / 30)
    game = Scripted(actions, frames, setup)
    board.run(game)
    return game, board.audio.played


def tap(name):
    return lambda game, sim: sim.touch(*game.buttons[name].rect.center)


def lift(game, sim):
    sim.release()


def taps(*names):
    actions = {}
    for i, name in enumerate(names):
        actions[i * 12] = tap(name)
        actions[i * 12 + 5] = lift
    return actions


def test_options_are_chosen_by_touch():
    game, _ = play(taps("colores", "mas", "mas", "menos", "jugar"), 62)
    assert (game.playing, game.by, game.physical, len(game.figures)) == (True, "colores", False, 6)


def test_virtual_figures_make_two_groups_without_overlap():
    random.seed(1)
    game, _ = play({}, 1)
    for by, value in (("figuras", "kind"), ("colores", "color")):
        for count in (5, 12):
            game.by, game.count = by, count
            figures = game.create_figures()
            assert len(figures) == count
            assert len({getattr(f, value) for f in figures}) == 2
            assert all(math.dist((a.x, a.y), (b.x, b.y)) >= 2 * RADIUS
                       for i, a in enumerate(figures) for b in figures[:i])


def drag(start, frame, path):
    actions = {frame + i: (lambda g, s, p=p: s.touch(*p)) for i, p in enumerate([start] * 3 + path)}
    actions[frame + len(actions) + 2] = lift
    return actions


def test_drag_then_verify_wins():
    a, b = Figure("circulo", "rojo", 450, 500), Figure("cuadrado", "azul", 450, 620)
    path = [(450 + 25 * i, 620) for i in range(1, 17)]
    actions = {
        **taps("jugar"),
        15: lambda g, s: s.press("v"),  # todavía juntas: error
        **drag((455, 625), 85, path),
        120: lambda g, s: s.press("v"),
    }
    game, sounds = play(actions, 130, [a, b])
    assert sounds == ["incorrect.mp3", "victory.mp3"]
    assert (a.x, a.y) == (450, 500)
    assert b.x == pytest.approx(845, abs=8) and b.y == pytest.approx(615, abs=8)


def test_figures_do_not_overlap_when_dragged():
    a, b = Figure("circulo", "rojo", 450, 500), Figure("cuadrado", "azul", 600, 500)
    actions = {**taps("jugar"), **drag((450, 500), 20, [(450 + 20 * i, 500) for i in range(1, 8)])}
    play(actions, 50, [a, b])
    assert 2 * RADIUS <= b.x - a.x < 2 * RADIUS + 30


def test_physical_pieces():
    pieces = [
        SimPiece("circulo", "rojo", 450, 450), SimPiece("circulo", "azul", 450, 600),
        SimPiece("cuadrado", "verde", 820, 450),
    ]

    def misplace(game, sim):
        pieces[1].x = 820

    actions = {
        **taps("fisicas", "jugar"), 45: lambda g, s: s.press("v"),
    }
    assert play(actions, 50, pieces=pieces)[1] == ["victory.mp3"]
    actions = {**taps("fisicas", "jugar"), 30: misplace, 65: lambda g, s: s.press("v")}
    game, sounds = play(actions, 70, pieces=pieces)
    assert sounds == ["incorrect.mp3"] and len(game.marks) == 1


def test_verifying_an_empty_table_does_nothing():
    assert play({**taps("fisicas", "jugar"), 40: lambda g, s: s.press("v")}, 45)[1] == []
