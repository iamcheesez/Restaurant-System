"""Employees: staff list with their order history; add employees, change passwords, remove employees.
Passwords and hashes are never shown."""
from tkinter import ttk

import restaurant_system as rs
from gui import manage_actions
from gui.formatting import plural
from gui.pages.base import Page
from gui.widgets import Card, Column, DataTable


class EmployeesPage(Page):
    key = "employees"
    title = "Employees"

    def build(self):
        self.add_button = self.header.add_action("Add employee", self.add_employee, style="Primary.TButton")
        card = Card(self.body)
        card.pack(fill="both", expand=True)
        self.table = DataTable(card.body, [
            Column("employee_id", "ID", 60),
            Column("name", "Name", 220, stretch=True),
            Column("username", "Username", 150),
            Column("orders", "Orders taken", 120, anchor="e"),
            Column("receipts", "Receipts issued", 140, anchor="e"),
            Column("note", "", 100),
        ], empty_message="No employees.", on_select=self._selected, height=12)
        # the reason and the buttons are packed at the bottom first, so a short window shrinks the list instead
        self.reason = ttk.Label(card.body, style="SurfaceMuted.TLabel", wraplength=700, justify="left")
        self.reason.pack(side="bottom", anchor="w", pady=(10, 0))
        actions = ttk.Frame(card.body, style="Surface.TFrame")
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        self.change_password = ttk.Button(actions, text="Change password", command=self.change_password_clicked)
        self.change_password.pack(side="left")
        self.remove = ttk.Button(actions, text="Remove employee", style="Danger.TButton",
                                 command=self.remove_clicked)
        self.remove.pack(side="right")
        self.table.pack(fill="both", expand=True)
        self._selected(None)

    def refresh(self):
        employees = self.load(rs.list_employees)
        if employees is None:
            return
        me = self.app.session.employee_id
        rows = [dict(e, note="You" if e["employee_id"] == me else "") for e in employees]
        self.table.set_rows(rows, key="employee_id")
        self.header.set(subtitle=f"{plural(len(rows), 'employee')}. Staff who have handled orders are kept "
                                 "so the order history stays complete.")
        self._selected(self.table.selected())

    def _selected(self, employee):
        if employee is None:
            self.change_password.state(["disabled"])
            self.remove.state(["disabled"])
            self.reason.configure(text="Select an employee to change their password or remove them.")
            return
        self.change_password.state(["!disabled"])
        # Ask the service whether removal is allowed, so the rule lives in one place.
        ok, problem = self.app.call(rs.check_employee_removable, employee["employee_id"],
                                    self.app.session.employee_id, report=False)
        self.remove.state(["!disabled"] if ok else ["disabled"])
        self.reason.configure(text="" if ok else problem.replace("\n", " "))

    # ------------------------------------------------------------ actions

    def add_employee(self):
        employee_id = manage_actions.add_employee(self.app)
        self.refresh()
        if employee_id is not None:
            self.table.select(employee_id)

    def change_password_clicked(self):
        employee = self.table.selected()
        if employee is None:
            return
        manage_actions.change_password(self.app, employee)
        self.refresh()

    def remove_clicked(self):
        employee = self.table.selected()
        if employee is None:
            return
        manage_actions.remove_employee(self.app, employee)
        self.refresh()
