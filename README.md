# BorrowBack — Personal Lending Tracker

**Tagline:** *Never forget money you've lent.*

BorrowBack is a full-stack personal lending tracker built with Python, Flask, SQLite, ReportLab, and Vanilla JavaScript. It helps individuals track money lent to friends, family, colleagues, and roommates—with partial repayments, automatic status calculation, polite reminders, WhatsApp click-to-chat message generation, borrower confirmation links, PDF digital receipts, analytics reports, and Free/Premium plan enforcement.

---

## Tech Stack

- **Backend:** Python 3, Flask, Flask-SQLAlchemy, Flask-Login, Flask-WTF (CSRF), Werkzeug password hashing
- **Database:** SQLite (`PRAGMA foreign_keys=ON`, decimal-safe integer paise storage)
- **PDF Generation:** ReportLab (`DejaVuSans` Unicode font support for `₹`)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Bootstrap Icons, Chart.js

---

## Project Structure

```text
BorrowBack/
├── app/
│   ├── __init__.py              # Flask app factory, SQLite FK pragma, CLI commands
│   ├── config.py                # Development, Testing, Production configs
│   ├── extensions.py            # SQLAlchemy, LoginManager, CSRFProtect
│   ├── seed.py                  # Optional development demo-data seeder
│   ├── models/
│   │   ├── user.py              # User accounts & password reset hashes
│   │   ├── borrower.py          # Borrowers belonging to a user
│   │   ├── loan.py              # Loans with integer paise & computed status
│   │   ├── repayment.py         # Partial/full repayments & correction tracking
│   │   ├── confirmation.py      # Hashed confirmation tokens & audit history
│   │   ├── reminder.py          # Scheduled & due repayment reminders
│   │   ├── subscription.py      # Free / Premium Monthly / Premium Annual plans
│   │   └── audit_log.py         # Immutable security & financial audit trail
│   ├── routes/
│   │   ├── auth.py              # Auth pages, REST API, data export, account deletion
│   │   ├── dashboard.py         # Dashboard stats & charts API
│   │   ├── borrowers.py         # Borrower CRUD, search, filter, detail history
│   │   ├── loans.py             # Loan CRUD, sort/filter, PDF receipt download
│   │   ├── repayments.py        # Transactional repayment CRUD
│   │   ├── confirmations.py     # Confirmation link generator & public confirm/dispute
│   │   ├── reminders.py         # Reminders CRUD & WhatsApp message generator
│   │   ├── reports.py           # Period reports, CSV & PDF exports
│   │   └── subscriptions.py     # Plan billing, mock checkout, verified webhook
│   ├── services/                # Business logic, PDF generation, reporting, audit
│   ├── utils/                   # Paise money helpers, date helpers, validators, rate limiter
│   ├── templates/               # Jinja2 HTML templates
│   └── static/                  # CSS stylesheets and Vanilla JS modules
├── instance/                    # SQLite database directory (borrowback.db)
├── tests/                       # Pytest automated test suite
├── .env.example
├── .gitignore
├── requirements.txt
├── run.py
├── README.md
└── LICENSE
```

---

## Local Development Setup

1. **Create and activate a virtual environment**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```
   Update `SECRET_KEY` in `.env` with a strong random string.

4. **Initialize the SQLite database**
   ```bash
   flask --app run.py init-db
   ```

5. *(Optional)* **Seed sample development data**
   ```bash
   flask --app run.py seed-demo
   ```
   This creates a development account (`demo@borrowback.local` / `DemoPassword123`) with sample borrowers, loans, repayments, and a confirmation link.

6. **Run the development server**
   ```bash
   python run.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

---

## Running Automated Tests

```bash
.venv/bin/pytest -v
```

---

## Production Deployment

1. **Environment variables**
   Set production values in `.env` or your process manager:
   ```env
   FLASK_ENV=production
   SECRET_KEY=<strong-64-char-random-secret>
   SESSION_COOKIE_SECURE=true
   DATABASE_URL=sqlite:////var/lib/borrowback/borrowback.db
   PAYMENT_MODE=razorpay
   RAZORPAY_KEY_ID=<your-key-id>
   RAZORPAY_KEY_SECRET=<your-key-secret>
   RAZORPAY_WEBHOOK_SECRET=<your-webhook-secret>
   ```

2. **Run with Gunicorn behind HTTPS (Nginx / Caddy reverse proxy)**
   ```bash
   gunicorn -w 2 -b 127.0.0.1:8000 "run:app"
   ```
   Ensure TLS termination sets `X-Forwarded-Proto: https` and `SESSION_COOKIE_SECURE=true` is enabled so session cookies are transmitted only over HTTPS.

3. **Persistent Storage & Backups**
   - Store `borrowback.db` on persistent disk outside ephemeral container filesystems.
   - Schedule automated online SQLite backups using `sqlite3 /var/lib/borrowback/borrowback.db ".backup '/backups/borrowback-$(date +%F).db'"` so writes are safely snapshotted.
   - Enable structured stdout/stderr logging in Gunicorn (`--access-logfile - --error-logfile -`) and monitor 5xx errors and disk usage.

4. **SQLite Limitations & Migrating to PostgreSQL**
   - SQLite allows one writer at a time (database-level write lock) and is ideal for single-instance MVPs and moderate traffic.
   - When scaling to multiple application workers/nodes or high concurrent writes:
     1. Provision PostgreSQL and install `psycopg[binary]`.
     2. Update `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/borrowback`.
     3. Initialize tables via SQLAlchemy/Flask-Migrate (`alembic`) and migrate existing rows from SQLite. Because BorrowBack uses standard SQLAlchemy models and integer paise columns, no business logic changes are required.
