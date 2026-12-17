"""
gui.py - ALL SCREENS (Tkinter desktop app, light charcoal theme).

"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from geopy.exc import GeocoderNotFound, GeocoderServiceError
from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import Nominatim
import tkintermapview
import utils
from utils import TaxiError
from db import DBError
from models import User, Customer, Driver

# ------------------------------------------------------------------ theme
BLACK, WHITE, GREY, MID, LINE, ERR = "#343a40", "#ffffff", "#f4f6f8", "#737b84", "#e1e5e9", "#c62828"
BUTTON, BUTTON_HOVER, ACTIVE = "#5f6872", "#505963", "#e7eaed"
FONT = "Helvetica"
_location_geocoder = Nominatim(user_agent="TaxiGo/1.0", timeout=5)
_reverse_geocode = RateLimiter(_location_geocoder.reverse, min_delay_seconds=1.1,
                               max_retries=0, swallow_exceptions=False)
_location_lookup_executor = ThreadPoolExecutor(max_workers=1)


# ================================================================ small widgets
class FlatButton(tk.Label):
    """A label that behaves like a button. (Plain tk.Button ignores colours on macOS.)"""
    def __init__(self, parent, text, command, dark=True, **kw):
        normal, hover = (BUTTON, BUTTON_HOVER) if dark else (WHITE, GREY)
        super().__init__(parent, text=text, bg=normal, fg=WHITE if dark else BLACK,
                         font=(FONT, 10, "bold"), padx=18, pady=10, cursor="hand2",
                         highlightthickness=1, highlightbackground=BUTTON if dark else LINE, **kw)
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self.config(bg=hover))
        self.bind("<Leave>", lambda e: self.config(bg=normal))


class Form(tk.Frame):
    """Generic form.  fields = [(label, validator, kind)]  kind = 'text' | 'password' | 'file'.
    On submit every validator runs; wrong fields get a red border + message UNDER the field
    (like the 'Welcome back' reference image). Only if all pass, on_submit(*values) is called.
    """
    def __init__(self, parent, fields, submit_text, on_submit, columns=1, bg=WHITE, extra=None, col_width=0):
        super().__init__(parent, bg=bg)
        self.fields, self.on_submit, self.bg = fields, on_submit, bg
        self.vars, self.entries, self.err_labels = [], [], []
        for c in range(columns):
            self.grid_columnconfigure(c, weight=1, uniform="col", minsize=col_width)
        for i, (label, _validator, kind) in enumerate(fields):
            r, c = divmod(i, columns)
            cell = tk.Frame(self, bg=bg)
            cell.grid(row=r, column=c, sticky="ew", padx=8)
            tk.Label(cell, text=label, bg=bg, fg=BLACK, font=(FONT, 10), anchor="w").pack(fill="x", pady=(5, 2))
            line = tk.Frame(cell, bg=bg)
            line.pack(fill="x")
            var = tk.StringVar()
            entry = tk.Entry(line, textvariable=var, show="•" if kind == "password" else "", relief="flat",
                             bg=GREY, fg=BLACK, insertbackground=BLACK, font=(FONT, 11),
                             highlightthickness=1, highlightbackground=LINE, highlightcolor=BLACK)
            entry.pack(side="left", fill="x", expand=True, ipady=6)
            if kind == "password":                      # show / hide password toggle
                toggle = tk.Label(line, text="Show", bg=bg, fg=MID, cursor="hand2", font=(FONT, 9))
                toggle.pack(side="left", padx=6)
                toggle.bind("<Button-1>", lambda e, en=entry, t=toggle: self._toggle(en, t))
            if kind == "file":                          # image upload (licence / number plate)
                FlatButton(line, "Browse", lambda v=var: v.set(filedialog.askopenfilename(
                    filetypes=[("Images", "*.png *.jpg *.jpeg *.gif"), ("All files", "*.*")]) or v.get()),
                    dark=False).pack(side="left", padx=(6, 0))
            err = tk.Label(cell, text="", bg=bg, fg=ERR, font=(FONT, 8), anchor="w")
            err.pack(fill="x")
            self.vars.append(var); self.entries.append(entry); self.err_labels.append(err)
        rows = (len(fields) + columns - 1) // columns
        if extra:                                        # extra widgets (e.g. Remember me checkbox)
            holder = tk.Frame(self, bg=bg)
            holder.grid(row=rows, column=0, columnspan=columns, sticky="ew", padx=8, pady=(4, 0))
            extra(holder)
            rows += 1
        FlatButton(self, submit_text, self.submit).grid(row=rows, column=0, columnspan=columns,
                                                       sticky="ew", padx=8, pady=(8, 2))
        self.form_error = tk.Label(self, text="", bg=bg, fg=ERR, font=(FONT, 10), wraplength=420)
        self.form_error.grid(row=rows + 1, column=0, columnspan=columns, pady=(2, 0))
        for entry in self.entries:                       # pressing Enter submits the form
            entry.bind("<Return>", lambda e: self.submit())
        if self.entries:
            self.entries[0].focus_set()

    @staticmethod
    def _toggle(entry, label):
        hidden = entry.cget("show") == "•"
        entry.config(show="" if hidden else "•")
        label.config(text="Hide" if hidden else "Show")

    def fill(self, values):
        for var, value in zip(self.vars, values):
            var.set(value)

    def submit(self):
        values, ok = [], True
        for (label, validator, kind), var, entry, err in zip(self.fields, self.vars, self.entries, self.err_labels):
            try:
                values.append(validator(var.get()))
                err.config(text=""); entry.config(highlightbackground=LINE)
            except TaxiError as e:
                err.config(text=str(e)); entry.config(highlightbackground=ERR); ok = False
        self.form_error.config(text="")
        if not ok:
            return
        try:
            self.on_submit(*values)
        except TaxiError as e:
            self.form_error.config(text=str(e))
        except DBError as e:
            self.form_error.config(text=f"Database error: {e}")


class Dialog(tk.Toplevel):
    """Small pop-up window used for details / update / assign driver."""
    def __init__(self, parent, title):
        super().__init__(parent, bg=WHITE, padx=26, pady=20)
        self.title(title)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.geometry(f"+{parent.winfo_rootx() + 160}+{parent.winfo_rooty() + 60}")
        tk.Label(self, text=title, font=(FONT, 15, "bold"), bg=WHITE).pack(anchor="w", pady=(0, 6))
        self.grab_set()


# ================================================================ illustrations
def draw_taxi(canvas):
    """Draw a taxi and skyline in the light app palette."""
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    s = min(w, h) / 520
    ox, oy = (w - 520 * s) / 2, (h - 520 * s) / 2 - 20 * s
    X = lambda x: ox + x * s
    Y = lambda y: oy + y * s
    R = lambda a, b, c, d, **k: canvas.create_rectangle(X(a), Y(b), X(c), Y(d), **k)
    P = lambda pts, **k: canvas.create_polygon([X(v) if i % 2 == 0 else Y(v) for i, v in enumerate(pts)], **k)
    O = lambda cx, cy, r, **k: canvas.create_oval(X(cx - r), Y(cy - r), X(cx + r), Y(cy + r), **k)
    for x1, y1, x2 in [(40, 230, 110), (120, 170, 200), (210, 250, 270), (280, 140, 360), (370, 215, 440), (450, 265, 495)]:
        R(x1, y1, x2, 380, outline=MID, width=2)
        for wx in range(int(x1) + 12, int(x2) - 12, 22):             # windows
            for wy in range(int(y1) + 14, 360, 30):
                R(wx, wy, wx + 8, wy + 12, fill=LINE, outline=LINE)
    R(0, 380, 520, 440, fill=BUTTON, outline=BUTTON)                   # road
    canvas.create_line(X(0), Y(412), X(520), Y(412), fill=WHITE, width=max(1, int(3 * s)), dash=(14, 12))
    R(95, 312, 425, 376, fill=WHITE, outline=LINE)                     # car body
    P([155, 312, 192, 262, 338, 262, 378, 312], fill=WHITE, outline=LINE)
    P([172, 306, 200, 270, 256, 270, 256, 306], fill=BLACK, outline=BLACK)    # windows
    P([266, 306, 266, 270, 326, 270, 355, 306], fill=BLACK, outline=BLACK)
    R(240, 244, 282, 262, fill=WHITE, outline=LINE)                    # roof sign
    canvas.create_text(X(261), Y(253), text="TAXI", fill=BLACK, font=(FONT, max(6, int(8 * s)), "bold"))
    for i in range(12):                                                # checker stripe
        R(130 + i * 20, 336 + (i % 2) * 9, 140 + i * 20, 345 + (i % 2) * 9, fill=BLACK, outline=BLACK)
    R(414, 326, 425, 342, fill=BLACK, outline=BLACK)                   # headlight
    for cx in (175, 345):                                              # wheels
        O(cx, 376, 28, fill=BLACK, outline=WHITE, width=max(2, int(4 * s)))
        O(cx, 376, 8, fill=WHITE, outline=WHITE)
    canvas.create_text(w / 2, Y(480), text="Book your ride in minutes", fill=BLACK, font=(FONT, max(10, int(20 * s)), "bold"))
    canvas.create_text(w / 2, Y(512), text="Fast  •  Safe  •  Simple", fill=MID, font=(FONT, max(8, int(12 * s))))


def draw_envelope(canvas):
    """Envelope icon for the email verification page."""
    canvas.create_rectangle(30, 30, 170, 110, outline=BLACK, width=3)
    canvas.create_line(30, 30, 100, 80, 170, 30, fill=BLACK, width=3)
    canvas.create_oval(150, 15, 178, 43, fill=BLACK, outline=BLACK)


def link(parent, text, command, bg=WHITE):
    lab = tk.Label(parent, text=text, bg=bg, fg=BLACK, cursor="hand2", font=(FONT, 10, "underline"))
    lab.bind("<Button-1>", lambda e: command())
    return lab


# ================================================================ LOGIN PAGE
class LoginPage(tk.Frame):
    """ONE login page for customer, driver and admin. After login the user lands on THEIR dashboard
    because User.login() returns a Customer / Driver / Admin object (polymorphism)."""
    def __init__(self, app):
        super().__init__(app, bg=WHITE)
        self.app = app
        self.grid_columnconfigure(0, weight=1, uniform="half")
        self.grid_columnconfigure(1, weight=1, uniform="half")
        self.grid_rowconfigure(0, weight=1)
        left = tk.Frame(self, bg=WHITE)
        left.grid(row=0, column=0, sticky="nsew")
        right = tk.Canvas(self, bg=GREY, highlightthickness=0)
        right.grid(row=0, column=1, sticky="nsew")
        right.bind("<Configure>", lambda e: draw_taxi(right))

        box = tk.Frame(left, bg=WHITE)
        box.place(relx=0.5, rely=0.5, anchor="center", width=380)
        tk.Label(box, text="■  TaxiGo", font=(FONT, 14, "bold"), bg=WHITE).pack(anchor="w", padx=8, pady=(0, 24))
        tk.Label(box, text="Welcome back", font=(FONT, 26, "bold"), bg=WHITE).pack(anchor="w", padx=8)
        tk.Label(box, text="Please enter your details", font=(FONT, 11), fg=MID, bg=WHITE).pack(anchor="w", padx=8, pady=(2, 10))

        self.remember = tk.BooleanVar()
        form = Form(box, [("Email or phone number", utils.v_required("Email or phone"), "text"),
                          ("Password", utils.v_filled_password, "password")],
                    "Sign in", self.login,
                    extra=lambda p: tk.Checkbutton(p, text="Remember me for 30 days", variable=self.remember,
                                                   bg=WHITE, activebackground=WHITE, font=(FONT, 10)).pack(anchor="w"))
        form.pack(fill="x")
        saved = utils.load_remembered()
        if saved:
            form.vars[0].set(saved); self.remember.set(True)

        row = tk.Frame(box, bg=WHITE)
        row.pack(pady=(10, 0))
        tk.Label(row, text="Don't have an account?", bg=WHITE, fg=MID, font=(FONT, 10)).pack(side="left")
        link(row, "  Sign up as Customer", lambda: app.show_register("customer")).pack(side="left")
        tk.Label(row, text="  |", bg=WHITE, fg=MID).pack(side="left")
        link(row, " Driver", lambda: app.show_register("driver")).pack(side="left")

    def login(self, identifier, password):
        user = User.login(identifier, password)          # works for all three roles
        utils.save_remembered(identifier) if self.remember.get() else utils.clear_remembered()
        self.app.show_dashboard(user)


# ================================================================ REGISTER PAGE
class RegisterPage(tk.Frame):
    """Customer and driver registration (admins never register)."""
    def __init__(self, app, role):
        super().__init__(app, bg=WHITE)
        R = utils.v_required
        box = tk.Frame(self, bg=WHITE)
        box.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(box, text=f"Create your {role} account", font=(FONT, 24, "bold"), bg=WHITE).pack(anchor="w", padx=8)
        tk.Label(box, text="Fill in your details to get started", font=(FONT, 11), fg=MID, bg=WHITE).pack(anchor="w", padx=8, pady=(2, 8))

        if role == "customer":            # customer: name, address, phone, email, DOB(18+), password
            fields = [("Full name", R("Full name"), "text"), ("Address", R("Address"), "text"),
                      ("Phone number", utils.v_phone, "text"), ("Email", utils.v_email, "text"),
                      ("Date of birth (YYYY-MM-DD)", utils.v_dob, "text"),
                      ("Password", utils.v_password, "password"), ("Confirm password", utils.v_filled_password, "password")]
            def submit(name, address, phone, email, dob, pw, confirm):
                self._check(pw, confirm, email, phone)
                app.show_verify(email, lambda: Customer.register(name, address, phone, email, pw, dob))
        else:                             # driver: + licence number/image, taxi number/plate image
            fields = [("Full name", R("Full name"), "text"), ("Phone number", utils.v_phone, "text"),
                      ("Email", utils.v_email, "text"), ("Date of birth (YYYY-MM-DD)", utils.v_dob, "text"),
                      ("Driving licence number", R("Licence number"), "text"), ("Driving licence image", R("Licence image"), "file"),
                      ("Taxi number", R("Taxi number"), "text"), ("Taxi number plate image", R("Plate image"), "file"),
                      ("Password", utils.v_password, "password"), ("Confirm password", utils.v_filled_password, "password")]
            def submit(name, phone, email, dob, lic, lic_img, taxi, plate, pw, confirm):
                self._check(pw, confirm, email, phone)
                app.show_verify(email, lambda: Driver.submit_registration_request(
                    name, email, phone, pw, dob, lic, lic_img, taxi, plate))
        Form(box, fields, "Continue", submit, columns=2).pack()
        link(box, "← Back to login", app.show_login).pack(pady=(4, 0))

    @staticmethod
    def _check(pw, confirm, email, phone):
        if pw != confirm:
            raise TaxiError("Passwords do not match.")
        User.ensure_unique(email, phone)


# ================================================================ VERIFY EMAIL PAGE
class VerifyPage(tk.Frame):
    """A demo code must be entered before the account is created."""
    def __init__(self, app, email, on_verified):
        super().__init__(app, bg=WHITE)
        self.app, self.email, self.on_verified = app, email, on_verified
        self.code, self.code_expires, self.attempts_left = None, None, 0
        box = tk.Frame(self, bg=WHITE)
        box.place(relx=0.5, rely=0.5, anchor="center", width=400)
        icon = tk.Canvas(box, width=200, height=130, bg=WHITE, highlightthickness=0)
        icon.pack(); draw_envelope(icon)
        tk.Label(box, text="Verify your email", font=(FONT, 22, "bold"), bg=WHITE).pack(pady=(8, 2))
        tk.Label(box, text=f"Enter the 6-digit demo code for\n{email}", font=(FONT, 11), fg=MID, bg=WHITE).pack()
        self.status = tk.Label(box, text="", font=(FONT, 10), bg=WHITE, fg=MID, wraplength=380)
        Form(box, [("Verification code", self.check_code, "text")], "Verify email", self.done).pack(fill="x", pady=(10, 0))
        self.status.pack(pady=(6, 0))
        link(box, "Resend code", self.send).pack(pady=(8, 0))
        link(box, "← Cancel", app.show_login).pack(pady=(4, 0))
        self.send()

    def send(self):
        code = utils.generate_code()
        self.code = code
        self.code_expires = datetime.now() + timedelta(minutes=10)
        self.attempts_left = 5
        self.status.config(text=f"Demo verification code: {code} (expires in 10 minutes)", fg=MID)

    def check_code(self, value):
        if self.code is None or self.code_expires is None:
            raise TaxiError("No active verification code. Send or resend the email first.")
        if datetime.now() >= self.code_expires:
            self.code, self.code_expires = None, None
            raise TaxiError("The verification code expired. Request a new one.")
        if value.strip() != self.code:
            self.attempts_left -= 1
            if self.attempts_left == 0:
                self.code, self.code_expires = None, None
                raise TaxiError("Too many incorrect attempts. Request a new code.")
            raise TaxiError(f"Incorrect code. {self.attempts_left} attempts remaining.")
        return value.strip()

    def done(self, _code):
        self.on_verified()                           # saves the user in MySQL
        self.code, self.code_expires = None, None
        messagebox.showinfo("Registration complete",
                            "Your account was created. You can now sign in.\n"
                            "(Drivers must wait for admin approval before getting rides.)")
        self.app.show_login()


# ================================================================ DASHBOARD
class Dashboard(tk.Frame):
    """Sidebar (menu) + content area. The menu items come from build_views() for each role."""
    def __init__(self, app, user):
        super().__init__(app, bg=WHITE)
        self.app, self.user = app, user
        self.views = self.build_views()
        self.rows, self.current, self.nav = [], None, {}

        side = tk.Frame(self, bg=GREY, width=240)
        side.pack(side="left", fill="y"); side.pack_propagate(False)
        tk.Label(side, text="■  TaxiGo", font=(FONT, 15, "bold"), bg=GREY, fg=BLACK).pack(anchor="w", padx=22, pady=(26, 2))
        tk.Label(side, text=user.full_name, font=(FONT, 11), bg=GREY, fg=BLACK).pack(anchor="w", padx=22)
        tk.Label(side, text=user.role.upper(), font=(FONT, 9, "bold"), bg=GREY, fg=MID).pack(anchor="w", padx=22, pady=(0, 22))
        FlatButton(side, "Logout", app.logout, dark=False).pack(side="bottom", fill="x", padx=22, pady=22)
        for v in self.views:
            lab = tk.Label(side, text=v["name"], bg=GREY, fg=MID, anchor="w", padx=22, pady=12,
                           cursor="hand2", font=(FONT, 11))
            lab.pack(fill="x")
            lab.bind("<Button-1>", lambda e, v=v: self.open(v))
            self.nav[v["name"]] = lab

        self.content = tk.Frame(self, bg=WHITE)
        self.content.pack(side="left", fill="both", expand=True)
        self.open(self.views[0])

    # ---------------------------------------------------------- generic screen engine
    def open(self, view):
        self.current = view
        for name, lab in self.nav.items():
            active = name == view["name"]
            lab.config(bg=ACTIVE if active else GREY, fg=BLACK if active else MID)
        for w in self.content.winfo_children():
            w.destroy()
        tk.Label(self.content, text=view["name"], font=(FONT, 22, "bold"), bg=WHITE).pack(anchor="w", padx=30, pady=(26, 4))
        if "form" in view:                                   # a form screen (e.g. Book a Taxi)
            view["form"](self.content)
            return
        bar = tk.Frame(self.content, bg=WHITE)
        bar.pack(fill="x", padx=30, pady=(6, 12))
        for label, fn, needs_row in view["actions"]:
            FlatButton(bar, label, lambda f=fn, n=needs_row: self.run_action(f, n)).pack(side="left", padx=(0, 8))
        FlatButton(bar, "Refresh", self.refresh, dark=False).pack(side="right")
        wrap = tk.Frame(self.content, bg=WHITE)
        wrap.pack(fill="both", expand=True, padx=30, pady=(0, 24))
        self.tree = ttk.Treeview(wrap, show="headings", selectmode="browse")
        ys = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        xs = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.tree.grid(row=0, column=0, sticky="nsew"); ys.grid(row=0, column=1, sticky="ns"); xs.grid(row=1, column=0, sticky="ew")
        wrap.grid_rowconfigure(0, weight=1); wrap.grid_columnconfigure(0, weight=1)
        self.refresh()

    def refresh(self):
        if not self.current or "load" not in self.current:
            return
        try:
            self.rows = self.current["load"]()
        except (TaxiError, DBError) as e:
            messagebox.showerror("Error", str(e)); self.rows = []
        cols = list(self.rows[0].keys()) if self.rows else ["info"]
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = cols
        for c in cols:
            self.tree.heading(c, text=c.replace("_", " ").upper())
            self.tree.column(c, width=60 if c == "id" else 170 if "time" in c or c in ("message", "settled_at") else 120, anchor="w", stretch=True)
        for i, r in enumerate(self.rows or [{"info": "Nothing to show yet."}]):
            self.tree.insert("", "end", iid=str(i), values=[("-" if r[c] is None else r[c]) for c in cols])

    def run_action(self, fn, needs_row):
        """Every action button goes through here: checks a row is selected + shows errors the same way."""
        row = None
        if needs_row:
            sel = self.tree.selection()
            if not sel or not self.rows:
                messagebox.showinfo("Select a row", "Please click a row in the table first.")
                return
            row = self.rows[int(sel[0])]
        try:
            fn(row)
        except TaxiError as e:
            messagebox.showerror("Error", str(e))
        except DBError as e:
            messagebox.showerror("Database error", str(e))
        self.refresh()

    def details_dialog(self, data, title="Ride details"):
        d = Dialog(self, title)
        for k, v in data.items():
            line = tk.Frame(d, bg=WHITE); line.pack(fill="x", pady=2)
            tk.Label(line, text=k.replace("_", " ").title(), width=18, anchor="w", fg=MID, bg=WHITE).pack(side="left")
            tk.Label(line, text="-" if v is None else str(v), anchor="w", bg=WHITE, font=(FONT, 10, "bold")).pack(side="left")
        FlatButton(d, "Close", d.destroy).pack(fill="x", pady=(14, 0))

    # ---------------------------------------------------------- the 3 role menus
    def build_views(self):
        u = self.user
        R = utils.v_required
        info = lambda msg: messagebox.showinfo("Done", msg)
        ask_yes = lambda msg: messagebox.askyesno("Please confirm", msg)

        # ============ CUSTOMER ============
        if u.role == "customer":
            def book_form(parent):                           # Pickup time is set automatically when the ride is requested.
                pending_locations = set()
                lookup_ids = [0, 0]

                def submit(pickup, drop):
                    if pending_locations:
                        raise TaxiError("Wait for the map place-name lookup to finish.")
                    bid = u.request_ride(pickup, drop)
                    info(f"Booking #{bid} created. An admin will assign a driver soon.")
                    self.open(self.views[1])
                tk.Label(parent, text="Tell us where you want to go", fg=MID, bg=WHITE, font=(FONT, 11)).pack(anchor="w", padx=30)
                f = Form(parent, [("Pickup location", R("Pickup location"), "text"),
                                  ("Drop-off location", R("Drop-off location"), "text")],
                         "Request taxi", submit, col_width=460)
                f.pack(anchor="w", padx=22, pady=10)
                map_controls = tk.Frame(parent, bg=WHITE)
                map_controls.pack(fill="x", padx=30, pady=(0, 6))
                selected_location = tk.IntVar(value=0)
                tk.Label(map_controls, text="Click the map to set:", bg=WHITE, fg=MID,
                         font=(FONT, 10)).pack(side="left")
                for label, value in (("Pickup", 0), ("Drop-off", 1)):
                    tk.Radiobutton(map_controls, text=label, variable=selected_location, value=value,
                                   bg=WHITE, activebackground=WHITE, font=(FONT, 10)).pack(side="left", padx=6)
                map_widget = tkintermapview.TkinterMapView(parent, width=700, height=300, corner_radius=0)
                map_widget.pack(fill="both", expand=True, padx=30)
                map_widget.set_position(27.7172, 85.3240)
                map_widget.set_zoom(12)
                markers = {}
                map_status = tk.StringVar(value="Click the map to add a nearby place name and coordinates.")

                def finish_location_lookup(index, request_id, coords, coordinate_text, completed):
                    try:
                        place = completed.result()
                        error = None
                    except (GeocoderNotFound, GeocoderServiceError) as exc:
                        place = None
                        error = str(exc)

                    def apply_result():
                        if request_id != lookup_ids[index] or not map_widget.winfo_exists():
                            return
                        pending_locations.discard(index)
                        if f.vars[index].get() != coordinate_text:
                            map_status.set("Your edited location was kept.")
                            return
                        label = "Pickup" if index == 0 else "Drop-off"
                        if error or not place or not place.address:
                            detail = error or "No nearby place name was found."
                            map_status.set(f"{label} name unavailable; coordinates remain editable.")
                            messagebox.showwarning(
                                "Place name unavailable",
                                f"{detail}\nThe coordinates are still in the location field. "
                                "You can enter a place name manually.")
                            return
                        location = f"{place.address[:120]} [{coords[0]:.6f}, {coords[1]:.6f}]"
                        f.vars[index].set(location)
                        map_status.set(f"{label} place name added.")

                    try:
                        self.app.after(0, apply_result)
                    except tk.TclError:
                        return

                def set_location(coords):
                    index = selected_location.get()
                    coordinate_text = f"{coords[0]:.6f}, {coords[1]:.6f}"
                    f.vars[index].set(coordinate_text)
                    f.err_labels[index].config(text="")
                    f.entries[index].config(highlightbackground=LINE)
                    if index in markers:
                        markers[index].delete()
                    markers[index] = map_widget.set_marker(
                        coords[0], coords[1], text="Pickup" if index == 0 else "Drop-off")
                    lookup_ids[index] += 1
                    request_id = lookup_ids[index]
                    pending_locations.add(index)
                    map_status.set("Looking up the nearby place name...")
                    future = _location_lookup_executor.submit(
                        _reverse_geocode, (coords[0], coords[1]), exactly_one=True, language="en")
                    future.add_done_callback(
                        lambda completed, i=index, token=request_id, point=coords, value=coordinate_text:
                            finish_location_lookup(i, token, point, value, completed))

                map_widget.add_left_click_map_command(set_location)
                map_footer = tk.Frame(parent, bg=WHITE)
                map_footer.pack(fill="x", padx=30, pady=(2, 8))
                tk.Label(map_footer, textvariable=map_status, bg=WHITE, fg=MID,
                         font=(FONT, 8)).pack(side="left")
                tk.Label(map_footer, text="Map tiles © OpenStreetMap contributors",
                         bg=WHITE, fg=MID, font=(FONT, 8)).pack(side="right")

            def update(row):
                dlg = Dialog(self, f"Update booking #{row['id']}")
                def submit(p, d):
                    u.update_booking(row["id"], p, d); dlg.destroy(); self.refresh()
                    info("Booking updated. It is back to 'Pending' for a new driver assignment.")
                f = Form(dlg, [("Pickup location", R("Pickup"), "text"),
                               ("Drop-off location", R("Drop-off"), "text")],
                         "Save changes", submit, col_width=420)
                f.pack(); f.fill([row["pickup"], row["dropoff"]])

            def pay(row):
                dlg = Dialog(self, f"Payment for booking #{row['id']}")
                tk.Label(dlg, text="Choose payment method:", bg=WHITE, fg=MID).pack(anchor="w")
                method = ttk.Combobox(dlg, values=("Cash", "Online"), state="readonly", width=28)
                method.current(0); method.pack(fill="x", pady=8)

                def confirm():
                    try:
                        amount = u.complete_payment(row["id"], method.get().lower())
                    except TaxiError as e:
                        messagebox.showerror("Payment error", str(e), parent=dlg); return
                    except DBError as e:
                        messagebox.showerror("Database error", str(e), parent=dlg); return
                    dlg.destroy()
                    info(f"Paid {utils.money(amount)} by {method.get().lower()}. Thank you!")
                    self.refresh()

                FlatButton(dlg, "Confirm payment", confirm).pack(fill="x")

            return [
                {"name": "Book a Taxi", "form": book_form},
                {"name": "My Bookings", "load": u.view_bookings, "actions": [
                    ("Details", lambda r: self.details_dialog(u.view_ride_details(r["id"])), True),
                    ("Update", update, True),
                    ("Cancel", lambda r: ask_yes(f"Cancel booking #{r['id']}?") and (u.cancel_booking(r["id"]), info("Booking cancelled.")), True),
                    ("Pay", pay, True),
                    ("Export CSV", lambda r: info("Saved to " + utils.export_csv("my_bookings", u.view_bookings())), False)]},
                {"name": "Ride History", "load": u.view_ride_history, "actions": []},
                {"name": "Notifications", "load": u.view_notifications, "actions": []},
            ]

        # ============ DRIVER ============
        if u.role == "driver":
            def complete(row):
                fare, comm = u.complete_ride(row["id"])
                distance = float(row["estimated_distance_km"])
                info(f"Ride completed.\nFinal distance: {distance:.1f} km\n"
                     f"Final fare: {utils.money(fare)}\nCommission due: {utils.money(comm)}")
            def set_status(value):
                return lambda r: (u.update_availability(value), info(f"You are now {value}."))
            def request_settlement():
                amount = u.request_settlement()
                info(f"Settlement request for {utils.money(amount)} sent to the admin. "
                     "Your due will change after confirmation.")
            return [
                {"name": "My Status", "load": u.status_rows, "actions": [
                    ("Go Available", set_status("Available"), False),
                    ("Go Unavailable", set_status("Unavailable"), False),
                    ("Request Settlement", lambda r: request_settlement(), False)]},
                {"name": "Assigned Trips", "load": u.view_assigned_rides, "actions": [
                    ("Details", lambda r: self.details_dialog(u.view_ride_details(r["id"])), True),
                    ("Accept", lambda r: (u.accept_ride(r["id"]), info("Ride accepted.")), True),
                    ("Reject", lambda r: ask_yes("Reject this ride?") and (u.reject_ride(r["id"]), info("Ride rejected.")), True),
                    ("Start Ride", lambda r: (u.start_ride(r["id"]), info("Ride started.")), True),
                    ("Complete Ride", complete, True)]},
                {"name": "Ride History", "load": u.view_ride_history, "actions": []},
                {"name": "Notifications", "load": u.view_notifications, "actions": []},
            ]

        # ============ ADMIN ============
        def assign(row):
            free = u.check_driver_availability(row["id"])    # approved + available + no overlap
            if not free:
                raise TaxiError("No driver is free at that pickup time.")
            dlg = Dialog(self, f"Assign driver to booking #{row['id']}")
            tk.Label(dlg, text="Free drivers for this time slot:", bg=WHITE, fg=MID).pack(anchor="w")
            options = [f"{d['id']} - {d['full_name']} ({d['taxi_number']})" for d in free]
            box = ttk.Combobox(dlg, values=options, state="readonly", width=40)
            box.current(0); box.pack(pady=8)
            def go():
                driver_id = int(box.get().split(" - ")[0])
                try:
                    (u.assign_driver if row["status"] == "Pending" else u.reassign_driver)(row["id"], driver_id)
                except TaxiError as e:
                    messagebox.showerror("Error", str(e), parent=dlg); return
                dlg.destroy(); self.refresh(); info("Driver assigned.")
            FlatButton(dlg, "Assign", go).pack(fill="x")
        return [
            {"name": "Driver Requests", "load": u.view_driver_register_requests, "actions": [
                ("Approve", lambda r: (u.approve_driver(r["id"]), info("Driver approved.")), True),
                ("Reject", lambda r: (u.reject_driver(r["id"]), info("Driver rejected.")), True)]},
            {"name": "Bookings", "load": u.view_bookings, "actions": [
                ("Assign / Re-assign Driver", assign, True),
                ("Cancel Booking", lambda r: ask_yes(f"Cancel booking #{r['id']}?") and (u.cancel_ride(r["id"]), info("Cancelled.")), True),
                ("Export CSV", lambda r: info("Saved to " + utils.export_csv("all_bookings", u.view_bookings())), False)]},
            {"name": "Drivers", "load": u.view_drivers, "actions": []},
            {"name": "Customers", "load": u.view_customers, "actions": []},
            {"name": "Commissions", "load": u.view_due_settlements, "actions": []},
            {"name": "Commission Requests", "load": u.view_commission_settlement_requests, "actions": [
                ("Confirm", lambda r: (u.confirm_commission_settlement(r["id"]),
                                       info(f"Confirmed settlement of {utils.money(r['amount'])}.")), True),
                ("Reject", lambda r: (u.reject_commission_settlement(r["id"]),
                                      info("Settlement request rejected; the amount remains due.")), True)]},
            {"name": "Notifications", "load": u.view_notifications, "actions": []},
        ]


# ================================================================ APP WINDOW
class App(tk.Tk):
    """The main window. It just swaps pages (login / register / verify / dashboard)."""
    def __init__(self):
        super().__init__()
        self.title("TaxiGo - Taxi Booking System")
        self.geometry("1150x700"); self.minsize(1000, 660)
        self.configure(bg=WHITE)
        self.page = None
        self.user = None
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=BLACK, rowheight=32, borderwidth=0, font=(FONT, 10))
        style.configure("Treeview.Heading", background=GREY, foreground=BLACK, font=(FONT, 10, "bold"), relief="flat", padding=8)
        style.map("Treeview", background=[("selected", ACTIVE)], foreground=[("selected", BLACK)])
        style.map("Treeview.Heading", background=[("active", LINE)])
        self.show_login()

    def _show(self, page):
        if self.page:
            self.page.destroy()
        self.page = page
        page.pack(fill="both", expand=True)

    def show_login(self):
        self.user = None
        self._show(LoginPage(self))

    def show_register(self, role):
        self._show(RegisterPage(self, role))

    def show_verify(self, email, on_verified):
        self._show(VerifyPage(self, email, on_verified))

    def show_dashboard(self, user):
        self.user = user
        self._show(Dashboard(self, user))

    def logout(self):
        if self.user:
            self.user.logout()
        self.show_login()
