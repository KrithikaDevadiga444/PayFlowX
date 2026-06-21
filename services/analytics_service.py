from database.db import get_db

class AnalyticsService:
    @staticmethod
    def get_merchant_dashboard(user_id: int) -> dict:
        """
        Calculates all key performance indicators (KPIs) for the merchant dashboard.
        """
        db = get_db()
        
        # 1. Total Volume & Counts
        totals_row = db.execute(
            """
            SELECT 
                COUNT(*) as total_count,
                SUM(CASE WHEN status IN ('SUCCESS', 'PARTIALLY_REFUNDED', 'FULLY_REFUNDED', 'REFUNDED') THEN amount ELSE 0 END) as success_volume,
                SUM(CASE WHEN status IN ('SUCCESS', 'PARTIALLY_REFUNDED', 'FULLY_REFUNDED', 'REFUNDED') THEN 1 ELSE 0 END) as success_count,
                SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) as failed_count,
                SUM(CASE WHEN status = 'PENDING' THEN 1 ELSE 0 END) as pending_count
            FROM transactions 
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchone()
        
        total_count = totals_row['total_count'] or 0
        success_volume = totals_row['success_volume'] or 0.0
        success_count = totals_row['success_count'] or 0
        failed_count = totals_row['failed_count'] or 0
        pending_count = totals_row['pending_count'] or 0

        # 2. Total Refund Volume
        refund_row = db.execute(
            """
            SELECT SUM(r.amount) as total_refunded
            FROM refunds r
            JOIN transactions t ON r.transaction_id = t.transaction_id
            WHERE t.user_id = ? AND r.status = 'SUCCESS'
            """,
            (user_id,)
        ).fetchone()
        
        total_refunded = refund_row['total_refunded'] or 0.0

        # Calculate Success Rate
        success_rate = 0.0
        if total_count > 0:
            success_rate = round((success_count / total_count) * 100, 2)

        # 3. Payment Method Distribution
        methods_rows = db.execute(
            """
            SELECT payment_method, COUNT(*) as count, SUM(amount) as volume
            FROM transactions
            WHERE user_id = ? AND status IN ('SUCCESS', 'PARTIALLY_REFUNDED', 'FULLY_REFUNDED', 'REFUNDED')
            GROUP BY payment_method
            """,
            (user_id,)
        ).fetchall()
        
        method_distribution = {}
        for row in methods_rows:
            method_distribution[row['payment_method']] = {
                "count": row['count'],
                "volume": row['volume']
            }

        # 4. Last 7 Days Analytics (Volume and Count)
        history_rows = db.execute(
            """
            SELECT 
                DATE(created_at) as txn_date, 
                COUNT(*) as count, 
                SUM(CASE WHEN status IN ('SUCCESS', 'PARTIALLY_REFUNDED', 'FULLY_REFUNDED', 'REFUNDED') THEN amount ELSE 0 END) as volume
            FROM transactions
            WHERE user_id = ? AND created_at >= date('now', '-7 days')
            GROUP BY DATE(created_at)
            ORDER BY txn_date ASC
            """,
            (user_id,)
        ).fetchall()
        
        daily_analytics = []
        for row in history_rows:
            daily_analytics.append({
                "date": row['txn_date'],
                "count": row['count'],
                "volume": row['volume'] or 0.0
            })

        # 5. Get 5 Recent Transactions
        recent_txns_rows = db.execute(
            """
            SELECT transaction_id, amount, status, payment_method, created_at
            FROM transactions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 5
            """,
            (user_id,)
        ).fetchall()
        
        recent_transactions = [dict(row) for row in recent_txns_rows]

        return {
            "metrics": {
                "total_transactions": total_count,
                "successful_transactions": success_count,
                "failed_transactions": failed_count,
                "pending_transactions": pending_count,
                "success_volume": success_volume,
                "refunded_volume": total_refunded,
                "net_volume": success_volume - total_refunded,
                "success_rate_percentage": success_rate
            },
            "payment_methods": method_distribution,
            "daily_trend_last_7_days": daily_analytics,
            "recent_transactions": recent_transactions
        }

    @staticmethod
    def get_merchant_summary(user_id: int) -> dict:
        """
        Calculates a high-level summary of transactions for a merchant.
        """
        db = get_db()
        
        # Calculate counts
        counts_row = db.execute(
            """
            SELECT 
                COUNT(*) as total_transactions,
                SUM(CASE WHEN status IN ('SUCCESS', 'FULLY_REFUNDED', 'REFUNDED', 'PARTIALLY_REFUNDED') THEN 1 ELSE 0 END) as total_success,
                SUM(CASE WHEN status = 'FAILED' THEN 1 ELSE 0 END) as total_failed,
                SUM(CASE WHEN status IN ('FULLY_REFUNDED', 'REFUNDED', 'PARTIALLY_REFUNDED') THEN 1 ELSE 0 END) as total_refunded
            FROM transactions 
            WHERE user_id = ?
            """,
            (user_id,)
        ).fetchone()
        
        total_transactions = counts_row['total_transactions'] or 0
        total_success = counts_row['total_success'] or 0
        total_failed = counts_row['total_failed'] or 0
        total_refunded = counts_row['total_refunded'] or 0
        
        # Calculate gross revenue
        gross_row = db.execute(
            """
            SELECT SUM(amount) as gross_revenue
            FROM transactions
            WHERE user_id = ? AND status IN ('SUCCESS', 'FULLY_REFUNDED', 'REFUNDED', 'PARTIALLY_REFUNDED')
            """,
            (user_id,)
        ).fetchone()
        gross_revenue = gross_row['gross_revenue'] or 0.0
        
        # Calculate total refunded volume
        refund_row = db.execute(
            """
            SELECT SUM(r.amount) as total_refund_volume
            FROM refunds r
            JOIN transactions t ON r.transaction_id = t.transaction_id
            WHERE t.user_id = ? AND r.status = 'SUCCESS'
            """,
            (user_id,)
        ).fetchone()
        total_refund_volume = refund_row['total_refund_volume'] or 0.0
        
        # Revenue is net revenue
        total_revenue = max(0.0, gross_revenue - total_refund_volume)
        
        return {
            "total_transactions": total_transactions,
            "total_success": total_success,
            "total_failed": total_failed,
            "total_refunded": total_refunded,
            "total_revenue": round(total_revenue, 2)
        }
