from database.db import get_db

class WebhookLog:
    @staticmethod
    def create(
        user_id: int,
        transaction_id: str,
        event_type: str,
        payload: str,
        response_status: int = None,
        response_body: str = None,
        delivery_status: str = 'FAILED',
        retry_count: int = 0,
        webhook_id: str = None
    ) -> dict:
        """
        Inserts a webhook attempt log in the database.
        """
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            """
            INSERT INTO webhook_logs (
                webhook_id, user_id, transaction_id, event_type, payload,
                response_status, response_body, delivery_status, retry_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                webhook_id, user_id, transaction_id, event_type, payload,
                response_status, response_body, delivery_status, retry_count
            )
        )
        db.commit()
        
        log_id = cursor.lastrowid
        return WebhookLog.get_by_id(log_id)

    @staticmethod
    def get_by_id(log_id: int) -> dict:
        """Retrieves a single webhook log by ID."""
        db = get_db()
        row = db.execute("SELECT * FROM webhook_logs WHERE id = ?", (log_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_user_id(user_id: int, limit: int = 50, offset: int = 0) -> tuple:
        """Retrieves webhook delivery logs for a specific merchant with total count."""
        db = get_db()
        count_row = db.execute(
            "SELECT COUNT(*) as total FROM webhook_logs WHERE user_id = ?",
            (user_id,)
        ).fetchone()
        total_count = count_row['total'] if count_row else 0

        rows = db.execute(
            """
            SELECT * FROM webhook_logs 
            WHERE user_id = ? 
            ORDER BY created_at DESC 
            LIMIT ? OFFSET ?
            """,
            (user_id, limit, offset)
        ).fetchall()
        return [dict(row) for row in rows], total_count

    @staticmethod
    def get_by_transaction_id(transaction_id: str) -> list:
        """Retrieves webhook delivery logs for a specific transaction."""
        db = get_db()
        rows = db.execute(
            "SELECT * FROM webhook_logs WHERE transaction_id = ? ORDER BY created_at DESC",
            (transaction_id,)
        ).fetchall()
        return [dict(row) for row in rows]
