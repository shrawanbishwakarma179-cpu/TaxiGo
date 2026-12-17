"""
models.py  -  all BUSINESS RULES, written as classes that follow the UML CLASS DIAGRAM.

"""
import os
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from zlib import crc32

import config
import utils
from utils import TaxiError
from db import DB


# ===================================================================== Booking
class Booking:
    """Booking + Payment rules (class diagram: Booking, Payment)."""

    ACTIVE = ("Assigned", "Accepted", "Started")   # statuses that occupy a driver's time

    # ---------------------------------------------------- fare algorithms
    @staticmethod
    def estimate_distance(pickup, dropoff):
        """Create a deterministic estimate from locations; no road-route service is used."""
        seed = crc32(pickup.strip().lower().encode()) ^ crc32(dropoff.strip().lower().encode())
        return round(2 + (seed % 2400) / 100, 1)        # 2.0 - 26.0 km

    @staticmethod
    def calculate_fare(km):
        """REQ 4.8: fare = base fare + km * rate."""
        return round(config.BASE_FARE + km * config.PER_KM_RATE, 2)

    # ---------------------------------------------------- overlap algorithm
    @staticmethod
    def has_overlap(driver_id, start, exclude_booking_id=0):
        """[ALGORITHM DESIGN] Assignment rule: "no two bookings overlap for the same driver".
        Two time slots [s1,e1) and [s2,e2) overlap  <=>  s1 < e2  AND  e1 > s2.
        """
        end = start + timedelta(minutes=config.RIDE_DURATION_MINUTES)
        row = DB.fetch_one(
            """SELECT COUNT(*) AS c FROM bookings
               WHERE driver_id=%s AND booking_id<>%s
                 AND ride_status IN ('Assigned','Accepted','Started')
                 AND pickup_datetime < %s
                 AND DATE_ADD(pickup_datetime, INTERVAL %s MINUTE) > %s""",
            (driver_id, exclude_booking_id, end, config.RIDE_DURATION_MINUTES, start))
        return row["c"] > 0

    # ---------------------------------------------------- common helpers
    @staticmethod
    def get(booking_id):
        row = DB.fetch_one("SELECT * FROM bookings WHERE booking_id=%s", (booking_id,))
        if not row:
            raise TaxiError(f"Booking #{booking_id} does not exist.")
        return row

    @staticmethod
    def set_status(booking_id, status, **extra):
        allowed_columns = {
            "driver_id", "vehicle_id", "assigned_at", "estimated_arrival_at",
            "pickup_datetime", "pickup_location", "dropoff_location",
            "distance_km", "estimated_fare", "started_at", "final_fare",
            "completed_at",
        }
        unknown = set(extra) - allowed_columns
        if unknown:
            raise TaxiError("Invalid booking update field.")

        cols = ", ".join(f"{column}=%s" for column in extra)
        sql = "UPDATE bookings SET ride_status=%s" + (", " + cols if cols else "") + " WHERE booking_id=%s"
        DB.execute(sql, (status, *extra.values(), booking_id))

    # ---------------------------------------------------- create (Algorithm: booking a trip)
    @staticmethod
    def create(customer_id, pickup, dropoff):
        """Algorithm - booking a trip:
        1 validate input  2 set pickup time to now  3 estimate distance and fare
        4 save booking as 'Pending'  5 notify customer."""
        if pickup.strip().lower() == dropoff.strip().lower():
            raise TaxiError("Pickup and drop-off cannot be the same place.")
        now = datetime.now()
        km = Booking.estimate_distance(pickup, dropoff)
        fare = Booking.calculate_fare(km)
        booking_id = DB.execute(
            """INSERT INTO bookings (customer_id,pickup_location,dropoff_location,pickup_datetime,
                                     booking_date,distance_km,estimated_fare,ride_status)
               VALUES (%s,%s,%s,%s,%s,%s,%s,'Pending')""",
            (customer_id, pickup.strip(), dropoff.strip(), now, now, km, fare))
        User.notify(customer_id, f"Booking #{booking_id} received. Estimated fare {utils.money(fare)}.")
        utils.log_activity(f"Booking #{booking_id} created by customer {customer_id}")
        return booking_id

    # ---------------------------------------------------- assign (Algorithm: assigning drivers)
    @staticmethod
    def assign(booking_id, driver_id, allowed_statuses):
        """Algorithm - assigning a driver:
        1 booking must be in an allowed status   2 driver must be Approved (REQ 4.5)
        3 driver must be Available (REQ 4.6)    4 time slot must not overlap
        5 save driver + vehicle, status 'Assigned', assignment time and 30-minute arrival deadline
        6 notify driver and customer."""
        b = Booking.get(booking_id)
        if b["ride_status"] not in allowed_statuses:
            raise TaxiError(f"Booking is '{b['ride_status']}', cannot assign a driver now.")
        d = DB.fetch_one("SELECT * FROM drivers WHERE driver_id=%s", (driver_id,))
        if not d:
            raise TaxiError("Driver not found.")
        if d["approval_status"] != "Approved":
            raise TaxiError("Only approved drivers can receive rides.")
        if d["availability_status"] != "Available":
            raise TaxiError("Driver is not available.")
        assigned_at = datetime.now()
        pickup_datetime = assigned_at + timedelta(minutes=config.DRIVER_ARRIVAL_MINUTES)
        if Booking.has_overlap(driver_id, pickup_datetime, booking_id):
            raise TaxiError("Driver already has another booking at that time (overlap).")
        vehicle = DB.fetch_one("SELECT vehicle_id FROM vehicles WHERE driver_id=%s", (driver_id,))
        Booking.set_status(booking_id, "Assigned", driver_id=driver_id,
                           vehicle_id=vehicle["vehicle_id"] if vehicle else None,
                           assigned_at=assigned_at,
                           estimated_arrival_at=pickup_datetime,
                           pickup_datetime=pickup_datetime)
        arrival_text = pickup_datetime.strftime("%Y-%m-%d %H:%M")
        User.notify(driver_id, f"New ride request: booking #{booking_id}. Pickup time: {arrival_text}.")
        User.notify(b["customer_id"], f"Driver assigned to booking #{booking_id}. Pickup time: {arrival_text}.")
        utils.log_activity(f"Booking #{booking_id} assigned to driver {driver_id}")

    @staticmethod
    def list_all(customer_id=None, driver_id=None, ride_status=None, active_driver=False):
        """One query reused by every role's 'view bookings' screen (pattern recognition)."""
        sql = """SELECT b.booking_id AS id, uc.full_name AS customer, ud.full_name AS driver,
                        b.pickup_location AS pickup, b.dropoff_location AS dropoff,
                        b.pickup_datetime AS pickup_time,
                        b.assigned_at AS assigned_time,
                        b.estimated_arrival_at AS estimated_arrival_time,
                        CASE WHEN b.ride_status <> 'Completed' THEN b.distance_km END AS estimated_distance_km,
                        CASE WHEN b.ride_status = 'Completed' THEN b.distance_km END AS distance_travelled_km,
                        b.estimated_fare AS est_fare,
                        b.final_fare, b.ride_status AS status
                 FROM bookings b
                 JOIN users uc ON uc.user_id=b.customer_id
                 LEFT JOIN users ud ON ud.user_id=b.driver_id"""
        conditions = []
        params = []
        if customer_id is not None:
            conditions.append("b.customer_id=%s")
            params.append(customer_id)
        if driver_id is not None:
            conditions.append("b.driver_id=%s")
            params.append(driver_id)
        if ride_status is not None:
            conditions.append("b.ride_status=%s")
            params.append(ride_status)
        if active_driver:
            conditions.append("b.ride_status IN ('Assigned','Accepted','Started')")
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY b.pickup_datetime"
        return DB.fetch_all(sql, tuple(params))


class Payment:
    """Class diagram: Payment (confirmPayment, confirmDueSettle)."""

    @staticmethod
    def confirm_payment(booking_id, customer_id, method):
        if not isinstance(method, str):
            raise TaxiError("Payment method must be cash or online.")
        method = method.strip().lower()
        if method not in ("cash", "online"):
            raise TaxiError("Payment method must be cash or online.")
        b = Booking.get(booking_id)
        if b["customer_id"] != customer_id:
            raise TaxiError("This is not your booking.")
        p = DB.fetch_one("SELECT * FROM payments WHERE booking_id=%s", (booking_id,))
        if not p:
            raise TaxiError("Payment is only possible after the ride is completed.")
        if p["payment_status"] == "Paid":
            raise TaxiError("Already paid.")
        DB.execute("UPDATE payments SET payment_status='Paid', payment_method=%s, paid_at=%s WHERE booking_id=%s",
                   (method, datetime.now(), booking_id))
        User.notify(customer_id, f"Payment of {utils.money(p['final_fare'])} confirmed for booking #{booking_id}.")
        return p["final_fare"]


class Vehicle:
    """Class diagram: Vehicle (operated by a Driver, used for Bookings)."""

    @staticmethod
    def create(driver_id, vehicle_number, plate_image, seats=4):
        return DB.execute(
            "INSERT INTO vehicles (driver_id,vehicle_number,plate_image,seating_capacity) VALUES (%s,%s,%s,%s)",
            (driver_id, vehicle_number, plate_image, seats))

    @staticmethod
    def update_details(driver_id, vehicle_number=None, seats=None, status=None):
        v = DB.fetch_one("SELECT * FROM vehicles WHERE driver_id=%s", (driver_id,))
        if not v:
            raise TaxiError("No vehicle found.")
        DB.execute("UPDATE vehicles SET vehicle_number=%s, seating_capacity=%s, vehicle_status=%s WHERE vehicle_id=%s",
                   (vehicle_number or v["vehicle_number"], seats or v["seating_capacity"],
                    status or v["vehicle_status"], v["vehicle_id"]))


# ======================================================================== User
class User(ABC):
    """<<abstract>> User - attributes and behaviour shared by all roles."""
    role = None

    def __init__(self, row):
        self.user_id = row["user_id"]
        self.full_name = row["full_name"]
        self.email = row["email"]
        self.phone = row["phone"]
        self.address = row.get("address")

    @abstractmethod
    def dashboard_title(self):
        """Each subclass names its own menu (polymorphism)."""

    # ----- login(): ONE function used by customers, drivers and admins -----
    @staticmethod
    def login(identifier, password):
        """[PATTERN RECOGNITION] REQ 1.2 / 4.1 - login with email OR phone + password.
        Returns the right subclass instance (Customer/Driver/Admin)."""
        row = DB.fetch_one("SELECT * FROM users WHERE email=%s OR phone=%s",
                           (identifier.strip().lower(), identifier.strip()))
        if not row or not utils.verify_password(password, row["password_hash"]):
            raise TaxiError("Incorrect email/phone or password.")
        user = ROLE_CLASSES[row["role"]](row)
        utils.log_activity(f"LOGIN {row['role']} {row['email']}")
        return user

    def logout(self):
        utils.log_activity(f"LOGOUT {self.role} {self.email}")

    # ----- account creation shared by Customer.register and Driver.register -----
    @staticmethod
    def _create_account(full_name, email, phone, password, role, address=None, dob=None):
        if DB.fetch_one("SELECT user_id FROM users WHERE email=%s OR phone=%s", (email, phone)):
            raise TaxiError("Email or phone is already registered.")
        return DB.execute(
            """INSERT INTO users (full_name,email,phone,password_hash,role,address,date_of_birth)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (full_name, email, phone, utils.hash_password(password), role, address, dob))

    @staticmethod
    def ensure_unique(email, phone):
        """Checked BEFORE email verification so the user is told about duplicates early."""
        if DB.fetch_one("SELECT user_id FROM users WHERE email=%s OR phone=%s", (email, phone)):
            raise TaxiError("This email or phone number is already registered.")

    def update_profile(self, full_name=None, address=None):
        self.full_name = full_name or self.full_name
        self.address = address or self.address
        DB.execute("UPDATE users SET full_name=%s, address=%s WHERE user_id=%s",
                   (self.full_name, self.address, self.user_id))

    # ----- notifications (REQ 4.11) -----
    @staticmethod
    def notify(user_id, message):
        DB.execute("INSERT INTO notifications (user_id,message) VALUES (%s,%s)", (user_id, message))

    def view_notifications(self):
        return DB.fetch_all("SELECT created_at AS time, message FROM notifications "
                            "WHERE user_id=%s ORDER BY notification_id DESC LIMIT 20", (self.user_id,))


# ===================================================================== Customer
class Customer(User):
    role = "customer"

    def dashboard_title(self):
        return f"CUSTOMER MENU - {self.full_name}"

    @staticmethod
    def register(full_name, address, phone, email, password, dob):
        """Customer registration use case (name, address, phone, email + password, 18+)."""
        return User._create_account(full_name, email, phone, password, "customer", address, dob)

    def request_ride(self, pickup, dropoff):
        return Booking.create(self.user_id, pickup, dropoff)

    def view_bookings(self):
        return Booking.list_all(customer_id=self.user_id)

    def view_ride_details(self, booking_id):
        """REQ 1.5 - ride details, driver details, base/estimated and final fare."""
        row = DB.fetch_one(
            """SELECT b.booking_id, b.pickup_location, b.dropoff_location, b.pickup_datetime,
                      b.assigned_at, b.estimated_arrival_at,
                      CASE WHEN b.ride_status <> 'Completed' THEN b.distance_km END AS estimated_distance_km,
                      CASE WHEN b.ride_status = 'Completed' THEN b.distance_km END AS distance_travelled_km,
                      b.estimated_fare, b.final_fare, b.ride_status,
                      u.full_name AS driver_name, u.phone AS driver_phone, v.vehicle_number AS taxi_number
               FROM bookings b LEFT JOIN users u ON u.user_id=b.driver_id
               LEFT JOIN vehicles v ON v.vehicle_id=b.vehicle_id
               WHERE b.booking_id=%s AND b.customer_id=%s""", (booking_id, self.user_id))
        if not row:
            raise TaxiError("Booking not found.")
        return row

    def update_booking(self, booking_id, pickup, dropoff):
        """Update booking: allowed until the driver accepts. The booking goes back to
        'Pending' with its pickup time reset to now, so the admin re-assigns a driver."""
        b = self.view_ride_details(booking_id)
        if b["ride_status"] not in ("Pending", "Assigned", "Rejected"):
            raise TaxiError(f"Cannot update a booking that is '{b['ride_status']}'.")
        pickup_time = datetime.now()
        km = Booking.estimate_distance(pickup, dropoff)
        Booking.set_status(booking_id, "Pending", pickup_location=pickup, dropoff_location=dropoff,
                           pickup_datetime=pickup_time, distance_km=km,
                           estimated_fare=Booking.calculate_fare(km), driver_id=None, vehicle_id=None,
                           assigned_at=None, estimated_arrival_at=None)

    def cancel_booking(self, booking_id):
        b = self.view_ride_details(booking_id)
        if b["ride_status"] in ("Started", "Completed", "Cancelled"):
            raise TaxiError(f"Cannot cancel a booking that is '{b['ride_status']}'.")
        Booking.set_status(booking_id, "Cancelled")
        utils.log_activity(f"Booking #{booking_id} cancelled by customer {self.user_id}")

    def view_ride_history(self):
        return Booking.list_all(customer_id=self.user_id, ride_status="Completed")

    def complete_payment(self, booking_id, method):
        return Payment.confirm_payment(booking_id, self.user_id, method)


# ======================================================================= Driver
class Driver(User):
    role = "driver"

    def dashboard_title(self):
        return f"DRIVER MENU - {self.full_name}"

    @staticmethod
    def submit_registration_request(full_name, email, phone, password, dob,
                                    license_number, license_image, taxi_number, plate_image, seats=4):
        uid = User._create_account(full_name, email, phone, password, "driver", dob=dob)
        DB.execute("INSERT INTO drivers (driver_id,license_number,license_image) VALUES (%s,%s,%s)",
                   (uid, license_number, license_image))
        Vehicle.create(uid, taxi_number, plate_image, seats)
        for admin in DB.fetch_all("SELECT user_id FROM users WHERE role='admin'"):
            User.notify(admin["user_id"], f"New driver registration request from {full_name}.")
        return uid

    # ----- helpers -----
    def _profile(self):
        return DB.fetch_one("SELECT * FROM drivers WHERE driver_id=%s", (self.user_id,))

    def _require_approved(self):
        if self._profile()["approval_status"] != "Approved":
            raise TaxiError("Your registration is not approved yet.")

    def _own_booking(self, booking_id, expected_status):
        """Same ownership + status check reused by accept/reject/start/complete."""
        b = Booking.get(booking_id)
        if b["driver_id"] != self.user_id:
            raise TaxiError("This ride is not assigned to you.")
        if b["ride_status"] != expected_status:
            raise TaxiError(f"Ride is '{b['ride_status']}', expected '{expected_status}'.")
        return b

    def view_ride_details(self, booking_id):
        """REQ 2.6 - customer details, pickup/drop-off and estimated fare (before AND after accepting)."""
        row = DB.fetch_one(
            """SELECT b.booking_id, cu.full_name AS customer_name, cu.phone AS customer_phone,
                      b.pickup_location, b.dropoff_location, b.pickup_datetime,
                      b.assigned_at, b.estimated_arrival_at,
                      CASE WHEN b.ride_status <> 'Completed' THEN b.distance_km END AS estimated_distance_km,
                      CASE WHEN b.ride_status = 'Completed' THEN b.distance_km END AS distance_travelled_km,
                      b.estimated_fare, b.final_fare, b.ride_status
               FROM bookings b JOIN users cu ON cu.user_id=b.customer_id
               WHERE b.booking_id=%s AND b.driver_id=%s""", (booking_id, self.user_id))
        if not row:
            raise TaxiError("This ride is not assigned to you.")
        return row

    def status_rows(self):
        """Show a clear verification label in the driver's status screen."""
        p = self._profile()
        status = {"Pending": "Unverified", "Approved": "Verified"}.get(
            p["approval_status"], p["approval_status"])
        return [{"registration": status, "availability": p["availability_status"],
                 "commission_due": utils.money(self.view_due())}]

    # ----- use cases -----
    def check_registration_status(self):
        return self._profile()["approval_status"]

    def view_assigned_rides(self):
        return Booking.list_all(driver_id=self.user_id, active_driver=True)

    def accept_ride(self, booking_id):
        self._require_approved()
        b = self._own_booking(booking_id, "Assigned")
        Booking.set_status(booking_id, "Accepted")
        User.notify(b["customer_id"], f"Driver {self.full_name} accepted booking #{booking_id}.")

    def reject_ride(self, booking_id):
        self._require_approved()
        b = self._own_booking(booking_id, "Assigned")
        Booking.set_status(booking_id, "Rejected")
        for admin in DB.fetch_all("SELECT user_id FROM users WHERE role='admin'"):
            User.notify(admin["user_id"], f"Driver {self.full_name} rejected booking #{booking_id}. Please reassign.")

    def start_ride(self, booking_id):
        b = self._own_booking(booking_id, "Accepted")
        Booking.set_status(booking_id, "Started", started_at=datetime.now())
        DB.execute("UPDATE drivers SET availability_status='Unavailable' WHERE driver_id=%s", (self.user_id,))
        User.notify(b["customer_id"], f"Your ride (booking #{booking_id}) has started.")

    def complete_ride(self, booking_id):
        """Algorithm - completing a ride:
        1 use the saved distance estimate and fare  2 calculate commission (REQ 2.12)
        3 save payment (Due) + commission record  4 driver Available again  5 notify customer."""
        b = self._own_booking(booking_id, "Started")
        final_fare = float(b["estimated_fare"])
        commission = round(final_fare * config.COMMISSION_RATE, 2)
        Booking.set_status(booking_id, "Completed", final_fare=final_fare,
                           completed_at=datetime.now())
        DB.execute("INSERT INTO payments (booking_id,final_fare) VALUES (%s,%s)", (booking_id, final_fare))
        DB.execute("INSERT INTO commissions (booking_id,driver_id,amount) VALUES (%s,%s,%s)",
                   (booking_id, self.user_id, commission))
        DB.execute("UPDATE drivers SET availability_status='Available' WHERE driver_id=%s", (self.user_id,))
        User.notify(b["customer_id"], f"Ride #{booking_id} completed. Final fare: {utils.money(final_fare)}.")
        return final_fare, commission

    def update_availability(self, status):
        self._require_approved()
        DB.execute("UPDATE drivers SET availability_status=%s WHERE driver_id=%s", (status, self.user_id))

    def view_ride_history(self):
        return Booking.list_all(driver_id=self.user_id, ride_status="Completed")

    def view_due(self):
        row = DB.fetch_one("SELECT COALESCE(SUM(amount),0) AS due FROM commissions "
                           "WHERE driver_id=%s AND is_settled=FALSE", (self.user_id,))
        return float(row["due"])

    def request_settlement(self):
        pending = DB.fetch_one(
            "SELECT request_id FROM commission_settlement_requests "
            "WHERE driver_id=%s AND status='Pending' LIMIT 1", (self.user_id,))
        if pending:
            raise TaxiError("A commission settlement request is already awaiting admin confirmation.")
        row = DB.fetch_one(
            """SELECT COALESCE(SUM(amount),0) AS due, MAX(commission_id) AS last_commission_id
               FROM commissions WHERE driver_id=%s AND is_settled=FALSE""", (self.user_id,))
        due = float(row["due"])
        if due <= 0:
            raise TaxiError("You have no outstanding commission dues.")
        DB.execute(
            """INSERT INTO commission_settlement_requests
               (driver_id, amount, last_commission_id) VALUES (%s,%s,%s)""",
            (self.user_id, due, row["last_commission_id"]))
        for admin in DB.fetch_all("SELECT user_id FROM users WHERE role='admin'"):
            User.notify(admin["user_id"],
                        f"Driver {self.full_name} requested commission settlement of {utils.money(due)}.")
        return due


# ======================================================================== Admin
class Admin(User):
    role = "admin"

    def dashboard_title(self):
        return f"ADMIN MENU - {self.full_name}"

    def view_driver_register_requests(self):
        return DB.fetch_all(
            """SELECT d.driver_id AS id, u.full_name, u.phone, d.license_number, v.vehicle_number AS taxi_number,
                      d.approval_status AS status
               FROM drivers d JOIN users u ON u.user_id=d.driver_id
               LEFT JOIN vehicles v ON v.driver_id=d.driver_id WHERE d.approval_status='Pending'""")

    def _decide_driver(self, driver_id, decision):
        d = DB.fetch_one("SELECT approval_status FROM drivers WHERE driver_id=%s", (driver_id,))
        if not d:
            raise TaxiError("Driver not found.")
        DB.execute("UPDATE drivers SET approval_status=%s WHERE driver_id=%s", (decision, driver_id))
        User.notify(driver_id, f"Your driver registration was {decision.lower()}.")   # REQ 3.5.3

    def approve_driver(self, driver_id):
        self._decide_driver(driver_id, "Approved")

    def reject_driver(self, driver_id):
        self._decide_driver(driver_id, "Rejected")

    def view_customers(self):
        return DB.fetch_all("SELECT user_id AS id, full_name, email, phone, address FROM users WHERE role='customer'")

    def view_drivers(self):
        return DB.fetch_all(
            """SELECT d.driver_id AS id, u.full_name, u.phone, v.vehicle_number AS taxi_number,
                      d.approval_status AS approval, d.availability_status AS availability
               FROM drivers d JOIN users u ON u.user_id=d.driver_id
               LEFT JOIN vehicles v ON v.driver_id=d.driver_id""")

    def check_driver_availability(self, booking_id):
        """Drivers that are Approved + Available + free at the booking's time (no overlap)."""
        b = Booking.get(booking_id)
        free = []
        for d in self.view_drivers():
            if d["approval"] == "Approved" and d["availability"] == "Available" \
                    and not Booking.has_overlap(d["id"], b["pickup_datetime"], booking_id):
                free.append(d)
        return free

    def view_bookings(self, status=None):
        return Booking.list_all(ride_status=status) if status else Booking.list_all()

    def assign_driver(self, booking_id, driver_id):
        Booking.assign(booking_id, driver_id, allowed_statuses=("Pending",))

    def reassign_driver(self, booking_id, driver_id):
        """REQ 3.7 - assign another driver after a rejection."""
        Booking.assign(booking_id, driver_id, allowed_statuses=("Rejected", "Assigned"))

    def cancel_ride(self, booking_id):
        Booking.set_status(booking_id, "Cancelled")
        User.notify(Booking.get(booking_id)["customer_id"], f"Booking #{booking_id} was cancelled by admin.")

    def view_due_settlements(self):
        return DB.fetch_all(
            """SELECT c.commission_id AS id, u.full_name AS driver, c.booking_id, c.amount,
                      IF(c.is_settled,'Settled','Due') AS status, c.settled_at
               FROM commissions c JOIN users u ON u.user_id=c.driver_id ORDER BY c.commission_id""")

    def view_commission_settlement_requests(self):
        return DB.fetch_all(
            """SELECT r.request_id AS id, u.full_name AS driver, r.amount, r.requested_at
               FROM commission_settlement_requests r
               JOIN users u ON u.user_id=r.driver_id
               WHERE r.status='Pending' ORDER BY r.requested_at""")

    def confirm_commission_settlement(self, request_id):
        request = DB.fetch_one(
            "SELECT * FROM commission_settlement_requests WHERE request_id=%s", (request_id,))
        if not request or request["status"] != "Pending":
            raise TaxiError("This commission settlement request is no longer pending.")
        now = datetime.now()
        DB.execute(
            """UPDATE commissions SET is_settled=TRUE, settled_at=%s
               WHERE driver_id=%s AND commission_id<=%s AND is_settled=FALSE""",
            (now, request["driver_id"], request["last_commission_id"]))
        DB.execute(
            """UPDATE commission_settlement_requests SET status='Approved', decided_at=%s
               WHERE request_id=%s AND status='Pending'""", (now, request_id))
        User.notify(request["driver_id"],
                    f"Your commission settlement of {utils.money(request['amount'])} was confirmed.")

    def reject_commission_settlement(self, request_id):
        request = DB.fetch_one(
            "SELECT * FROM commission_settlement_requests WHERE request_id=%s", (request_id,))
        if not request or request["status"] != "Pending":
            raise TaxiError("This commission settlement request is no longer pending.")
        DB.execute(
            """UPDATE commission_settlement_requests SET status='Rejected', decided_at=%s
               WHERE request_id=%s AND status='Pending'""", (datetime.now(), request_id))
        User.notify(request["driver_id"],
                    f"Your commission settlement request for {utils.money(request['amount'])} "
                    "was rejected; the amount remains due.")


ROLE_CLASSES = {"customer": Customer, "driver": Driver, "admin": Admin}
