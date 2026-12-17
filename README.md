# TaxiGo - Taxi Booking System (Python + Tkinter + MySQL)

## 1. Set up the database (you do this yourself)
1. Install MySQL Server + MySQL Workbench.
2. Open `database.sql` in Workbench and run it (lightning icon). It creates the database, the tables
   and the admin account.
3. Open `config.py` and put your MySQL password in `DB_PASSWORD`
   (for an online/remote database also change `DB_HOST`).

If you already initialized the database with an older version, run `database.sql` again to add the
corrected admin account and the commission settlement request table.

## 2. Demo verification
Registration generates a six-digit demo code and displays it on screen; no email is sent.
The code expires after 10 minutes and allows five attempts. This is for demonstration
only and does not verify ownership of the email address.

## 3. Run
```
pip install -r requirements.txt
python app.py
```
Admin login: `admin@taxi.com` / `Admin@123`.  Customers and drivers use **Sign up** on the login page.
Drivers can sign in straight away but get rides only after the admin approves them.
On **Book a Taxi**, the pickup time is set to the current time when you submit;
scheduled bookings are not supported. Choose Pickup or Drop-off and click the map
to add the nearby place name and coordinates; you can still edit either location
manually. Map tiles and place-name lookup need an internet connection.
Payments offer **Cash** or **Online** (online is recorded as a simulated method; no
payment gateway is connected). The saved distance estimate is used as the final trip
distance and fare basis; drivers do not enter a separate distance. The estimate is
generated from the location text and is not a road-route calculation.
Drivers request commission settlement from **My Status**; the amount remains due until an
admin confirms it under **Commission Requests**.

## 4. Files
| File | Job |
|---|---|
| `app.py` | Main file - checks the DB connection, opens the window |
| `db.py` | Database connection + 3 helpers (fetch_all / fetch_one / execute) |
| `config.py` | DB login, fare rates, commission %, email settings |
| `models.py` | Business rules as classes (User, Customer, Driver, Admin, Booking, Payment, Vehicle) |
| `utils.py` | Validation, password hashing, CSV/log files, remember-me, email code |
| `gui.py` | All screens: Login, Register, Verify email, Dashboards |
| `database.sql` | SQL queries to create everything in MySQL |

## 5. Concepts (look for the tags in comments)
- **Decomposition** - layers db.py -> models.py -> gui.py; one class per screen; one method per task.
- **Pattern recognition** - one login for all roles, one `Form` class for every form, one `Dashboard` class for all roles.
- **Abstraction** - only essential data in the tables; settings hidden in config.py; estimated distance is simulated until the driver records actual km.
- **Algorithm design** - booking steps, `Booking.assign` + `has_overlap` (no overlapping bookings), `complete_ride` (fare + commission), file handling (activity log, CSV export, remember-me file).
