import logging
import threading

import pytest

from cashd_core.log import FileLog


def test_writes_formatted_entries(tmp_path):
    log = FileLog(tmp_path / "x.log")
    log.info("hello %s", "world")
    log.warning("careful")
    text = (tmp_path / "x.log").read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) == 2
    assert lines[0].endswith(":: INFO hello world")
    assert lines[1].endswith(":: WARNING careful")


def test_creates_missing_directories(tmp_path):
    file = tmp_path / "a" / "b" / "x.log"
    FileLog(file).info("created")
    assert file.is_file()


def test_appends_to_existing_file(tmp_path):
    file = tmp_path / "x.log"
    FileLog(file).info("first")
    FileLog(file).info("second")  # another instance, same file
    assert len(file.read_text().splitlines()) == 2


@pytest.mark.parametrize(
    ("method", "level_name"),
    [
        ("debug", "DEBUG"),
        ("info", "INFO"),
        ("warning", "WARNING"),
        ("error", "ERROR"),
    ],
)
def test_level_methods(tmp_path, method, level_name):
    log = FileLog(tmp_path / "x.log")
    getattr(log, method)("msg")
    assert f":: {level_name} msg" in (tmp_path / "x.log").read_text()


def test_minimum_level_is_respected(tmp_path):
    file = tmp_path / "x.log"
    log = FileLog(file, level=logging.WARNING)
    log.debug("no")
    log.info("no")
    assert not file.exists()
    log.warning("yes")
    log.error("yes")
    assert len(file.read_text().splitlines()) == 2


def test_exception_includes_traceback(tmp_path):
    log = FileLog(tmp_path / "x.log")
    try:
        1 / 0
    except ZeroDivisionError:
        log.exception("failed")
    text = (tmp_path / "x.log").read_text()
    assert ":: ERROR failed" in text
    assert "Traceback" in text
    assert "ZeroDivisionError" in text


def test_instances_write_to_their_own_files(tmp_path):
    a, b = FileLog(tmp_path / "a.log"), FileLog(tmp_path / "b.log")
    a.info("only in a")
    b.info("only in b")
    assert "only in a" in (tmp_path / "a.log").read_text()
    assert "only in b" not in (tmp_path / "a.log").read_text()
    assert "only in b" in (tmp_path / "b.log").read_text()


def test_does_not_use_global_logging(tmp_path):
    root_handlers = list(logging.getLogger().handlers)
    FileLog(tmp_path / "x.log").info("msg")
    assert logging.getLogger().handlers == root_handlers
    assert logging.getLogger("cashd_core.log").handlers == []


def test_unwritable_log_never_raises(tmp_path, capsys):
    blocker = tmp_path / "blocker"
    blocker.write_text("i am a file, not a directory")
    FileLog(blocker / "sub" / "x.log").error("cannot be written")  # no exception
    assert "could not write to the log" in capsys.readouterr().err


def test_concurrent_threads_write_whole_lines(tmp_path):
    file = tmp_path / "x.log"
    log = FileLog(file)
    payload = "x" * 300

    def work(n):
        for i in range(100):
            log.info("t%d-%d %s", n, i, payload)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    lines = file.read_text().splitlines()
    assert len(lines) == 800
    assert all(line.endswith(payload) for line in lines)


def test_set_dir_moves_the_log(tmp_path):
    log = FileLog(tmp_path / "old" / "x.log")
    log.info("in old")
    log.set_dir(tmp_path / "new")
    log.info("in new")
    assert "in new" not in (tmp_path / "old" / "x.log").read_text()
    assert "in new" in (tmp_path / "new" / "x.log").read_text()
