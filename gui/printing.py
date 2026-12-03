"""Send plain text to the computer's default printer, or save it as a text file.

Printing uses what the operating system already offers: on Windows the text file's "print"
action (Notepad prints it), on macOS and Linux the lp/lpr command. Any failure is raised as
PrintError with a message for the user, so the GUI can suggest saving the receipt instead.
"""
import os
import shutil
import subprocess
import sys
import tempfile


class PrintError(Exception):
    """Printing did not work. str(error) is a message meant for the user."""


def print_text(text, name="receipt"):
    if sys.platform.startswith("win"):
        handle, path = tempfile.mkstemp(prefix=f"{name}_", suffix=".txt")
        with os.fdopen(handle, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text + "\n")
        try:
            os.startfile(path, "print")  # noqa: the file stays for the print spooler; Windows cleans temp
        except OSError as e:
            raise PrintError(f"Windows could not print the receipt ({e.strerror or e}). "
                             "Check that a printer is set up, or use Save as text.") from None
        return
    command = shutil.which("lp") or shutil.which("lpr")
    if command is None:
        raise PrintError("No printer command (lp or lpr) was found on this computer. Use Save as text instead.")
    try:
        done = subprocess.run([command], input=text + "\n", text=True, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PrintError(f"The receipt could not be sent to the printer ({e}). Use Save as text instead.") from None
    if done.returncode != 0:
        reason = (done.stderr or done.stdout).strip().splitlines()
        raise PrintError("The printer refused the receipt" + (f": {reason[0]}" if reason else ".") +
                         " Check the printer, or use Save as text.")


def save_text(path, text):
    """Write text to path. Raises PrintError with a readable message if the file can't be written."""
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError as e:
        raise PrintError(f"The file could not be saved: {e.strerror or e}.") from None
