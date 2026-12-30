
from datetime import date, timedelta
from functools import wraps
from io import BytesIO
import os
import sqlite3

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, g, send_file
)
from werkzeug.security import generate_password_hash, check_password_hash

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle,
    Paragraph, Spacer
)
from reportlab.lib.styles import getSampleStyleSheet
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


APP_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(APP_DIR, "medbay.db")

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "MEDBAY_SECRET_KEY", "CHANGE_ME_BEFORE_DEPLOYING"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("FLASK_ENV") == "production"
)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS medicines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        category TEXT DEFAULT '',
        batch_no TEXT DEFAULT '',
        quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
        purchase_date TEXT,
        expiry_date TEXT NOT NULL,
        notes TEXT DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );

    CREATE INDEX IF NOT EXISTS idx_medicines_user_expiry
    ON medicines(user_id, expiry_date);
    """)
    db.commit()
    db.close()


init_db()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("தொடர, முதலில் Login செய்யுங்கள்.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def medicine_status(expiry_date):
    today = date.today()
    exp = date.fromisoformat(expiry_date)

    if exp < today:
        return "Expired"
    if exp <= today + timedelta(days=30):
        return "Expiring Soon"
    return "Safe"


def get_report_data():
    rows = get_db().execute(
        """SELECT * FROM medicines
        WHERE user_id=? ORDER BY expiry_date ASC""",
        (session["user_id"],)
    ).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        item["status"] = medicine_status(row["expiry_date"])
        result.append(item)

    return result


@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 6:
            flash(
                "பெயர், சரியான Email, குறைந்தது 6 எழுத்து Password தேவை.",
                "danger"
            )
            return render_template("register.html")

        db = get_db()
        try:
            cur = db.execute(
                "INSERT INTO users(name,email,password_hash) VALUES(?,?,?)",
                (name, email, generate_password_hash(password))
            )
            db.commit()

            session["user_id"] = cur.lastrowid
            session["user_name"] = name

            flash("Account உருவாக்கப்பட்டது. வரவேற்கிறோம்!", "success")
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            flash("இந்த Email ஏற்கனவே பதிவு செய்யப்பட்டுள்ளது.", "danger")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = get_db().execute(
            "SELECT * FROM users WHERE email=?", (email,)
        ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return redirect(url_for("dashboard"))

        flash("Email அல்லது Password தவறு.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Logout செய்துவிட்டீர்கள்.", "success")
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    uid = session["user_id"]

    rows = db.execute(
        "SELECT * FROM medicines WHERE user_id=? ORDER BY expiry_date ASC",
        (uid,)
    ).fetchall()

    counts = {"total": len(rows), "safe": 0, "soon": 0, "expired": 0}

    for row in rows:
        status = medicine_status(row["expiry_date"])
        if status == "Safe":
            counts["safe"] += 1
        elif status == "Expiring Soon":
            counts["soon"] += 1
        else:
            counts["expired"] += 1

    latest = rows[:6]
    low_stock = sum(
        1 for row in rows if 0 < row["quantity"] <= 10
    )

    return render_template(
        "dashboard.html",
        counts=counts,
        medicines=latest,
        status_fn=medicine_status,
        low_stock=low_stock
    )


@app.route("/medicines")
@login_required
def medicines():
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "")

    sql = "SELECT * FROM medicines WHERE user_id=?"
    params = [session["user_id"]]

    if q:
        sql += " AND (name LIKE ? OR batch_no LIKE ? OR category LIKE ?)"
        params.extend([f"%{q}%"] * 3)

    rows = get_db().execute(
        sql + " ORDER BY expiry_date ASC", params
    ).fetchall()

    items = []
    for row in rows:
        item = dict(row)
        item["status"] = medicine_status(row["expiry_date"])

        if not status_filter or item["status"] == status_filter:
            items.append(item)

    return render_template(
        "medicines.html",
        medicines=items,
        q=q,
        selected_status=status_filter
    )


@app.route("/medicine/add", methods=["GET", "POST"])
@app.route("/medicine/<int:medicine_id>/edit", methods=["GET", "POST"])
@login_required
def medicine_form(medicine_id=None):
    db = get_db()
    item = None

    if medicine_id is not None:
        item = db.execute(
            "SELECT * FROM medicines WHERE id=? AND user_id=?",
            (medicine_id, session["user_id"])
        ).fetchone()

        if not item:
            flash("Medicine கிடைக்கவில்லை.", "danger")
            return redirect(url_for("medicines"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        expiry = request.form.get("expiry_date", "")

        try:
            quantity = int(request.form.get("quantity", "0"))
        except ValueError:
            quantity = -1

        if not name or not expiry or quantity < 0:
            flash(
                "Medicine பெயர், சரியான Expiry Date, "
                "0 அல்லது அதற்கு மேற்பட்ட Quantity தேவை.",
                "danger"
            )
        else:
            values = (
                name,
                request.form.get("category", "").strip(),
                request.form.get("batch_no", "").strip(),
                quantity,
                request.form.get("purchase_date") or None,
                expiry,
                request.form.get("notes", "").strip()
            )

            if medicine_id is None:
                db.execute(
                    """INSERT INTO medicines
                    (user_id,name,category,batch_no,quantity,
                    purchase_date,expiry_date,notes)
                    VALUES(?,?,?,?,?,?,?,?)""",
                    (session["user_id"], *values)
                )
                flash("Medicine சேர்க்கப்பட்டது.", "success")
            else:
                db.execute(
                    """UPDATE medicines SET name=?,category=?,batch_no=?,
                    quantity=?,purchase_date=?,expiry_date=?,notes=?
                    WHERE id=? AND user_id=?""",
                    (*values, medicine_id, session["user_id"])
                )
                flash("Medicine விவரங்கள் மாற்றப்பட்டன.", "success")

            db.commit()
            return redirect(url_for("medicines"))

    return render_template("medicine_form.html", medicine=item)


@app.route("/medicine/<int:medicine_id>/delete", methods=["POST"])
@login_required
def delete_medicine(medicine_id):
    db = get_db()
    db.execute(
        "DELETE FROM medicines WHERE id=? AND user_id=?",
        (medicine_id, session["user_id"])
    )
    db.commit()

    flash("Medicine நீக்கப்பட்டது.", "success")
    return redirect(url_for("medicines"))


@app.route("/reports")
@login_required
def reports():
    return render_template(
        "reports.html",
        medicines=get_report_data()
    )


@app.route("/reports/pdf")
@login_required
def download_pdf():
    medicines = get_report_data()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=30,
        leftMargin=30,
        topMargin=35,
        bottomMargin=30
    )

    styles = getSampleStyleSheet()
    story = [
        Paragraph("MEDBAY - Medicine Inventory Report", styles["Title"]),
        Spacer(1, 15),
        Paragraph(
            f"Generated: {date.today().isoformat()}",
            styles["Normal"]
        ),
        Spacer(1, 15)
    ]

    data = [[
        "Medicine", "Category", "Batch",
        "Quantity", "Expiry", "Status"
    ]]

    for item in medicines:
        data.append([
            str(item["name"]),
            str(item["category"] or ""),
            str(item["batch_no"] or ""),
            str(item["quantity"]),
            str(item["expiry_date"]),
            str(item["status"])
        ])

    if len(data) == 1:
        data.append(["No medicines", "", "", "", "", ""])

    table = Table(
        data,
        repeatRows=1,
        colWidths=[105, 75, 75, 48, 75, 75]
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#092b2b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#eef5f2")])
    ]))

    story.append(table)
    doc.build(story)
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="MEDBAY_Report.pdf",
        mimetype="application/pdf"
    )


@app.route("/reports/excel")
@login_required
def download_excel():
    medicines = get_report_data()

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Medicine Inventory"

    sheet.append([
        "Medicine", "Category", "Batch Number",
        "Quantity", "Purchase Date", "Expiry Date", "Status"
    ])

    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(
            fill_type="solid",
            fgColor="092B2B"
        )

    for item in medicines:
        sheet.append([
            item["name"],
            item["category"] or "",
            item["batch_no"] or "",
            item["quantity"],
            item["purchase_date"] or "",
            item["expiry_date"],
            item["status"]
        ])

    for column in sheet.columns:
        max_length = max(
            len(str(cell.value or "")) for cell in column
        )
        sheet.column_dimensions[column[0].column_letter].width = (
            min(max_length + 3, 35)
        )

    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name="MEDBAY_Inventory.xlsx",
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )


@app.route("/analytics")
@login_required
def analytics():
    rows = get_db().execute(
        "SELECT * FROM medicines WHERE user_id=? ORDER BY expiry_date ASC",
        (session["user_id"],)
    ).fetchall()

    items = [dict(row) for row in rows]

    summary = {
        "total_items": len(items),
        "total_units": sum(int(x["quantity"] or 0) for x in items),
        "low_stock": sum(
            1 for x in items if 0 < int(x["quantity"] or 0) <= 10
        ),
        "out_of_stock": sum(
            1 for x in items if int(x["quantity"] or 0) == 0
        ),
        "expired": sum(
            1 for x in items
            if medicine_status(x["expiry_date"]) == "Expired"
        ),
        "expiring": sum(
            1 for x in items
            if medicine_status(x["expiry_date"]) == "Expiring Soon"
        ),
        "safe": sum(
            1 for x in items
            if medicine_status(x["expiry_date"]) == "Safe"
        )
    }

    categories = {}
    for item in items:
        key = item["category"] or "Uncategorized"
        categories[key] = categories.get(key, 0) + int(
            item["quantity"] or 0
        )

    return render_template(
        "analytics.html",
        summary=summary,
        categories=sorted(
            categories.items(),
            key=lambda x: x[1],
            reverse=True
        )[:8]
    )


@app.route("/alerts")
@login_required
def alerts():
    rows = get_db().execute(
        "SELECT * FROM medicines WHERE user_id=? ORDER BY expiry_date ASC",
        (session["user_id"],)
    ).fetchall()

    alerts_list = []

    for row in rows:
        status = medicine_status(row["expiry_date"])

        if status != "Safe":
            alerts_list.append({
                "kind": status,
                "message": (
                    f"{row['name']} · Batch "
                    f"{row['batch_no'] or '—'} · Expiry {row['expiry_date']}"
                )
            })

        if 0 < int(row["quantity"] or 0) <= 10:
            alerts_list.append({
                "kind": "Low stock",
                "message": (
                    f"{row['name']} · Only {row['quantity']} units left"
                )
            })

        if int(row["quantity"] or 0) == 0:
            alerts_list.append({
                "kind": "Out of stock",
                "message": f"{row['name']} · Stock is empty"
            })

    return render_template("alerts.html", alerts=alerts_list)


@app.route("/manifest.json")
def manifest():
    return app.send_static_file("manifest.json")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
