from flask import Blueprint, request, jsonify, g
from services.auth_service import AuthService, require_jwt
from models.user import User
from utils.helpers import clean_request_data

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/signup', methods=['POST'])
def signup():
    """
    Registers a new merchant.
    Request body: { "username": "...", "password": "...", "webhook_url": "..." }
    """
    data = clean_request_data(request.get_json() or {})
    username = data.get('username')
    password = data.get('password')
    webhook_url = data.get('webhook_url')

    response, status_code = AuthService.register_merchant(username, password, webhook_url)
    return jsonify(response), status_code

@auth_bp.route('/login', methods=['POST'])
def login():
    """
    Authenticates merchant and returns a JWT dashboard token.
    Request body: { "username": "...", "password": "..." }
    """
    data = clean_request_data(request.get_json() or {})
    username = data.get('username')
    password = data.get('password')

    response, status_code = AuthService.login_merchant(username, password)
    return jsonify(response), status_code

@auth_bp.route('/profile', methods=['GET'])
@require_jwt
def get_profile():
    """
    Returns profile information for the authenticated user.
    """
    user = g.user
    return jsonify({
        "merchant_id": user["id"],
        "username": user["username"],
        "merchant_key": user["merchant_key"],
        "webhook_url": user["webhook_url"],
        "created_at": user["created_at"]
    }), 200

@auth_bp.route('/profile/webhook', methods=['PUT'])
@require_jwt
def update_webhook():
    """
    Updates the merchant's webhook callback URL.
    Request body: { "webhook_url": "..." }
    """
    data = clean_request_data(request.get_json() or {})
    webhook_url = data.get('webhook_url')

    if not webhook_url:
        return jsonify({"error": "INVALID_REQUEST", "message": "webhook_url is required"}), 400

    success = User.update_webhook_url(g.user["id"], webhook_url)
    if success:
        return jsonify({
            "message": "Webhook URL updated successfully",
            "webhook_url": webhook_url
        }), 200
        
    return jsonify({"error": "INTERNAL_SERVER_ERROR", "message": "Failed to update webhook URL"}), 500
