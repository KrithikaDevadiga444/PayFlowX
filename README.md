# PayFlowX 💳 – Fintech-Grade Mock Payment Gateway

**PayFlowX** is a production-like mock payment gateway and transaction simulation backend built with **Python (Flask)** and **SQLite**. Inspired by **Stripe, Razorpay, and Juspay**, it simulates realistic payment lifecycles, failure engines, async webhooks with retries, merchant analytics, and structured audit logging.

Ideal for backend SDE portfolios, QA automation sandboxes, and fintech interview showcases.

---

## 🚀 Key Features (v2.0)

| Feature | Description |
|---------|-------------|
| **Payment Lifecycle** | `PENDING` → `SUCCESS` / `FAILED` → `PARTIALLY_REFUNDED` / `FULLY_REFUNDED` with enforced state transitions |
| **Failure Simulation Engine** | Amount limits, card suffix rules, decimal triggers, and HTTP header overrides |
| **Webhook System** | Async POST callbacks on payment/refund events with 3 retries + exponential backoff |
| **Analytics API** | Dashboard KPIs + `/analytics/summary` for revenue and transaction counts |
| **Filtering & Pagination** | Status, date range, limit/offset on payment history |
| **Structured Logging** | JSON logs to console + rotating `payflowx.log` file |
| **API Documentation** | `GET /api/v1/docs` returns full endpoint spec with sample payloads |
| **Standardized Errors** | All errors: `{ "error": "ERROR_TYPE", "message": "..." }` |
| **Dual Authentication** | JWT (dashboard) + `X-Merchant-Key` (server-to-server payments) |
| **Rate Limiting** | 100 requests/minute per IP |
| **Duplicate Prevention** | Blocks identical charges within 120 seconds |

---

## 📁 Project Structure

```text
PayFlowX/
│
├── app.py                    # App factory, middleware, error handlers, /api/v1/docs
├── requirements.txt
├── payflowx.log              # Rotating JSON log file (auto-created)
├── payflowx.db               # SQLite database (auto-created on startup)
│
├── database/
│   ├── db.py                 # Thread-safe SQLite connection & migrations
│   └── schema.sql            # Users, transactions, refunds, webhook_logs
│
├── models/
│   ├── user.py               # Merchant accounts & webhook URL storage
│   ├── transaction.py        # Payments, state machine, history queries
│   ├── refund.py             # Refund records & balance tracking
│   └── webhook_log.py        # Webhook delivery audit trail
│
├── routes/
│   ├── auth_routes.py        # Signup, login, profile, webhook URL update
│   ├── payment_routes.py     # Initiate, verify, refund, history
│   ├── webhook_routes.py     # Sandbox callback & delivery logs
│   └── analytics_routes.py     # Dashboard & summary KPIs
│
├── services/
│   ├── auth_service.py       # JWT/API key auth decorators
│   ├── payment_service.py      # Payment logic & failure simulation
│   ├── webhook_service.py      # Async webhook dispatcher + retries
│   └── analytics_service.py    # SQL aggregations
│
├── utils/
│   ├── helpers.py            # JSON logging, ID generation, validators
│   ├── api_docs.py           # API specification for /api/v1/docs
│   ├── errors.py             # Custom exceptions (InvalidTransitionError)
│   └── security.py           # Password hashing, JWT, merchant keys
│
└── tests/
    ├── test_api.py           # Pytest integration tests (15+ cases)
    └── PayFlowX.postman_collection.json
```

---

## 🛠️ Setup & Run

### Prerequisites
- Python 3.8+

### Install & Start

```bash
# Clone and enter project
cd PayFlowX

# Create virtual environment
python -m venv venv

# Activate (Windows)
venv\Scripts\activate
# Activate (macOS/Linux)
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run server
python app.py
```

Server starts at **http://127.0.0.1:5000**

### Run Tests

```bash
pytest -v
```

---

## 🔁 Payment Status Lifecycle

```
PENDING ──→ SUCCESS ──→ PARTIALLY_REFUNDED ──→ FULLY_REFUNDED
   │            │
   └──→ FAILED  └──→ FULLY_REFUNDED (full refund in one step)
```

| State | Description |
|-------|-------------|
| `PENDING` | Awaiting bank confirmation (auto-resolves on GET verify) |
| `SUCCESS` | Payment captured successfully |
| `FAILED` | Payment declined (terminal) |
| `PARTIALLY_REFUNDED` | One or more partial refunds applied |
| `FULLY_REFUNDED` | Entire amount refunded (terminal) |

Illegal transitions return HTTP 400 with `INVALID_TRANSITION`.

---

## 🎯 Failure Simulation Rules

### Priority 1: Hard Rules (cannot be overridden)

| Rule | Result | `failure_reason` |
|------|--------|------------------|
| `amount > 5000` | `FAILED` | `AMOUNT_LIMIT_EXCEEDED` |
| CARD ending in `0000` | `FAILED` | `CARD_DECLINED` |
| Invalid `payment_method` | HTTP 400 | `INVALID_REQUEST` |

Valid methods: `CARD`, `UPI`, `NETBANKING`

### Priority 2: HTTP Headers

| Header | Effect |
|--------|--------|
| `X-Simulate-Status: SUCCESS` | Force success |
| `X-Simulate-Status: FAILED` | Force failure (`SIMULATED_FAILURE`) |
| `X-Simulate-Status: PENDING` | Force pending |
| `X-Simulate-Status: INSUFFICIENT_BALANCE` | Force failure |
| `X-Simulate-Status: DECLINED` | Force card decline |
| `X-Simulate-Latency: true` | Add 100–800ms delay |

### Priority 3: Amount Decimals & Card Suffixes

| Trigger | Result |
|---------|--------|
| Amount ends in `.99` | `FAILED` – insufficient balance |
| Amount ends in `.50` | `PENDING` |
| Amount ends in `.44` | `FAILED` – gateway timeout |
| Card ends in `1111` | `FAILED` – insufficient funds |
| Card ends in `2222` | `FAILED` – expired card |

---

## 🔔 Webhook System

Merchants register a `webhook_url` at signup or via `PUT /api/v1/auth/profile/webhook`.

On payment success/failure/pending/refund, PayFlowX sends an async HTTP POST:

```json
{
  "event": "payment.success",
  "transaction_id": "tx_f47ac10b-58cc-4372-a567-0e02b2c3d479",
  "amount": 500,
  "status": "SUCCESS",
  "webhook_id": "wh_a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

| Event | Trigger |
|-------|---------|
| `payment.success` | Payment succeeds |
| `payment.failed` | Payment fails |
| `payment.pending` | Payment is pending |
| `payment.refunded` | Refund processed |

**Retry policy:** 1 initial attempt + 3 retries with exponential backoff (1s, 2s, 4s). All attempts logged in `webhook_logs` table.

**Local testing:** Set webhook URL to `http://localhost:5000/api/v1/webhooks/test-callback`

---

## 📝 API Endpoints

Full spec: **`GET /api/v1/docs`**

### Authentication

| Method | Endpoint | Auth |
|--------|----------|------|
| POST | `/api/v1/auth/signup` | None |
| POST | `/api/v1/auth/login` | None |
| GET | `/api/v1/auth/profile` | JWT |
| PUT | `/api/v1/auth/profile/webhook` | JWT |

### Payments

| Method | Endpoint | Auth |
|--------|----------|------|
| POST | `/api/v1/payments/` | Merchant Key |
| GET | `/api/v1/payments/<transaction_id>` | Merchant Key |
| POST | `/api/v1/payments/<transaction_id>/refund` | Merchant Key |
| GET | `/api/v1/payments/history` | Merchant Key |

### Analytics

| Method | Endpoint | Auth |
|--------|----------|------|
| GET | `/api/v1/analytics/dashboard` | JWT |
| GET | `/api/v1/analytics/summary` | JWT or Merchant Key |

### Webhooks

| Method | Endpoint | Auth |
|--------|----------|------|
| POST | `/api/v1/webhooks/test-callback` | None (sandbox) |
| GET | `/api/v1/webhooks/logs` | JWT |

---

## 📋 Sample Postman Requests

Import `tests/PayFlowX.postman_collection.json` into Postman/Thunder Client.

### 1. Signup Merchant

```http
POST http://localhost:5000/api/v1/auth/signup
Content-Type: application/json

{
  "username": "my_merchant",
  "password": "securepassword123",
  "webhook_url": "http://localhost:5000/api/v1/webhooks/test-callback"
}
```

### 2. Login (save token + merchant_key)

```http
POST http://localhost:5000/api/v1/auth/login
Content-Type: application/json

{
  "username": "my_merchant",
  "password": "securepassword123"
}
```

### 3. Initiate Payment

```http
POST http://localhost:5000/api/v1/payments/
X-Merchant-Key: pf_test_<your_key>
Content-Type: application/json

{
  "amount": 500,
  "currency": "INR",
  "payment_method": "CARD",
  "customer_email": "jane@example.com",
  "card_details": { "card_number": "4111111111111111" }
}
```

### 4. Simulate Failure (amount > 5000)

```http
POST http://localhost:5000/api/v1/payments/
X-Merchant-Key: pf_test_<your_key>
Content-Type: application/json

{
  "amount": 5500,
  "payment_method": "UPI",
  "customer_email": "fail@example.com"
}
```

### 5. Refund Payment

```http
POST http://localhost:5000/api/v1/payments/tx_<transaction_id>/refund
X-Merchant-Key: pf_test_<your_key>
Content-Type: application/json

{
  "amount": 100,
  "reason": "Customer return"
}
```

### 6. Payment History (filtered)

```http
GET http://localhost:5000/api/v1/payments/history?status=SUCCESS&limit=10&offset=0
X-Merchant-Key: pf_test_<your_key>
```

### 7. Analytics Summary

```http
GET http://localhost:5000/api/v1/analytics/summary
Authorization: Bearer <jwt_token>
```

**Response:**

```json
{
  "total_transactions": 10,
  "total_success": 8,
  "total_failed": 2,
  "total_refunded": 1,
  "total_revenue": 4500.00
}
```

### 8. API Documentation

```http
GET http://localhost:5000/api/v1/docs
```

### 9. Webhook Logs

```http
GET http://localhost:5000/api/v1/webhooks/logs?limit=20
Authorization: Bearer <jwt_token>
```

---

## 🆔 ID Formats

| Entity | Format | Example |
|--------|--------|---------|
| Transaction | `tx_<uuid>` | `tx_f47ac10b-58cc-4372-a567-0e02b2c3d479` |
| Refund | `rf_<uuid>` | `rf_e2b9c811-f2a4-92ef-8b7a-6d8e9f0a1b2c` |
| Webhook | `wh_<uuid>` | `wh_a1b2c3d4-e5f6-7890-abcd-ef1234567890` |
| Gateway Ref | `gw_<uuid>` | `gw_2901a1c3-...` |
| Merchant Key | `pf_test_<24hex>` | `pf_test_8f3d6232bc...` |

---

## 📊 Structured Logging

All payment, refund, and webhook events are logged as JSON to:
- **Console** (stdout)
- **File:** `payflowx.log` (10 MB rotating, 5 backups)

Example log entry:

```json
{
  "timestamp": "2026-06-21T10:30:00Z",
  "level": "INFO",
  "message": "Payment request processed",
  "merchant_id": 1,
  "transaction_id": "tx_...",
  "amount": 500,
  "status": "SUCCESS",
  "event": "payment_request"
}
```

---

## ⚠️ Error Format

All API errors follow:

```json
{
  "error": "ERROR_TYPE",
  "message": "Human readable message"
}
```

Common codes: `INVALID_REQUEST`, `UNAUTHORIZED`, `TRANSACTION_NOT_FOUND`, `DUPLICATE_TRANSACTION`, `REFUND_LIMIT_EXCEEDED`, `INVALID_TRANSITION`, `RATE_LIMIT_EXCEEDED`

---

## ☁️ Deployment

Add `gunicorn` to requirements and use:

```bash
gunicorn "app:create_app()" --bind 0.0.0.0:5000
```

Set environment variables: `SECRET_KEY`, `JWT_SECRET`

---

## 🏆 Resume-Ready Feature Summary

**PayFlowX – Fintech Payment Gateway Simulation System** | *Python, Flask, SQLite, REST, PyJWT, Pytest*

- Built a **modular payment gateway simulator** with enforced transaction state machine (`PENDING` → `SUCCESS`/`FAILED` → `PARTIALLY_REFUNDED`/`FULLY_REFUNDED`) and duplicate-charge prevention (120s window).
- Implemented a **multi-tier failure simulation engine** (amount limits, card suffix rules, decimal triggers, HTTP header overrides) returning structured failure reasons for QA automation.
- Architected an **async webhook dispatcher** with background threads, 3-retry exponential backoff (1s/2s/4s), SQLite audit logging, and sandbox callback endpoint.
- Designed **merchant analytics APIs** computing transaction KPIs, net revenue, refund volumes, and 7-day sales trends with JWT + API key dual authentication.
- Added **structured JSON logging**, standardized error responses, paginated/filtered payment history, and machine-readable API docs endpoint.
- Achieved **100% pytest integration test coverage** across payments, refunds, webhooks, analytics, state transitions, and failure scenarios.
