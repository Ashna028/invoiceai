import os
import sys
import tempfile
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["INVOICEAI_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import app as invoiceai  # noqa: E402


def client():
    invoiceai.app.config["TESTING"] = True
    return invoiceai.app.test_client()


def login(c):
    return c.post("/login", json={"email": "demo@invoiceai.app",
                                  "password": "demo1234"})


def test_login_required():
    c = client()
    assert c.get("/api/summary").status_code == 401
    assert c.post("/login", json={"email": "demo@invoiceai.app",
                                  "password": "wrong"}).status_code == 401


def test_summary_totals():
    c = client()
    assert login(c).status_code == 200
    data = c.get("/api/summary").get_json()
    assert data["invoice_count"] >= 14
    assert data["collected"] > 0
    assert data["outstanding"] > 0
    assert data["overdue_count"] >= 1
    assert 0 < data["forecast_30d"] <= data["outstanding"]
    assert data["net"] == round(data["collected"] - data["expenses_total"], 2)


def test_create_invoice_with_tax():
    c = client()
    login(c)
    due = (date.today() + timedelta(days=10)).isoformat()
    r = c.post("/api/invoices", json={"client_id": 1, "service": "Logo design",
                                      "amount": 1000, "tax_rate": 10,
                                      "due_date": due, "status": "sent"})
    assert r.status_code == 201
    rows = c.get("/api/invoices").get_json()
    created = [i for i in rows if i["number"] == r.get_json()["number"]][0]
    assert created["total"] == 1100.0
    assert created["effective_status"] == "sent"


def test_bad_invoice_rejected():
    c = client()
    login(c)
    r = c.post("/api/invoices", json={"client_id": 999, "service": "X",
                                      "amount": 100, "due_date": "2026-01-01"})
    assert r.status_code == 400
    r = c.post("/api/invoices", json={"client_id": 1, "service": "X",
                                      "amount": -5, "due_date": "2026-01-01"})
    assert r.status_code == 400


def test_mark_paid_moves_money():
    c = client()
    login(c)
    before = c.get("/api/summary").get_json()
    unpaid = [i for i in before["invoices"]
              if i["effective_status"] != "paid"][0]
    assert c.post("/api/invoices/%d/pay" % unpaid["id"]).status_code == 200
    after = c.get("/api/summary").get_json()
    assert after["collected"] == round(before["collected"] + unpaid["total"], 2)
    assert c.post("/api/invoices/%d/pay" % unpaid["id"]).status_code == 404


def test_expense_and_client_creation():
    c = client()
    login(c)
    assert c.post("/api/expenses", json={"title": "Hosting", "category": "Hosting",
                                         "amount": 25}).status_code == 201
    assert c.post("/api/expenses", json={"title": "", "amount": 25}).status_code == 400
    r = c.post("/api/clients", json={"name": "Test Client", "company": "Test Co",
                                     "email": "t@test.co"})
    assert r.status_code == 201
    assert c.post("/api/clients", json={"name": ""}).status_code == 400


def test_risk_scoring():
    today = date.today()
    overdue = {"status": "sent", "amount": 6000, "tax_rate": 0,
               "due_date": (today - timedelta(days=20)).isoformat()}
    fresh = {"status": "sent", "amount": 500, "tax_rate": 0,
             "due_date": (today + timedelta(days=25)).isoformat()}
    paid = dict(fresh, status="paid")
    assert invoiceai.payment_risk(overdue, late_count=2, today=today) >= 65
    assert invoiceai.payment_risk(fresh, today=today) < 35
    assert invoiceai.payment_risk(paid, today=today) == 0


def test_csv_export():
    c = client()
    login(c)
    r = c.get("/export/invoices.csv")
    assert r.status_code == 200
    assert b"INV-1001" in r.data
    assert b"Payment risk" in r.data
