"""De dónde salen las imágenes: Kinect real o una grabación.

Una fuente es cualquier objeto con `open()`, `read() -> Frame | None` y `close()`.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol

import cv2
import numpy as np


@dataclass
class Frame:
    color: np.ndarray
    """Imagen BGR, uint8, (alto, ancho, 3)."""
    depth: np.ndarray
    """Profundidad en mm, uint16, (alto, ancho)."""


class Source(Protocol):
    def open(self) -> None: ...
    def read(self) -> Frame | None: ...
    def close(self) -> None: ...


class KinectSource:
    """Kinect por OpenNI2. Abre los streams una sola vez para todos los juegos."""

    def __init__(self, redist: str | None = None, mirror: bool = True, register_depth: bool = False):
        """`register_depth` alinea profundidad y color; si lo cambias, vuelve a calibrar."""
        self.redist = redist or os.environ.get("OPENNI2_REDIST64") or "C:/Program Files/OpenNI2/Redist"
        self.mirror = mirror
        self.register_depth = register_depth
        self._openni = self._color = self._depth = None

    def open(self) -> None:
        try:
            from openni import openni2
        except ImportError as error:
            raise RuntimeError('Falta el soporte de Kinect: pip install -e ".[kinect]"') from error
        openni2.initialize(self.redist)
        self._openni = openni2
        try:
            device = openni2.Device.open_any()
            if self.register_depth:
                device.set_image_registration_mode(openni2.IMAGE_REGISTRATION_DEPTH_TO_COLOR)
            self._color = device.create_color_stream()
            self._depth = device.create_depth_stream()
            self._color.start()
            self._depth.start()
        except Exception:
            self.close()
            raise

    def read(self) -> Frame | None:
        color = self._color.read_frame()
        depth = self._depth.read_frame()
        if color is None or depth is None:
            return None
        rgb = np.frombuffer(color.get_buffer_as_uint8(), np.uint8).reshape(color.height, color.width, 3)
        mm = np.frombuffer(depth.get_buffer_as_uint16(), np.uint16).reshape(depth.height, depth.width)
        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        if self.mirror:
            return Frame(cv2.flip(bgr, 1), cv2.flip(mm, 1))
        return Frame(bgr, mm.copy())

    def close(self) -> None:
        for stream in (self._color, self._depth):
            if stream is not None:
                stream.stop()
        self._color = self._depth = None
        if self._openni is not None:
            self._openni.unload()
            self._openni = None


class RecordedSource:
    """Reproduce una grabación hecha con `record`, para probar sin la mesa."""

    def __init__(self, path, loop: bool = True):
        self.path = path
        self.loop = loop
        self._index = 0

    def open(self) -> None:
        with np.load(self.path) as data:
            self._color, self._depth = data["color"], data["depth"]
        self._index = 0

    def read(self) -> Frame | None:
        if self._index >= len(self._color):
            if not self.loop:
                return None
            self._index = 0
        frame = Frame(self._color[self._index].copy(), self._depth[self._index].copy())
        self._index += 1
        return frame

    def close(self) -> None:
        self._color = self._depth = np.empty(0)


def record(source: Source, path, frames: int = 150) -> None:
    """Graba `frames` imágenes de una fuente ya abierta en un archivo .npz."""
    captured = [f for f in (source.read() for _ in range(frames)) if f is not None]
    if not captured:
        raise RuntimeError("La cámara no entregó imágenes para grabar.")
    np.savez_compressed(
        path, color=np.stack([f.color for f in captured]), depth=np.stack([f.depth for f in captured])
    )
