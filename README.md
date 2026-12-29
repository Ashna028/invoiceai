# InvoiceAI — Smart Invoicing for Small Businesses

InvoiceAI is a full-stack web app that helps freelancers plus small businesses stay on top of their money. It tracks every invoice from draft to paid. It logs business expenses beside income. It also scores each unpaid invoice for late-payment risk so follow-ups happen before cash flow gets tight.

## The problem

Many small businesses still track invoices in spreadsheets or chat threads. Due dates get missed. Overdue payments pile up quietly. Owners rarely know how much cash will actually land next month. InvoiceAI fixes that with one clear money dashboard.

## Features

- **Secure login** with hashed passwords plus session handling
- **Live money dashboard** showing collected, outstanding, overdue plus net position
- **Payment-risk score** on every unpaid invoice with Low, Medium or High bands
- **30-day cash-flow forecast** weighted by payment risk
- **Invoice management** with automatic numbering, tax calculation, search, status filters plus one-click mark-as-paid
- **Expense tracking** with category breakdowns plus recent spending
- **Client records** that feed straight into the invoice form
- **Revenue chart** grouping collected money by month
- **REST API** for summary data, invoices, expenses plus clients
- **CSV export** of the full invoice list
- **Seeded demo data** with 6 clients, 14 invoices plus 8 expenses so the dashboard feels alive on first login
- **Aesthetic responsive design** with a light emerald plus gold money theme, a ledger-style forecast panel with a collection ring, icon stat cards, client avatar initials plus a dark mode toggle that works on phones, tablets plus desktops

## How the risk score works

Each unpaid invoice gets a score from 0 to 100. The score rises when the due date passes. It also rises when the same client already has overdue invoices. Larger invoice amounts add a small extra weight. The forecast then counts risky invoices at a discount. Money that looks likely to arrive late counts for less in the 30-day outlook.

## Tech stack

- Python with Flask for the backend
- SQLite for storage
- Vanilla JavaScript plus custom CSS for the frontend
- Pytest test suite covering auth, totals, risk scoring, invoice creation, payments, expenses, clients plus CSV export

## Run it locally

```bash
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000 in your browser.

Demo login:

- Email: `demo@invoiceai.app`
- Password: `demo1234`

## Run the tests

```bash
python -m pytest tests/ -q
```

## API overview

| Route | Method | Purpose |
| --- | --- | --- |
| `/api/summary` | GET | Dashboard totals, forecast, charts plus lists |
| `/api/invoices` | GET / POST | List invoices or create a new one |
| `/api/invoices/<id>/pay` | POST | Mark an invoice as paid |
| `/api/expenses` | POST | Add an expense |
| `/api/clients` | POST | Add a client |
| `/export/invoices.csv` | GET | Download invoices as CSV |

## Use case

A freelance designer, a small agency or a local services business can run daily billing from this one screen. The owner sees who owes money, who looks likely to pay late plus how much cash should arrive soon. That makes follow-up calls earlier, calmer plus far more effective.

## Author

Built by Ashna Irfan, BS Artificial Intelligence student at Green International University, Lahore. Focus areas include Computer Vision, Machine Learning plus practical web development for real business problems.
