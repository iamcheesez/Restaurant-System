"""Modal dialogs: messages, confirmations for destructive actions, and a base class for forms.

Every dialog is centered on the main window, closes with Escape and runs its main button with Enter.
"""
import tkinter as tk
from tkinter import ttk

from gui.theme import COLORS


class Dialog(tk.Toplevel):
    def __init__(self, parent, title, width=420):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(background=COLORS["surface"])
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.result = None
        self.title_text = title
        self.buttons = {}
        self._width = width
        self.body = ttk.Frame(self, style="Surface.TFrame", padding=(24, 22, 24, 16))
        self.body.pack(fill="both", expand=True)
        self.button_row = ttk.Frame(self, style="Surface.TFrame", padding=(24, 0, 24, 20))
        self.button_row.pack(fill="x")
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda e: self.cancel())
        self._default = None

    def add_buttons(self, buttons):
        """buttons: list of (text, command, style), left to right. The last one is the default (Enter).
        Returns the buttons in the same order."""
        made = []
        for text, command, style in reversed(buttons):
            button = ttk.Button(self.button_row, text=text, command=command, style=style)
            button.pack(side="right", padx=(8, 0))
            self.buttons[text] = button
            made.insert(0, button)
        self._default = made[-1]
        self.bind("<Return>", lambda e: self._default.invoke())
        return made

    def show(self, focus=None):
        """Show the dialog, wait until it closes, and return its result."""
        parent = self.master.winfo_toplevel()
        self.update_idletasks()
        width = max(self._width, self.winfo_reqwidth())
        height = self.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 3
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass  # the window manager refused the grab; the dialog still works
        (focus or self).focus_set()
        self.wait_window()
        return self.result

    def refit(self):
        """Grow or shrink to fit the content after it changed (for example an error message appeared),
        keeping the dialog where it is, so its buttons never get cut off."""
        self.update_idletasks()
        width = max(self._width, self.winfo_reqwidth())
        self.geometry(f"{width}x{self.winfo_reqheight()}+{self.winfo_x()}+{self.winfo_y()}")

    def close(self, result=None):
        self.result = result
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def cancel(self):
        self.close(None)


class MessageDialog(Dialog):
    def __init__(self, parent, title, message, error=False):
        super().__init__(parent, title)
        self.message_text, self.error = message, error
        ttk.Label(self.body, text=title, style="Section.TLabel").pack(anchor="w")
        ttk.Label(self.body, text=message, style="SurfaceError.TLabel" if error else "Surface.TLabel",
                  wraplength=380, justify="left").pack(anchor="w", pady=(8, 0))
        self.add_buttons([("OK", lambda: self.close(True), "Primary.TButton")])


class ConfirmDialog(Dialog):
    """Ask before an action that changes or removes data. The confirm button names the action
    ('Cancel order'). Subclasses can add choices to self.body and override confirm()."""

    def __init__(self, parent, title, message, confirm_text, danger=True, cancel_text="Go back", width=420):
        super().__init__(parent, title, width=width)
        self.message_text = message
        ttk.Label(self.body, text=title, style="Section.TLabel").pack(anchor="w")
        ttk.Label(self.body, text=message, style="Surface.TLabel", wraplength=max(380, width - 48),
                  justify="left").pack(anchor="w", pady=(8, 0))
        self.cancel_button, self.confirm_button = self.add_buttons([
            (cancel_text, self.cancel, "TButton"),
            (confirm_text, self.confirm, "Danger.TButton" if danger else "Primary.TButton")])

    def confirm(self):
        self.close(True)


class FormDialog(Dialog):
    """Base for forms (add dish, edit dish, add employee, change password).

    Subclasses add fields with add_entry()/add_combo() and implement submit(values). submit runs
    the service call and returns None when it worked (after setting self.outcome to what the dialog
    should return) or an error message, which is shown inside the dialog so the user can fix the
    input. The dialog's result is self.outcome, never the typed values, so passwords never leave it.
    Password fields are cleared after every failed attempt.
    """

    def __init__(self, parent, title, submit_text, intro=None, danger=False, width=440):
        super().__init__(parent, title, width=width)
        ttk.Label(self.body, text=title, style="Section.TLabel").pack(anchor="w")
        if intro:
            ttk.Label(self.body, text=intro, style="SurfaceMuted.TLabel", wraplength=width - 48,
                      justify="left").pack(anchor="w", pady=(4, 0))
        self.fields, self.entries, self.secret = {}, {}, set()
        self.outcome = None
        self.form = ttk.Frame(self.body, style="Surface.TFrame")
        self.form.pack(fill="x", pady=(10, 0))
        self.error = ttk.Label(self.body, style="SurfaceError.TLabel", wraplength=width - 48, justify="left")
        self.error.pack(anchor="w", pady=(10, 0))
        self.cancel_button, self.submit_button = self.add_buttons([
            ("Cancel", self.cancel, "TButton"), (submit_text, self._submit, "Danger.TButton" if danger else "Primary.TButton")])

    def add_entry(self, key, label, show=None, initial=""):
        ttk.Label(self.form, text=label, style="SurfaceSmall.TLabel").pack(anchor="w", pady=(8, 0))
        var = tk.StringVar(value=initial)
        entry = ttk.Entry(self.form, textvariable=var, show=show or "")
        entry.pack(fill="x", pady=(3, 0))
        self.fields[key], self.entries[key] = var, entry
        if show:
            self.secret.add(key)
        return entry

    def add_combo(self, key, label, values, initial=None, editable=False):
        """A drop-down list. editable=True also lets the user type a value that is not in the list."""
        ttk.Label(self.form, text=label, style="SurfaceSmall.TLabel").pack(anchor="w", pady=(8, 0))
        var = tk.StringVar(value=initial if initial is not None else ("" if editable or not values else values[0]))
        combo = ttk.Combobox(self.form, textvariable=var, values=list(values),
                             state="normal" if editable else "readonly")
        combo.pack(fill="x", pady=(3, 0))
        self.fields[key], self.entries[key] = var, combo
        return combo

    def add_note(self, text):
        label = ttk.Label(self.form, text=text, style="SurfaceSmall.TLabel", wraplength=self._width - 48,
                          justify="left")
        label.pack(anchor="w", pady=(6, 0))
        return label

    def values(self):
        return {key: var.get() for key, var in self.fields.items()}

    def submit(self, values):
        self.outcome = True
        return None

    def _submit(self):
        problem = self.submit(self.values())
        if problem:
            self.error.configure(text=problem)
            self.refit()
            for key in self.secret:  # never leave a rejected password sitting in the form
                self.fields[key].set("")
        else:
            self.close(self.outcome)


def show_message(parent, title, message, error=False):
    return MessageDialog(parent, title, message, error).show()


def ask_confirm(parent, title, message, confirm_text, danger=True, cancel_text="Go back"):
    return bool(ConfirmDialog(parent, title, message, confirm_text, danger, cancel_text).show())
