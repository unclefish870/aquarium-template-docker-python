"""Ctrl+C and SIGTERM during a job only set a flag; a second Ctrl+C aborts (DAT-10)."""

import os
import signal
import threading

import pytest

from app.modules.jobs.adapters.signals import SignalInterruption


def test_sigterm_sets_the_flag_and_the_old_handler_returns() -> None:
    before = signal.getsignal(signal.SIGTERM)
    with SignalInterruption().watch() as signalled:
        assert not signalled()
        os.kill(os.getpid(), signal.SIGTERM)
        assert signalled()
    assert signal.getsignal(signal.SIGTERM) == before


def test_a_second_ctrl_c_aborts() -> None:
    with pytest.raises(KeyboardInterrupt), SignalInterruption().watch() as signalled:
        os.kill(os.getpid(), signal.SIGINT)
        assert signalled()
        os.kill(os.getpid(), signal.SIGINT)


def test_outside_the_main_thread_no_handler_is_installed() -> None:
    seen: list[bool] = []

    def run() -> None:
        with SignalInterruption().watch() as signalled:
            seen.append(signalled())

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()
    assert seen == [False]
