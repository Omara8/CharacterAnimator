"""A camera for tests that need one but are about something else."""

from characteranimator.performance.shots import CameraCrew, CrewShots
from characteranimator.performance.standpoint import Standpoint


def moving_camera(seed: int) -> CrewShots:
    crew = CameraCrew(Standpoint(is_whole_body=True), "dynamic", seed, beside_screen=False)
    return CrewShots(crew, seed, follows=True)
