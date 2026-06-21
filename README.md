# 💳 PayFlowX – Fintech Payment Gateway Simulation System

A modular, production-style backend payment gateway simulation built with **Python, Flask, and SQLite**. Inspired by real-world fintech systems such as Stripe, Razorpay, and Juspay, PayFlowX simulates the full lifecycle of payment processing — including authentication, transaction state management, failure simulation, refunds, asynchronous webhooks, and analytics — with the rigor of a real backend system.

**Version:** 2.0.0 — validated, polished, and expanded with deeper testing and documentation.

---

## 🚀 Quick Start

```
git clone https://github.com/KrithikaDevadiga444/PayFlowX.git
cd PayFlowX

python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # Linux/macOS

pip install -r requirements.txt
python app.py
```

Server runs at: `http://127.0.0.1:5000`

Run tests:
```
pytest -v
```

---

## 🎯 Problem Statement

Modern payment gateways must handle payment processing, authentication and authorization, refund management, transaction tracking, merchant onboarding, webhook notifications, and analytics and reporting. PayFlowX recreates these functionalities in a simplified but realistic environment for developers and learners to understand payment infrastructure end-to-end.

---

## ✨ Features

### 🔐 Authentication
- Merchant signup & login
- JWT-based authentication and API key authentication
- Secure password hashing

### 💳 Payment Processing & State Machine
Full transaction lifecycle with enforced state transitions:
```
PENDING → SUCCESS / FAILED
SUCCESS → PARTIALLY_REFUNDED / FULLY_REFUNDED
PARTIALLY_REFUNDED → PARTIALLY_REFUNDED / FULLY_REFUNDED
```
Illegal state transitions are blocked and raise a `400 INVALID_TRANSITION` error, mirroring how real gateways (Stripe, Juspay) track charge lifecycle. Refunds don't create new payment records — they transition the parent transaction.

### 🛡️ Multi-Tier Failure Simulation Engine
| Priority | Rule | Result |
|---|---|---|
| 1 (hard) | amount > 5000 | FAILED / AMOUNT_LIMIT_EXCEEDED |
| 1 (hard) | Card ending 0000 | FAILED / CARD_DECLINED |
| 1 (hard) | Invalid payment_method | HTTP 400 |
| 2 | `X-Simulate-Status` header | Override status |
| 3 | Decimal/card suffix rules (.99, .50, .44, 1111, 2222) | Triggered outcomes |

Hard rules run first, like real gateway risk checks; header/decimal rules act as QA automation triggers.

### 🔄 Refund Management
Full and partial refunds, refund tracking, and refund validation tied directly into the transaction state machine.

### 📡 Asynchronous Webhook System
- Webhook URL stored at signup / profile update
- Async POST notifications on payment success/failure/pending/refund
- 3 retries with exponential backoff (1s → 2s → 4s), run in daemon threads so webhook delivery never blocks the payment API
- All attempts logged in `webhook_logs` with `wh_<uuid>` IDs for full auditability

### 📊 Analytics API
`GET /api/v1/analytics/summary` — returns total transactions, success/failure counts, total refunded, and net revenue (gross successful charges minus refunds). Supports both JWT and merchant-key authentication.

### 🔍 Filtering & Pagination
`GET /api/v1/payments/history?status=SUCCESS&start_date=...&end_date=...&limit=20&offset=0` — efficient `COUNT` + `LIMIT/OFFSET` queries with composite database indexes, returning `total_count`, `has_more`, `count`, and `data`.

### 🚦 Middleware
- Custom in-memory rate limiting (100 requests/minute per IP)
- Optional latency simulation (`X-Simulate-Latency` header) for realistic payment delay testing
- Centralized request validation and error handling

### 📝 Structured Logging & Error Handling
JSON-structured logs to console and a rotating log file (`payflowx.log`, 10MB), recording every payment, refund, and webhook attempt. All API errors follow a standardized shape:
```json
{ "error": "ERROR_TYPE", "message": "Human readable message" }
```

### 📖 Self-Documenting API
`GET /api/v1/docs` — returns the full API specification: endpoints, sample payloads, error codes, status lifecycle, webhook events, and ID formats.

### 🧪 Testing
15 pytest integration tests covering authentication, payments, failure simulation, refunds, analytics, webhooks/retries, state transitions, pagination, API docs, ID formats, error format, and date filters. A Postman collection is also included for manual/API testing.

---

## 🛠 Tech Stack

| Category | Technologies |
|---|---|
| Backend | Python, Flask |
| Database | SQLite |
| Authentication | JWT, API Keys |
| Testing | Pytest, Postman / Thunder Client |
| Version Control | Git, GitHub |

---

## 📂 Project Structure

```
PayFlowX/
├── app.py                      # App factory, middleware, blueprints, error handlers
├── requirements.txt
├── README.md
├── database/                   # db.py, schema.sql
├── models/                     # user, transaction, refund, webhook_log
├── routes/                     # auth, payment, webhook, analytics blueprints
├── services/                   # auth, payment, webhook, analytics business logic
├── utils/                      # helpers, api_docs, errors, security
└── tests/                      # test_api.py, Postman collection
```

---

## 🔄 System Workflow

```
Merchant Registration/Login
        ↓
   Authentication
        ↓
   Payment Request
        ↓
Transaction Processing (State Machine)
        ↓
Failure Simulation Engine
        ↓
Webhook Notification (async, retried)
        ↓
Analytics Dashboard
```

---

## 📡 Main API Endpoints

**Authentication**
| Method | Endpoint |
|---|---|
| POST | `/api/v1/auth/signup` |
| POST | `/api/v1/auth/login` |

**Payments**
| Method | Endpoint |
|---|---|
| POST | `/api/v1/payments` |
| GET | `/api/v1/payments/<transaction_id>` |
| POST | `/api/v1/payments/<transaction_id>/refund` |
| GET | `/api/v1/payments/history` |

**Webhooks**
| Method | Endpoint |
|---|---|
| GET | `/api/v1/webhooks/logs` |

**Analytics**
| Method | Endpoint |
|---|---|
| GET | `/api/v1/analytics/summary` |

**Docs & Health**
| Method | Endpoint |
|---|---|
| GET | `/api/v1/docs` |
| GET | `/health` |

---

## 💡 Key Highlights

- Enforced transaction state machine with illegal-transition protection
- Multi-tier payment failure simulation engine
- Asynchronous webhook dispatcher with retry + exponential backoff and audit logging
- Merchant analytics with net revenue calculation
- Paginated, filterable transaction history with DB indexing
- Structured JSON logging and standardized error responses
- Custom rate limiting and latency simulation middleware
- 15 passing pytest integration tests

---

## 📸 Future Enhancements

- PostgreSQL integration
- Docker deployment
- Payment gateway sandbox UI
- Email notifications
- Admin dashboard
- Swagger API documentation
- CI/CD pipeline using GitHub Actions

---

## 👩‍💻 Author

**Krithika Devadiga**
GitHub: https://github.com/KrithikaDevadiga444
LinkedIn: https://www.linkedin.com/in/krithika-devadiga-7322592ba/
