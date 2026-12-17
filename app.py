"""
[DECOMPOSITION] This file only checks the database connection and starts the window.
"""
import tkinter as tk
from tkinter import messagebox

from db import DB, DBError


def main():
    try:
        DB.connection()                      # fail early with a clear message if MySQL is not reachable
    except DBError as err:
        root = tk.Tk(); root.withdraw()
        messagebox.showerror(
            "Cannot connect to MySQL",
            "Please check:\n1. MySQL is running\n2. You ran database.sql\n3. config.py has the right "
            f"host, user and password\n\nDetails: {err}")
        return
    from gui import App                      # imported after the check so errors above are friendly
    App().mainloop()


if __name__ == "__main__":
    main()
