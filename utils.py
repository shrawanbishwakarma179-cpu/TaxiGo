"""
utils.py - small reusable helpers used by every part of the app.

[PATTERN RECOGNITION] Customers, drivers and admins all need validated input, password
hashing, money formatting and file saving. It is written ONCE here and reused.
"""
import csv
import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, date, timedelta

import config


class TaxiError(Exception):
    """Raised for any rule/validation problem. The GUI simply shows its message (REQ 3.5)."""


# ------------------------------------------------------------------ passwords
def hash_password(password):
    """REQ 2.3.5 - passwords are never stored as plain text (salted PBKDF2-SHA256)."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    salt_hex, digest_hex = stored.split("$")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), 100_000)
    return hmac.compare_digest(digest.hex(), digest_hex)


# ----------------------------------------------------------------- validators
# Every validator takes the text typed by the user and returns the cleaned value,
# or raises TaxiError with a friendly message (shown under the field in red).
def v_required(label):
    def check(value):
        value = value.strip()
        if not value:
            raise TaxiError(f"{label} is required.")
        return value
    return check


def v_email(value):
    value = value.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise TaxiError("Please enter a valid email address.")
    return value


def v_phone(value):
    value = value.strip()
    if not re.fullmatch(r"\+?\d{7,15}", value):
        raise TaxiError("Phone must contain 7-15 digits.")
    return value


def v_password(value):
    if len(value) < 6:
        raise TaxiError("Password must be at least 6 characters.")
    return value


def v_filled_password(value):
    if not value:
        raise TaxiError("Password is required.")
    return value


def v_dob(value):
    """'18+ Authentication' extension use case."""
    try:
        dob = datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise TaxiError("Use the format YYYY-MM-DD.")
    today = date.today()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if age < config.MIN_AGE:
        raise TaxiError(f"You must be at least {config.MIN_AGE} years old.")
    return dob


def v_positive_float(value):
    try:
        number = float(value)
    except ValueError:
        raise TaxiError("Enter a number.")
    if number <= 0:
        raise TaxiError("Number must be greater than 0.")
    return number


def money(value):
    return f"{config.CURRENCY} {float(value):,.2f}"


# ------------------------------------------------------------- file handling
def log_activity(message):
    """[ALGORITHM - file handling] append a timestamped line to logs/activity.log"""
    os.makedirs(os.path.dirname(config.LOG_FILE), exist_ok=True)
    with open(config.LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}\n")


def export_csv(filename, rows):
    """[ALGORITHM - file handling] save table rows to exports/<name>_<time>.csv"""
    if not rows:
        raise TaxiError("There are no records to export.")
    os.makedirs(config.EXPORT_DIR, exist_ok=True)
    path = os.path.join(config.EXPORT_DIR, f"{filename}_{datetime.now():%Y%m%d_%H%M%S}.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return path


# ------------------------------------------------------- "Remember me" (30 days)
def save_remembered(identifier):
    """Stores ONLY the email/phone (never the password) with an expiry date."""
    data = {"identifier": identifier, "expires": (datetime.now() + timedelta(days=30)).isoformat()}
    with open(config.REMEMBER_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f)


def load_remembered():
    try:
        with open(config.REMEMBER_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if datetime.fromisoformat(data["expires"]) > datetime.now():
            return data["identifier"]
    except (OSError, ValueError, KeyError):
        pass
    return ""


def clear_remembered():
    if os.path.exists(config.REMEMBER_FILE):
        os.remove(config.REMEMBER_FILE)


# ------------------------------------------------------------ email verification
def generate_code():
    return f"{secrets.randbelow(1_000_000):06d}"
