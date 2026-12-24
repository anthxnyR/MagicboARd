from pathlib import Path

import cv2
import numpy as np
import pytest

from magicboard import (
    Board, Calibration, CalibrationError, Canvas, Frame, Game, RecordedSource, Rect, SimPiece,
    Simulator, calibrate, grid, record,
)
from magicboard.shapes import ShapeDetector, classify
from magicboard.simulator import default_calibration
from magicboard.touch import TouchDetector
from magicboard.tracking import Tracker

LEGACY = Path(__file__).parent.parent / "config/ultima_configuracion_coordenadas.json"


class SilentAudio:
    def __init__(self):
        self.played = []

    def open(self): ...
    def close(self): ...

    def play(self, path):
        self.played.append(Path(path).name)
        return 0.5


class Script(Game):
    """Ejecuta una acción por frame y anota los eventos."""

    def __init__(self, actions, frames):
        self.actions, self.frames, self.events, self.n = actions, frames, [], 0

    def on_touch_down(self, t): self.events.append(("down", t.id, t.x, t.y))
    def on_touch_move(self, t): self.events.append(("move", t.id, t.x, t.y))
    def on_touch_up(self, t): self.events.append(("up", t.id, t.x, t.y))
    def on_piece_placed(self, p): self.events.append(("placed", p.color))
    def on_piece_removed(self, p): self.events.append(("removed", p.color))
    def on_stop(self): self.events.append(("stop",))

    def update(self, dt):
        if self.n in self.actions:
            self.actions[self.n]()
        self.n += 1
        if self.n >= self.frames:
            self.board.quit()


def names(game):
    return [e[0] for e in game.events]


# --- Calibración ------------------------------------------------------------

def test_legacy_calibration_maps_corners_and_center():
    cal = Calibration.load(LEGACY)
    h, w = cal.surface.shape
    assert (w, h) == (482, 321)
    mapped = cal.roi_to_projector([(0, 0), (w, h), (w / 2, h / 2)])
    np.testing.assert_allclose(mapped, [(275, 275), (1005, 775), (640, 525)], atol=1e-3)


def test_save_and_load(tmp_path):
    cal = Calibration.load(LEGACY)
    cal.save(tmp_path / "mesa.json")
    loaded = Calibration.load(tmp_path / "mesa.json")
    np.testing.assert_allclose(loaded.homography, cal.homography)
    np.testing.assert_array_equal(loaded.surface, cal.surface)
    assert (loaded.area, loaded.camera_roi) == (cal.area, cal.camera_roi)


def test_wrong_surface_size_is_rejected():
    with pytest.raises(CalibrationError):
        Calibration((0, 0, 10, 10), np.eye(3), np.zeros((5, 5)), Rect(0, 0, 1, 1))


class ProjectedTable:
    """Cámara que ve, en perspectiva, lo que se proyecta sobre la mesa."""

    size = (1280, 800)

    def __init__(self, blind=False):
        camera = np.float32([(120, 90), (560, 70), (610, 420), (80, 400)])
        area = np.float32(Rect(275, 275, 1005, 775).corners)
        self.to_camera = cv2.getPerspectiveTransform(area, camera)
        self.blind = blind
        self.image = np.zeros((800, 1280, 3), np.uint8)

    def show(self, image): self.image = image.copy()
    def poll_key(self): return None

    def read(self):
        view = np.zeros_like(self.image) if self.blind else self.image
        color = cv2.warpPerspective(view, self.to_camera, (640, 480)) // 2 + 40
        return Frame(color, np.full((480, 640), 900, np.uint16))


def test_calibrate_recovers_perspective():
    table = ProjectedTable()
    cal = calibrate(table, table, settle_frames=1, surface_frames=5)
    probes = np.array([(300, 300), (640, 525), (980, 700)], np.float64)
    camera = cv2.perspectiveTransform(probes.reshape(-1, 1, 2), table.to_camera).reshape(-1, 2)
    found = cal.roi_to_projector(camera - np.array(cal.camera_roi[:2]))
    assert np.abs(found - probes).max() < 4
    assert (cal.surface == 900).all()


def test_calibrate_explains_missing_marker():
    table = ProjectedTable(blind=True)
    with pytest.raises(CalibrationError, match="marca 1"):
        calibrate(table, table, settle_frames=1, surface_frames=5)


# --- Detección --------------------------------------------------------------

@pytest.mark.parametrize("cal", [default_calibration(), Calibration.load(LEGACY)], ids=["plana", "tesis"])
@pytest.mark.parametrize("point", [(320, 320), (640, 525), (960, 730)])
def test_touch_lands_where_the_finger_is(cal, point):
    sim = Simulator(calibration=cal, headless=True)
    detector = TouchDetector(cal)
    assert detector.detect(sim.read().depth) == []
    sim.touch(*point)
    (touch,) = detector.detect(sim.read().depth)
    assert np.hypot(touch.x - point[0], touch.y - point[1]) < 4


def test_missing_depth_is_not_a_touch():
    cal = default_calibration()
    cal.surface[:] = 8  # el rango de toque incluiría el 0 si no se descartara
    assert TouchDetector(cal).detect(np.zeros((480, 640), np.uint16)) == []


def test_pieces_are_classified_and_are_not_touches():
    kinds = ["cuadrado", "circulo", "triangulo", "rectangulo", "circulo", "cuadrado"]
    colors = ["rojo", "verde", "azul", "amarillo", "morado", "naranja"]
    pieces = [SimPiece(k, c, 350 + 110 * i, 500, 90) for i, (k, c) in enumerate(zip(kinds, colors))]
    sim = Simulator(pieces, headless=True)
    frame = sim.read()
    found = ShapeDetector(sim.calibration).detect(frame.color)
    assert {(p.kind, p.color) for p in found} == set(zip(kinds, colors))
    for piece in found:
        original = next(p for p in pieces if p.color == piece.color)
        assert piece.contains(original)
        assert not piece.contains((original.x + 100, original.y))
    assert TouchDetector(sim.calibration).detect(frame.depth) == []


def test_rotated_square_is_still_a_square():
    square = cv2.boxPoints(((100, 100), (80, 80), 30))
    assert classify(square) == "cuadrado"
    assert classify(cv2.boxPoints(((100, 100), (80, 40), 30))) == "rectangulo"


# --- Seguimiento y ciclo de juego -------------------------------------------

def test_touch_lifecycle_keeps_identity():
    board = Board.simulated(headless=True, audio=SilentAudio())
    sim = board.source
    game = Script(
        {1: lambda: sim.touch(400, 400), 6: lambda: sim.touch(430, 400), 10: sim.release}, frames=20
    )
    board.run(game)
    kinds = names(game)
    assert (kinds.count("down"), kinds.count("up"), kinds[-1]) == (1, 1, "stop")
    assert {e[1] for e in game.events[:-1]} == {1}
    assert game.events[-2][2] == pytest.approx(430, abs=4)


def test_two_fingers_are_two_touches():
    board = Board.simulated(headless=True, audio=SilentAudio())
    sim = board.source
    game = Script({0: lambda: (sim.touch(400, 400, "a"), sim.touch(800, 600, "b"))}, frames=6)
    board.run(game)
    assert {e[1] for e in game.events if e[0] == "down"} == {1, 2}


def test_single_frame_flicker_is_ignored():
    board = Board.simulated(headless=True, audio=SilentAudio())
    sim = board.source
    game = Script({1: lambda: sim.touch(400, 400), 2: sim.release}, frames=10)
    board.run(game)
    assert names(game) == ["stop"]


def test_piece_placed_and_removed():
    board = Board.simulated([SimPiece("cuadrado", "rojo", 500, 500)], headless=True, audio=SilentAudio())
    game = Script({10: lambda: board.source.press("x")}, frames=30)
    game.track_pieces = True
    board.run(game)
    assert game.events == [("placed", "rojo"), ("removed", "rojo"), ("stop",)]


def test_tracker_does_not_swap_nearby_items():
    class Dot:
        def __init__(self, x): self.x, self.y, self.id = x, 0, 0

    tracker = Tracker(50, confirm=1, release=1)
    tracker.update([Dot(0), Dot(40)])
    tracker.update([Dot(45), Dot(5)])
    assert {d.id: d.x for d in tracker.active} == {1: 5, 2: 45}


def test_board_closes_when_a_game_fails():
    class Broken(Game):
        def update(self, dt): raise ValueError("falla")

    board = Board.simulated(headless=True, audio=SilentAudio())
    closed = []
    board.source.close = lambda: closed.append(True)
    with pytest.raises(ValueError):
        board.run(Broken())
    assert closed == [True]


def test_several_games_in_one_session():
    board = Board.simulated(headless=True, audio=SilentAudio())
    closed = []
    board.source.close = lambda: closed.append(True)
    with board:
        for _ in range(2):
            game = Script({}, frames=2)
            board.run(game)
            assert names(game) == ["stop"]
        assert closed == []
    assert closed == [True]


# --- Utilidades -------------------------------------------------------------

def test_recording_round_trip(tmp_path):
    sim = Simulator([SimPiece("circulo", "verde", 500, 500)], headless=True)
    record(sim, tmp_path / "toma.npz", frames=2)
    replay = RecordedSource(tmp_path / "toma.npz", loop=False)
    replay.open()
    found = ShapeDetector(sim.calibration).detect(replay.read().color)
    assert [p.color for p in found] == ["verde"]
    assert replay.read() is not None and replay.read() is None


def test_grid_and_canvas_image_clipping(tmp_path):
    cells = grid(Rect(0, 0, 100, 60), 2, 3, gap=5)
    assert len(cells) == 6 and (cells[-1].x1, cells[-1].y1) == (100, 60)
    cv2.imwrite(str(tmp_path / "a.png"), np.full((10, 10, 4), (0, 0, 255, 255), np.uint8))
    canvas = Canvas((50, 50))
    canvas.image(tmp_path / "a.png", Rect(-10, -10, 10, 10))
    assert canvas.pixels[5, 5].tolist() == [0, 0, 255] and not canvas.pixels[20, 20].any()
