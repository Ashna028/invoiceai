"""InvoiceAI - invoice plus expense manager for small businesses.

A full-stack Flask app with session login, a live money dashboard,
invoice tracking, expense logging, client records, a payment-risk
score for every unpaid invoice plus a 30-day cash-flow forecast.
"""
import csv
import io
import os
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import (Flask, Response, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "invoiceai-dev-key-change-me")
DB_PATH = os.environ.get("INVOICEAI_DB",
                         os.path.join(os.path.dirname(__file__), "invoiceai.db"))

DEMO_EMAIL = "demo@invoiceai.app"
DEMO_PASSWORD = "demo1234"


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def money(value):
    return round(float(value or 0), 2)


def invoice_total(row):
    return money(row["amount"] * (1 + row["tax_rate"] / 100.0))


def effective_status(row, today=None):
    today = today or date.today()
    if row["status"] == "paid":
        return "paid"
    if row["status"] == "sent" and row["due_date"] < today.isoformat():
        return "overdue"
    return row["status"]


def payment_risk(row, late_count=0, today=None):
    """Score 0-100: how likely this invoice is to be paid late."""
    today = today or date.today()
    if row["status"] == "paid":
        return 0
    due = date.fromisoformat(row["due_date"])
    days = (due - today).days
    score = 18
    if days < 0:
        score += min(48, abs(days) * 2)
    elif days <= 3:
        score += 14
    elif days <= 7:
        score += 7
    score += min(20, late_count * 7)
    total = invoice_total(row)
    if total >= 5000:
        score += 8
    elif total >= 2000:
        score += 4
    if row["status"] == "draft":
        score += 6
    return max(2, min(97, score))


def risk_band(score):
    if score >= 65:
        return "High"
    if score >= 35:
        return "Medium"
    return "Low"


def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password TEXT);
    CREATE TABLE IF NOT EXISTS clients(
        id INTEGER PRIMARY KEY, name TEXT, email TEXT, company TEXT);
    CREATE TABLE IF NOT EXISTS invoices(
        id INTEGER PRIMARY KEY, number TEXT UNIQUE, client_id INTEGER,
        service TEXT, amount REAL, tax_rate REAL, issue_date TEXT,
        due_date TEXT, status TEXT, paid_date TEXT);
    CREATE TABLE IF NOT EXISTS expenses(
        id INTEGER PRIMARY KEY, title TEXT, category TEXT, amount REAL,
        expense_date TEXT);
    """)
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed(conn)
    conn.commit()
    conn.close()


def seed(conn):
    today = date.today()
    conn.execute("INSERT INTO users(name,email,password) VALUES(?,?,?)",
                 ("Demo Owner", DEMO_EMAIL, generate_password_hash(DEMO_PASSWORD)))
    clients = [
        ("Sara Khan", "sara@brightstudio.co", "Bright Studio"),
        ("Ali Raza", "ali@novatech.io", "NovaTech"),
        ("Emily Carter", "emily@carterlaw.com", "Carter Law"),
        ("Usman Tariq", "usman@freshmart.pk", "FreshMart"),
        ("Lena Hoffmann", "lena@hoffmann.design", "Hoffmann Design"),
        ("Bilal Ahmed", "bilal@swiftlogistics.com", "Swift Logistics"),
    ]
    conn.executemany("INSERT INTO clients(name,email,company) VALUES(?,?,?)", clients)
    # number, client, service, amount, tax, issued days ago, due in days, status
    rows = [
        ("INV-1001", 1, "Brand identity design", 1800, 0, 62, -32, "paid"),
        ("INV-1002", 2, "AI chatbot build", 4200, 5, 55, -25, "paid"),
        ("INV-1003", 3, "Website redesign", 2600, 0, 48, -18, "paid"),
        ("INV-1004", 4, "Inventory dashboard", 1500, 5, 40, -10, "paid"),
        ("INV-1005", 5, "Landing page design", 950, 0, 34, -4, "paid"),
        ("INV-1006", 6, "Dispatch automation", 3100, 5, 30, 0, "sent"),
        ("INV-1007", 1, "Social media kit", 750, 0, 26, -9, "sent"),
        ("INV-1008", 2, "Data pipeline setup", 3800, 5, 21, 9, "sent"),
        ("INV-1009", 3, "SEO audit report", 620, 0, 16, -3, "sent"),
        ("INV-1010", 4, "POS integration", 2200, 5, 12, 18, "sent"),
        ("INV-1011", 5, "Portfolio website", 1400, 0, 8, 22, "sent"),
        ("INV-1012", 6, "Monthly support plan", 900, 5, 4, 26, "draft"),
        ("INV-1013", 1, "Pitch deck design", 540, 0, 2, 28, "draft"),
        ("INV-1014", 2, "ML price predictor", 4600, 5, 1, 29, "draft"),
    ]
    for number, cid, service, amount, tax, issued_ago, due_in, status in rows:
        issue = today - timedelta(days=issued_ago)
        due = today + timedelta(days=due_in)
        paid = (due - timedelta(days=2)).isoformat() if status == "paid" else None
        conn.execute(
            "INSERT INTO invoices(number,client_id,service,amount,tax_rate,"
            "issue_date,due_date,status,paid_date) VALUES(?,?,?,?,?,?,?,?,?)",
            (number, cid, service, amount, tax, issue.isoformat(),
             due.isoformat(), status, paid))
    expenses = [
        ("Figma subscription", "Software", 15, 20),
        ("Cloud hosting", "Hosting", 49, 18),
        ("Freelance illustrator", "Contractors", 320, 15),
        ("Office internet", "Utilities", 35, 12),
        ("Meta ads test", "Marketing", 120, 9),
        ("Accounting tool", "Software", 29, 6),
        ("Team lunch", "Operations", 64, 3),
        ("Domain renewals", "Hosting", 38, 1),
    ]
    for title, category, amount, days_ago in expenses:
        conn.execute(
            "INSERT INTO expenses(title,category,amount,expense_date) VALUES(?,?,?,?)",
            (title, category, amount, (today - timedelta(days=days_ago)).isoformat()))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            if request.path.startswith("/api/"):
                return jsonify(error="Login required"), 401
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def all_invoices(conn):
    rows = conn.execute(
        "SELECT i.*, c.name AS client_name, c.company AS client_company "
        "FROM invoices i JOIN clients c ON c.id=i.client_id "
        "ORDER BY i.due_date").fetchall()
    late = {}
    today = date.today()
    for r in rows:
        if effective_status(r, today) == "overdue":
            late[r["client_id"]] = late.get(r["client_id"], 0) + 1
    result = []
    for r in rows:
        item = dict(r)
        item["total"] = invoice_total(r)
        item["effective_status"] = effective_status(r, today)
        item["risk"] = payment_risk(r, late.get(r["client_id"], 0), today)
        item["risk_band"] = risk_band(item["risk"])
        item["days_to_due"] = (date.fromisoformat(r["due_date"]) - today).days
        result.append(item)
    return result


def summary_data():
    conn = db()
    invoices = all_invoices(conn)
    expenses = [dict(r) for r in conn.execute(
        "SELECT * FROM expenses ORDER BY expense_date DESC")]
    clients = [dict(r) for r in conn.execute("SELECT * FROM clients ORDER BY name")]
    conn.close()
    paid = [i for i in invoices if i["effective_status"] == "paid"]
    unpaid = [i for i in invoices if i["effective_status"] != "paid"]
    overdue = [i for i in invoices if i["effective_status"] == "overdue"]
    collected = money(sum(i["total"] for i in paid))
    outstanding = money(sum(i["total"] for i in unpaid))
    spent = money(sum(e["amount"] for e in expenses))
    # Expected collections in the next 30 days, weighted by payment risk.
    horizon = date.today() + timedelta(days=30)
    forecast = money(sum(
        i["total"] * (1 - i["risk"] / 100.0) for i in unpaid
        if date.fromisoformat(i["due_date"]) <= horizon))
    by_month = {}
    for i in paid:
        key = (i["paid_date"] or i["issue_date"])[:7]
        by_month[key] = money(by_month.get(key, 0) + i["total"])
    by_category = {}
    for e in expenses:
        by_category[e["category"]] = money(by_category.get(e["category"], 0) + e["amount"])
    top_risk = sorted(unpaid, key=lambda i: -i["risk"])[:3]
    return {
        "collected": collected,
        "outstanding": outstanding,
        "overdue_total": money(sum(i["total"] for i in overdue)),
        "overdue_count": len(overdue),
        "expenses_total": spent,
        "net": money(collected - spent),
        "forecast_30d": forecast,
        "invoice_count": len(invoices),
        "paid_count": len(paid),
        "client_count": len(clients),
        "collection_rate": round(100 * len(paid) / len(invoices)) if invoices else 0,
        "revenue_by_month": [{"month": k, "total": v}
                             for k, v in sorted(by_month.items())],
        "expenses_by_category": [{"category": k, "total": v} for k, v in
                                 sorted(by_category.items(), key=lambda x: -x[1])],
        "top_risk": top_risk,
        "invoices": invoices,
        "expenses": expenses,
        "clients": clients,
    }


@app.route("/")
@login_required
def index():
    return render_template("index.html", user=session.get("user_name", "Owner"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.get_json(silent=True) or request.form
        conn = db()
        user = conn.execute("SELECT * FROM users WHERE email=?",
                            ((data.get("email") or "").strip().lower(),)).fetchone()
        conn.close()
        if user and check_password_hash(user["password"], data.get("password") or ""):
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            return jsonify(ok=True)
        return jsonify(error="Wrong email or password"), 401
    return render_template("index.html", user=None)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/api/summary")
@login_required
def api_summary():
    return jsonify(summary_data())


@app.route("/api/invoices", methods=["GET", "POST"])
@login_required
def api_invoices():
    if request.method == "GET":
        return jsonify(summary_data()["invoices"])
    data = request.get_json(force=True)
    try:
        amount = float(data["amount"])
        tax = float(data.get("tax_rate") or 0)
        due = date.fromisoformat(data["due_date"])
        client_id = int(data["client_id"])
        service = str(data["service"]).strip()
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Please fill service, amount, client plus due date"), 400
    if amount <= 0 or not service:
        return jsonify(error="Amount must be above zero"), 400
    conn = db()
    if not conn.execute("SELECT 1 FROM clients WHERE id=?", (client_id,)).fetchone():
        conn.close()
        return jsonify(error="Client not found"), 400
    count = conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0]
    number = "INV-%d" % (1001 + count)
    while conn.execute("SELECT 1 FROM invoices WHERE number=?", (number,)).fetchone():
        count += 1
        number = "INV-%d" % (1001 + count)
    conn.execute(
        "INSERT INTO invoices(number,client_id,service,amount,tax_rate,issue_date,"
        "due_date,status) VALUES(?,?,?,?,?,?,?,?)",
        (number, client_id, service, amount, tax, date.today().isoformat(),
         due.isoformat(), data.get("status") if data.get("status") in
         ("draft", "sent") else "sent"))
    conn.commit()
    conn.close()
    return jsonify(ok=True, number=number), 201


@app.route("/api/invoices/<int:invoice_id>/pay", methods=["POST"])
@login_required
def api_pay(invoice_id):
    conn = db()
    cur = conn.execute(
        "UPDATE invoices SET status='paid', paid_date=? WHERE id=? AND status!='paid'",
        (date.today().isoformat(), invoice_id))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return jsonify(error="Invoice not found or already paid"), 404
    return jsonify(ok=True)


@app.route("/api/expenses", methods=["POST"])
@login_required
def api_expenses():
    data = request.get_json(force=True)
    try:
        amount = float(data["amount"])
        title = str(data["title"]).strip()
        category = str(data.get("category") or "Operations").strip()
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Please fill title plus amount"), 400
    if amount <= 0 or not title:
        return jsonify(error="Amount must be above zero"), 400
    conn = db()
    conn.execute("INSERT INTO expenses(title,category,amount,expense_date) "
                 "VALUES(?,?,?,?)",
                 (title, category, amount, date.today().isoformat()))
    conn.commit()
    conn.close()
    return jsonify(ok=True), 201


@app.route("/api/clients", methods=["POST"])
@login_required
def api_clients():
    data = request.get_json(force=True)
    name = str(data.get("name") or "").strip()
    if not name:
        return jsonify(error="Client name is required"), 400
    conn = db()
    cur = conn.execute("INSERT INTO clients(name,email,company) VALUES(?,?,?)",
                       (name, str(data.get("email") or "").strip(),
                        str(data.get("company") or "").strip()))
    conn.commit()
    client_id = cur.lastrowid
    conn.close()
    return jsonify(ok=True, id=client_id), 201


@app.route("/export/invoices.csv")
@login_required
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Number", "Client", "Company", "Service", "Total",
                     "Issue date", "Due date", "Status", "Payment risk %"])
    for i in summary_data()["invoices"]:
        writer.writerow([i["number"], i["client_name"], i["client_company"],
                         i["service"], i["total"], i["issue_date"],
                         i["due_date"], i["effective_status"], i["risk"]])
    return Response(output.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": "attachment; filename=invoiceai-invoices.csv"})


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
