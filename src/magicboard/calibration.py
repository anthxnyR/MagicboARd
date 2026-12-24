"""Relación entre lo que ve la cámara y lo que pinta el proyector.

Es el único lugar de la librería que convierte coordenadas de cámara a proyector.
"""
from __future__ import annotations

import json
import warnings
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .geometry import Rect


class CalibrationError(RuntimeError):
    pass


@dataclass
class Calibration:
    camera_roi: tuple[int, int, int, int]
    """Recorte útil de la cámara: x0, y0, x1, y1."""
    homography: np.ndarray
    """Matriz 3x3 que lleva píxeles de la cámara completa a píxeles del proyector."""
    surface: np.ndarray
    """Profundidad en mm de la mesa vacía, con el tamaño del recorte. 0 = sin dato."""
    area: Rect
    """Zona interactiva, en píxeles del proyector."""
    projector_size: tuple[int, int] = (1280, 800)

    def __post_init__(self):
        x0, y0, x1, y1 = self.camera_roi
        if not (0 <= x0 < x1 and 0 <= y0 < y1):
            raise CalibrationError(f"Recorte de cámara inválido: {self.camera_roi}")
        if self.surface.shape != (y1 - y0, x1 - x0):
            raise CalibrationError(
                f"El mapa de profundidad mide {self.surface.shape} y el recorte {(y1 - y0, x1 - x0)}"
            )

    def crop(self, image: np.ndarray) -> np.ndarray:
        x0, y0, x1, y1 = self.camera_roi
        if image.shape[0] < y1 or image.shape[1] < x1:
            raise CalibrationError(
                f"La imagen {image.shape[:2]} es menor que el recorte calibrado {self.camera_roi}"
            )
        return image[y0:y1, x0:x1]

    def roi_to_projector(self, points) -> np.ndarray:
        """Convierte puntos (N, 2) del recorte de cámara a píxeles del proyector."""
        pts = np.asarray(points, np.float64).reshape(-1, 1, 2) + np.array(self.camera_roi[:2])
        return cv2.perspectiveTransform(pts, self.homography).reshape(-1, 2)

    def projector_to_camera(self, points) -> np.ndarray:
        """Convierte puntos (N, 2) del proyector a píxeles de la cámara completa."""
        pts = np.asarray(points, np.float64).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(pts, np.linalg.inv(self.homography)).reshape(-1, 2)

    # --- Archivos -----------------------------------------------------------

    def save(self, path) -> None:
        """Guarda `mesa.json` y, a su lado, `mesa.npy` con la profundidad."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path.with_suffix(".npy"), self.surface.astype(np.uint16))
        data = {
            "camera_roi": [int(v) for v in self.camera_roi],
            "homography": np.asarray(self.homography).tolist(),
            "area": [self.area.x0, self.area.y0, self.area.x1, self.area.y1],
            "projector_size": list(self.projector_size),
        }
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "Calibration":
        """Carga una calibración; también acepta el JSON de la versión de la tesis."""
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        if "xv_min" in data:
            return cls._from_legacy(data, path.with_name("dmax_map.txt"))
        return cls(
            camera_roi=tuple(data["camera_roi"]),
            homography=np.array(data["homography"], np.float64),
            surface=np.load(path.with_suffix(".npy")),
            area=Rect(*data["area"]),
            projector_size=tuple(data["projector_size"]),
        )

    @classmethod
    def _from_legacy(cls, data: dict, depth_path: Path) -> "Calibration":
        roi = tuple(data[k] for k in ("xw_min", "yw_min", "xw_max", "yw_max"))
        area = Rect(*(data[k] for k in ("xv_min", "yv_min", "xv_max", "yv_max")))
        depth = np.loadtxt(depth_path, dtype=np.uint16)
        shape = (roi[3] - roi[1], roi[2] - roi[0])
        if depth.size != shape[0] * shape[1]:
            raise CalibrationError(f"{depth_path} no corresponde al recorte {roi}")
        return cls(roi, homography_from(Rect(*roi).corners, area.corners), depth.reshape(shape), area)


def homography_from(camera_points, projector_points) -> np.ndarray:
    """Homografía a partir de 4 parejas de puntos en el mismo orden."""
    return cv2.getPerspectiveTransform(
        np.asarray(camera_points, np.float32), np.asarray(projector_points, np.float32)
    )


def measure_surface(source, roi, frames: int = 60) -> np.ndarray:
    """Mediana de profundidad de la mesa vacía, ignorando las lecturas sin dato (0)."""
    x0, y0, x1, y1 = roi
    samples = np.stack([_read(source).depth[y0:y1, x0:x1] for _ in range(frames)]).astype(np.float32)
    samples[samples == 0] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # píxeles sin ninguna lectura
        median = np.nanmedian(samples, axis=0)
    return np.nan_to_num(median).round().astype(np.uint16)


def calibrate(
    source,
    display,
    area: Rect = Rect(275, 275, 1005, 775),
    marker_size: int = 50,
    settle_frames: int = 15,
    surface_frames: int = 60,
    min_contrast: int = 40,
) -> Calibration:
    """Calibra con la mesa vacía. `source` y `display` ya deben estar abiertos.

    Proyecta un cuadrado cada vez, en las 4 esquinas de `area`, y lo busca comparando
    con la mesa a oscuras. Así cada punto se identifica sin ambigüedad.
    """
    width, height = display.size
    black = np.zeros((height, width, 3), np.uint8)

    def capture(image):
        display.show(image)
        display.poll_key()
        for _ in range(settle_frames):  # deja pasar los frames con la imagen anterior
            _read(source)
        gray = [cv2.cvtColor(_read(source).color, cv2.COLOR_BGR2GRAY) for _ in range(5)]
        return np.median(np.stack(gray), axis=0).astype(np.uint8)

    dark = capture(black)
    camera_points = []
    for number, (cx, cy) in enumerate(area.corners, 1):
        image = black.copy()
        half = marker_size // 2
        top_left = (int(cx) - half, int(cy) - half)
        cv2.rectangle(image, top_left, (int(cx) + half, int(cy) + half), (255, 255, 255), -1)
        difference = cv2.subtract(capture(image), dark)
        mask = cv2.threshold(difference, min_contrast, 255, cv2.THRESH_BINARY)[1]
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        best = max(contours, key=cv2.contourArea, default=None)
        if best is None or cv2.contourArea(best) < 50:
            raise CalibrationError(
                f"La cámara no ve la marca {number} de 4. Revisa que toda la zona esté en cuadro "
                "y baja la luz ambiente."
            )
        m = cv2.moments(best)
        camera_points.append((m["m10"] / m["m00"], m["m01"] / m["m00"]))

    points = np.array(camera_points)
    x0, y0 = np.floor(points.min(axis=0)).astype(int)
    x1, y1 = np.ceil(points.max(axis=0)).astype(int)
    roi = (int(x0), int(y0), int(x1), int(y1))
    if roi[2] - roi[0] < 50 or roi[3] - roi[1] < 50:
        raise CalibrationError("Las marcas detectadas están demasiado juntas; repite la calibración.")

    capture(black)
    surface = measure_surface(source, roi, surface_frames)
    if not surface.any():
        raise CalibrationError("El sensor no entregó profundidad en la zona calibrada.")
    return Calibration(roi, homography_from(points, area.corners), surface, area, (width, height))


def _read(source, attempts: int = 100):
    for _ in range(attempts):
        frame = source.read()
        if frame is not None:
            return frame
    raise CalibrationError("La cámara no está entregando imágenes.")
