import json
import time
from time import sleep
import threading
import requests
from models.webhook_log import WebhookLog
from utils.helpers import logger, generate_id, log_structured

class WebhookService:
    @staticmethod
    def dispatch_webhook_async(user_id: int, webhook_url: str, transaction_id: str, event_type: str, payload: dict):
        """
        Launches a background thread to deliver the webhook payload,
        preventing external HTTP requests from slowing down the API response.
        """
        # Generate webhook_id
        webhook_id = generate_id('wh')
        
        # Inject webhook_id into the payload
        payload['webhook_id'] = webhook_id
        
        thread = threading.Thread(
            target=WebhookService._dispatch_webhook_sync,
            args=(webhook_id, user_id, webhook_url, transaction_id, event_type, payload)
        )
        thread.daemon = True
        thread.start()

    @staticmethod
    def _dispatch_webhook_sync(webhook_id: str, user_id: int, webhook_url: str, transaction_id: str, event_type: str, payload: dict):
        """
        Synchronously delivers webhook to merchant.
        Attempts delivery up to 4 times (1 initial attempt + 3 retries) with exponential backoff.
        Logs each outcome in SQLite.
        """
        # We need a separate connection context for SQLite because threads in Flask
        # cannot share the main thread's Flask request-based g._database connection.
        # So we initialize a connection specifically for this thread.
        import sqlite3
        import os
        from database.db import get_db_path
        
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "PayFlowX-Webhook-Dispatcher/1.0"
        }
        
        max_attempts = 4 # 1 initial attempt + 3 retries
        retry_delay = 1 # Start with 1 second delay
        
        response_status = None
        response_body = None
        delivery_status = 'FAILED'
        attempt = 0
        
        for attempt in range(max_attempts):
            log_structured(
                'info',
                "Webhook dispatch attempt initiated",
                {
                    "webhook_id": webhook_id,
                    "transaction_id": transaction_id,
                    "event_type": event_type,
                    "attempt": attempt + 1,
                    "max_attempts": max_attempts,
                    "webhook_url": webhook_url
                }
            )
            try:
                # Timeout after 5 seconds to prevent hanging
                res = requests.post(webhook_url, json=payload, headers=headers, timeout=5)
                response_status = res.status_code
                response_body = res.text[:500] # Limit size logged
                
                # Consider 2xx as success
                if 200 <= res.status_code < 300:
                    delivery_status = 'SUCCESS'
                    log_structured(
                        'info',
                        "Webhook delivery succeeded",
                        {
                            "webhook_id": webhook_id,
                            "transaction_id": transaction_id,
                            "event_type": event_type,
                            "attempt": attempt + 1,
                            "response_status": response_status
                        }
                    )
                    break
                else:
                    log_structured(
                        'warning',
                        "Webhook attempt returned non-2xx status",
                        {
                            "webhook_id": webhook_id,
                            "transaction_id": transaction_id,
                            "event_type": event_type,
                            "attempt": attempt + 1,
                            "response_status": response_status,
                            "response_body": response_body
                        }
                    )
                    
            except requests.exceptions.RequestException as e:
                response_status = None
                response_body = str(e)[:500]
                log_structured(
                    'warning',
                    "Webhook connection failure",
                    {
                        "webhook_id": webhook_id,
                        "transaction_id": transaction_id,
                        "event_type": event_type,
                        "attempt": attempt + 1,
                        "error": response_body
                    }
                )
                
            # If not last attempt, sleep with backoff
            if attempt < max_attempts - 1:
                sleep(retry_delay)
                retry_delay *= 2 # Exponential backoff: 1s, 2s, 4s...
                
        if delivery_status == 'FAILED':
            log_structured(
                'error',
                "Webhook delivery exhausted and failed",
                {
                    "webhook_id": webhook_id,
                    "transaction_id": transaction_id,
                    "event_type": event_type,
                    "webhook_url": webhook_url,
                    "total_attempts": attempt + 1
                }
            )

        try:
            conn = sqlite3.connect(get_db_path())
            conn.execute("PRAGMA foreign_keys = ON;")
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO webhook_logs (
                    webhook_id, user_id, transaction_id, event_type, payload,
                    response_status, response_body, delivery_status, retry_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    webhook_id, user_id, transaction_id, event_type, json.dumps(payload),
                    response_status, response_body, delivery_status, attempt
                )
            )
            conn.commit()
            conn.close()
        except Exception as db_err:
            log_structured(
                'error',
                "Failed to save webhook log in thread",
                {
                    "webhook_id": webhook_id,
                    "transaction_id": transaction_id,
                    "error": str(db_err)
                }
            )
