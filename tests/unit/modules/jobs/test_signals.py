"""Ctrl+C and SIGTERM during a job only set a flag; a second Ctrl+C aborts (DAT-10)."""

import os
import signal
import threading

import pytest

from app.modules.jobs.adapters.signals import SignalInterruption


def test_sigterm_sets_the_flag_and_the_old_handler_returns() -> None:
    before = signal.getsignal(signal.SIGTERM)
    with SignalInterruption().watch() as signaled:
        assert not signaled()
        os.kill(os.getpid(), signal.SIGTERM)
        assert signaled()
    assert signal.getsignal(signal.SIGTERM) == before


def test_a_second_ctrl_c_aborts() -> None:
    with pytest.raises(KeyboardInterrupt), SignalInterruption().watch() as signaled:
        os.kill(os.getpid(), signal.SIGINT)
        assert signaled()
        os.kill(os.getpid(), signal.SIGINT)


def test_outside_the_main_thread_no_handler_is_installed() -> None:
    seen: list[bool] = []

    def run() -> None:
        with SignalInterruption().watch() as signaled:
            seen.append(signaled())

    thread = threading.Thread(target=run)
    thread.start()
    thread.join()
    assert seen == [False]
