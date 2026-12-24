"""Decide cuándo se puede confiar en las piezas que ve la cámara.

Una mano o un dibujo proyectado pueden tener color y forma de pieza. Las manos se
descartan por altura, usando la profundidad, y los dibujos comparando con lo proyectado.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

from .calibration import Calibration
from .geometry import as_xy


@dataclass
class SceneConfig:
    max_piece_mm: int = 40
    """Lo que sobresalga más que esto es una mano o un brazo, no una pieza."""
    min_hand_area: int = 300
    motion_area: int = 250
    """Píxeles de cámara que deben cambiar para considerar que hay movimiento."""
    still_frames: int = 5
    """Frames que la mesa debe llevar quieta."""


class Scene:
    def __init__(self, calibration: Calibration, config: SceneConfig | None = None):
        self.calibration = calibration
        self.config = config or SceneConfig()
        x0, y0, _, _ = calibration.camera_roi
        to_roi = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], np.float64)
        self._projector_to_roi = to_roi @ np.linalg.inv(calibration.homography)
        self.reset()

    def reset(self) -> None:
        self.calm = False
        """True si no hay manos sobre la mesa y nada se mueve."""
        self._raised = None
        self._hands = None
        self._grays: deque[np.ndarray] = deque(maxlen=self.config.still_frames + 1)
        # Más larga que la anterior: la cámara ve la proyección con retraso.
        self._projected: deque = deque(maxlen=self.config.still_frames + 4)

    def projected(self, pixels: np.ndarray) -> None:
        """Anota lo que se acaba de enviar al proyector."""
        blue, green, red = cv2.split(pixels)
        brightest = cv2.max(cv2.max(blue, green), red)
        lit = cv2.threshold(brightest, 40, 1, cv2.THRESH_BINARY)[1]
        if not cv2.countNonZero(lit):
            self._projected.append(None)
            return
        height, width = self.calibration.surface.shape
        roi = cv2.warpPerspective(lit, self._projector_to_roi, (width, height))
        self._projected.append((pixels.copy(), cv2.dilate(roi, np.ones((9, 9), np.uint8)) > 0))

    def observe(self, frame) -> None:
        """Actualiza `calm` con un frame nuevo."""
        surface = self.calibration.surface.astype(np.int32)
        depth = self.calibration.crop(frame.depth).astype(np.int32)
        raised = (depth > 0) & (surface > 0) & (surface - depth > self.config.max_piece_mm)
        raised = cv2.morphologyEx(raised.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        self._raised = cv2.dilate(raised, np.ones((31, 31), np.uint8)) > 0
        hands = np.count_nonzero(raised) >= self.config.min_hand_area
        self._hands = raised if hands else None

        gray = cv2.cvtColor(self.calibration.crop(frame.color), cv2.COLOR_BGR2GRAY)
        self._grays.append(cv2.GaussianBlur(gray, (9, 9), 0))
        # Se compara con varios frames atrás para notar también movimientos lentos.
        changed = cv2.absdiff(self._grays[0], self._grays[-1]) > 25
        for entry in self._projected:
            if entry is not None:
                changed &= ~entry[1]
        still = np.count_nonzero(changed) < self.config.motion_area
        self.calm = not hands and still and len(self._grays) == self._grays.maxlen

    def hand_near(self, point, radius: float) -> bool:
        """True si hay una mano o algo alto a menos de `radius` píxeles del proyector."""
        if self._hands is None:
            return False
        x, y = as_xy(point)
        angles = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        ring = np.stack([x + radius * np.cos(angles), y + radius * np.sin(angles)], axis=1)
        near = np.zeros(self._hands.shape, np.uint8)
        outline = cv2.perspectiveTransform(ring.reshape(-1, 1, 2), self._projector_to_roi)
        cv2.fillPoly(near, [outline.round().astype(np.int32)], 1)
        return bool((near & self._hands).any())

    def is_real(self, piece, hue_range) -> bool:
        """False si la pieza coincide con una mano o con un dibujo proyectado de su color."""
        height, width = self.calibration.surface.shape
        if self._raised is not None:
            x, y = cv2.perspectiveTransform(
                np.array([[[piece.x, piece.y]]], np.float64), self._projector_to_roi
            )[0, 0]
            if self._raised[int(np.clip(y, 0, height - 1)), int(np.clip(x, 0, width - 1))]:
                return False

        contour = piece.contour.round().astype(np.int32)
        x0, y0 = np.maximum(contour.min(axis=0), 0)
        x1, y1 = contour.max(axis=0) + 1
        for entry in self._projected:
            if entry is None:
                continue
            patch = entry[0][y0:y1, x0:x1]
            if patch.size == 0:
                continue
            inside = np.zeros(patch.shape[:2], np.uint8)
            cv2.drawContours(inside, [contour.reshape(-1, 1, 2)], -1, 1, -1, offset=(int(-x0), int(-y0)))
            lit = (inside > 0) & (patch.max(axis=2) > 40)
            if np.count_nonzero(lit) < 0.5 * np.count_nonzero(inside):
                continue
            hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)[lit]
            colored = hsv[hsv[:, 1] > 50]
            if 2 * len(colored) >= len(hsv) and _hue_matches(colored[:, 0], hue_range):
                return False
        return True


def _hue_matches(hues: np.ndarray, hue_range, margin: int = 12) -> bool:
    low, high = hue_range
    center, half = (low + high) / 2, (high - low) / 2 + margin
    distance = np.abs((hues.astype(np.float32) - center + 90) % 180 - 90)
    return np.count_nonzero(distance <= half) >= 0.5 * len(hues)
