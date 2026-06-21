from database.db import get_db
from sqlite3 import IntegrityError
from utils.security import generate_merchant_key

class User:
    @staticmethod
    def create(username: str, password_hash: str, webhook_url: str = None) -> dict:
        """
        Creates a new user (merchant) in the database and generates their API merchant key.
        """
        db = get_db()
        merchant_key = generate_merchant_key()
        
        try:
            cursor = db.cursor()
            cursor.execute(
                """
                INSERT INTO users (username, password_hash, merchant_key, webhook_url)
                VALUES (?, ?, ?, ?)
                """,
                (username, password_hash, merchant_key, webhook_url)
            )
            db.commit()
            
            user_id = cursor.lastrowid
            return {
                "id": user_id,
                "username": username,
                "merchant_key": merchant_key,
                "webhook_url": webhook_url
            }
        except IntegrityError:
            # Username already exists
            return None

    @staticmethod
    def get_by_id(user_id: int) -> dict:
        """Retrieves a user by their user ID."""
        db = get_db()
        row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_username(username: str) -> dict:
        """Retrieves a user by their username (for login checks)."""
        db = get_db()
        row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_merchant_key(merchant_key: str) -> dict:
        """Retrieves a user by their secret API key (for transaction verification)."""
        db = get_db()
        row = db.execute("SELECT * FROM users WHERE merchant_key = ?", (merchant_key,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def update_webhook_url(user_id: int, webhook_url: str) -> bool:
        """Updates the registered webhook callback URL for the merchant."""
        db = get_db()
        cursor = db.cursor()
        cursor.execute(
            "UPDATE users SET webhook_url = ? WHERE id = ?",
            (webhook_url, user_id)
        )
        db.commit()
        return cursor.rowcount > 0
