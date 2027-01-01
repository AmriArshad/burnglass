"""For tests that stop a program."""

import signal


def normal_signals() -> None:
    """For Popen's preexec_fn. A program that was started with an ignored signal keeps ignoring it,
    and bash cannot even trap it. Some containers start with SIGHUP ignored, as `nohup` does."""
    for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(number, signal.SIG_DFL)
