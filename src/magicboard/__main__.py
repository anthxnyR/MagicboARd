"""Herramientas de línea de comandos: `python -m magicboard calibrate`."""
from __future__ import annotations

import argparse

from .calibration import CalibrationError, calibrate
from .display import ProjectorDisplay
from .sources import KinectSource, record


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="magicboard")
    commands = parser.add_subparsers(dest="command", required=True)
    cal = commands.add_parser("calibrate", help="calibra la mesa vacía")
    cal.add_argument("--out", default="config/mesa.json")
    cal.add_argument("--screen-x", type=int, default=1920, help="posición X del proyector")
    rec = commands.add_parser("record", help="graba la cámara para probar sin la mesa")
    rec.add_argument("out", help="archivo .npz")
    rec.add_argument("--frames", type=int, default=150)
    args = parser.parse_args(argv)

    source = KinectSource()
    source.open()
    try:
        if args.command == "record":
            record(source, args.out, args.frames)
        else:
            display = ProjectorDisplay(position=(args.screen_x, 0))
            display.open()
            try:
                calibrate(source, display).save(args.out)
            finally:
                display.close()
    except CalibrationError as error:
        parser.exit(1, f"No se pudo calibrar: {error}\n")
    finally:
        source.close()
    print(f"Guardado en {args.out}")


if __name__ == "__main__":
    main()
