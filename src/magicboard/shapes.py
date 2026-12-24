"""Reconocimiento de piezas físicas por color y forma."""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from .calibration import Calibration
from .geometry import as_xy

# Rangos HSV de OpenCV (H va de 0 a 180). Parten de los juegos originales; el límite
# verde-azul y el del amarillo se ampliaron con fotos de las piezas reales.
COLORS = {
    "rojo": ((170, 50, 50), (180, 255, 255)),
    "verde": ((40, 50, 50), (97, 255, 255)),
    "azul": ((98, 50, 50), (129, 255, 255)),
    "amarillo": ((20, 100, 100), (35, 255, 255)),
    "naranja": ((0, 100, 100), (10, 255, 255)),
    "morado": ((130, 50, 50), (160, 255, 255)),
}
BLACK = {"negro": ((0, 0, 0), (180, 255, 30))}
"""Aparte porque se confunde con sombras y mesas oscuras."""

BGR = {
    "rojo": (0, 0, 255),
    "verde": (0, 255, 0),
    "azul": (255, 0, 0),
    "amarillo": (0, 255, 255),
    "naranja": (0, 165, 255),
    "morado": (128, 0, 128),
    "negro": (0, 0, 0),
}


SQUARE_RATIO = 0.75
"""Lado corto entre lado largo a partir del cual algo es un cuadrado."""


@dataclass
class ShapeConfig:
    colors: dict = field(default_factory=lambda: dict(COLORS))
    min_area: int = 500
    max_area: int = 20000
    """Áreas en píxeles de cámara."""
    max_distance: float = 60
    confirm_frames: int = 5
    release_frames: int = 10


@dataclass
class Piece:
    kind: str
    """triangulo, cuadrado, rectangulo o circulo."""
    color: str
    x: float
    y: float
    contour: np.ndarray
    """Silueta en píxeles del proyector, (N, 2)."""
    id: int = 0

    @property
    def bgr(self) -> tuple[int, int, int]:
        return BGR.get(self.color, (255, 255, 255))

    def contains(self, point) -> bool:
        contour = self.contour.astype(np.float32).reshape(-1, 1, 2)
        return cv2.pointPolygonTest(contour, as_xy(point), False) >= 0


class ShapeDetector:
    def __init__(self, calibration: Calibration, config: ShapeConfig | None = None):
        self.calibration = calibration
        self.config = config or ShapeConfig()

    def detect(self, color_image: np.ndarray) -> list[Piece]:
        hsv = cv2.cvtColor(self.calibration.crop(color_image), cv2.COLOR_BGR2HSV)
        kernel = np.ones((5, 5), np.uint8)
        pieces = []
        for color, (low, high) in self.config.colors.items():
            mask = cv2.inRange(hsv, np.array(low, np.uint8), np.array(high, np.uint8))
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                if not self.config.min_area < cv2.contourArea(contour) < self.config.max_area:
                    continue
                points = self.calibration.roi_to_projector(contour)
                m = cv2.moments(contour)
                center = (m["m10"] / m["m00"], m["m01"] / m["m00"])
                x, y = self.calibration.roi_to_projector([center])[0]
                pieces.append(Piece(classify(points), color, float(x), float(y), points))
        return pieces


def classify(points: np.ndarray) -> str:
    """Clasifica una silueta por su número de vértices, aunque esté girada."""
    contour = np.asarray(points, np.float32).reshape(-1, 1, 2)
    vertices = len(cv2.approxPolyDP(contour, 0.04 * cv2.arcLength(contour, True), True))
    if vertices == 3:
        return "triangulo"
    if vertices == 4:
        width, height = cv2.minAreaRect(contour)[1]
        return "cuadrado" if min(width, height) / max(width, height) >= SQUARE_RATIO else "rectangulo"
    return "circulo"
