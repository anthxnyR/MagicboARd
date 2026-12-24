"""Figuras geométricas simples, siempre en píxeles del proyector."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def center(self) -> tuple[float, float]:
        return (self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2

    @property
    def corners(self) -> list[tuple[float, float]]:
        """Esquinas en sentido horario, empezando arriba a la izquierda."""
        return [(self.x0, self.y0), (self.x1, self.y0), (self.x1, self.y1), (self.x0, self.y1)]

    def contains(self, point) -> bool:
        """`point` puede ser una tupla (x, y) o cualquier objeto con x e y."""
        x, y = as_xy(point)
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1


def shape_outline(kind: str, center, size: float, rotation: float = 0) -> np.ndarray:
    """Contorno (N, 2) de una figura de lado o diámetro `size`, girada en grados horarios."""
    r = size / 2
    if kind == "circulo":
        points = _around(48) * r
    elif kind == "estrella":
        points = _around(10) * r
        points[1::2] *= 0.45
    elif kind == "rombo":
        points = _around(4) * r
    elif kind == "corazon":
        t = np.linspace(0, 2 * np.pi, 60, endpoint=False)
        x = np.sin(t) ** 3
        y = 0.4 * np.cos(2 * t) + 0.2 * np.cos(3 * t) - np.cos(t)
        points = np.stack([x, y], axis=1) * r
    elif kind == "triangulo":
        points = np.array([(0, -r), (r, r), (-r, r)])
    elif kind in ("cuadrado", "rectangulo"):
        half = r / 2 if kind == "rectangulo" else r
        points = np.array([(-r, -half), (r, -half), (r, half), (-r, half)])
    else:
        raise ValueError(f"Figura desconocida: {kind}")
    if rotation:
        cos, sin = np.cos(np.radians(rotation)), np.sin(np.radians(rotation))
        points = points @ np.array([(cos, sin), (-sin, cos)])
    return points + as_xy(center)


def _around(count: int) -> np.ndarray:
    angles = np.linspace(0, 2 * np.pi, count, endpoint=False) - np.pi / 2
    return np.stack([np.cos(angles), np.sin(angles)], axis=1)


def as_xy(point) -> tuple[float, float]:
    if hasattr(point, "x") and hasattr(point, "y"):
        return float(point.x), float(point.y)
    x, y = point
    return float(x), float(y)
