import cv2
import numpy as np
import pytest

import games.menu as menu_module
from games.menu import GAMES, Menu, run_menu
from games.simon import ERROR_TIME, FLASH_TIME, TURN_TIME, Simon, player_name
from magicboard import Board, Canvas, Game, Rect, TouchConfig
from magicboard.display import CLOSED
from magicboard.geometry import shape_outline
from tests.test_core import SilentAudio


def make_avatars(folder, *names):
    folder.mkdir(exist_ok=True)
    image = cv2.imencode(".png", np.full((50, 56, 3), 200, np.uint8))[1].tobytes()
    for name in names:
        (folder / f"{name}.png").write_bytes(image)


def simon(folder):
    """Juego iniciado sin bucle, para probar las reglas directamente."""
    game = Simon()
    game.folder = folder
    game.board = Board.simulated(headless=True, audio=SilentAudio())
    game.on_start()
    return game



class Finger:
    def __init__(self, point): self.x, self.y = point


def press(game, button, side=None):
    side = game.turn if side is None else side
    game.on_touch_down(Finger(game.cells[side][button].center))


# --- Simón Dice ---------------------------------------------------------------

@pytest.fixture
def playing(tmp_path):
    make_avatars(tmp_path / "a", "ana_1", "luis_1")
    game = simon(tmp_path / "a")
    for rect, _ in game.options():
        game.on_touch_down(Finger(rect.center))
    assert game.playing
    game.update(TURN_TIME)
    return game


def test_players_alternate_and_grow_the_sequence(playing):
    game, first = playing, playing.turn
    press(game, 2)
    assert game.sequence == [2] and game.turn == 1 - first
    press(game, 2)
    assert game.entered == []  # durante el cambio de turno no se aceptan toques
    game.update(TURN_TIME)
    press(game, 2)
    assert game.entered == [2] and game.turn == 1 - first
    press(game, 0)
    assert game.sequence == [2, 0] and game.turn == first
    assert game.board.audio.played == ["D.mp3", "D.mp3", "F.mp3"]


def test_mistake_restarts_the_round(playing):
    game = playing
    press(game, 1)
    game.update(TURN_TIME)
    press(game, 3)
    assert game.failed and game.board.audio.played[-1] == "incorrect.mp3"
    game.update(ERROR_TIME / 2)
    assert game.failed
    game.update(ERROR_TIME)
    assert not game.failed and game.sequence == []


def test_only_the_player_on_turn_can_press(playing):
    press(playing, 1, side=1 - playing.turn)
    assert playing.sequence == [] and playing.flash is None


def test_button_light_goes_out(playing):
    press(playing, 1)
    assert playing.flash[0] == 1
    playing.update(FLASH_TIME)
    assert playing.flash is None


def test_groups_pages_and_unselecting(tmp_path):
    folder = tmp_path / "a"
    make_avatars(folder, "sola_9", "ana_2", "luis_2", *[f"n{i:02}_1" for i in range(16)])
    game = simon(folder)
    assert sorted(game.avatars) == ["1", "2"]  # el grupo 9 no llega a dos jugadores
    game.choose("1")
    assert len(game.options()) == 15 and game.options()[-1][1] == "mas"
    game.choose("mas")
    assert len(game.options()) == 3
    player = game.options()[0][1]
    game.choose(player)
    game.choose(player)
    assert game.players == [] and not game.playing


def test_without_avatars_a_touch_exits(tmp_path):
    game = simon(tmp_path / "nada")
    game.draw(game.board.canvas)
    game.on_touch_down(Finger((640, 500)))
    assert game.board._quit


def test_every_screen_can_be_drawn(playing, tmp_path):
    playing.draw(playing.board.canvas)
    press(playing, 0)
    playing.draw(playing.board.canvas)
    assert playing.board.canvas.pixels.any()
    make_avatars(tmp_path / "b", "ana_1", "luis_1", "eva_2", "leo_2")
    game = simon(tmp_path / "b")
    game.draw(game.board.canvas)
    game.choose("2")
    game.draw(game.board.canvas)


def test_player_name(tmp_path):
    assert player_name(tmp_path / "ana_maría_1.png") == "Ana maría"


# --- Menú ---------------------------------------------------------------------

class Probe(Game):
    """Juego de prueba que anota los toques y termina solo."""

    touch_config = TouchConfig(offset_mm=7, band_mm=50)
    log: list = []

    def on_start(self):
        self.n = 0
        self.log.append(self.board.touch_detector.config.band_mm)

    def on_touch_down(self, touch):
        self.log.append("toque")

    def update(self, dt):
        self.n += 1
        if self.n == 8:
            self.log.append("suelta")
            self.board.source.release()
        if self.n == 14:
            self.board.source.touch(600, 500)
        if self.n == 20:
            self.board.source.release()
            self.board.quit()


def test_menu_opens_a_game_and_comes_back(monkeypatch):
    monkeypatch.setitem(GAMES, "Piano", (Probe, "piano.jpg"))
    Probe.log = []
    visits = []

    class Visitor(Menu):
        def on_start(self):
            super().on_start()
            visits.append(self.board.touch_detector.config.band_mm)
            self.n = 0

        def update(self, dt):
            self.n += 1
            if self.n == 5:
                if len(visits) == 1:
                    self.board.source.touch(*self.cells["Piano"].center)
                else:
                    self.board.source.press("q")

    monkeypatch.setattr(menu_module, "Menu", Visitor)
    run_menu(Board.simulated(headless=True, audio=SilentAudio()))
    # El dedo que eligió el juego sigue apoyado y no cuenta; el toque nuevo sí.
    assert Probe.log == [50, "suelta", "toque"]
    assert visits == [10, 10]  # al volver se recuperan los ajustes de la mesa


def test_closing_the_window_leaves_the_menu():
    board = Board.simulated(headless=True, audio=SilentAudio())
    board.source.press(CLOSED)
    run_menu(board)
    assert board.closed


def test_menu_lists_every_game_with_its_picture():
    board = Board.simulated(headless=True, audio=SilentAudio())
    menu = Menu()
    menu.board = board
    menu.on_start()
    menu.draw(board.canvas)
    assert len(menu.cells) == 7


# --- Dibujo -------------------------------------------------------------------

def test_rotation_is_clockwise(tmp_path):
    tip = shape_outline("triangulo", (0, 0), 10, rotation=90)[0]
    np.testing.assert_allclose(tip, (5, 0), atol=1e-9)
    image = np.zeros((10, 10, 3), np.uint8)
    image[:5] = 255  # mitad de arriba
    path = tmp_path / "a.png"
    cv2.imwrite(str(path), image)
    canvas = Canvas((10, 10))
    canvas.image(path, Rect(0, 0, 10, 10), rotation=90, brightness=0.2)
    assert canvas.pixels[5, 8, 0] == 51 and canvas.pixels[5, 1, 0] == 0
