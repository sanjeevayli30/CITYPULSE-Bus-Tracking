import os
import sqlite3
from functools import wraps
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "citypulse.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-development-key")

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'passenger'
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS buses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_number TEXT NOT NULL,
            source TEXT NOT NULL,
            destination TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'On Route'
        )""")
        count = con.execute("SELECT COUNT(*) FROM buses").fetchone()[0]
        if count == 0:
            demo_buses = [
                ("KA-01-AB-1234", "Bengaluru", "Mysuru", 12.9716, 77.5946, "On Route"),
                ("KA-03-CD-5678", "Bengaluru", "Tumakuru", 13.0827, 77.4200, "On Route"),
                ("MH-12-EF-9012", "Pune", "Mumbai", 18.5204, 73.8567, "On Route"),
                ("DL-01-GH-3456", "Delhi", "Jaipur", 28.6139, 77.2090, "Scheduled")
            ]
            con.executemany(
                "INSERT INTO buses (bus_number,source,destination,lat,lng,status) VALUES (?,?,?,?,?,?)",
                demo_buses
            )
        admin_email = os.environ.get("ADMIN_EMAIL", "admin@citypulse.local").lower()
        admin_password = os.environ.get("ADMIN_PASSWORD", "CitypulseDemo123!")
        existing = con.execute("SELECT id FROM users WHERE email=?", (admin_email,)).fetchone()
        if not existing:
            con.execute(
                "INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                ("CITYPULSE Admin", admin_email, generate_password_hash(admin_password), "admin")
            )

def login_required(role=None):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please log in to continue.", "info")
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("You do not have permission to open that page.", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator

@app.route("/")
def home():
    with db() as con:
        bus_count = con.execute("SELECT COUNT(*) FROM buses").fetchone()[0]
        route_count = con.execute("SELECT COUNT(DISTINCT source || '-' || destination) FROM buses").fetchone()[0]
    return render_template("index.html", bus_count=bus_count, route_count=route_count)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email, and a password of at least 8 characters.", "error")
            return render_template("auth.html", mode="register")
        try:
            with db() as con:
                con.execute(
                    "INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?)",
                    (name, email, generate_password_hash(password), "passenger")
                )
            flash("Account created. You can now log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("That email is already registered.", "error")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        with db() as con:
            user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            flash("Welcome back, " + user["name"] + "!", "success")
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))

@app.route("/dashboard")
@login_required()
def dashboard():
    with db() as con:
        buses = con.execute("SELECT * FROM buses ORDER BY id").fetchall()
        total = len(buses)
        active = sum(1 for b in buses if b["status"] == "On Route")
    return render_template("dashboard.html", buses=buses, total=total, active=active)

@app.route("/track")
def track():
    return render_template("track.html")

@app.route("/api/buses")
def api_buses():
    with db() as con:
        buses = con.execute("SELECT * FROM buses ORDER BY id").fetchall()
    return jsonify([dict(b) for b in buses])

@app.route("/admin")
@login_required("admin")
def admin():
    with db() as con:
        users = con.execute("SELECT id,name,email,role FROM users ORDER BY id DESC").fetchall()
        buses = con.execute("SELECT * FROM buses ORDER BY id").fetchall()
    return render_template("admin.html", users=users, buses=buses)

@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404

if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)
