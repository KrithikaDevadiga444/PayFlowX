from flask import Blueprint, request, jsonify, g
from services.auth_service import require_jwt
from models.webhook_log import WebhookLog
from utils.helpers import logger, clean_request_data

webhook_bp = Blueprint('webhooks', __name__)

@webhook_bp.route('/test-callback', methods=['POST'])
def test_callback():
    """
    A sandbox callback URL. Developers can set their webhook_url to this
    endpoint to test webhook dispatches locally without external servers.
    """
    payload = request.get_json() or {}
    event_type = payload.get('event', 'unknown')
    txn_id = payload.get('transaction_id') or payload.get('data', {}).get('transaction_id', 'N/A')
    
    logger.info(f"[SANDBOX WEBHOOK] Event: {event_type} | Transaction: {txn_id} | Payload: {payload}")
    
    return jsonify({
        "status": "received",
        "message": "Webhook processed successfully by PayFlowX Sandbox Listener",
        "received_event": event_type,
        "received_transaction_id": txn_id,
        "received_payload": payload
    }), 200

@webhook_bp.route('/logs', methods=['GET'])
@require_jwt
def get_webhook_logs():
    """
    Retrieves webhook delivery attempt logs for the merchant dashboard.
    Secured by JWT.
    """
    try:
        limit = min(int(request.args.get('limit', 20)), 100)
        offset = max(int(request.args.get('offset', 0)), 0)
    except ValueError:
        return jsonify({"error": "INVALID_REQUEST", "message": "Limit and offset must be integers"}), 400

    logs, total_count = WebhookLog.get_by_user_id(
        user_id=g.user["id"],
        limit=limit,
        offset=offset
    )

    has_more = (offset + limit) < total_count

    return jsonify({
        "object": "list",
        "count": len(logs),
        "total_count": total_count,
        "has_more": has_more,
        "data": logs
    }), 200
