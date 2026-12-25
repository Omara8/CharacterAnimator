import tomllib

from characteranimator.config import PROJECT_ROOT
from characteranimator.doctor.status import Status
from characteranimator.doctor.system import (
    MIN_PYTHON,
    Graphics,
    NvidiaCard,
    check_graphics_memory,
    check_python,
    parse_nvidia_smi,
    pick_card,
)

SMI_OUTPUT = "NVIDIA GeForce RTX 4060, 600.00, 8192\nNVIDIA GeForce GTX 1060 6GB, 600.00, 6144\n"


def test_required_python_matches_pyproject():
    pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    major, minor = MIN_PYTHON
    assert pyproject["project"]["requires-python"] == f">={major}.{minor}"


def test_running_python_is_ready():
    assert check_python().status is Status.READY


def test_parse_nvidia_smi_reads_every_card():
    assert parse_nvidia_smi(SMI_OUTPUT) == [
        NvidiaCard("NVIDIA GeForce RTX 4060", "600.00", 8192),
        NvidiaCard("NVIDIA GeForce GTX 1060 6GB", "600.00", 6144),
    ]


def test_pick_card_matches_the_renderer_name():
    cards = parse_nvidia_smi(SMI_OUTPUT)
    picked = pick_card(cards, "NVIDIA GeForce GTX 1060 6GB/PCIe/SSE2")
    assert picked.memory_mib == 6144


def test_pick_card_returns_none_when_nothing_matches():
    assert pick_card(parse_nvidia_smi(SMI_OUTPUT), "AMD Radeon RX 7800") is None


def test_unreadable_memory_is_not_fully_ready_and_assumes_nothing(tmp_path):
    graphics = Graphics("ATI Technologies Inc.", "AMD Radeon RX 7800", "4.6", 460, True)
    result = check_graphics_memory(graphics, None, tmp_path)
    assert result.status is Status.NOT_FULLY_READY
    assert "assumes nothing" in result.detail


def test_memory_check_without_a_card_is_not_fully_ready(tmp_path):
    assert check_graphics_memory(None, None, tmp_path).status is Status.NOT_FULLY_READY
