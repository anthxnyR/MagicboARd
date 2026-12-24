"""Elementos de interfaz para proyectar sobre la mesa."""
from __future__ import annotations

from dataclasses import dataclass

from .geometry import Rect


@dataclass
class Button:
    rect: Rect
    label: str = ""
    color: tuple[int, int, int] = (255, 255, 255)

    def contains(self, point) -> bool:
        return self.rect.contains(point)

    def draw(self, canvas, filled: bool = False) -> None:
        canvas.rect(self.rect, self.color, -1 if filled else 2)
        if self.label:
            text_color = (0, 0, 0) if filled and sum(self.color) > 380 else (255, 255, 255)
            canvas.text(self.label, self.rect.center, 0.8, text_color)


def grid(area: Rect, rows: int, cols: int, gap: float = 0) -> list[Rect]:
    """Divide `area` en celdas iguales, por filas."""
    width = (area.width - gap * (cols - 1)) / cols
    height = (area.height - gap * (rows - 1)) / rows
    if width <= 0 or height <= 0:
        raise ValueError("La cuadrícula no cabe en el área")
    cells = []
    for row in range(rows):
        for col in range(cols):
            x = area.x0 + col * (width + gap)
            y = area.y0 + row * (height + gap)
            cells.append(Rect(x, y, x + width, y + height))
    return cells
