"""Versioned physical SO-101 builds and their camera slots."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CameraSlot:
    device: str
    relay: str
    width: int
    height: int


@dataclass(frozen=True)
class RigModel:
    gripper: str
    software: str
    table: CameraSlot
    wrist: CameraSlot


TABLE = CameraSlot("D435i", "realsense", 1920, 1080)
D405 = CameraSlot("D405", "d405", 1280, 720)
BASE_MODELS = {
    "01": RigModel("stock", "0.2.2rc5", TABLE, CameraSlot("icSpring", "camera_1", 640, 480)),
    "02": RigModel("stock", "0.2.2rc5", TABLE, D405),
    "03": RigModel("Norma", "0.2.2rc5", TABLE, D405),
}
