"""Lienzo de dibujo y ventana del proyector."""
from __future__ import annotations

import unicodedata
from pathlib import Path

import cv2
import numpy as np

from .geometry import Rect, as_xy, shape_outline

ESC = "\x1b"
CLOSED = "ventana cerrada"
"""Lo que devuelve `poll_key` cuando cierran la ventana."""


class Canvas:
    """Imagen del tamaño del proyector. Los colores son BGR, como en OpenCV."""

    def __init__(self, size: tuple[int, int]):
        self.size = size
        self.pixels = np.zeros((size[1], size[0], 3), np.uint8)
        self._images: dict[tuple, np.ndarray] = {}
        self._scaled: dict[tuple, np.ndarray] = {}

    def clear(self, color=(0, 0, 0)) -> None:
        self.pixels[:] = color

    def circle(self, center, radius: float, color, thickness: int = -1) -> None:
        cv2.circle(self.pixels, _int(center), int(radius), color, thickness)

    def rect(self, rect: Rect, color, thickness: int = -1) -> None:
        cv2.rectangle(self.pixels, _int((rect.x0, rect.y0)), _int((rect.x1, rect.y1)), color, thickness)

    def line(self, start, end, color, thickness: int = 2) -> None:
        cv2.line(self.pixels, _int(start), _int(end), color, thickness)

    def polygon(self, points, color, thickness: int = -1) -> None:
        contour = np.asarray(points).round().astype(np.int32).reshape(-1, 1, 2)
        cv2.drawContours(self.pixels, [contour], -1, color, thickness)

    def ellipse(self, center, axes, color, thickness: int = -1) -> None:
        """`axes` son los semiejes horizontal y vertical."""
        cv2.ellipse(self.pixels, _int(center), _int(axes), 0, 0, 360, color, thickness)

    def shape(self, kind, center, size: float, color, thickness: int = -1, rotation: float = 0):
        """Figura con nombre: circulo, cuadrado, rectangulo, triangulo, estrella, rombo o corazon."""
        self.polygon(shape_outline(kind, center, size, rotation), color, thickness)

    def text(self, text: str, center, scale: float = 1.0, color=(255, 255, 255), thickness: int = 2):
        """Texto centrado. Con OpenCV 4 se quitan las tildes, porque su fuente no las tiene."""
        if cv2.__version__.startswith("4."):
            text = unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode()
        font = cv2.FONT_HERSHEY_SIMPLEX
        (width, height), _ = cv2.getTextSize(text, font, scale, thickness)
        x, y = as_xy(center)
        origin = _int((x - width / 2, y + height / 2))
        cv2.putText(self.pixels, text, origin, font, scale, color, thickness, cv2.LINE_AA)

    def image(
        self, path, rect: Rect, keep_aspect: bool = False, rotation: int = 0, brightness: float = 1
    ) -> None:
        """Dibuja un archivo de imagen ajustado a `rect`, respetando su transparencia.

        Con `keep_aspect` no se deforma: queda centrado dentro de `rect`.
        `rotation` son grados horarios, en múltiplos de 90.
        """
        # Con la fecha: si el archivo cambia, se vuelve a leer.
        key = (str(path), Path(path).stat().st_mtime_ns, rotation)
        if key not in self._images:
            data = np.frombuffer(Path(path).read_bytes(), np.uint8)
            image = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
            if image is None:
                raise ValueError(f"No es una imagen válida: {path}")
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
            self._images[key] = np.rot90(image, -(rotation // 90)).copy()
        if keep_aspect:
            h, w = self._images[key].shape[:2]
            scale = min(rect.width / w, rect.height / h) / 2
            cx, cy = rect.center
            rect = Rect(cx - w * scale, cy - h * scale, cx + w * scale, cy + h * scale)
        width, height = round(rect.width), round(rect.height)
        scaled = (key, width, height)
        if scaled not in self._scaled:
            if len(self._scaled) >= 64:  # una imagen animada no debe llenar la memoria
                self._scaled.clear()
            self._scaled[scaled] = cv2.resize(
                self._images[key], (width, height), interpolation=cv2.INTER_AREA
            )
        image = self._scaled[scaled]
        x, y = round(rect.x0), round(rect.y0)
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + width, self.size[0]), min(y + height, self.size[1])
        if x0 >= x1 or y0 >= y1:
            return
        image = image[y0 - y : y1 - y, x0 - x : x1 - x]
        target = self.pixels[y0:y1, x0:x1]
        if brightness != 1:
            image = image.copy()
            image[:, :, :3] = (image[:, :, :3] * brightness).round()
        if image.shape[2] == 4:
            alpha = image[:, :, 3:] / 255.0
            target[:] = (image[:, :, :3] * alpha + target * (1 - alpha)).round()
        else:
            target[:] = image


class ProjectorDisplay:
    """Ventana a pantalla completa en el proyector."""

    def __init__(self, size=(1280, 800), position=(1920, 0), title: str = "MagicboARd"):
        """`position` es donde empieza el proyector en el escritorio extendido."""
        self.size = size
        self.position = position
        self.title = title

    def open(self) -> None:
        cv2.namedWindow(self.title, cv2.WINDOW_NORMAL)
        cv2.moveWindow(self.title, *self.position)
        cv2.setWindowProperty(self.title, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)

    def show(self, pixels: np.ndarray) -> None:
        cv2.imshow(self.title, pixels)

    def poll_key(self) -> str | None:
        return poll_window_key(self.title)

    def close(self) -> None:
        close_window(self.title)


def poll_window_key(title: str) -> str | None:
    code = cv2.waitKey(1)
    if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
        return CLOSED
    return chr(code & 0xFF) if code != -1 else None


def close_window(title: str) -> None:
    try:
        cv2.destroyWindow(title)
    except cv2.error:
        pass  # ya estaba cerrada


def _int(point) -> tuple[int, int]:
    x, y = as_xy(point)
    return round(x), round(y)
