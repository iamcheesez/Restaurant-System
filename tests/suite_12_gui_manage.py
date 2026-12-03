"""Phase 4B GUI integration tests: Menu, Receipts and Employees, driven through the real pages and dialogs.

Same approach as suite 11: each dialog is handed to a "driver" that fills in its real fields and
clicks its real buttons, some drivers change the database from a second connection while a dialog
is open (the way another terminal could), and the database is checked for consistency after every
kind of operation. Printing and the save-file picker are replaced by recorders, so no printer or
window is needed. Needs Tkinter and a display; otherwise SKIPPED.
"""
import os, shutil, sqlite3, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the project folder
WORK_ROOT = os.environ.get("RESTAURANT_TEST_WORK", os.path.join(ROOT, "tests", "_work"))
sys.path.insert(0, ROOT)
try:
    import tkinter as tk
    tk.Tk().destroy()
except Exception as e:
    print(f"SKIPPED: the GUI cannot open here ({type(e).__name__}: {str(e).splitlines()[0][:80]})")
    sys.exit(0)

import restaurant_system as rs  # noqa: E402
import seed_database  # noqa: E402
import gui.app as app_module  # noqa: E402
from gui import dialogs, manage_actions, printing  # noqa: E402
from gui.formatting import receipt_text  # noqa: E402

WORK = os.path.join(WORK_ROOT, "gui_manage")
shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
DB = os.path.join(WORK, "restaurant.db")
seed_database.seed(DB)
app_module.ERROR_LOG = os.path.join(WORK, "gui_error.log")

results, LOG, PLAN, callback_errors, background_errors = [], [], [], [], []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def driven_show(dialog, focus=None):
    """Replaces Dialog.show: log the dialog, let the planned driver click it, close anything left open."""
    dialog.update_idletasks()
    LOG.append({"kind": type(dialog).__name__, "title": dialog.title_text,
                "message": getattr(dialog, "message_text", ""), "error": getattr(dialog, "error", False)})
    if PLAN and PLAN[0][0] == type(dialog).__name__:
        PLAN.pop(0)[1](dialog)
    if dialog.winfo_exists():
        dialog.cancel()
    return dialog.result


dialogs.Dialog.show = driven_show


def plan(kind, driver):
    PLAN.append((kind, driver))


def errors_since(n):
    return [e["message"] for e in LOG[n:] if e["kind"] == "MessageDialog" and e["error"]]


def kinds_since(n):
    return [e["kind"] for e in LOG[n:]]


confirm = lambda d: d.confirm_button.invoke()
decline = lambda d: d.cancel_button.invoke()


def fill(**values):
    """A form driver: type the values into the form's real fields and press its submit button.
    Records the error shown in the form, what is left in its fields (None once it closed) and its result."""
    def driver(d):
        for key, value in values.items():
            d.fields[key].set(value)
        d.submit_button.invoke()
        FORM_ERRORS.append(d.error.cget("text") if d.winfo_exists() else "")
        FORM_LEFT.append({k: v.get() for k, v in d.fields.items()} if d.winfo_exists() else None)
        FORM_RESULTS.append(d.result)
    return driver


FORM_ERRORS, FORM_LEFT, FORM_RESULTS = [], [], []


def other(fn, *args, **kwargs):
    """Change the database from a second connection, like another terminal would."""
    con = rs.connect(DB)
    try:
        return fn(con, *args, **kwargs)
    finally:
        con.close()


def q(sql, *args):
    con = sqlite3.connect(DB)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def dump():
    con = sqlite3.connect(DB)
    try:
        return list(con.iterdump())
    finally:
        con.close()


def consistent():
    """The rules every operation must keep (same as suite 11). Returns a list of problems."""
    one = lambda sql: q(sql)[0][0]
    problems = []
    if q("PRAGMA foreign_key_check"):
        problems.append("foreign keys")
    if one("SELECT COUNT(*) FROM Tables t WHERE (t.status = 'occupied') != "
           "EXISTS (SELECT 1 FROM Orders o WHERE o.table_id = t.table_id AND o.status = 'open')"):
        problems.append("table status does not match open orders")
    if one("SELECT COUNT(*) FROM Orders o WHERE (o.status = 'paid') != ((SELECT COUNT(*) FROM Receipt r "
           "WHERE r.order_id = o.order_id) = 1)"):
        problems.append("paid orders need exactly one receipt, open orders none")
    if one("SELECT COUNT(*) FROM Receipt r JOIN Orders o ON o.order_id = r.order_id WHERE r.table_id != o.table_id "
           "OR ABS(r.amount - (SELECT SUM(quantity * price_at_order) FROM OrderItems WHERE order_id = r.order_id)) > 0.001"):
        problems.append("receipt table or amount wrong")
    if q("SELECT receipt_id, item_id FROM ReceiptItems ORDER BY 1, 2") != q(
            "SELECT r.receipt_id, oi.item_id FROM Receipt r JOIN OrderItems oi ON oi.order_id = r.order_id ORDER BY 1, 2"):
        problems.append("receipt items differ from order items")
    if one("SELECT COUNT(*) FROM OrderItems oi LEFT JOIN MenuItems m ON m.item_id = oi.item_id WHERE m.item_id IS NULL"):
        problems.append("an order line points to a deleted dish")
    return problems


def check_db(label):
    problems = consistent()
    check(f"{label}: database consistent", not problems, problems)


def settle():
    for _ in range(3):
        app.update_idletasks()
        app.update()


def disabled(button):
    return button.instate(["disabled"])


def dish(name):
    rows = q("SELECT item_id, name, category, price, available FROM MenuItems WHERE name = ?", name)
    return rows[0] if rows else None


def history():
    """Every order line and receipt line, which no menu or employee change may alter."""
    return (q("SELECT order_id, item_id, quantity, price_at_order FROM OrderItems ORDER BY 1, 2"),
            q("SELECT * FROM Receipt ORDER BY 1"), q("SELECT * FROM ReceiptItems ORDER BY 1, 2"),
            q("SELECT order_id, table_id, employee_id, order_time, status FROM Orders ORDER BY 1"))


def can_sign_in(username, password):
    try:
        other(rs.authenticate, username, password)
        return True
    except rs.RestaurantError:
        return False


# ================================================================== start, sign in
app = app_module.RestaurantApp(DB)
app.report_callback_exception = lambda *a: callback_errors.append(a)
app.tk.createcommand("bgerror", lambda *m: background_errors.append(m))
app.login_view.username.set("admin")
app.login_view.password.set("1234")
app.login_view.submit()
settle()
check("signed in", app.session is not None and app.session.employee_id == 1)
HISTORY = history()

# ================================================================== M. menu
app.show_page("menu")
settle()
mp = app.shell.current
check("M with nothing selected, Edit, availability and Delete are disabled",
      all(disabled(b) for b in (mp.edit, mp.availability, mp.delete)))

# --- add
n = len(LOG)
plan("DishDialog", fill(name="Mango Salad", category="Starter", price="65"))
mp.add_button.invoke()
settle()
new = dish("Mango Salad")
check("M add dish: Mango Salad (Starter, 65.00) is on the menu and available",
      new is not None and new[2:] == ("Starter", 65.0, 1), new)
MANGO = new[0] if new else None
check("M add dish: the form closed without an error", FORM_ERRORS[-1] == "" and FORM_LEFT[-1] is None, FORM_ERRORS[-1])
check("M add dish: the new dish is listed and selected", mp.table.selected() and mp.table.selected()["item_id"] == MANGO)
check("M add dish: status message", app.status.kind == "success" and "Added Mango Salad" in app.status.text,
      app.status.text)

plan("DishDialog", fill(name="Prawn Crackers", category="Snack", price="40.50"))
manage_actions.add_dish(app)
mp.refresh()
check("M add dish in a new category typed into the box", dish("Prawn Crackers") is not None
      and dish("Prawn Crackers")[2:] == ("Snack", 40.5, 1) and "Snack" in other(rs.list_categories))
CRACKERS = dish("Prawn Crackers")[0]

before = dump()
for values, expected in (
        (dict(name="", category="Starter", price="50"), "Name and category are required."),
        (dict(name="Soup X", category="", price="50"), "Name and category are required."),
        (dict(name="Soup X", category="Soup", price="abc"), "Price must be a number."),
        (dict(name="Soup X", category="Soup", price=""), "Price must be a number."),
        (dict(name="Soup X", category="Soup", price="-5"), "Price cannot be negative."),
        (dict(name="Soup X", category="Soup", price="nan"), "Price must be a number.")):
    plan("DishDialog", fill(**values))
    manage_actions.add_dish(app)
    check(f"M add dish refused with the service's message, form stays open: {values} -> {expected}",
          FORM_ERRORS[-1] == expected and FORM_LEFT[-1] is not None, FORM_ERRORS[-1])
check("M refused adds changed nothing", dump() == before)
n = len(LOG)
plan("DishDialog", lambda d: d.cancel_button.invoke())
check("M cancelling the add form adds nothing", manage_actions.add_dish(app) is None and dump() == before)
check_db("M after adding")

# --- edit
mp.refresh()
settle()
pad = dish("Pad Thai")
old_lines = q("SELECT order_id, quantity, price_at_order FROM OrderItems WHERE item_id = ?", pad[0])
mp.table.select(pad[0])
settle()
check("M selecting a dish enables Edit, Mark sold out and Delete",
      not any(disabled(b) for b in (mp.edit, mp.availability, mp.delete)) and mp.availability.cget("text") == "Mark sold out")
plan("DishDialog", lambda d: (FORM_LEFT.append(d.values()), fill(price="85")(d)))
mp.edit.invoke()
settle()
check("M edit form starts with the dish's current values",
      FORM_LEFT[-2] == {"name": "Pad Thai", "category": "Main", "price": "80.00"}, FORM_LEFT[-2])
check("M edit price of Pad Thai: 80.00 -> 85.00", dish("Pad Thai")[3] == 85.0)
check("M ... order lines keep their price at order", q("SELECT order_id, quantity, price_at_order FROM OrderItems "
                                                       "WHERE item_id = ?", pad[0]) == old_lines)
check("M ... the page shows the new price with the dish still selected",
      mp.table.selected() and mp.table.selected()["item_id"] == pad[0] and mp.table.selected()["price"] == 85.0)
check("M ... status message", app.status.kind == "success" and "Pad Thai" in app.status.text, app.status.text)

before = dump()
plan("DishDialog", fill(name="Pad Thai Special"))
mp.edit.invoke()
settle()
check("M renaming a dish that is on orders is refused with the service's message",
      FORM_ERRORS[-1].startswith("Pad Thai cannot be renamed: it is on") and FORM_LEFT[-1] is not None, FORM_ERRORS[-1])
check("M ... nothing changed", dump() == before)
plan("DishDialog", fill(price="1e999"))
mp.edit.invoke()
check("M an infinite price is refused", FORM_ERRORS[-1] == "Price must be a number." and dump() == before,
      FORM_ERRORS[-1])

mp.table.select(MANGO)
settle()
plan("DishDialog", fill(name="Green Mango Salad", category="Salad", price="70"))
mp.edit.invoke()
settle()
check("M renaming a dish that was never ordered works (name, category and price)",
      dish("Green Mango Salad") is not None and dish("Green Mango Salad")[2:] == ("Salad", 70.0, 1))

mp.table.select(CRACKERS)
settle()


def deleted_meanwhile(d):
    other(rs.delete_menu_item, CRACKERS)
    fill(price="45")(d)


before_rows = q("SELECT COUNT(*) FROM MenuItems")
plan("DishDialog", deleted_meanwhile)
mp.edit.invoke()
settle()
check("M editing a dish another terminal just deleted: the service's 'Item not found.' is shown",
      FORM_ERRORS[-1] == "Item not found.", FORM_ERRORS[-1])
check("M ... the page drops the deleted dish after refreshing", str(CRACKERS) not in mp.table.rows)
check_db("M after editing")

# --- availability
mp.refresh()
settle()
mp.table.select(pad[0])
settle()
mp.availability.invoke()
settle()
check("M mark Pad Thai sold out", dish("Pad Thai")[4] == 0)
check("M ... the button now offers Mark available, status message says sold out",
      mp.availability.cget("text") == "Mark available" and "sold out" in app.status.text, app.status.text)
check("M ... a sold-out dish can no longer be ordered (service)",
      not any(d["item_id"] == pad[0] for d in other(rs.list_menu)))
try:
    other(rs.add_order_item, 27, pad[0], 1)
    refused = False
except rs.RestaurantError:
    refused = True
check("M ... and add_order_item refuses it", refused)
mp.show_sold_out.state(["!selected"])
mp.refresh()
settle()
check("M hiding sold-out dishes hides Pad Thai", str(pad[0]) not in mp.table.rows)
mp.show_sold_out.state(["selected"])
mp.refresh()
mp.table.select(pad[0])
settle()
mp.availability.invoke()
settle()
check("M mark Pad Thai available again", dish("Pad Thai")[4] == 1 and mp.availability.cget("text") == "Mark sold out")

mp.show_sold_out.state(["!selected"])
mp.refresh()
mp.table.select(pad[0])
settle()
mp.availability.invoke()  # sold out while sold-out dishes are hidden: the page shows it anyway, still selected
settle()
check("M marking sold out while sold-out dishes are hidden keeps the dish visible and selected",
      dish("Pad Thai")[4] == 0 and mp.table.selected() and mp.table.selected()["item_id"] == pad[0]
      and mp.show_sold_out.instate(["selected"]))
mp.availability.invoke()
settle()
check_db("M after availability changes")

# --- delete
mp.table.select(dish("Green Mango Salad")[0])
settle()
before = dump()
n = len(LOG)
plan("ConfirmDialog", decline)
mp.delete.invoke()
settle()
check("M delete asks for confirmation; declining keeps the dish",
      kinds_since(n) == ["ConfirmDialog"] and dump() == before and LOG[n]["title"] == "Delete Green Mango Salad?")
plan("ConfirmDialog", confirm)
mp.delete.invoke()
settle()
check("M delete a dish that was never ordered", dish("Green Mango Salad") is None)
check("M ... the page refreshed and the status says so", str(MANGO) not in mp.table.rows
      and app.status.kind == "success" and "Deleted Green Mango Salad" in app.status.text, app.status.text)

mp.table.select(pad[0])
settle()
before = dump()
n = len(LOG)
plan("ConfirmDialog", confirm)
mp.delete.invoke()
settle()
check("M deleting a dish that is on orders is refused with the service's message",
      len(errors_since(n)) == 1 and errors_since(n)[0].startswith("Pad Thai cannot be deleted: it is on"),
      errors_since(n))
check("M ... nothing changed", dump() == before)

new_id = other(rs.add_menu_item, "Late Dish", "Main", 50)
mp.refresh()
mp.table.select(new_id)
settle()


def ordered_meanwhile(d):
    other(rs.add_order_item, 27, new_id, 1)  # another terminal orders the dish while the question is open
    d.confirm_button.invoke()


n = len(LOG)
plan("ConfirmDialog", ordered_meanwhile)
mp.delete.invoke()
settle()
check("M a dish ordered while the delete question was open is kept (service refuses)",
      dish("Late Dish") is not None and len(errors_since(n)) == 1 and "cannot be deleted" in errors_since(n)[0],
      errors_since(n))
other(rs.remove_order_item, 27, new_id)
check_db("M after deleting")
check("M menu changes left order and receipt history untouched", history() == HISTORY)

# ================================================================== R. receipts
app.show_page("receipts")
settle()
rp = app.shell.current
check("R with no receipt selected, Print and Save are disabled", disabled(rp.print_button) and disabled(rp.save_button))
RID = max(int(k) for k in rp.table.rows)
rp.table.select(RID)
settle()
receipt = other(rs.get_receipt, RID)
check("R selecting a receipt enables Print and Save and previews it",
      not disabled(rp.print_button) and not disabled(rp.save_button)
      and rp.paper.get("1.0", "end-1c") == receipt_text(receipt))
before = dump()

printed = []
real_print = printing.print_text
printing.print_text = lambda text, name="receipt": printed.append((text, name))
rp.print_button.invoke()
settle()
check("R print sends the receipt text to the printer", printed == [(receipt_text(receipt), f"receipt_{RID}")],
      printed[:1])
check("R ... status message", app.status.kind == "success" and f"receipt #{RID}" in app.status.text, app.status.text)


def no_printer(text, name="receipt"):
    raise printing.PrintError("No printer command (lp or lpr) was found on this computer. Use Save as text instead.")


printing.print_text = no_printer
n = len(LOG)
rp.print_button.invoke()
settle()
check("R a printing problem is shown as a readable message", errors_since(n) ==
      ["No printer command (lp or lpr) was found on this computer. Use Save as text instead."], errors_since(n))
printing.print_text = real_print
saved_path = os.environ.get("PATH", "")
os.environ["PATH"] = os.path.join(WORK, "empty-bin")
try:
    real_print("x")
    real_error = None
except printing.PrintError as e:
    real_error = str(e)
finally:
    os.environ["PATH"] = saved_path
check("R the real printing helper reports a missing printer command instead of crashing",
      real_error is not None and "Save as text" in real_error, real_error)

target = os.path.join(WORK, "saved", f"receipt_{RID}.txt")
os.makedirs(os.path.dirname(target))
asked = []
manage_actions.ask_save_path = lambda **kw: (asked.append(kw), target)[1]
rp.save_button.invoke()
settle()
check("R save as text writes the receipt exactly as previewed",
      os.path.exists(target) and open(target, encoding="utf-8").read() == receipt_text(receipt) + "\n")
check("R ... the file picker suggests receipt_<n>.txt", asked and asked[-1]["initialfile"] == f"receipt_{RID}.txt")
check("R ... status message", app.status.kind == "success" and f"receipt_{RID}.txt" in app.status.text, app.status.text)
manage_actions.ask_save_path = lambda **kw: ""
check("R cancelling the file picker saves nothing", manage_actions.save_receipt(app, RID) is None)
manage_actions.ask_save_path = lambda **kw: os.path.join(WORK, "no-such-folder", "r.txt")
n = len(LOG)
rp.save_button.invoke()
settle()
check("R a file that can't be written gives a readable message", len(errors_since(n)) == 1
      and errors_since(n)[0].startswith("The file could not be saved"), errors_since(n))
n = len(LOG)
check("R a receipt that doesn't exist: the service's message", manage_actions.save_receipt(app, 99999) is None
      and errors_since(n) == ["Receipt not found."], errors_since(n))
check("R printing and saving receipts changed nothing in the database", dump() == before)

# ================================================================== E. employees
app.show_page("employees")
settle()
ep = app.shell.current
check("E with nothing selected, Change password and Remove are disabled",
      disabled(ep.change_password) and disabled(ep.remove))

n = len(LOG)
plan("NewEmployeeDialog", fill(name="Ploy Rattana", username="ploy", password="ploy-pass", confirm="ploy-pass"))
ep.add_button.invoke()
settle()
row = q("SELECT employee_id, name, username, password FROM Employees WHERE username = 'ploy'")
check("E add employee: stored with the password as a hash, never the password itself",
      len(row) == 1 and row[0][1] == "Ploy Rattana" and row[0][3] == rs.hash_password("ploy-pass")
      and row[0][3] != "ploy-pass", row)
PLOY = row[0][0] if row else None
check("E ... they can sign in", can_sign_in("ploy", "ploy-pass"))
check("E ... the form returns only the new employee id, never the typed password", FORM_RESULTS[-1] == PLOY,
      FORM_RESULTS[-1])
check("E ... listed and selected, status message", ep.table.selected() and ep.table.selected()["employee_id"] == PLOY
      and app.status.kind == "success" and "Ploy Rattana" in app.status.text, app.status.text)
hashes = [r[0] for r in q("SELECT password FROM Employees")]
cells = " ".join(" ".join(map(str, ep.table.tree.item(i, "values"))) for i in ep.table.tree.get_children())
check("E no password or hash appears in the employee list", not any(h in cells for h in hashes)
      and "ploy-pass" not in cells)

before = dump()
for values, expected in (
        (dict(name="Test", username="test1", password="a", confirm="b"), "Passwords do not match."),
        (dict(name="Test", username="admin", password="a", confirm="a"), "Username 'admin' is already taken."),
        (dict(name="Test", username="two words", password="a", confirm="a"), "Username cannot contain spaces."),
        (dict(name="", username="test1", password="a", confirm="a"), "Name and username are required."),
        (dict(name="Test", username="test1", password="", confirm=""), "Password is required.")):
    plan("NewEmployeeDialog", fill(**values))
    ep.add_employee()
    check(f"E add employee refused: {expected}", FORM_ERRORS[-1] == expected and FORM_LEFT[-1] is not None
          and FORM_LEFT[-1]["password"] == "" and FORM_LEFT[-1]["confirm"] == "", (FORM_ERRORS[-1], FORM_LEFT[-1]))
check("E ... refused adds changed nothing (and the password fields were cleared each time)", dump() == before)


def masked(d):
    MASKS.append({k: d.entries[k].cget("show") for k in d.entries})
    d.cancel_button.invoke()


MASKS = []
plan("NewEmployeeDialog", masked)
check("E cancelling the add form returns nothing", ep.add_employee() is None and dump() == before)

# --- change password
ep.table.select(PLOY)
settle()
check("E selecting an employee enables Change password", not disabled(ep.change_password))
plan("PasswordDialog", masked)
ep.change_password.invoke()
check("E password fields are masked in both forms", MASKS == [
    {"name": "", "username": "", "password": "*", "confirm": "*"}, {"password": "*", "confirm": "*"}], MASKS)
for values, expected in ((dict(password="new1", confirm="new2"), "Passwords do not match."),
                         (dict(password="", confirm=""), "Password is required.")):
    plan("PasswordDialog", fill(**values))
    ep.change_password.invoke()
    settle()
    check(f"E change password refused: {expected}", FORM_ERRORS[-1] == expected, FORM_ERRORS[-1])
check("E ... the old password still works", can_sign_in("ploy", "ploy-pass") and dump() == before)
plan("PasswordDialog", fill(password="fresh-pass", confirm="fresh-pass"))
ep.change_password.invoke()
settle()
check("E change password: the new one works, the old one doesn't",
      can_sign_in("ploy", "fresh-pass") and not can_sign_in("ploy", "ploy-pass"))
check("E ... only that employee's password changed", q("SELECT employee_id, password FROM Employees WHERE employee_id != ?",
                                                       PLOY) == [r for r in q("SELECT employee_id, password FROM Employees")
                                                                 if r[0] != PLOY]
      and can_sign_in("admin", "1234") and can_sign_in("nok", "nok123"))
check("E ... status message", app.status.kind == "success" and "Ploy Rattana" in app.status.text, app.status.text)

other(rs.add_employee, "Gone Soon", "gone", "x")
gone = q("SELECT employee_id FROM Employees WHERE username = 'gone'")[0][0]
ep.refresh()
ep.table.select(gone)
settle()
other(rs.remove_employee, gone, 1)
n = len(LOG)
ep.change_password.invoke()
settle()
check("E change password for someone another terminal removed: the service's message",
      errors_since(n) == ["Employee not found."] and str(gone) not in ep.table.rows, errors_since(n))

# --- remove
ep.table.select(1)
settle()
check("E you can't remove yourself: Remove disabled with the service's reason",
      disabled(ep.remove) and "yourself" in ep.reason.cget("text"))
me = other(rs.list_employees)[0]
n = len(LOG)
check("E ... and the action itself is refused by the service if called anyway",
      manage_actions.remove_employee(app, me) is None and errors_since(n) == ["You cannot remove yourself while you are logged in."]
      and kinds_since(n) == ["MessageDialog"], errors_since(n))
nok = [e for e in other(rs.list_employees) if e["username"] == "nok"][0]
n = len(LOG)
check("E someone with order history is refused with the service's message, without asking first",
      manage_actions.remove_employee(app, nok) is None and kinds_since(n) == ["MessageDialog"]
      and "cannot be removed" in errors_since(n)[0], errors_since(n))

ep.refresh()
ep.table.select(PLOY)
settle()
before = dump()
n = len(LOG)
plan("ConfirmDialog", decline)
ep.remove.invoke()
settle()
check("E remove asks for confirmation; declining keeps them",
      kinds_since(n) == ["ConfirmDialog"] and LOG[n]["title"] == "Remove Ploy Rattana?" and dump() == before)
plan("ConfirmDialog", confirm)
ep.remove.invoke()
settle()
check("E remove an employee without history", not q("SELECT 1 FROM Employees WHERE employee_id = ?", PLOY))
check("E ... they can no longer sign in", not can_sign_in("ploy", "fresh-pass"))
check("E ... the page refreshed and the status says so", str(PLOY) not in ep.table.rows and app.status.kind == "success"
      and "Ploy Rattana" in app.status.text, app.status.text)

mali = q("SELECT employee_id FROM Employees WHERE username = 'mali'")[0][0]
ep.table.select(mali)
settle()


def mali_takes_an_order(d):
    free = q("SELECT MIN(table_id) FROM Tables WHERE status = 'free'")[0][0]
    other(rs.open_order, mali, free)  # another terminal: Mali seats a free table while the question is open
    d.confirm_button.invoke()


n = len(LOG)
plan("ConfirmDialog", mali_takes_an_order)
ep.remove.invoke()
settle()
check("E someone who took an order while the remove question was open is kept (service refuses)",
      q("SELECT 1 FROM Employees WHERE employee_id = ?", mali) and len(errors_since(n)) == 1
      and "cannot be removed" in errors_since(n)[0], errors_since(n))
check("E ... and the page now explains why Remove is disabled", disabled(ep.remove)
      and "cannot be removed" in ep.reason.cget("text"))
check_db("E after employee changes")

# ================================================================== Z. the end
shown_errors = [e["message"] for e in LOG if e["kind"] == "MessageDialog" and e["error"]]
check(f"Z all {len(shown_errors)} error dialogs show a readable message, never a traceback",
      shown_errors and not any("Traceback" in m or "File \"" in m for m in shown_errors))
time.sleep(0.3)
settle()
check("Z no unexpected errors in event handlers and no Tcl background errors",
      not callback_errors and not background_errors, (callback_errors[:1], background_errors[:1]))
check("Z no gui_error.log written", not os.path.exists(app_module.ERROR_LOG))
check("Z every planned dialog was used", not PLAN, PLAN)
check_db("Z at the end")
app.close()

print(f"\n{sum(ok for _, ok in results)}/{len(results)} checks passed")
