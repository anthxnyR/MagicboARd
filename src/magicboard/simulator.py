"""Mesa simulada: hace de cámara y de proyector a la vez.

Genera imágenes de color y profundidad como las del sensor, así que los juegos
pasan por la misma detección que con la mesa real.

Mouse: botón izquierdo = tocar, botón derecho = levantar y mover una pieza.
Rueda pulsada = apoyar una mano. Tecla x = retirar o devolver todas las piezas.
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

from .calibration import Calibration, homography_from
from .display import close_window, poll_window_key
from .geometry import Rect, shape_outline
from .shapes import BGR, BLACK, COLORS
from .sources import Frame

CAMERA_SIZE = (640, 480)
TABLE_BGR = (190, 190, 190)
SKIN_BGR = (130, 155, 230)
AMBIENT, PROJECTOR = 0.75, 0.6
"""Intensidad de la luz del cuarto y del proyector vistas por la cámara."""
HAND_HEIGHT_MM = 60
PIECE_HEIGHT_MM = 25
FINGER_RADIUS = 16
FINGER_HEIGHT_MM = 10


def _camera_color(name: str) -> tuple[int, int, int]:
    """Tono central del rango del detector: así ve la cámara original cada pieza."""
    low, high = np.array({**COLORS, **BLACK}[name], np.int32)
    hsv = ((low + high) // 2).astype(np.uint8).reshape(1, 1, 3)
    return tuple(int(v) for v in cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)[0, 0])


CAMERA_BGR = {name: _camera_color(name) for name in BGR}


@dataclass
class SimPiece:
    kind: str
    color: str
    x: float
    y: float
    size: float = 80
    """Lado o diámetro, en píxeles del proyector."""

    @property
    def outline(self) -> np.ndarray:
        return shape_outline(self.kind, self, self.size)


def default_calibration() -> Calibration:
    """Mesa plana a 760 mm con las medidas de la instalación original."""
    roi, area = (116, 84, 598, 405), Rect(275, 275, 1005, 775)
    surface = np.full((roi[3] - roi[1], roi[2] - roi[0]), 760, np.uint16)
    return Calibration(roi, homography_from(Rect(*roi).corners, area.corners), surface, area)


class Simulator:
    title = "MagicboARd (simulador)"

    def __init__(self, pieces=(), calibration=None, headless=False, noise_mm=1.0):
        self.calibration = calibration or default_calibration()
        self.size = self.calibration.projector_size
        self.pieces = list(pieces)
        self.pieces_visible = True
        self.headless = headless
        self.last_image: np.ndarray | None = None
        """Última imagen enviada al proyector."""
        self.last_view: np.ndarray | None = None
        """Lo que muestra la ventana: proyección, piezas y dedos."""
        self._fingers: dict[str, tuple[float, float]] = {}
        self._hands: dict[str, tuple[float, float]] = {}
        self._keys: deque[str] = deque()
        self._dragged: SimPiece | None = None
        width, height = CAMERA_SIZE
        # Unos pocos frames de ruido que se repiten: generarlo cada vez es muy lento.
        random = np.random.default_rng(0)
        self._noise = random.normal(0, noise_mm, (7, height, width)).astype(np.float32)
        self._reads = 0
        self._last_read = 0.0

    # --- Control por código (pruebas) ---------------------------------------

    def touch(self, x: float, y: float, finger: str = "1") -> None:
        self._fingers[finger] = (x, y)

    def release(self, finger: str = "1") -> None:
        self._fingers.pop(finger, None)

    def hand(self, x: float, y: float, name: str = "1") -> None:
        """Pone una mano sobre la mesa, sin tocar."""
        self._hands[name] = (x, y)

    def remove_hand(self, name: str = "1") -> None:
        self._hands.pop(name, None)

    def press(self, key: str) -> None:
        self._keys.append(key)

    # --- Fuente -------------------------------------------------------------

    def open(self) -> None:
        if not self.headless:
            cv2.namedWindow(self.title, cv2.WINDOW_AUTOSIZE)
            cv2.setMouseCallback(self.title, self._on_mouse)

    def read(self) -> Frame:
        if not self.headless:  # ritmo de 30 fps, como el sensor
            time.sleep(max(0.0, self._last_read + 1 / 30 - time.monotonic()))
            self._last_read = time.monotonic()
        width, height = CAMERA_SIZE
        x0, y0, x1, y1 = self.calibration.camera_roi
        surface = np.full((height, width), np.median(self.calibration.surface), np.float32)
        surface[y0:y1, x0:x1] = self.calibration.surface
        raised = np.zeros((height, width), np.float32)  # mm sobre la mesa
        color = np.full((height, width, 3), TABLE_BGR, np.uint8)

        for piece in self._shown_pieces():
            outline = self._to_camera(piece.outline)
            cv2.fillPoly(color, [outline], CAMERA_BGR[piece.color])
            height_mm = HAND_HEIGHT_MM if piece is self._dragged else PIECE_HEIGHT_MM
            cv2.fillPoly(raised, [outline], height_mm)
        for x, y in self._fingers.values():
            finger = SimPiece("circulo", "negro", x, y, FINGER_RADIUS * 2)
            cv2.fillPoly(raised, [self._to_camera(finger.outline)], FINGER_HEIGHT_MM)
        for x, y in self._hands.values():
            outline = self._to_camera(SimPiece("circulo", "negro", x, y, 150).outline)
            cv2.fillPoly(color, [outline], SKIN_BGR)
            cv2.fillPoly(raised, [outline], HAND_HEIGHT_MM)
        color = self._illuminate(color)
        depth = surface - raised + self._noise[self._reads % len(self._noise)]
        self._reads += 1
        depth[surface == 0] = 0
        return Frame(color, cv2.max(depth, 0).round().astype(np.uint16))

    def _illuminate(self, color: np.ndarray) -> np.ndarray:
        """Suma la luz del cuarto y la imagen proyectada."""
        if self.last_image is None or not self.last_image.any():
            return cv2.convertScaleAbs(color, alpha=AMBIENT)
        to_camera = np.linalg.inv(self.calibration.homography)
        projected = cv2.warpPerspective(self.last_image, to_camera, CAMERA_SIZE)
        # La luz total puede pasar de 255: se guarda a la mitad y se compensa al final.
        light = cv2.convertScaleAbs(projected, alpha=PROJECTOR / 2, beta=255 * AMBIENT / 2)
        return cv2.multiply(color, light, scale=2 / 255)

    def _to_camera(self, points) -> np.ndarray:
        return self.calibration.projector_to_camera(points).round().astype(np.int32)

    def _shown_pieces(self) -> list[SimPiece]:
        return self.pieces if self.pieces_visible else []

    # --- Proyector ----------------------------------------------------------

    def show(self, pixels: np.ndarray) -> None:
        self.last_image = pixels.copy()
        if self.headless:
            return
        view = pixels.copy()
        area = self.calibration.area
        cv2.rectangle(view, (int(area.x0), int(area.y0)), (int(area.x1), int(area.y1)), (90, 90, 90), 1)
        for piece in self._shown_pieces():
            outline = piece.outline.round().astype(np.int32)
            cv2.fillPoly(view, [outline], BGR[piece.color])
            cv2.polylines(view, [outline], True, (255, 255, 255), 2)
        for x, y in self._fingers.values():
            cv2.circle(view, (int(x), int(y)), FINGER_RADIUS, (255, 255, 255), 2)
        for x, y in self._hands.values():
            cv2.circle(view, (int(x), int(y)), 75, SKIN_BGR, -1)
        help_text = "Clic izq: tocar | Clic der: mover pieza | Rueda: mano | x: quitar/poner piezas | q: salir"
        cv2.putText(view, help_text, (20, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (160, 160, 160), 1)
        self.last_view = view
        cv2.imshow(self.title, view)

    def poll_key(self) -> str | None:
        key = self._keys.popleft() if self._keys else None
        if not self.headless:
            key = poll_window_key(self.title) or key
        if key == "x":
            self.pieces_visible = not self.pieces_visible
            return None
        return key

    def close(self) -> None:
        if not self.headless:
            close_window(self.title)

    def _on_mouse(self, event, x, y, flags, _param) -> None:
        if event == cv2.EVENT_LBUTTONDOWN or (
            event == cv2.EVENT_MOUSEMOVE and flags & cv2.EVENT_FLAG_LBUTTON
        ):
            self.touch(x, y, "mouse")
        elif event == cv2.EVENT_LBUTTONUP:
            self.release("mouse")
        elif event == cv2.EVENT_MBUTTONDOWN or (
            event == cv2.EVENT_MOUSEMOVE and flags & cv2.EVENT_FLAG_MBUTTON
        ):
            self.hand(x, y, "mouse")
        elif event == cv2.EVENT_MBUTTONUP:
            self.remove_hand("mouse")
        elif event == cv2.EVENT_RBUTTONDOWN:
            for piece in reversed(self._shown_pieces()):
                if cv2.pointPolygonTest(piece.outline.astype(np.float32), (x, y), False) >= 0:
                    self._dragged = piece
                    break
        elif event == cv2.EVENT_MOUSEMOVE and self._dragged:
            self._dragged.x, self._dragged.y = x, y
        elif event == cv2.EVENT_RBUTTONUP:
            self._dragged = None
