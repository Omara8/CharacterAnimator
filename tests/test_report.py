from characteranimator.doctor.report import format_report
from characteranimator.doctor.status import CheckResult, Status, Step


def test_report_shows_status_fix_steps_and_summary():
    results = [
        CheckResult(
            "Python", Status.READY, True, "folder/python.exe", "Python 3.13.5.", "ignored fix"
        ),
        CheckResult("FFmpeg", Status.MISSING, True, "", "", "Install FFmpeg"),
        CheckResult(
            "Voice engine",
            Status.NOT_FULLY_READY,
            False,
            "",
            "",
            "Start it",
            (Step("Service answering", Status.NOT_FULLY_READY, "not running"),),
        ),
    ]
    report = format_report(results)
    assert "[READY          ] Python" in report
    assert "Found: folder/python.exe" in report
    assert "ignored fix" not in report
    assert "[MISSING        ] FFmpeg" in report
    assert "Fix: Install FFmpeg" in report
    assert "[NOT FULLY READY] Voice engine (optional)" in report
    assert "[not fully ready] Service answering: not running" in report
    assert report.endswith(
        "1 ready, 1 not fully ready, 1 missing (1 of the missing ones are required)."
    )
