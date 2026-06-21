import os
import json
import pytest
import sqlite3
from app import create_app
from database.db import init_db

TEST_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'test_payflowx.db'))

@pytest.fixture
def client():
    """
    Configures a test app instance with a dedicated test database
    and yields a Flask test client.
    """
    # Override standard DB path with a test DB path
    os.environ['DATABASE_PATH'] = TEST_DB_PATH
    
    # Use config dict to pass testing flag
    app = create_app({
        'TESTING': True,
        'SECRET_KEY': 'test_secret',
        'JWT_SECRET': 'test_jwt_secret'
    })
    
    # Initialize the schema inside test DB
    with app.app_context():
        init_db(app)
        
    with app.test_client() as client:
        yield client
        
    # Clean up test DB after testing finishes
    if os.path.exists(TEST_DB_PATH):
        try:
            os.remove(TEST_DB_PATH)
        except PermissionError:
            pass

def test_root_and_health(client):
    """Test standard status page works."""
    response = client.get('/')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data["status"] == "online"
    
    response = client.get('/health')
    assert response.status_code == 200

def test_merchant_auth_flow(client):
    """Test signup, login, and profile operations."""
    # 1. Signup
    signup_payload = {
        "username": "test_merchant",
        "password": "securepassword123",
        "webhook_url": "http://localhost:5000/api/v1/webhooks/test-callback"
    }
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    assert res.status_code == 201
    data = json.loads(res.data)
    assert "merchant_key" in data
    merchant_key = data["merchant_key"]
    
    # Double signup check (Username Conflict)
    res_dup = client.post('/api/v1/auth/signup', json=signup_payload)
    assert res_dup.status_code == 409
    
    # 2. Login
    login_payload = {
        "username": "test_merchant",
        "password": "securepassword123"
    }
    res_log = client.post('/api/v1/auth/login', json=login_payload)
    assert res_log.status_code == 200
    log_data = json.loads(res_log.data)
    assert "token" in log_data
    jwt_token = log_data["token"]
    
    # 3. Profile Fetching (JWT protected)
    headers = {"Authorization": f"Bearer {jwt_token}"}
    res_profile = client.get('/api/v1/auth/profile', headers=headers)
    assert res_profile.status_code == 200
    profile_data = json.loads(res_profile.data)
    assert profile_data["username"] == "test_merchant"
    assert profile_data["merchant_key"] == merchant_key

def test_payment_and_simulation_flow(client):
    """Test initiating standard payments, failures, and duplicate handling."""
    # Register user first
    signup_payload = {"username": "payment_merchant", "password": "password"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    m_key = json.loads(res.data)["merchant_key"]
    
    headers = {"X-Merchant-Key": m_key}
    
    # 1. Standard Success Payment
    pay_payload = {
        "amount": 100.00,
        "currency": "INR",
        "payment_method": "CARD",
        "customer_email": "jane@example.com",
        "customer_phone": "9999999999",
        "description": "Premium Subscription"
    }
    res_pay = client.post('/api/v1/payments/', json=pay_payload, headers=headers)
    assert res_pay.status_code == 201
    pay_data = json.loads(res_pay.data)
    assert pay_data["status"] == "SUCCESS"
    assert "transaction_id" in pay_data
    txn_id = pay_data["transaction_id"]
    
    # 2. Verify Payment details
    res_verify = client.get(f'/api/v1/payments/{txn_id}', headers=headers)
    assert res_verify.status_code == 200
    assert json.loads(res_verify.data)["status"] == "SUCCESS"
    
    # 3. Duplicate Transaction Block (same payload within 120s window)
    res_dup = client.post('/api/v1/payments/', json=pay_payload, headers=headers)
    assert res_dup.status_code == 409
    assert json.loads(res_dup.data)["error"] == "DUPLICATE_TRANSACTION"
    
    # 4. Simulation Failures (Amount ending in .99)
    fail_payload = {
        "amount": 49.99,
        "currency": "INR",
        "payment_method": "CARD",
        "customer_email": "fail@example.com"
    }
    res_fail = client.post('/api/v1/payments/', json=fail_payload, headers=headers)
    assert res_fail.status_code == 201
    fail_data = json.loads(res_fail.data)
    assert fail_data["status"] == "FAILED"
    assert fail_data["failure_reason"] == "INSUFFICIENT_BALANCE"

def test_refunds(client):
    """Test full and partial refunds on payments."""
    signup_payload = {"username": "refund_merchant", "password": "password"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    m_key = json.loads(res.data)["merchant_key"]
    
    headers = {"X-Merchant-Key": m_key}
    
    # Create successful payment
    pay_payload = {
        "amount": 250.00,
        "payment_method": "UPI",
        "customer_email": "buyer@example.com"
    }
    txn = json.loads(client.post('/api/v1/payments/', json=pay_payload, headers=headers).data)
    txn_id = txn["transaction_id"]
    
    # 1. Partial Refund #1: 100.00
    ref_res1 = client.post(f'/api/v1/payments/{txn_id}/refund', json={"amount": 100.00, "reason": "damaged item"}, headers=headers)
    assert ref_res1.status_code == 201
    assert json.loads(ref_res1.data)["status"] == "SUCCESS"
    
    # Verify transaction status transitions to PARTIALLY_REFUNDED
    txn_state1 = json.loads(client.get(f'/api/v1/payments/{txn_id}', headers=headers).data)
    assert txn_state1["status"] == "PARTIALLY_REFUNDED"
    
    # 2. Exceeding Refund limits: trying to refund 200.00 more (100 + 200 = 300 > 250)
    ref_res_exc = client.post(f'/api/v1/payments/{txn_id}/refund', json={"amount": 200.00}, headers=headers)
    assert ref_res_exc.status_code == 400
    assert "limit exceeded" in json.loads(ref_res_exc.data)["message"]
    
    # 3. Complete Refund: refund remaining 150.00
    ref_res2 = client.post(f'/api/v1/payments/{txn_id}/refund', json={"amount": 150.00}, headers=headers)
    assert ref_res2.status_code == 201
    
    # Verify transaction status transitions to FULLY_REFUNDED
    txn_state2 = json.loads(client.get(f'/api/v1/payments/{txn_id}', headers=headers).data)
    assert txn_state2["status"] == "FULLY_REFUNDED"

def test_dashboard_analytics(client):
    """Test dashboard endpoints aggregates data correctly."""
    # Signup and Login
    signup_payload = {"username": "analytics_merchant", "password": "password"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    merchant = json.loads(res.data)
    m_key = merchant["merchant_key"]
    
    log_res = client.post('/api/v1/auth/login', json={"username": "analytics_merchant", "password": "password"})
    token = json.loads(log_res.data)["token"]
    
    # Perform a success payment (150) and a failed payment (49.99)
    client.post('/api/v1/payments/', json={"amount": 150.00, "payment_method": "UPI", "customer_email": "t1@ex.com"}, headers={"X-Merchant-Key": m_key})
    client.post('/api/v1/payments/', json={"amount": 49.99, "payment_method": "UPI", "customer_email": "t2@ex.com"}, headers={"X-Merchant-Key": m_key})
    
    # Fetch dashboard data
    headers = {"Authorization": f"Bearer {token}"}
    dash_res = client.get('/api/v1/analytics/dashboard', headers=headers)
    assert dash_res.status_code == 200
    
    dash_data = json.loads(dash_res.data)
    assert dash_data["metrics"]["total_transactions"] == 2
    assert dash_data["metrics"]["successful_transactions"] == 1
    assert dash_data["metrics"]["failed_transactions"] == 1
    assert dash_data["metrics"]["success_volume"] == 150.00

def test_analytics_summary(client):
    """Test analytics summary KPIs endpoint."""
    signup_payload = {"username": "summary_merchant", "password": "password"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    merchant = json.loads(res.data)
    m_key = merchant["merchant_key"]
    
    headers = {"X-Merchant-Key": m_key}
    
    # Create payments: 1 success, 1 failed, 1 partial refund
    client.post('/api/v1/payments/', json={"amount": 200.00, "payment_method": "UPI", "customer_email": "t1@ex.com"}, headers=headers)
    client.post('/api/v1/payments/', json={"amount": 5001.00, "payment_method": "UPI", "customer_email": "t2@ex.com"}, headers=headers) # Failed (amount > 5000)
    
    p3_res = client.post('/api/v1/payments/', json={"amount": 100.00, "payment_method": "UPI", "customer_email": "t3@ex.com"}, headers=headers)
    p3_id = json.loads(p3_res.data)["transaction_id"]
    
    # Partial refund of 40.00
    client.post(f'/api/v1/payments/{p3_id}/refund', json={"amount": 40.00, "reason": "discount"}, headers=headers)

    # Login to get JWT
    log_res = client.post('/api/v1/auth/login', json={"username": "summary_merchant", "password": "password"})
    token = json.loads(log_res.data)["token"]
    auth_headers = {"Authorization": f"Bearer {token}"}
    
    # Test GET /api/v1/analytics/summary
    summary_res = client.get('/api/v1/analytics/summary', headers=auth_headers)
    assert summary_res.status_code == 200
    summary = json.loads(summary_res.data)
    
    assert summary["total_transactions"] == 3
    assert summary["total_success"] == 2
    assert summary["total_failed"] == 1
    assert summary["total_refunded"] == 1 # p3 is partially refunded
    assert summary["total_revenue"] == 260.00 # (200 + 100) - 40 = 260.00

def test_payment_failure_engine(client):
    """Test various simulation rules and failure cases."""
    signup_payload = {"username": "fail_engine_merchant", "password": "password"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    m_key = json.loads(res.data)["merchant_key"]
    
    headers = {"X-Merchant-Key": m_key}
    
    # 1. Amount > 5000 fails
    res_large = client.post('/api/v1/payments/', json={
        "amount": 5000.01,
        "payment_method": "UPI",
        "customer_email": "rich@example.com"
    }, headers=headers)
    assert res_large.status_code == 201
    assert json.loads(res_large.data)["status"] == "FAILED"
    assert json.loads(res_large.data)["failure_reason"] == "AMOUNT_LIMIT_EXCEEDED"
    
    # 2. Card ending in 0000 forced failure
    res_card_zero = client.post('/api/v1/payments/', json={
        "amount": 100.00,
        "payment_method": "CARD",
        "customer_email": "cardzero@example.com",
        "card_details": {"card_number": "1111222233330000"}
    }, headers=headers)
    assert res_card_zero.status_code == 201
    assert json.loads(res_card_zero.data)["status"] == "FAILED"
    assert json.loads(res_card_zero.data)["failure_reason"] == "CARD_DECLINED"

def test_invalid_state_transitions(client):
    """Test state transition validations on transactions."""
    signup_payload = {"username": "transition_merchant", "password": "password"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    m_key = json.loads(res.data)["merchant_key"]
    
    from models.transaction import Transaction
    from utils.errors import InvalidTransitionError
    
    # Create PENDING transaction via .50 decimal amount rules
    headers = {"X-Merchant-Key": m_key}
    txn_res = client.post('/api/v1/payments/', json={
        "amount": 10.50,
        "payment_method": "UPI",
        "customer_email": "pending@example.com"
    }, headers=headers)
    txn_id = json.loads(txn_res.data)["transaction_id"]
    
    with client.application.app_context():
        # Test transition validation directly
        # PENDING -> SUCCESS: Valid
        assert Transaction.validate_transition('PENDING', 'SUCCESS') is True
        # SUCCESS -> FAILED: Invalid
        assert Transaction.validate_transition('SUCCESS', 'FAILED') is False
        # FAILED -> SUCCESS: Invalid
        assert Transaction.validate_transition('FAILED', 'SUCCESS') is False
        
        # Enforce validation in update_status
        import pytest
        with pytest.raises(InvalidTransitionError):
            Transaction.update_status(txn_id, "PARTIALLY_REFUNDED") # Can't go PENDING -> PARTIALLY_REFUNDED
            
        # Transition PENDING -> FAILED: Valid
        assert Transaction.update_status(txn_id, "FAILED") is True
        
        # Transition FAILED -> SUCCESS: Invalid, raises InvalidTransitionError
        with pytest.raises(InvalidTransitionError):
            Transaction.update_status(txn_id, "SUCCESS")

def test_history_pagination_and_filtering(client):
    """Test payment history status filtering, date filters, and total counts/has_more metadata."""
    signup_payload = {"username": "history_merchant", "password": "password"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    m_key = json.loads(res.data)["merchant_key"]
    headers = {"X-Merchant-Key": m_key}
    
    # Insert 3 transactions: 2 SUCCESS, 1 FAILED
    client.post('/api/v1/payments/', json={"amount": 10.00, "payment_method": "UPI", "customer_email": "t1@ex.com"}, headers=headers)
    client.post('/api/v1/payments/', json={"amount": 20.00, "payment_method": "UPI", "customer_email": "t2@ex.com"}, headers=headers)
    client.post('/api/v1/payments/', json={"amount": 5001.00, "payment_method": "UPI", "customer_email": "t3@ex.com"}, headers=headers)
    
    # 1. Test status filter (SUCCESS)
    history_res = client.get('/api/v1/payments/history?status=SUCCESS', headers=headers)
    assert history_res.status_code == 200
    data = json.loads(history_res.data)
    assert data["total_count"] == 2
    assert len(data["data"]) == 2
    
    # 2. Test status filter (FAILED)
    history_res_fail = client.get('/api/v1/payments/history?status=FAILED', headers=headers)
    assert history_res_fail.status_code == 200
    data_fail = json.loads(history_res_fail.data)
    assert data_fail["total_count"] == 1
    
    # 3. Test pagination: limit=1, offset=0
    history_pag1 = client.get('/api/v1/payments/history?limit=1&offset=0', headers=headers)
    assert history_pag1.status_code == 200
    data_pag1 = json.loads(history_pag1.data)
    assert data_pag1["total_count"] == 3
    assert len(data_pag1["data"]) == 1
    assert data_pag1["has_more"] is True
    
    # 4. Test pagination: limit=1, offset=2
    history_pag2 = client.get('/api/v1/payments/history?limit=1&offset=2', headers=headers)
    assert history_pag2.status_code == 200
    data_pag2 = json.loads(history_pag2.data)
    assert data_pag2["total_count"] == 3
    assert len(data_pag2["data"]) == 1
    assert data_pag2["has_more"] is False

def test_webhooks_and_retries(client):
    """Test webhook dispatches, database logging, and retries using mocked requests."""
    from unittest.mock import patch, MagicMock
    import requests
    signup_payload = {"username": "webhook_merchant", "password": "password", "webhook_url": "http://example.com/webhook"}
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    merchant = json.loads(res.data)
    m_key = merchant["merchant_key"]
    
    headers = {"X-Merchant-Key": m_key}
    pay_payload = {
        "amount": 100.00,
        "payment_method": "UPI",
        "customer_email": "buyer@example.com"
    }

    # Scenario 1: Webhook Succeeds
    with patch('services.webhook_service.requests.post') as mock_post:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "OK"
        mock_post.return_value = mock_response
        
        # Initiate payment
        txn_res = client.post('/api/v1/payments/', json=pay_payload, headers=headers)
        assert txn_res.status_code == 201
        
        # Wait briefly for background thread to complete
        import time
        time.sleep(0.5)
        
        # Verify requests.post was called
        assert mock_post.called
        call_args, call_kwargs = mock_post.call_args
        assert call_args[0] == "http://example.com/webhook"
        payload = call_kwargs["json"]
        assert payload["event"] == "payment.success"
        assert payload["status"] == "SUCCESS"
        assert "webhook_id" in payload

        # Verify webhook logs via API
        log_res = client.post('/api/v1/auth/login', json={"username": "webhook_merchant", "password": "password"})
        token = json.loads(log_res.data)["token"]
        auth_headers = {"Authorization": f"Bearer {token}"}
        
        logs_res = client.get('/api/v1/webhooks/logs', headers=auth_headers)
        assert logs_res.status_code == 200
        logs_data = json.loads(logs_res.data)["data"]
        assert len(logs_data) > 0
        assert logs_data[0]["delivery_status"] == "SUCCESS"
        assert logs_data[0]["retry_count"] == 0

    # Scenario 2: Webhook fails and retries
    with patch('services.webhook_service.sleep', return_value=None):
        with patch('services.webhook_service.requests.post') as mock_post_fail:
            mock_post_fail.side_effect = requests.exceptions.ConnectionError("Connection Refused")
            
            pay_payload["amount"] = 120.00
            client.post('/api/v1/payments/', json=pay_payload, headers=headers)
            
            import time
            time.sleep(0.5) # Let the background thread execute retries instantly
            
            # Should be called 4 times (1 initial + 3 retries)
            assert mock_post_fail.call_count == 4

def test_api_docs_endpoint(client):
    """Test API documentation endpoint returns full specification."""
    res = client.get('/api/v1/docs')
    assert res.status_code == 200
    docs = json.loads(res.data)
    assert docs["info"]["version"] == "2.0.0"
    assert "payment_status_lifecycle" in docs
    assert "webhook_payload_example" in docs
    assert docs["webhook_payload_example"]["event"] == "payment.success"
    assert "/api/v1/analytics/summary" in docs["paths"]

def test_invalid_payment_method_rejection(client):
    """Test invalid payment_method is rejected with standardized error."""
    res = client.post('/api/v1/auth/signup', json={"username": "invalid_pm", "password": "password"})
    m_key = json.loads(res.data)["merchant_key"]
    headers = {"X-Merchant-Key": m_key}

    res = client.post('/api/v1/payments/', json={
        "amount": 100.00,
        "payment_method": "BITCOIN",
        "customer_email": "test@example.com"
    }, headers=headers)
    assert res.status_code == 400
    data = json.loads(res.data)
    assert data["error"] == "INVALID_REQUEST"
    assert "payment method" in data["message"].lower()

def test_id_format_prefixes(client):
    """Test transaction, refund, and webhook IDs use correct prefixes."""
    from unittest.mock import patch, MagicMock

    signup_payload = {
        "username": "id_format_merchant",
        "password": "password",
        "webhook_url": "http://example.com/hook"
    }
    res = client.post('/api/v1/auth/signup', json=signup_payload)
    m_key = json.loads(res.data)["merchant_key"]
    headers = {"X-Merchant-Key": m_key}

    with patch('services.webhook_service.requests.post') as mock_post:
        mock_post.return_value = MagicMock(status_code=200, text="OK")
        pay_res = client.post('/api/v1/payments/', json={
            "amount": 75.00,
            "payment_method": "UPI",
            "customer_email": "idtest@example.com"
        }, headers=headers)
        pay_data = json.loads(pay_res.data)
        assert pay_data["transaction_id"].startswith("tx_")
        assert pay_data["gateway_reference"].startswith("gw_")
        txn_id = pay_data["transaction_id"]

        ref_res = client.post(f'/api/v1/payments/{txn_id}/refund', json={"amount": 25.00}, headers=headers)
        ref_data = json.loads(ref_res.data)
        assert ref_data["refund_id"].startswith("rf_")

        import time
        time.sleep(0.5)
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["json"]["webhook_id"].startswith("wh_")

def test_standardized_error_responses(client):
    """Test error responses follow { error, message } format."""
    res = client.get('/api/v1/payments/nonexistent_tx', headers={"X-Merchant-Key": "pf_test_invalid"})
    assert res.status_code == 401
    data = json.loads(res.data)
    assert "error" in data
    assert "message" in data
    assert data["error"] == "UNAUTHORIZED"

def test_history_date_range_filter(client):
    """Test payment history supports optional date range filters."""
    res = client.post('/api/v1/auth/signup', json={"username": "date_filter_m", "password": "password"})
    m_key = json.loads(res.data)["merchant_key"]
    headers = {"X-Merchant-Key": m_key}

    client.post('/api/v1/payments/', json={
        "amount": 50.00, "payment_method": "UPI", "customer_email": "d1@ex.com"
    }, headers=headers)

    history_res = client.get(
        '/api/v1/payments/history?start_date=2020-01-01&end_date=2099-12-31',
        headers=headers
    )
    assert history_res.status_code == 200
    data = json.loads(history_res.data)
    assert data["total_count"] >= 1

    future_res = client.get(
        '/api/v1/payments/history?start_date=2099-01-01',
        headers=headers
    )
    assert json.loads(future_res.data)["total_count"] == 0
