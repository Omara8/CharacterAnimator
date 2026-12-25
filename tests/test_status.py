from characteranimator.doctor.status import CheckResult, Status, exit_code


def result(status, required):
    return CheckResult("tool", status, required, "", "")


def test_all_ready_exits_zero():
    assert exit_code([result(Status.READY, True), result(Status.READY, False)]) == 0


def test_required_missing_exits_non_zero():
    assert exit_code([result(Status.READY, True), result(Status.MISSING, True)]) == 1


def test_optional_missing_still_exits_zero():
    assert exit_code([result(Status.MISSING, False)]) == 0


def test_required_not_fully_ready_still_exits_zero():
    assert exit_code([result(Status.NOT_FULLY_READY, True)]) == 0
