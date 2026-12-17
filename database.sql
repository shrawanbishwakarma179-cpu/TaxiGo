-- =====================================================================
-- database.sql  -  RUN THIS YOURSELF in MySQL Workbench (File > Open SQL Script > Run all).
-- The Python app never creates tables; it only connects (see db.py).
-- [ABSTRACTION] Only the essential data is stored.
-- =====================================================================
CREATE DATABASE IF NOT EXISTS taxi_booking_db;
USE taxi_booking_db;

-- 1) ONE table for every login (customer, driver, admin) -> same login page for all roles.
CREATE TABLE IF NOT EXISTS users (
    user_id        INT AUTO_INCREMENT PRIMARY KEY,
    full_name      VARCHAR(100) NOT NULL,
    email          VARCHAR(120) NOT NULL UNIQUE,
    phone          VARCHAR(20)  NOT NULL UNIQUE,
    password_hash  VARCHAR(255) NOT NULL,              -- hashed, never plain text
    role           ENUM('customer','driver','admin') NOT NULL,
    address        VARCHAR(255),
    date_of_birth  DATE,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2) Extra details only drivers have (registration approval + availability).
CREATE TABLE IF NOT EXISTS drivers (
    driver_id           INT PRIMARY KEY,
    license_number      VARCHAR(50) NOT NULL,
    license_image       VARCHAR(255),
    approval_status     ENUM('Pending','Approved','Rejected') DEFAULT 'Pending',
    availability_status ENUM('Available','Unavailable') DEFAULT 'Unavailable',
    FOREIGN KEY (driver_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- 3) The taxi of a driver (class diagram: Vehicle).
CREATE TABLE IF NOT EXISTS vehicles (
    vehicle_id       INT AUTO_INCREMENT PRIMARY KEY,
    driver_id        INT NOT NULL,
    vehicle_number   VARCHAR(30) NOT NULL,             -- the taxi number
    plate_image      VARCHAR(255),
    seating_capacity INT DEFAULT 4,
    vehicle_status   VARCHAR(20) DEFAULT 'Active',
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id) ON DELETE CASCADE
);

-- 4) Every trip request (class diagram: Booking).
CREATE TABLE IF NOT EXISTS bookings (
    booking_id       INT AUTO_INCREMENT PRIMARY KEY,
    customer_id      INT NOT NULL,
    driver_id        INT NULL,                         -- filled when the admin assigns a driver
    vehicle_id       INT NULL,
    pickup_location  VARCHAR(150) NOT NULL,
    dropoff_location VARCHAR(150) NOT NULL,
    pickup_datetime  DATETIME NOT NULL,
    booking_date     DATETIME NOT NULL,
    distance_km      DECIMAL(6,1) NOT NULL,             -- saved estimate; retained as final trip distance
    estimated_fare   DECIMAL(10,2) NOT NULL,
    final_fare       DECIMAL(10,2) NULL,
    ride_status      ENUM('Pending','Assigned','Accepted','Started','Completed','Rejected','Cancelled')
                     NOT NULL DEFAULT 'Pending',
    assigned_at       DATETIME NULL,
    estimated_arrival_at DATETIME NULL,
    started_at       DATETIME NULL,
    completed_at     DATETIME NULL,
    FOREIGN KEY (customer_id) REFERENCES users(user_id),
    FOREIGN KEY (driver_id)   REFERENCES drivers(driver_id),
    FOREIGN KEY (vehicle_id)  REFERENCES vehicles(vehicle_id)
);

-- 5) What the customer pays for a completed ride (class diagram: Payment).
CREATE TABLE IF NOT EXISTS payments (
    payment_id     INT AUTO_INCREMENT PRIMARY KEY,
    booking_id     INT NOT NULL UNIQUE,
    final_fare     DECIMAL(10,2) NOT NULL,
    payment_method VARCHAR(30),
    payment_status ENUM('Due','Paid') DEFAULT 'Due',
    paid_at        DATETIME NULL,
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
);

-- 6) The fixed-percent commission the driver owes the company on each completed ride.
CREATE TABLE IF NOT EXISTS commissions (
    commission_id INT AUTO_INCREMENT PRIMARY KEY,
    booking_id    INT NOT NULL UNIQUE,
    driver_id     INT NOT NULL,
    amount        DECIMAL(10,2) NOT NULL,
    is_settled    BOOLEAN DEFAULT FALSE,
    settled_at    DATETIME NULL,
    FOREIGN KEY (booking_id) REFERENCES bookings(booking_id),
    FOREIGN KEY (driver_id)  REFERENCES drivers(driver_id)
);

-- Drivers request commission settlement; the admin decision marks commissions as settled.
CREATE TABLE IF NOT EXISTS commission_settlement_requests (
    request_id         INT AUTO_INCREMENT PRIMARY KEY,
    driver_id          INT NOT NULL,
    amount             DECIMAL(10,2) NOT NULL,
    last_commission_id INT NOT NULL,
    status             ENUM('Pending','Approved','Rejected') NOT NULL DEFAULT 'Pending',
    requested_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_at         DATETIME NULL,
    FOREIGN KEY (driver_id) REFERENCES drivers(driver_id)
);

-- 7) Messages shown to users (ride started/completed, driver approved, ...).
CREATE TABLE IF NOT EXISTS notifications (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id         INT NOT NULL,
    message         VARCHAR(255) NOT NULL,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- 8) THE ADMIN ACCOUNT (admins do not register).  Login:  admin@taxi.com  /  Admin@123
INSERT IGNORE INTO users (full_name, email, phone, password_hash, role)
VALUES ('System Admin', 'admin@taxi.com', '9800000000',
        'admin@123',
        'admin');

-- ---------------------------------------------------------------------
-- Handy queries for checking your data in Workbench (optional):
-- SELECT * FROM users;
-- SELECT * FROM drivers;
-- SELECT * FROM bookings;
-- ---------------------------------------------------------------------
