from games.piano import SHAPES, SOUNDS, ROOT, Piano
from magicboard import Board, SimPiece
from tests.test_core import SilentAudio


class ScriptedPiano(Piano):
    def __init__(self, actions, frames):
        self.actions, self.frames, self.n, self.lit = actions, frames, 0, []

    def update(self, dt):
        super().update(dt)
        self.actions.get(self.n, lambda: None)()
        self.n += 1
        if self.n >= self.frames:
            self.board.quit()

    def draw(self, canvas):
        super().draw(canvas)
        self.lit.append(canvas.pixels[500, 400].tolist())


def play(actions, frames=40):
    now = iter(range(10_000))
    board = Board.simulated(
        [SimPiece("cuadrado", "rojo", 400, 500), SimPiece("circulo", "azul", 700, 500)],
        headless=True, audio=SilentAudio(), shapes=SHAPES, clock=lambda: next(now) / 30,
    )
    game = ScriptedPiano({n: (lambda a=a: a(board.source)) for n, a in actions.items()}, frames)
    board.run(game)
    return board.audio.played, game


START = {1: lambda s: s.press("c"), 2: lambda s: s.press("x"), 3: lambda s: s.press("r")}


def test_touching_a_key_plays_once_and_lights_it():
    played, game = play({**START, 5: lambda s: s.touch(400, 500)})
    assert played == ["cardinal.mp3"]  # el dedo sigue apoyado y no se repite
    assert [0, 0, 255] in game.lit
    assert game.lit[-1] == [0, 0, 0]  # se apaga al acabar el sonido


def test_touch_outside_or_before_starting_is_silent():
    assert play({**START, 5: lambda s: s.touch(550, 650)})[0] == []
    assert play({1: lambda s: s.touch(400, 650)})[0] == []


def test_all_sound_files_exist():
    assert set(SOUNDS) == set(SHAPES.colors)
    assert all((ROOT / name).is_file() for name in SOUNDS.values())
