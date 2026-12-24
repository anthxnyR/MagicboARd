import pytest

from games.memoria import Memoria
from magicboard import Board, SimPiece
from tests.test_core import SilentAudio

LIFT = 75  # frames por paso: 2,5 s


class Scripted(Memoria):
    def __init__(self, animals, steps):
        self.animals, self.steps, self.n, self.log = animals, steps, 0, []

    def deal(self, pairs):
        return self.animals

    def update(self, dt):
        super().update(dt)
        index, phase = divmod(self.n, LIFT)
        if index == len(self.steps):
            return self.board.quit()
        self.steps[index](phase)
        if phase == LIFT - 1:
            self.log.append(sorted(c.animal for c in self.shown))
        self.n += 1


def play(pieces, animals, moves):
    """Cada movimiento es ("lift" | "back", índice) o ("wait",). Siempre pasa una mano."""
    now = iter(range(100_000))
    board = Board.simulated(pieces, headless=True, audio=SilentAudio(), clock=lambda: next(now) / 30)
    sim, everything = board.source, list(pieces)

    def step(move):
        def run(phase):
            if move[0] == "wait":
                return
            piece = everything[move[1]]
            if phase == 0:
                sim.hand(piece.x, piece.y)
            elif phase == 10:
                sim.pieces.remove(piece) if move[0] == "lift" else sim.pieces.append(piece)
            elif phase == 14:
                sim.remove_hand()
        return run

    deal = lambda phase: sim.press("c") if phase == 40 else None
    game = Scripted(animals, [deal] + [step(m) for m in moves])
    board.run(game)
    return game, board.audio.played


def two_pairs():
    return [
        SimPiece("cuadrado", "amarillo", 400, 400), SimPiece("cuadrado", "naranja", 850, 400),
        SimPiece("circulo", "azul", 400, 650), SimPiece("circulo", "rojo", 850, 650),
    ]


def test_wrong_pair_goes_back_even_under_an_animal_of_its_color():
    # El pajarito es amarillo y el león naranja, como las piezas que los tapan.
    game, sounds = play(
        two_pairs(), ["pajarito", "leon", "pajarito", "leon"],
        [("lift", 0), ("lift", 1), ("back", 0), ("back", 1)],
    )
    assert game.log[1:] == [["pajarito"], ["leon", "pajarito"], ["leon"], []]
    assert sounds == ["incorrect.mp3"]
    assert all(c.piece_id is not None for c in game.cards)


def test_finding_every_pair_wins():
    # Las cartas siguen el orden de detección: rojo, azul, amarillo, naranja.
    game, sounds = play(
        two_pairs(), ["gato", "perro", "gato", "perro"],
        [("lift", 0), ("lift", 3), ("wait",), ("lift", 1), ("lift", 2), ("wait",), ("wait",)],
    )
    assert sounds == ["correct.mp3", "correct.mp3", "victory.mp3"]
    assert game.confetti is not None


@pytest.mark.parametrize("animal", ["pajarito", "leon", "gato", "perro", "elefante"])
def test_projected_animal_is_not_taken_for_a_piece(animal):
    game, _ = play(two_pairs(), [animal, "x", animal, "x"], [("lift", 0), ("wait",)])
    assert game.log[-1] == [animal] and len(game.pieces) == 3


@pytest.mark.parametrize("count", [0, 1, 3])
def test_needs_an_even_number_of_pieces(count):
    game, _ = play(two_pairs()[:count], [], [])
    assert game.cards == []
