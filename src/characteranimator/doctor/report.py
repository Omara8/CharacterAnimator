"""Plain-text report for the doctor command."""

from collections import Counter

from characteranimator.doctor.status import CheckResult, Status

STATUS_WIDTH = max(len(status.value) for status in Status)


def format_report(results: list[CheckResult]) -> str:
    lines: list[str] = []
    for result in results:
        optional = "" if result.required else " (optional)"
        lines.append(f"[{result.status.value.upper():<{STATUS_WIDTH}}] {result.name}{optional}")
        if result.found:
            lines.append(f"    Found: {result.found}")
        if result.detail:
            lines.append(f"    {result.detail}")
        lines.extend(
            f"      [{step.status.value}] {step.name}" + (f": {step.note}" if step.note else "")
            for step in result.steps
        )
        if result.fix and result.status is not Status.READY:
            lines.append(f"    Fix: {result.fix}")
        lines.append("")
    counts = Counter(result.status for result in results)
    required_missing = sum(1 for r in results if r.required and r.status is Status.MISSING)
    lines.append(
        f"Summary: {counts[Status.READY]} ready, {counts[Status.NOT_FULLY_READY]} not fully ready, "
        f"{counts[Status.MISSING]} missing ({required_missing} of the missing ones are required)."
    )
    return "\n".join(lines)
