"""Menu, receipt and employee actions used by their pages.

Same pattern as gui/actions.py: ask the service layer whether an action is allowed where it has a
check function, show the dialog, run exactly one service function, report the result in the status
bar. If the service refuses, its own message is shown. The calling page refreshes afterwards either
way, so the screen always matches the database. Each action returns its result, or None when it was
cancelled or refused.
"""
import os
from tkinter import filedialog

import restaurant_system as rs
from gui import dialogs, printing
from gui.formatting import money, receipt_text
from gui.manage_dialogs import DishDialog, NewEmployeeDialog, PasswordDialog

# The file picker; tests replace it so no window waits for a person.
ask_save_path = filedialog.asksaveasfilename


# ---------------------------------------------------------------- menu

def add_dish(app):
    """Returns the new dish's item id."""
    ok, categories = app.call(rs.list_categories, title="Can't add a dish")
    if not ok:
        return None
    dialog = DishDialog(app, categories)
    item_id = dialog.show(focus=dialog.name_entry)
    if item_id is None:
        return None
    values = dialog.values()
    app.status.success(f"Added {values['name'].strip()} to the menu. It is available to order now.")
    return item_id


def edit_dish(app, dish):
    """dish is a row from list_menu. Returns its item id once saved."""
    ok, categories = app.call(rs.list_categories, title="Can't edit this dish")
    if not ok:
        return None
    dialog = DishDialog(app, categories, dish)
    item_id = dialog.show(focus=dialog.name_entry)
    if item_id is None:
        return None
    app.status.success(f"Saved the changes to {dialog.values()['name'].strip()}.")
    return item_id


def set_availability(app, dish, available):
    """Mark a dish available (True) or sold out (False). Returns the new state."""
    ok, _ = app.call(rs.set_menu_availability, dish["item_id"], available, title="Can't change availability")
    if not ok:
        return None
    app.status.success(f"{dish['name']} is available again." if available else
                       f"{dish['name']} is marked sold out. It can't be added to orders until it is available.")
    return available


def delete_dish(app, dish):
    """Delete a dish after confirmation. Returns its name once deleted."""
    if not dialogs.ask_confirm(app, f"Delete {dish['name']}?",
                               f"{dish['name']} ({dish['category']}, {money(dish['price'])}) will be removed from "
                               "the menu. This can't be undone.", "Delete dish", cancel_text="Keep it"):
        return None
    ok, name = app.call(rs.delete_menu_item, dish["item_id"], title=f"Can't delete {dish['name']}")
    if not ok:
        return None
    app.status.success(f"Deleted {name} from the menu.")
    return name


# ---------------------------------------------------------------- receipts

def _receipt(app, receipt_id, title):
    ok, receipt = app.call(rs.get_receipt, receipt_id, title=title)
    return receipt if ok else None


def print_receipt(app, receipt_id):
    """Send a receipt to the default printer. Returns True when it was sent."""
    receipt = _receipt(app, receipt_id, "Can't print this receipt")
    if receipt is None:
        return None
    try:
        printing.print_text(receipt_text(receipt), name=f"receipt_{receipt_id}")
    except printing.PrintError as e:
        app.status.error(str(e))
        dialogs.show_message(app, "Can't print this receipt", str(e), error=True)
        return None
    app.status.success(f"Sent receipt #{receipt_id} to the printer.")
    return True


def save_receipt(app, receipt_id):
    """Save a receipt as a text file the user picks. Returns the file path."""
    receipt = _receipt(app, receipt_id, "Can't save this receipt")
    if receipt is None:
        return None
    path = ask_save_path(parent=app, title=f"Save receipt #{receipt_id}", initialfile=f"receipt_{receipt_id}.txt",
                         defaultextension=".txt", filetypes=[("Text files", "*.txt"), ("All files", "*.*")])
    if not path:
        return None
    try:
        printing.save_text(path, receipt_text(receipt))
    except printing.PrintError as e:
        app.status.error(str(e))
        dialogs.show_message(app, "Can't save this receipt", str(e), error=True)
        return None
    app.status.success(f"Saved receipt #{receipt_id} as {os.path.basename(path)}.")
    return path


# ---------------------------------------------------------------- employees

def add_employee(app):
    """Returns the new employee id."""
    dialog = NewEmployeeDialog(app)
    employee_id = dialog.show(focus=dialog.name_entry)
    if employee_id is None:
        return None
    values = dialog.values()
    app.status.success(f"Added employee #{employee_id} ({values['name'].strip()}). "
                       f"They sign in as '{values['username'].strip()}'.")
    return employee_id


def change_password(app, employee):
    """employee is a row from list_employees. Returns True once changed."""
    ok, _ = app.call(rs.get_employee, employee["employee_id"], title="Can't change the password")
    if not ok:
        return None
    dialog = PasswordDialog(app, employee)
    if not dialog.show(focus=dialog.password_entry):
        return None
    app.status.success(f"Changed the password for {employee['name']}.")
    return True


def remove_employee(app, employee):
    """Remove an employee after confirmation. Returns their name once removed."""
    me = app.session.employee_id
    ok, name = app.call(rs.check_employee_removable, employee["employee_id"], me, title="Can't remove this employee")
    if not ok:
        return None
    if not dialogs.ask_confirm(app, f"Remove {name}?",
                               f"Employee #{employee['employee_id']} ({name}) will no longer be able to sign in. "
                               "This can't be undone.", "Remove employee", cancel_text="Keep them"):
        return None
    ok, name = app.call(rs.remove_employee, employee["employee_id"], me, title="Can't remove this employee")
    if not ok:
        return None
    app.status.success(f"Removed employee #{employee['employee_id']} ({name}).")
    return name
