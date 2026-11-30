import secrets
import sqlite3
from pathlib import Path

from flask import (
    Blueprint, Flask, abort, current_app, g, redirect, render_template,
    request, session, url_for,
)

from varasto import Varasto


MAX_QUANTITY = 2**53 - 1  # Largest integer a browser can represent exactly.
MAX_NAME_LENGTH = 100
pages = Blueprint("warehouses", __name__)


def database():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["WAREHOUSE_DATABASE"])
        g.db.row_factory = sqlite3.Row
    return g.db


def close_database(_error):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def initialize_database():
    with database() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS warehouses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                capacity INTEGER NOT NULL CHECK (capacity > 0),
                stock INTEGER NOT NULL DEFAULT 0
                    CHECK (stock BETWEEN 0 AND capacity)
            )
        """)


def create_app(database_path=None):
    app = Flask(__name__)
    app.secret_key = secrets.token_hex(32)
    path = Path(database_path or Path(app.instance_path) / "warehouses.sqlite3")
    path.parent.mkdir(parents=True, exist_ok=True)
    app.config["WAREHOUSE_DATABASE"] = path
    app.teardown_appcontext(close_database)
    app.register_blueprint(pages)
    with app.app_context():
        initialize_database()
    return app


def positive_quantity(field):
    value = request.form.get(field, "").strip()
    if not value.isascii() or not value.isdecimal() or len(value) > 16:
        return None
    quantity = int(value)
    return quantity if 1 <= quantity <= MAX_QUANTITY else None


@pages.before_request
def check_form_token():
    if request.method == "POST":
        expected = session.get("form_token", "")
        supplied = request.form.get("form_token", "")
        if not expected or not secrets.compare_digest(
            expected.encode(), supplied.encode()
        ):
            abort(400, "Invalid form token. Reload the warehouse page.")


def warehouse_page(error=None):
    warehouses = database().execute("""
        SELECT id, name, capacity, stock FROM warehouses ORDER BY id
    """).fetchall()
    if "form_token" not in session:
        session["form_token"] = secrets.token_urlsafe(32)
    return render_template(
        "warehouses.html", warehouses=warehouses, error=error,
        form_token=session["form_token"], max_name_length=MAX_NAME_LENGTH,
    ), 400 if error else 200


@pages.get("/")
def index():
    return warehouse_page()


@pages.post("/warehouses")
def create_warehouse():
    name = request.form.get("name", "").strip()
    capacity = positive_quantity("capacity")
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        return warehouse_page(
            f"Enter a warehouse name (1–{MAX_NAME_LENGTH} characters)."
        )
    if capacity is None:
        return warehouse_page("Enter a positive whole number for capacity.")

    with database() as connection:
        connection.execute(
            "INSERT INTO warehouses (name, capacity) VALUES (?, ?)",
            (name, capacity),
        )
    return redirect(url_for(".index"), code=303)


def adjust_stock(warehouse_id, action, quantity):
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        warehouse = connection.execute(
            "SELECT capacity, stock FROM warehouses WHERE id = ?",
            (str(warehouse_id),),
        ).fetchone()
        if warehouse is None:
            abort(404)
        stock = Varasto(warehouse["capacity"], warehouse["stock"])
        error = apply_stock_change(stock, action, quantity)
        if error is None:
            connection.execute(
                "UPDATE warehouses SET stock = ? WHERE id = ?",
                (stock.saldo, str(warehouse_id)),
            )
    return error


def apply_stock_change(stock, action, quantity):
    if action == "add":
        if quantity > stock.paljonko_mahtuu():
            return "Not enough space in this warehouse."
        stock.lisaa_varastoon(quantity)
    else:
        if quantity > stock.saldo:
            return "Not enough items in this warehouse."
        stock.ota_varastosta(quantity)
    return None


@pages.post("/warehouses/<int:warehouse_id>/stock")
def change_stock(warehouse_id):
    quantity = positive_quantity("quantity")
    action = request.form.get("action")
    if action not in ("add", "remove") or quantity is None:
        return warehouse_page("Enter a positive whole number for the quantity.")
    error = adjust_stock(warehouse_id, action, quantity)
    if error is not None:
        return warehouse_page(error)
    return redirect(url_for(".index"), code=303)


@pages.post("/warehouses/<int:warehouse_id>/delete")
def delete_warehouse(warehouse_id):
    with database() as connection:
        result = connection.execute(
            "DELETE FROM warehouses WHERE id = ?", (str(warehouse_id),)
        )
        if not result.rowcount:
            abort(404)
    return redirect(url_for(".index"), code=303)
