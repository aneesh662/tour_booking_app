from flask import Flask, render_template, request, redirect, session
import sqlite3, os
from datetime import datetime
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = "secret123"

# ================= PATHS =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static/uploads/packages")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ================= DATABASE =================
def get_db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    con = get_db()
    cur = con.cursor()

    # USERS
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT,
        role TEXT
    )
    """)

    # PACKAGES
    cur.execute("""
    CREATE TABLE IF NOT EXISTS packages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        description TEXT,
        price REAL,
        image TEXT
    )
    """)

    # ORDERS
    cur.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        package_id INTEGER,
        customer_name TEXT,
        phone TEXT,
        persons INTEGER,
        trip_date TEXT,
        total REAL,
        order_date TEXT
    )
    """)

    # EXPENSES
    cur.execute("""
    CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        package_id INTEGER,
        expense_name TEXT,
        amount REAL,
        expense_date TEXT
    )
    """)

    # DEFAULT USERS
    cur.execute("""
    INSERT OR IGNORE INTO users (id, username, password, role)
    VALUES
    (1,'admin','admin123','admin'),
    (2,'staff','staff123','staff')
    """)

    con.commit()
    con.close()

init_db()

# ================= PUBLIC =================
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/packages")
def packages():
    con = get_db()
    packages = con.execute("SELECT * FROM packages").fetchall()
    con.close()
    return render_template("packages.html", packages=packages)

@app.route("/book/<int:pid>", methods=["GET", "POST"])
def book(pid):
    con = get_db()
    pkg = con.execute("SELECT * FROM packages WHERE id=?", (pid,)).fetchone()

    if not pkg:
        con.close()
        return "Package not found"

    if request.method == "POST":
        persons = int(request.form["persons"])
        total = persons * pkg["price"]

        con.execute("""
        INSERT INTO orders
        (package_id, customer_name, phone, persons, trip_date, total, order_date)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            pid,
            request.form["name"],
            request.form["phone"],
            persons,
            request.form["trip_date"],
            total,
            datetime.now().strftime("%Y-%m-%d")
        ))
        con.commit()
        con.close()
        return redirect("/packages")

    con.close()
    return render_template("book.html", pkg=pkg)

# ================= AUTH =================
@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        con = get_db()
        user = con.execute("""
        SELECT * FROM users
        WHERE username=? AND password=?
        """, (request.form["username"], request.form["password"])).fetchone()
        con.close()

        if user:
            session.clear()
            session["role"] = user["role"]
            return redirect("/dashboard")
        else:
            error = "Invalid username or password"

    return render_template("admin_login.html", error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ================= DASHBOARD =================
@app.route("/dashboard")
def dashboard():
    if "role" not in session:
        return redirect("/admin")

    con = get_db()
    revenue = con.execute("SELECT COALESCE(SUM(total),0) FROM orders").fetchone()[0]
    packages = con.execute("SELECT * FROM packages").fetchall()
    con.close()

    return render_template(
        "dashboard.html",
        total=revenue,
        role=session["role"],
        packages=packages
    )

# ================= PACKAGES (ADMIN) =================
@app.route("/add_package", methods=["GET", "POST"])
def add_package():
    if session.get("role") != "admin":
        return redirect("/dashboard")

    if request.method == "POST":
        image = request.files["image"]
        filename = secure_filename(image.filename)
        image.save(os.path.join(UPLOAD_FOLDER, filename))

        con = get_db()
        con.execute("""
        INSERT INTO packages (title, description, price, image)
        VALUES (?, ?, ?, ?)
        """, (
            request.form["title"],
            request.form["desc"],
            request.form["price"],
            f"uploads/packages/{filename}"
        ))
        con.commit()
        con.close()
        return redirect("/dashboard")

    return render_template("add_package.html")

@app.route("/edit_package/<int:id>", methods=["GET", "POST"])
def edit_package(id):
    if session.get("role") != "admin":
        return redirect("/dashboard")

    con = get_db()
    pkg = con.execute("SELECT * FROM packages WHERE id=?", (id,)).fetchone()

    if request.method == "POST":
        title = request.form["title"]
        desc = request.form["desc"]
        price = request.form["price"]
        image_file = request.files.get("image")

        if image_file and image_file.filename:
            filename = secure_filename(image_file.filename)
            image_file.save(os.path.join(UPLOAD_FOLDER, filename))
            image_path = f"uploads/packages/{filename}"

            con.execute("""
            UPDATE packages
            SET title=?, description=?, price=?, image=?
            WHERE id=?
            """, (title, desc, price, image_path, id))
        else:
            con.execute("""
            UPDATE packages
            SET title=?, description=?, price=?
            WHERE id=?
            """, (title, desc, price, id))

        con.commit()
        con.close()
        return redirect("/dashboard")

    con.close()
    return render_template("edit_package.html", pkg=pkg)

@app.route("/delete_package/<int:id>")
def delete_package(id):
    if session.get("role") != "admin":
        return redirect("/dashboard")

    con = get_db()
    con.execute("DELETE FROM packages WHERE id=?", (id,))
    con.commit()
    con.close()
    return redirect("/dashboard")

# ================= ORDERS =================
@app.route("/orders")
def orders():
    if "role" not in session:
        return redirect("/admin")

    con = get_db()
    orders = con.execute("""
    SELECT o.id,
           p.title,
           p.image,
           o.customer_name,
           o.phone,
           o.persons,
           o.trip_date,
           o.total
    FROM orders o
    JOIN packages p ON o.package_id = p.id
    ORDER BY o.id DESC
    """).fetchall()
    con.close()

    return render_template("orders.html", orders=orders)

@app.route("/edit_order/<int:id>", methods=["GET", "POST"])
def edit_order(id):
    if "role" not in session:
        return redirect("/admin")

    con = get_db()
    order = con.execute("""
    SELECT o.id, p.price, o.persons, o.trip_date
    FROM orders o
    JOIN packages p ON o.package_id = p.id
    WHERE o.id=?
    """, (id,)).fetchone()

    if request.method == "POST":
        persons = int(request.form["persons"])
        total = persons * order["price"]

        con.execute("""
        UPDATE orders
        SET persons=?, trip_date=?, total=?
        WHERE id=?
        """, (persons, request.form["trip_date"], total, id))
        con.commit()
        con.close()
        return redirect("/orders")

    con.close()
    return render_template("edit_order.html", order=order)

@app.route("/delete_order/<int:id>")
def delete_order(id):
    if session.get("role") != "admin":
        return redirect("/admin")

    con = get_db()
    con.execute("DELETE FROM orders WHERE id=?", (id,))
    con.commit()
    con.close()
    return redirect("/orders")

# ================= EXPENSES =================
@app.route("/add_expense", methods=["GET", "POST"])
def add_expense():
    if session.get("role") != "admin":
        return redirect("/dashboard")

    con = get_db()
    packages = con.execute("SELECT id, title FROM packages").fetchall()

    if request.method == "POST":
        con.execute("""
        INSERT INTO expenses
        (package_id, expense_name, amount, expense_date)
        VALUES (?, ?, ?, ?)
        """, (
            request.form["package_id"],
            request.form["expense_name"],
            request.form["amount"],
            request.form["expense_date"]
        ))
        con.commit()
        con.close()
        return redirect("/reports")

    con.close()
    return render_template("add_expense.html", packages=packages)

# ================= REPORTS =================
@app.route("/reports")
def reports():
    if "role" not in session:
        return redirect("/admin")

    con = get_db()
    data = con.execute("""
    SELECT p.title,
           COALESCE(SUM(o.total),0) AS revenue,
           COALESCE(SUM(e.amount),0) AS expenses,
           COALESCE(SUM(o.total),0) - COALESCE(SUM(e.amount),0) AS profit
    FROM packages p
    LEFT JOIN orders o ON o.package_id = p.id
    LEFT JOIN expenses e ON e.package_id = p.id
    GROUP BY p.id
    """).fetchall()
    con.close()

    return render_template("reports.html", data=data)

# ================= RUN =================
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=10000)
