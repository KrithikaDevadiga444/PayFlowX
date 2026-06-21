"""
Machine-readable API specification returned by GET /api/v1/docs.
"""

API_DOCS = {
    "info": {
        "title": "PayFlowX API",
        "version": "2.0.0",
        "description": "Production-grade Mock Payment Gateway & Transaction Simulation API (Stripe/Juspay-style architecture)"
    },
    "error_format": {
        "description": "All error responses follow this structure",
        "example": {
            "error": "ERROR_TYPE",
            "message": "Human readable message"
        },
        "common_codes": [
            "INVALID_REQUEST",
            "UNAUTHORIZED",
            "TRANSACTION_NOT_FOUND",
            "DUPLICATE_TRANSACTION",
            "REFUND_LIMIT_EXCEEDED",
            "INVALID_TRANSACTION_STATUS",
            "INVALID_TRANSITION",
            "RATE_LIMIT_EXCEEDED",
            "INTERNAL_SERVER_ERROR"
        ]
    },
    "id_formats": {
        "transaction_id": "tx_<uuid>",
        "refund_id": "rf_<uuid>",
        "webhook_id": "wh_<uuid>",
        "gateway_reference": "gw_<uuid>",
        "merchant_key": "pf_test_<24_hex_chars>"
    },
    "payment_status_lifecycle": {
        "states": ["PENDING", "SUCCESS", "FAILED", "PARTIALLY_REFUNDED", "FULLY_REFUNDED"],
        "transitions": {
            "PENDING": ["SUCCESS", "FAILED"],
            "SUCCESS": ["PARTIALLY_REFUNDED", "FULLY_REFUNDED"],
            "PARTIALLY_REFUNDED": ["PARTIALLY_REFUNDED", "FULLY_REFUNDED"],
            "FAILED": [],
            "FULLY_REFUNDED": []
        }
    },
    "failure_simulation": {
        "hard_rules": [
            {"rule": "amount > 5000", "status": "FAILED", "failure_reason": "AMOUNT_LIMIT_EXCEEDED"},
            {"rule": "CARD ending in 0000", "status": "FAILED", "failure_reason": "CARD_DECLINED"},
            {"rule": "invalid payment_method", "status": "400", "failure_reason": "INVALID_REQUEST"}
        ],
        "headers": {
            "X-Simulate-Status": "SUCCESS | FAILED | PENDING | INSUFFICIENT_BALANCE | DECLINED",
            "X-Simulate-Latency": "true (adds 100-800ms delay on payment routes)"
        }
    },
    "webhook_events": {
        "payment.success": "Fired when payment succeeds",
        "payment.failed": "Fired when payment fails",
        "payment.pending": "Fired when payment is pending",
        "payment.refunded": "Fired after refund (partial or full)"
    },
    "webhook_payload_example": {
        "event": "payment.success",
        "transaction_id": "tx_123",
        "amount": 500,
        "status": "SUCCESS",
        "webhook_id": "wh_456"
    },
    "security": {
        "MerchantKeyAuth": {
            "type": "apiKey",
            "in": "header",
            "name": "X-Merchant-Key",
            "description": "Server-to-server payment API key. Format: pf_test_<hex>"
        },
        "JWTAuth": {
            "type": "bearer",
            "in": "header",
            "name": "Authorization",
            "description": "Dashboard JWT from /api/v1/auth/login. Format: Bearer <token>"
        }
    },
    "paths": {
        "/api/v1/auth/signup": {
            "POST": {
                "summary": "Register a new merchant",
                "requestBody": {
                    "username": "string (required)",
                    "password": "string (required)",
                    "webhook_url": "string (optional, URL for webhook callbacks)"
                },
                "sample_request": {
                    "username": "my_merchant",
                    "password": "securepassword123",
                    "webhook_url": "http://localhost:5000/api/v1/webhooks/test-callback"
                },
                "sample_response_201": {
                    "message": "Merchant registered successfully",
                    "merchant_id": 1,
                    "merchant_key": "pf_test_abc123...",
                    "username": "my_merchant",
                    "webhook_url": "http://localhost:5000/api/v1/webhooks/test-callback"
                }
            }
        },
        "/api/v1/auth/login": {
            "POST": {
                "summary": "Authenticate merchant and receive JWT + API key",
                "requestBody": {"username": "string", "password": "string"},
                "sample_response_200": {
                    "message": "Login successful",
                    "token": "eyJhbGciOiJIUzI1NiIs...",
                    "merchant_key": "pf_test_abc123...",
                    "webhook_url": "http://localhost:5000/api/v1/webhooks/test-callback"
                }
            }
        },
        "/api/v1/auth/profile": {
            "GET": {
                "summary": "Get merchant profile",
                "security": ["JWTAuth"]
            }
        },
        "/api/v1/auth/profile/webhook": {
            "PUT": {
                "summary": "Update merchant webhook callback URL",
                "security": ["JWTAuth"],
                "requestBody": {"webhook_url": "string (required)"}
            }
        },
        "/api/v1/payments/": {
            "POST": {
                "summary": "Initiate payment (alias: /initiate)",
                "security": ["MerchantKeyAuth"],
                "sample_request": {
                    "amount": 500,
                    "currency": "INR",
                    "payment_method": "CARD",
                    "customer_email": "jane@example.com",
                    "card_details": {"card_number": "4111111111111111"},
                    "metadata": {"order_id": "ord_123"}
                },
                "sample_response_201": {
                    "transaction_id": "tx_f47ac10b-58cc-4372-a567-0e02b2c3d479",
                    "status": "SUCCESS",
                    "amount": 500,
                    "currency": "INR",
                    "gateway_reference": "gw_...",
                    "failure_reason": None
                }
            }
        },
        "/api/v1/payments/<transaction_id>": {
            "GET": {
                "summary": "Verify payment status (alias: /verify/<transaction_id>)",
                "security": ["MerchantKeyAuth"]
            }
        },
        "/api/v1/payments/<transaction_id>/refund": {
            "POST": {
                "summary": "Process partial or full refund",
                "security": ["MerchantKeyAuth"],
                "sample_request": {"amount": 100, "reason": "Customer return"},
                "sample_response_201": {
                    "refund_id": "rf_e2b9c811-f2a4-92ef-...",
                    "transaction_id": "tx_...",
                    "amount": 100,
                    "status": "SUCCESS"
                }
            }
        },
        "/api/v1/payments/history": {
            "GET": {
                "summary": "Paginated payment history with filters",
                "security": ["MerchantKeyAuth"],
                "parameters": {
                    "status": "PENDING | SUCCESS | FAILED | PARTIALLY_REFUNDED | FULLY_REFUNDED",
                    "start_date": "YYYY-MM-DD (optional)",
                    "end_date": "YYYY-MM-DD (optional)",
                    "limit": "integer (default 20, max 100)",
                    "offset": "integer (default 0)"
                },
                "sample_response_200": {
                    "object": "list",
                    "count": 2,
                    "total_count": 10,
                    "has_more": True,
                    "data": []
                }
            }
        },
        "/api/v1/analytics/dashboard": {
            "GET": {
                "summary": "Full merchant dashboard with trends",
                "security": ["JWTAuth"]
            }
        },
        "/api/v1/analytics/summary": {
            "GET": {
                "summary": "High-level KPI summary",
                "security": ["JWTAuth", "MerchantKeyAuth"],
                "sample_response_200": {
                    "total_transactions": 100,
                    "total_success": 85,
                    "total_failed": 10,
                    "total_refunded": 5,
                    "total_revenue": 45000.00
                }
            }
        },
        "/api/v1/webhooks/test-callback": {
            "POST": {
                "summary": "Sandbox webhook receiver for local testing",
                "security": []
            }
        },
        "/api/v1/webhooks/logs": {
            "GET": {
                "summary": "Webhook delivery audit logs",
                "security": ["JWTAuth"],
                "parameters": {"limit": "integer", "offset": "integer"}
            }
        }
    }
}
