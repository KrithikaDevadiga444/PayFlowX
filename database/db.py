import sqlite3
import os
from flask import g

SCHEMA_PATH = os.path.join(os.path.dirname(__file__), 'schema.sql')

def get_db_path():
    """
    Dynamically determines the database path.
    Prioritizes os.environ['DATABASE_PATH'], then Flask config, falling back to default.
    """
    if 'DATABASE_PATH' in os.environ:
        return os.environ['DATABASE_PATH']
    try:
        from flask import current_app
        if current_app and 'DATABASE' in current_app.config:
            return current_app.config['DATABASE']
    except Exception:
        pass
    return os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'payflowx.db'))

def get_db():
    """
    Get a database connection.
    Flask request-specific connection that is reused during a single request.
    """
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(get_db_path())
        # Enable foreign keys support in SQLite (disabled by default)
        db.execute("PRAGMA foreign_keys = ON;")
        # Enable Dict-like row access so we can access columns by name: row['username']
        db.row_factory = sqlite3.Row
    return db

def close_db(exception=None):
    """
    Close the database connection at the end of the request context.
    """
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db(app=None):
    """
    Initializes the database schema using the schema.sql file.
    Creates payflowx.db if it does not exist.
    """
    db_path = get_db_path()
    db_dir = os.path.dirname(db_path)
    if not os.path.exists(db_dir):
        os.makedirs(db_dir)
        
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    
    with open(SCHEMA_PATH, 'r') as f:
        schema_sql = f.read()
        
    conn.executescript(schema_sql)
    conn.commit()

    # Dynamic migrations for backward compatibility with existing databases
    # 1. Check if 'FULLY_REFUNDED' is supported in the transactions CHECK constraint.
    # If not, migrate transactions table constraint.
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='transactions'")
        row = cursor.fetchone()
        if row and 'FULLY_REFUNDED' not in row[0]:
            print("Migrating transactions table schema to support 'FULLY_REFUNDED' status...")
            # We disable foreign keys temporarily to rebuild table
            conn.execute("PRAGMA foreign_keys=OFF;")
            conn.execute("BEGIN TRANSACTION;")
            conn.execute("ALTER TABLE transactions RENAME TO old_transactions;")
            conn.execute("""
            CREATE TABLE transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                currency TEXT NOT NULL DEFAULT 'INR',
                status TEXT NOT NULL CHECK(status IN ('PENDING', 'SUCCESS', 'FAILED', 'REFUNDED', 'FULLY_REFUNDED', 'PARTIALLY_REFUNDED')),
                payment_method TEXT,
                description TEXT,
                customer_email TEXT,
                customer_phone TEXT,
                gateway_reference TEXT UNIQUE,
                failure_reason TEXT,
                metadata_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """)
            conn.execute("INSERT INTO transactions SELECT * FROM old_transactions;")
            conn.execute("DROP TABLE old_transactions;")
            conn.commit()
            conn.execute("PRAGMA foreign_keys=ON;")
            print("Successfully migrated transactions table.")
    except Exception as e:
        try:
            conn.rollback()
        except:
            pass
        print(f"Failed to migrate transactions table CHECK constraint: {e}")

    # 2. Add webhook_id column to webhook_logs if not present
    try:
        conn.execute("ALTER TABLE webhook_logs ADD COLUMN webhook_id TEXT UNIQUE;")
        conn.commit()
        print("Added webhook_id column to webhook_logs table.")
    except sqlite3.OperationalError:
        pass # Already exists

    # 3. Create missing composite indexes for performance/pagination
    try:
        conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_user_status_created ON transactions(user_id, status, created_at DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_transactions_user_created ON transactions(user_id, created_at DESC);")
        conn.commit()
    except Exception as e:
        print(f"Failed to create composite indexes: {e}")

    conn.close()
    
    if app:
        # Register teardown function with Flask application context
        app.teardown_appcontext(close_db)
    print(f"Database initialized successfully at: {get_db_path()}")
