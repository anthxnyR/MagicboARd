"""KinectSource contra un OpenNI2 falso: comprueba formato, espejo y cierre, no el sensor."""
import ctypes
import sys
from types import SimpleNamespace

import numpy as np

from magicboard import KinectSource


class Stream:
    def __init__(self, image):
        self.image, self.running = image, False

    def start(self): self.running = True
    def stop(self): self.running = False

    def read_frame(self):
        kind = ctypes.c_uint8 if self.image.dtype == np.uint8 else ctypes.c_uint16
        buffer = (kind * self.image.size)(*self.image.ravel().tolist())
        return SimpleNamespace(
            height=self.image.shape[0], width=self.image.shape[1],
            get_buffer_as_uint8=lambda: buffer, get_buffer_as_uint16=lambda: buffer,
        )


def test_kinect_frames_are_mirrored_bgr_and_streams_stop(monkeypatch):
    rgb = np.zeros((2, 3, 3), np.uint8)
    rgb[0, 0] = (255, 0, 0)
    color, depth = Stream(rgb), Stream(np.arange(6, dtype=np.uint16).reshape(2, 3))
    device = SimpleNamespace(create_color_stream=lambda: color, create_depth_stream=lambda: depth)
    unloaded = []
    openni2 = SimpleNamespace(
        initialize=lambda path: None, unload=lambda: unloaded.append(True),
        Device=SimpleNamespace(open_any=lambda: device),
    )
    monkeypatch.setitem(sys.modules, "openni", SimpleNamespace(openni2=openni2))
    source = KinectSource()
    source.open()
    frame = source.read()
    source.close()
    assert frame.color[0, 2].tolist() == [0, 0, 255]
    assert frame.depth.tolist() == [[2, 1, 0], [5, 4, 3]]
    assert not color.running and not depth.running and unloaded == [True]
