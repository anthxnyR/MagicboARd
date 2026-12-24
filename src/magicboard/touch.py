"""Detección de toques a partir de la profundidad."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .calibration import Calibration


@dataclass
class TouchConfig:
    offset_mm: int = 5
    """Altura mínima sobre la mesa. Súbela si aparecen toques fantasma."""
    band_mm: int = 10
    """Grosor de la franja donde algo cuenta como toque."""
    min_area: int = 50
    """Área mínima del contacto, en píxeles de cámara."""
    max_distance: float = 80
    """Cuánto puede moverse un dedo entre frames, en píxeles del proyector."""
    confirm_frames: int = 2
    release_frames: int = 3


@dataclass
class Touch:
    x: float
    y: float
    area: float
    contour: np.ndarray
    """Silueta del contacto en píxeles del proyector, (N, 2)."""
    id: int = 0
    """Se mantiene mientras dure el contacto."""


class TouchDetector:
    def __init__(self, calibration: Calibration, config: TouchConfig | None = None):
        self.calibration = calibration
        self.config = config or TouchConfig()
        surface = calibration.surface.astype(np.int32)  # con signo: evita desbordes al restar
        self._max = surface - self.config.offset_mm
        self._min = self._max - self.config.band_mm

    def mask(self, depth: np.ndarray) -> np.ndarray:
        """Máscara de contacto en el recorte de cámara; útil para depurar."""
        roi = self.calibration.crop(depth).astype(np.int32)
        mask = ((roi > 0) & (roi > self._min) & (roi < self._max)).astype(np.uint8) * 255
        mask = cv2.medianBlur(mask, 5)
        mask = cv2.GaussianBlur(mask, (7, 7), 0)
        mask = cv2.blur(mask, (3, 3))
        mask = cv2.threshold(mask, 150, 255, cv2.THRESH_BINARY)[1]
        return cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    def detect(self, depth: np.ndarray) -> list[Touch]:
        contours, _ = cv2.findContours(self.mask(depth), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        touches = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < max(self.config.min_area, 1):
                continue
            m = cv2.moments(contour)
            center = (m["m10"] / m["m00"], m["m01"] / m["m00"])
            x, y = self.calibration.roi_to_projector([center])[0]
            if self.calibration.area.contains((x, y)):
                points = self.calibration.roi_to_projector(contour)
                touches.append(Touch(float(x), float(y), area, points))
        return touches
