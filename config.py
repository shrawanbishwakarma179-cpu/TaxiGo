"""
config.py - every setting in ONE place.

[ABSTRACTION] The rest of the program never contains raw numbers such as the fare
rate or the database password; it just reads them from here.
You can edit the values below OR set them as environment variables.
"""
import os

# ---------------- MySQL connection ----------------
# For a database on another computer / online server, change DB_HOST to its address
# (e.g. "db.example.com") - the app connects over the network, so it works online too.
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "67oo179E@")
DB_NAME = os.getenv("DB_NAME", "taxi_booking_db")

# ---------------- Business rules (from the requirements document) ----------------
CURRENCY = "Rs."
BASE_FARE = 100.0            # REQ 4.8  fare = base fare + km * rate
PER_KM_RATE = 40.0
COMMISSION_RATE = 0.15       # REQ 4.9  fixed % commission taken from every completed ride
RIDE_DURATION_MINUTES = 60   # time a ride blocks in a driver's schedule (no-overlap rule)
DRIVER_ARRIVAL_MINUTES = 30  # driver should reach the pickup point within this time
MIN_AGE = 18                 # "18+ Authentication" use case

# ---------------- Files ----------------
LOG_FILE = "logs/activity.log"
EXPORT_DIR = "exports"
REMEMBER_FILE = ".remember_me.json"   # used by the "Remember me for 30 days" checkbox
