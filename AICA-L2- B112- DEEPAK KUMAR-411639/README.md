# 🏛️ D I T & Company. — CA Firm Task Delegation App

A complete Python & Streamlit Task Delegation, Practice Tracking, and Billing Automation application built specifically for **D I T & Company. (Chartered Accountants)** with a persistent SQLite database backend.

---

## ✨ Key Features Implemented

### 1. 🔐 Authentication & Strict Authorization
- **Login & Sign Up Portal**: Email ID and password authentication (PBKDF2-HMAC-SHA256 salted password hashing).
- **First User = Admin by Default**: The very first user who signs up is automatically designated as the Firm Administrator.
- **Admin-Controlled Employee Onboarding**: Admin adds employees with their Email IDs, Roles (`Partner`, `Manager`, `Tax Consultant`, `Audit Executive`, `Accountant`, `Paid Assistant`, `Articles`), and hourly billable rates.
- **Allowlist Enforcement**: Employees must sign up using the exact email ID added by Admin; any unlisted email ID is blocked from signing up.
- **Full Auth Audit Logs**: Every sign-up, successful sign-in, failed login, and rejected sign-up attempt is recorded in the `auth_logs` database table.

### 2. 👥 Role-Based Access Control (RBAC)
- **Admin Dashboard**: Full access to Visual Dashboard, Team Member Wise view, Task Wise view, Analytics, Employee Management, Task Library, Recurring Task Scheduler, Email-to-Task Importer, and Billing App Connector.
- **Employee Workspace**: Employees can **only see and edit pending/active tasks allocated to themselves** — other team members' tasks, firm analytics, and billing configurations remain completely hidden.

### 3. 📚 Standard CA Firm Task Library & Custom Tasks
Pre-loaded with 16 common CA office tasks (GSTR-1, GSTR-3B, GSTR-9/9C, TDS 24Q/26Q/27Q, ITR-1 to 7, Tax Audit u/s 44AB, Statutory Audit u/s 143, Internal Audit, Advance Tax, ROC AOC-4 & MGT-7, Monthly Bookkeeping, Payroll/PF/ESIC, Notice Replies, Incorporation) plus the ability for Admin to add custom standard tasks.

### 4. 🔄 Automatic Recurring Task Engine
- Ask whether a task is repetitive (`Yes`/`No`) and choose its frequency (`Daily`, `Weekly`, `Monthly`, `Quarterly`, `Half-Yearly`, `Annually`).
- Automatically creates due recurring task instances on sign-in / dashboard load (or manually via the scheduler tab) without duplicating cycles.

### 5. 💰 Role & Handler-Based Billable Engine
- Automatic hourly billing rate tied to who handles the work (`Partner`: ₹5,000/hr, `Manager`: ₹2,500/hr, `Tax Consultant`: ₹2,000/hr, `Audit Executive`: ₹1,500/hr, `Accountant`: ₹1,200/hr, `Paid Assistant`: ₹800/hr, `Articles`: ₹400/hr — customizable per employee).
- Reassigning a task automatically updates its hourly rate and recalculates the billable fee.

### 6. 📧 Email-to-Task Importer
- **Live IMAP Sync**: Connect to Gmail / Outlook / Custom IMAP server over SSL to fetch unread/recent emails and convert them into tasks.
- **`.eml` Upload & Raw Email Paste**: Parse emails offline to automatically infer client name, CA category, priority, and due date before allocating.

### 7. 💳 Billing App Connector
- Configurable connection to external billing software via **REST Webhook / API (HTTP POST JSON with Bearer Token)**, plus one-click export in **CSV**, **Excel (.xlsx)**, and **JSON** formats with SAC Code (`998221`) and GST calculation.

---

## 📂 Project Structure

```text
CA Office Automation/
├── app.py                     # Main Streamlit application
├── run_app.py                 # Launcher script
├── requirements.txt           # Python dependencies
├── README.md                  # Documentation
├── data/
│   └── dit_company.db         # SQLite database (auto-created on first run)
├── database/
│   ├── __init__.py
│   └── db.py                  # Database schema & standard CA task templates
├── services/
│   ├── __init__.py
│   ├── auth_service.py        # Signup (first=Admin, allowlist), Login, Auth Logs
│   ├── employee_service.py    # Employee CRUD, roles & hourly billing rates
│   ├── task_service.py        # Task allocation, RBAC queries, analytics
│   ├── recurring_service.py   # Automatic recurring task scheduler
│   ├── email_service.py       # IMAP + .eml / text email parser -> tasks
│   └── billing_service.py     # Billing calculations, API push & CSV/Excel/JSON exports
└── tests/
    └── test_dit_app.py        # Comprehensive automated test suite
```

---

## 🚀 How to Run

1. **Install dependencies** (if not already installed):
   ```bash
   pip install -r requirements.txt
   ```
2. **Launch the application**:
   ```bash
   python run_app.py
   ```
   *(Or `streamlit run app.py`)*
3. **First-time login**:
   - Open `http://localhost:8501` in your browser.
   - Go to **Sign Up** and register the first user — this user automatically becomes the **Admin** of **D I T & Company.**
   - Log in as Admin, add your team members in **Employees & Task Library**, and they can now sign up with their registered email IDs!

## 🧪 Run Automated Tests
```bash
python -m unittest tests/test_dit_app.py
```
