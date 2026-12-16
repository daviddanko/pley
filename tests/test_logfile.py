import datetime
import logging

from pley.logfile import PruningFileHandler


def _day(n):
    return (datetime.date.today() - datetime.timedelta(days=n)).isoformat()


def test_prunes_old_lines_and_their_tracebacks(tmp_path):
    path = tmp_path / "pley.log"
    path.write_text(
        f"{_day(40)} 10:00:00 ERROR pley: old\n"
        "Traceback (most recent call last):\n"
        "  old frame\n"
        f"{_day(29)} 10:00:00 INFO pley: recent\n"
        "  recent continuation\n"
        f"{_day(0)} 10:00:00 INFO pley: today\n"
    )
    h = PruningFileHandler(str(path), retention_days=30)
    h.setFormatter(logging.Formatter("%(message)s"))
    h.emit(logging.makeLogRecord({"msg": "new", "levelno": logging.INFO}))
    h.close()
    assert path.read_text().splitlines() == [
        f"{_day(29)} 10:00:00 INFO pley: recent",
        "  recent continuation",
        f"{_day(0)} 10:00:00 INFO pley: today",
        "new",
    ]


def test_missing_file_is_fine(tmp_path):
    h = PruningFileHandler(str(tmp_path / "pley.log"), retention_days=30)
    h.close()
