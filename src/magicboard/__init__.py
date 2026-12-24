"""MagicboARd: juegos sobre una mesa interactiva con Kinect y proyector."""
from .board import Board
from .calibration import Calibration, CalibrationError, calibrate
from .display import Canvas, ProjectorDisplay
from .game import Game
from .geometry import Rect
from .launcher import board_from_args, launch
from .scene import SceneConfig
from .shapes import BGR, BLACK, COLORS, Piece, ShapeConfig
from .simulator import SimPiece, Simulator
from .sources import Frame, KinectSource, RecordedSource, record
from .touch import Touch, TouchConfig
from .ui import Button, grid

__all__ = [
    "BGR", "BLACK", "Board", "Button", "COLORS", "Calibration", "CalibrationError", "Canvas",
    "Frame", "Game", "KinectSource", "Piece", "ProjectorDisplay", "RecordedSource", "Rect", "SceneConfig",
    "ShapeConfig", "SimPiece", "Simulator", "Touch", "TouchConfig", "board_from_args",
    "calibrate", "grid", "launch",
    "record",
]
