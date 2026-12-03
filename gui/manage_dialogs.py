"""Forms for the Menu and Employees pages: add or edit a dish, add an employee, change a password.

Each form runs exactly one service function when submitted. If the service refuses, its own
message is shown inside the form so the user can correct the input; the form decides no business
rules itself. Password fields are masked, cleared after a failed attempt, and never returned.
"""
import restaurant_system as rs
from gui.dialogs import FormDialog
from gui.formatting import money, plural


class DishDialog(FormDialog):
    """Add a dish (dish=None) or edit one (a row from list_menu). The result is the item id."""

    def __init__(self, app, categories, dish=None):
        self.app, self.dish = app, dish
        if dish is None:
            super().__init__(app, "Add a dish", "Add dish",
                             intro="New dishes are available straight away. Choose an existing category or type "
                                   "a new one.")
        else:
            super().__init__(app, f"Edit {dish['name']}", "Save changes",
                             intro="A new price applies to dishes added from now on. Bills and receipts keep the "
                                   "price at the time of ordering.")
        self.name_entry = self.add_entry("name", "Dish name", initial=dish["name"] if dish else "")
        self.add_combo("category", "Category", categories, initial=dish["category"] if dish else "", editable=True)
        self.add_entry("price", "Price", initial=f"{dish['price']:.2f}" if dish else "")
        if dish is not None and dish["order_count"]:
            self.add_note(f"{dish['name']} is on {plural(dish['order_count'], 'order')}.")

    def submit(self, values):
        price = values["price"].strip()  # passed as typed: the service says if it isn't a valid price
        if self.dish is None:
            ok, result = self.app.call(rs.add_menu_item, values["name"], values["category"], price, report=False)
        else:
            ok, result = self.app.call(rs.update_menu_item, self.dish["item_id"], values["name"], values["category"],
                                       price, report=False)
            result = self.dish["item_id"] if ok else result
        if not ok:
            return result
        self.outcome = result
        return None


class NewEmployeeDialog(FormDialog):
    """Add an employee with a password typed twice. The result is the new employee id."""

    def __init__(self, app):
        self.app = app
        super().__init__(app, "Add an employee", "Add employee",
                         intro="They sign in with this username and password. The password is stored only as a "
                               "hash and is never shown again.")
        self.name_entry = self.add_entry("name", "Full name")
        self.add_entry("username", "Username (no spaces)")
        self.add_entry("password", "Password", show="*")
        self.add_entry("confirm", "Type the password again", show="*")

    def submit(self, values):
        if values["password"] != values["confirm"]:
            return "Passwords do not match."
        ok, result = self.app.call(rs.add_employee, values["name"], values["username"], values["password"],
                                   report=False)
        if not ok:
            return result
        self.outcome = result
        return None


class PasswordDialog(FormDialog):
    """Set a new password for one employee (a row from list_employees). The result is True."""

    def __init__(self, app, employee):
        self.app, self.employee = app, employee
        super().__init__(app, f"Change password for {employee['name']}", "Change password",
                         intro=f"{employee['name']} signs in as '{employee['username']}'. The old password stops "
                               "working as soon as you save.")
        self.password_entry = self.add_entry("password", "New password", show="*")
        self.add_entry("confirm", "Type the new password again", show="*")

    def submit(self, values):
        if values["password"] != values["confirm"]:
            return "Passwords do not match."
        ok, result = self.app.call(rs.change_password, self.employee["employee_id"], values["password"], report=False)
        if not ok:
            return result
        self.outcome = True
        return None


def dish_summary(dish):
    return f"{dish['name']} ({dish['category']}, {money(dish['price'])})"
