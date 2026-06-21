import jwt
import os
import uuid
import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask import current_app

def hash_password(password: str) -> str:
    """Hash a password using Werkzeug's default pbkdf2:sha256 security method."""
    return generate_password_hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plain password against its hashed value."""
    return check_password_hash(password_hash, password)

def generate_merchant_key() -> str:
    """
    Generates a secure API key for merchants.
    Simulates Stripe-like api keys (e.g. pf_test_51a2b3c...)
    """
    random_hex = uuid.uuid4().hex[:24]
    return f"pf_test_{random_hex}"

def generate_jwt_token(user_id: int, username: str) -> str:
    """
    Generates a JWT token for dashboard/session-based API requests.
    Valid for 24 hours.
    """
    secret = current_app.config.get('JWT_SECRET', 'payflowx_jwt_secret_12345')
    payload = {
        'exp': datetime.datetime.utcnow() + datetime.timedelta(days=1),
        'iat': datetime.datetime.utcnow(),
        'sub': user_id,
        'username': username
    }
    return jwt.encode(payload, secret, algorithm='HS256')

def decode_jwt_token(token: str) -> dict:
    """
    Decodes and validates a JWT token.
    Returns payload dict if valid, raises jwt.PyJWTError if invalid/expired.
    """
    secret = current_app.config.get('JWT_SECRET', 'payflowx_jwt_secret_12345')
    # jwt.decode raises ExpiredSignatureError, InvalidTokenError, etc.
    return jwt.decode(token, secret, algorithms=['HS256'])
