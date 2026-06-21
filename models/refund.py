from database.db import get_db

class Refund:
    @staticmethod
    def create(
        refund_id: str,
        transaction_id: str,
        amount: float,
        reason: str,
        status: str
    ) -> dict:
        """
        Creates a new refund record.
        """
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            """
            INSERT INTO refunds (refund_id, transaction_id, amount, reason, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (refund_id, transaction_id, amount, reason, status)
        )
        db.commit()
        return Refund.get_by_id(refund_id)

    @staticmethod
    def get_by_id(refund_id: str) -> dict:
        """Retrieves a refund by its prefixed ID."""
        db = get_db()
        row = db.execute("SELECT * FROM refunds WHERE refund_id = ?", (refund_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_transaction_id(transaction_id: str) -> list:
        """Retrieves all refunds processed for a specific transaction."""
        db = get_db()
        rows = db.execute(
            "SELECT * FROM refunds WHERE transaction_id = ? ORDER BY created_at DESC",
            (transaction_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def get_total_refunded(transaction_id: str) -> float:
        """
        Calculates the sum of all SUCCESSFUL refunds for a given transaction.
        Helps check if partial refunds exceed original amount.
        """
        db = get_db()
        row = db.execute(
            """
            SELECT SUM(amount) as total 
            FROM refunds 
            WHERE transaction_id = ? AND status = 'SUCCESS'
            """,
            (transaction_id,)
        ).fetchone()
        
        return row['total'] if row and row['total'] is not None else 0.0

    @staticmethod
    def update_status(refund_id: str, status: str) -> bool:
        """Updates the status of a refund record."""
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "UPDATE refunds SET status = ? WHERE refund_id = ?",
            (status, refund_id)
        )
        db.commit()
        return cursor.rowcount > 0
