from functools import wraps
from flask import request, jsonify, g
from models.user import User
from utils.security import hash_password, verify_password, generate_jwt_token, decode_jwt_token
import jwt

class AuthService:
    @staticmethod
    def register_merchant(username: str, password: str, webhook_url: str = None) -> dict:
        """
        Registers a new merchant user. Hashes the password and initializes SQLite records.
        """
        if not username or not password:
            return {"error": "INVALID_REQUEST", "message": "Username and password are required"}, 400
            
        # Check if user already exists
        existing_user = User.get_by_username(username)
        if existing_user:
            return {"error": "USERNAME_ALREADY_EXISTS", "message": "Username already exists"}, 409
            
        password_hash = hash_password(password)
        new_user = User.create(username, password_hash, webhook_url)
        
        if not new_user:
            return {"error": "INTERNAL_SERVER_ERROR", "message": "Failed to create user. Please try again."}, 500
            
        return {
            "message": "Merchant registered successfully",
            "merchant_id": new_user["id"],
            "username": new_user["username"],
            "merchant_key": new_user["merchant_key"],
            "webhook_url": new_user["webhook_url"]
        }, 201

    @staticmethod
    def login_merchant(username: str, password: str) -> dict:
        """
        Logins a merchant and issues a dashboard JWT session token.
        """
        if not username or not password:
            return {"error": "INVALID_REQUEST", "message": "Username and password are required"}, 400
            
        user = User.get_by_username(username)
        if not user or not verify_password(password, user["password_hash"]):
            return {"error": "INVALID_CREDENTIALS", "message": "Invalid username or password"}, 401
            
        # Issue JWT Token
        token = generate_jwt_token(user["id"], user["username"])
        
        return {
            "message": "Login successful",
            "token": token,
            "merchant_key": user["merchant_key"],
            "webhook_url": user["webhook_url"]
        }, 200

# Decorator to secure Dashboard APIs using JWT
def require_jwt(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        # Check for Authorization header
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            try:
                token = auth_header.split(" ")[1] # Bearer <token>
            except IndexError:
                return jsonify({"error": "UNAUTHORIZED", "message": "Bearer token malformed"}), 401
                
        if not token:
            return jsonify({"error": "UNAUTHORIZED", "message": "Token is missing"}), 401
            
        try:
            payload = decode_jwt_token(token)
            # Store merchant user data in Flask g context
            g.user = User.get_by_id(payload['sub'])
            if not g.user:
                return jsonify({"error": "UNAUTHORIZED", "message": "User not found"}), 401
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "UNAUTHORIZED", "message": "Token has expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "UNAUTHORIZED", "message": "Invalid token"}), 401
            
        return f(*args, **kwargs)
    return decorated

# Decorator to secure Transaction APIs using Merchant Secret Key (X-Merchant-Key)
def require_merchant_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        merchant_key = request.headers.get('X-Merchant-Key')
        
        # Alternatively support Bearer token format with pf_test key
        if not merchant_key and 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            if auth_header.startswith("Bearer "):
                potential_key = auth_header.split(" ")[1]
                if potential_key.startswith("pf_test_"):
                    merchant_key = potential_key
                    
        if not merchant_key:
            return jsonify({
                "error": "UNAUTHORIZED",
                "message": "API Key is missing. Pass X-Merchant-Key header or Bearer token."
            }), 401
            
        merchant = User.get_by_merchant_key(merchant_key)
        if not merchant:
            return jsonify({
                "error": "UNAUTHORIZED",
                "message": "Invalid API Key provided."
            }), 401
            
        # Store active merchant details in Flask g context
        g.merchant = merchant
        return f(*args, **kwargs)
    return decorated

# Decorator to secure APIs with either JWT or Merchant Key (flexible auth)
def require_jwt_or_merchant_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        # 1. Try JWT Bearer first
        token = None
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            if auth_header.startswith("Bearer "):
                potential_token = auth_header.split(" ")[1]
                # If it's a merchant key in Bearer, skip to next check
                if not potential_token.startswith("pf_test_"):
                    token = potential_token
                    
        if token:
            try:
                payload = decode_jwt_token(token)
                g.user = User.get_by_id(payload['sub'])
                if g.user:
                    g.merchant = g.user
                    return f(*args, **kwargs)
            except Exception:
                pass
                
        # 2. Try Merchant Key
        merchant_key = request.headers.get('X-Merchant-Key')
        if not merchant_key and 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            if auth_header.startswith("Bearer "):
                potential_key = auth_header.split(" ")[1]
                if potential_key.startswith("pf_test_"):
                    merchant_key = potential_key
                    
        if merchant_key:
            merchant = User.get_by_merchant_key(merchant_key)
            if merchant:
                g.merchant = merchant
                g.user = merchant
                return f(*args, **kwargs)
                
        return jsonify({
            "error": "UNAUTHORIZED",
            "message": "Authentication required. Provide valid JWT token or Merchant Key."
        }), 401
    return decorated
