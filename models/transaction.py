import json
import datetime
from database.db import get_db
from utils.errors import InvalidTransitionError

class Transaction:
    @staticmethod
    def validate_transition(current_status: str, new_status: str) -> bool:
        """
        Validates whether a transaction can move from current_status to new_status.
        """
        if current_status == new_status:
            return True
        
        valid_transitions = {
            'PENDING': {'SUCCESS', 'FAILED'},
            'SUCCESS': {'PARTIALLY_REFUNDED', 'FULLY_REFUNDED'},
            'PARTIALLY_REFUNDED': {'PARTIALLY_REFUNDED', 'FULLY_REFUNDED'}
        }
        
        return new_status in valid_transitions.get(current_status, set())

    @staticmethod
    def create(
        transaction_id: str,
        user_id: int,
        amount: float,
        currency: str,
        status: str,
        payment_method: str = None,
        description: str = None,
        customer_email: str = None,
        customer_phone: str = None,
        gateway_reference: str = None,
        failure_reason: str = None,
        metadata_json: str = None
    ) -> dict:
        """
        Inserts a new payment transaction record into the database.
        """
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            """
            INSERT INTO transactions (
                transaction_id, user_id, amount, currency, status,
                payment_method, description, customer_email, customer_phone,
                gateway_reference, failure_reason, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                transaction_id, user_id, amount, currency or 'INR', status,
                payment_method, description, customer_email, customer_phone,
                gateway_reference, failure_reason, metadata_json
            )
        )
        db.commit()
        return Transaction.get_by_id(transaction_id, user_id)

    @staticmethod
    def get_by_id(transaction_id: str, user_id: int = None) -> dict:
        """
        Retrieves a transaction by its prefixed ID.
        If user_id is provided, checks ownership to prevent cross-merchant data leaks.
        """
        db = get_db()
        if user_id:
            row = db.execute(
                "SELECT * FROM transactions WHERE transaction_id = ? AND user_id = ?",
                (transaction_id, user_id)
            ).fetchone()
        else:
            row = db.execute(
                "SELECT * FROM transactions WHERE transaction_id = ?",
                (transaction_id,)
            ).fetchone()
            
        if not row:
            return None
            
        data = dict(row)
        # Parse JSON metadata if present
        if data.get('metadata_json'):
            try:
                data['metadata'] = json.loads(data['metadata_json'])
            except json.JSONDecodeError:
                data['metadata'] = {}
        else:
            data['metadata'] = {}
        return data

    @staticmethod
    def get_by_gateway_ref(gateway_reference: str) -> dict:
        """Retrieves a transaction by its external gateway reference."""
        db = get_db()
        row = db.execute(
            "SELECT * FROM transactions WHERE gateway_reference = ?",
            (gateway_reference,)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def update_status(transaction_id: str, status: str, failure_reason: str = None) -> bool:
        """
        Updates status and timestamps of an existing transaction.
        Enforces state transition rules.
        """
        db = get_db()
        
        # Query current status to validate transition
        row = db.execute(
            "SELECT status FROM transactions WHERE transaction_id = ?",
            (transaction_id,)
        ).fetchone()
        
        if not row:
            return False
            
        current_status = row['status']
        if not Transaction.validate_transition(current_status, status):
            raise InvalidTransitionError(
                f"Cannot transition transaction {transaction_id} from state {current_status} to {status}"
            )
            
        cursor = db.cursor()
        
        # If there's a failure reason, update it, otherwise preserve the existing one
        if failure_reason:
            cursor.execute(
                """
                UPDATE transactions 
                SET status = ?, failure_reason = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE transaction_id = ?
                """,
                (status, failure_reason, transaction_id)
            )
        else:
            cursor.execute(
                """
                UPDATE transactions 
                SET status = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE transaction_id = ?
                """,
                (status, transaction_id)
            )
            
        db.commit()
        return cursor.rowcount > 0

    @staticmethod
    def get_history(
        user_id: int,
        status: str = None,
        start_date: str = None,
        end_date: str = None,
        limit: int = 20,
        offset: int = 0
    ) -> tuple:
        """
        Retrieves list of payments with filtering and pagination, alongside the total count.
        """
        db = get_db()
        base_query = "FROM transactions WHERE user_id = ?"
        params = [user_id]
        
        if status:
            base_query += " AND status = ?"
            params.append(status)
            
        if start_date:
            if len(start_date) == 10:
                base_query += " AND created_at >= ?"
                params.append(f"{start_date} 00:00:00")
            else:
                base_query += " AND created_at >= ?"
                params.append(start_date)
                
        if end_date:
            if len(end_date) == 10:
                base_query += " AND created_at <= ?"
                params.append(f"{end_date} 23:59:59")
            else:
                base_query += " AND created_at <= ?"
                params.append(end_date)
                
        # Count query for pagination metadata
        count_query = f"SELECT COUNT(*) as total {base_query}"
        count_row = db.execute(count_query, params).fetchone()
        total_count = count_row['total'] if count_row else 0
        
        # Data query
        data_query = f"SELECT * {base_query} ORDER BY created_at DESC LIMIT ? OFFSET ?"
        data_params = list(params) + [limit, offset]
        
        rows = db.execute(data_query, data_params).fetchall()
        results = []
        for row in rows:
            d = dict(row)
            if d.get('metadata_json'):
                try:
                    d['metadata'] = json.loads(d['metadata_json'])
                except json.JSONDecodeError:
                    d['metadata'] = {}
            else:
                d['metadata'] = {}
            results.append(d)
        return results, total_count

    @staticmethod
    def check_duplicate(
        user_id: int,
        amount: float,
        customer_email: str,
        payment_method: str,
        window_seconds: int = 120
    ) -> dict:
        """
        Checks if an identical transaction (same amount, customer, method) was 
        submitted recently to prevent double charging.
        Returns the matching transaction if found within the time window.
        """
        db = get_db()
        
        # Calculate time threshold in SQLite format
        time_threshold = (
            datetime.datetime.utcnow() - datetime.timedelta(seconds=window_seconds)
        ).strftime('%Y-%m-%d %H:%M:%S')
        
        row = db.execute(
            """
            SELECT * FROM transactions 
            WHERE user_id = ? 
              AND amount = ? 
              AND customer_email = ? 
              AND payment_method = ?
              AND created_at >= ?
              AND status IN ('PENDING', 'SUCCESS')
            ORDER BY created_at DESC LIMIT 1
            """,
            (user_id, amount, customer_email, payment_method, time_threshold)
        ).fetchone()
        
        return dict(row) if row else None
