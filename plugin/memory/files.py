"""Replacing a file in one step, on every system (piece 15).

Windows refuses to replace or rename a file another process holds open
(PermissionError), and two hooks of one session can run at once; there the
replace is tried again a few times. On Mac and Linux it is plain os.replace.
"""
import os
import time

import system

TRIES = 6
PAUSE_SECONDS = 0.1


def replace_with_retry(source, target):
    """os.replace(source, target); on Windows, up to 5 more tries 100 ms
    apart while another process holds the target."""
    if system.name() != system.WINDOWS:
        os.replace(source, target)
        return
    for attempt in range(TRIES):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == TRIES - 1:
                raise
            time.sleep(PAUSE_SECONDS)
