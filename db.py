"""
db.py - DATABASE CONNECTION ONLY.

This file does NOT create the database or tables (you run database.sql yourself).
It only connects and gives three simple helpers used by models.py:

    DB.fetch_all(sql, params)  -> list of dict rows   (SELECT many)
    DB.fetch_one(sql, params)  -> one dict row / None (SELECT one)
    DB.execute(sql, params)    -> runs INSERT/UPDATE/DELETE, returns new row id

[DECOMPOSITION] Data access is separated from business rules (models.py) and the screens (gui.py).
[PATTERN RECOGNITION] Every query in the project goes through these 3 functions, so the
connection and cursor handling is written only once.
Always pass values as %s parameters (never build SQL with f-strings) -> prevents SQL injection.
"""
import mysql.connector
from mysql.connector import Error as DBError   # imported here so other files can catch it

import config


class DB:
    _conn = None   # one shared connection for the whole app

    @classmethod
    def connection(cls):
        """Return a live connection, (re)connecting when needed (works for online servers too)."""
        if cls._conn is None or not cls._conn.is_connected():
            cls._conn = mysql.connector.connect(
                host=config.DB_HOST, port=config.DB_PORT,
                user=config.DB_USER, password=config.DB_PASSWORD,
                database=config.DB_NAME, autocommit=True)
            cls._ensure_booking_arrival_columns()
        return cls._conn

    @classmethod
    def _ensure_booking_arrival_columns(cls):
        """Automatically add arrival-tracking columns to databases created by an older SQL script."""
        cur = cls._conn.cursor()
        cur.execute(
            """SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
               WHERE TABLE_SCHEMA=%s AND TABLE_NAME='bookings'
                 AND COLUMN_NAME IN ('assigned_at','estimated_arrival_at')""",
            (config.DB_NAME,))
        existing = {row[0] for row in cur.fetchall()}
        if "assigned_at" not in existing:
            cur.execute("ALTER TABLE bookings ADD COLUMN assigned_at DATETIME NULL")
        if "estimated_arrival_at" not in existing:
            cur.execute("ALTER TABLE bookings ADD COLUMN estimated_arrival_at DATETIME NULL")
        cur.close()

    @classmethod
    def fetch_all(cls, sql, params=()):
        cur = cls.connection().cursor(dictionary=True)
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        return rows

    @classmethod
    def fetch_one(cls, sql, params=()):
        rows = cls.fetch_all(sql, params)
        return rows[0] if rows else None

    @classmethod
    def execute(cls, sql, params=()):
        cur = cls.connection().cursor()
        cur.execute(sql, params)
        last_id = cur.lastrowid
        cur.close()
        return last_id
