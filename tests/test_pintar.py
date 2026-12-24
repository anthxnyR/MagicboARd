"""Manos y Avatares."""
import cv2
import numpy as np
import pytest

from games import avatares, manos
from games.avatares import DRAWINGS, ROOT, Avatares, ColoringPage, file_part
from games.manos import Manos
from magicboard import Board
from tests.test_core import SilentAudio

RED, GREEN = [0, 0, 255], [0, 255, 0]


def play(game, actions, frames, touch):
    """Ejecuta `actions` (frame -> función del simulador) y devuelve la última imagen."""
    board = Board.simulated(headless=True, audio=SilentAudio(), touch=touch)
    update, count = game.update, iter(range(10_000))

    def scripted(dt):
        update(dt)
        n = next(count)
        if n in actions:
            actions[n](board.source)
        if n >= frames:
            board.quit()

    game.update = scripted
    board.run(game)
    return board.source.last_image


def taps(*points):
    actions = {}
    for i, point in enumerate(points):
        actions[i * 10] = lambda sim, p=point: sim.touch(*p)
        actions[i * 10 + 5] = lambda sim: sim.release()
    return actions


def button_center(game_class, touch, pick):
    game = game_class()
    play(game, {}, 0, touch)
    return pick(game).rect.center


# --- Manos --------------------------------------------------------------------

def test_hands_paint_only_after_choosing_a_color():
    red = button_center(Manos, manos.TOUCH, lambda g: g.buttons["rojo"])
    image = play(Manos(), taps((700, 500), red, (900, 600)), 32, manos.TOUCH)
    assert not image[470:530, 670:730].any()
    around = image[570:630, 870:930].reshape(-1, 3)
    assert (around == RED).all(axis=1).sum() > 100
    assert image[600, 900].tolist() == [0, 0, 0]  # silueta, no mancha


def test_two_hands_paint_at_once():
    green = button_center(Manos, manos.TOUCH, lambda g: g.buttons["verde"])
    actions = {**taps(green), 10: lambda s: (s.touch(600, 500, "a"), s.touch(900, 500, "b"))}
    image = play(Manos(), actions, 18, manos.TOUCH)
    for x in (600, 900):
        assert (image[470:530, x - 30 : x + 30] == GREEN).all(axis=2).any()


# --- Avatares -----------------------------------------------------------------

@pytest.mark.parametrize("name", DRAWINGS.values())
def test_every_drawing_has_zones_and_keeps_its_lines(name):
    page = ColoringPage(ROOT / f"drawings/{name}.png", (560, 500))
    assert page.zones.max() >= 8
    lines = page.ink < 30
    y, x = np.argwhere(page.ink == 255)[1000]
    assert page.paint(x, y, RED)
    assert page.pixels[y, x].tolist() == RED
    assert (page.pixels[lines] < 30).all()


def test_black_zone_can_be_repainted_without_leaking():
    page = ColoringPage(ROOT / "drawings/robot.png", (560, 500))
    y, x = np.argwhere(page.ink == 255)[5000]
    page.paint(x, y, RED)
    painted = page.pixels.copy()
    page.paint(x, y, (0, 0, 0))
    page.paint(x, y, RED)
    np.testing.assert_array_equal(page.pixels, painted)


def test_touch_far_from_any_zone_paints_nothing():
    page = ColoringPage(ROOT / "drawings/robot.png", (560, 500))
    assert not page.paint(3, 3, RED) and not page.paint(-50, 900, RED)


class Saved(Avatares):
    def __init__(self, folder, *answers):
        self.folder, self.answers = folder, list(answers)

    def ask(self, question):
        return self.answers.pop(0)


def test_choose_color_paint_and_save(tmp_path):
    game = Saved(tmp_path / "avatars", "José Ángel", "2")
    probe = Avatares()
    play(probe, {}, 0, avatares.TOUCH)
    robot, red = probe.choices["Robot"].center, probe.palette[2].rect.center
    page = ColoringPage(ROOT / "drawings/robot.png", (560, 500))
    head = (280, 90)
    assert page.ink[head[1], head[0]] > 250
    target = (probe.paper.x0 + head[0], probe.paper.y0 + head[1])
    actions = {**taps(robot, red, target), 30: lambda s: s.press("s")}
    play(game, actions, 60, avatares.TOUCH)
    (saved,) = (tmp_path / "avatars").iterdir()
    assert saved.name == "José_Ángel_2.png"
    image = cv2.imdecode(np.frombuffer(saved.read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (500, 560, 3) and image[head[1], head[0]].tolist() == RED


def test_nothing_is_saved_without_a_name(tmp_path):
    game = Saved(tmp_path / "avatars", "  ", "1")
    probe = Avatares()
    play(probe, {}, 0, avatares.TOUCH)
    actions = {**taps(probe.choices["Mago"].center), 10: lambda s: s.press("s")}
    play(game, actions, 14, avatares.TOUCH)
    assert not (tmp_path / "avatars").exists()


def test_file_part_removes_path_characters():
    assert file_part(" ../Ana María/:* ") == "Ana_María"
