"""Piezas falsas (manos y dibujos proyectados) y colores de las piezas de foami."""
import cv2
import numpy as np
import pytest

from magicboard import Board, Calibration, Rect, SimPiece
from magicboard.shapes import ShapeDetector
from tests.test_core import Script, SilentAudio


def board_with(*pieces):
    return Board.simulated(pieces, headless=True, audio=SilentAudio())


def run(board, actions, frames, draw=lambda canvas: None):
    game = Script(actions, frames)
    game.track_pieces = True
    game.draw = draw
    board.run(game)
    return [e for e in game.events if e[0] in ("placed", "removed")]


# Tonos HSV medidos en las piezas reales con dos luces distintas.
FOAM = [
    ("verde", (86, 179, 131)), ("verde", (85, 189, 108)),
    ("naranja", (7, 173, 189)), ("naranja", (7, 177, 151)),
    ("rojo", (172, 180, 145)), ("rojo", (173, 181, 117)),
    ("azul", (109, 199, 151)), ("azul", (109, 204, 131)),
    ("amarillo", (27, 251, 184)),
]


@pytest.mark.parametrize("color, hsv", FOAM)
def test_real_foam_colors(color, hsv):
    image = np.full((300, 300, 3), 190, np.uint8)
    bgr = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0, 0].tolist()
    # Un cuadrado visto algo de lado, como en una mesa sin calibrar.
    corners = cv2.boxPoints(((150, 150), (80, 64), 20)).round().astype(np.int32)
    cv2.fillPoly(image, [corners], bgr)
    cal = Calibration((0, 0, 300, 300), np.eye(3), np.zeros((300, 300), np.uint16), Rect(0, 0, 300, 300), (300, 300))
    assert [(p.kind, p.color) for p in ShapeDetector(cal).detect(image)] == [("cuadrado", color)]


def test_resting_hand_is_not_a_piece():
    board = board_with()
    board.source.hand(600, 500)
    raw = ShapeDetector(board.calibration).detect(board.source.read().color)
    assert raw, "la mano simulada debe parecer una pieza; si no, la prueba no vale"
    assert run(board, {}, 40) == []


def test_hand_covering_a_piece_does_not_remove_it():
    board = board_with(SimPiece("cuadrado", "azul", 600, 500))
    sim = board.source
    events = run(board, {15: lambda: sim.hand(600, 500), 45: sim.remove_hand}, 70)
    assert events == [("placed", "azul")]


def yellow_disc(canvas):
    canvas.circle((600, 500), 60, (0, 255, 255))


def test_projected_drawing_is_not_a_piece():
    board = board_with()
    board.source.show(np.zeros((800, 1280, 3), np.uint8))
    yellow_disc(board.canvas)
    board.source.show(board.canvas.pixels)
    raw = ShapeDetector(board.calibration).detect(board.source.read().color)
    assert [p.color for p in raw] == ["amarillo"], "el dibujo debe parecer una pieza"
    board.source.last_image = None
    assert run(board, {}, 40, yellow_disc) == []


def test_real_piece_under_a_drawing_of_another_color_is_seen():
    board = board_with(SimPiece("cuadrado", "azul", 600, 500))
    assert run(board, {}, 40, lambda c: c.circle((600, 500), 60, (255, 255, 255))) == [("placed", "azul")]


def test_animation_does_not_block_pieces():
    board = board_with(SimPiece("cuadrado", "azul", 400, 400))
    step = iter(range(1000))
    draw = lambda c: c.circle((600 + 8 * (next(step) % 30), 650), 40, (255, 255, 255))
    assert run(board, {}, 40, draw) == [("placed", "azul")]


def test_slow_drag_only_reports_the_final_place():
    piece = SimPiece("cuadrado", "azul", 350, 400)
    board = board_with(piece)

    def move(): piece.x += 12

    events = run(board, {n: move for n in range(0, 40)}, 65)
    assert events == [("placed", "azul")]
