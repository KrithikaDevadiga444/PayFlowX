from flask import Blueprint, request, jsonify, g
from services.auth_service import require_merchant_key
from services.payment_service import PaymentService
from models.transaction import Transaction
from utils.helpers import clean_request_data

payment_bp = Blueprint('payments', __name__)

@payment_bp.route('/', methods=['POST'])
@payment_bp.route('/initiate', methods=['POST'])
@require_merchant_key
def create_payment():
    """
    Initiates a new transaction.
    Secure header: X-Merchant-Key
    Request body: {
        "amount": 100.00,
        "currency": "INR",
        "payment_method": "CARD",
        "customer_email": "customer@example.com",
        "customer_phone": "9999999999",
        "description": "Invoice #101",
        "card_details": { "card_number": "..." }, -- Optional
        "metadata": { "order_id": "ord_102" } -- Optional
    }
    """
    data = clean_request_data(request.get_json() or {})
    # Check if a custom payment simulation is requested via headers
    simulation_header = request.headers.get('X-Simulate-Status')

    response, status_code = PaymentService.initiate_payment(
        user_id=g.merchant["id"],
        data=data,
        simulation_header=simulation_header
    )
    return jsonify(response), status_code

@payment_bp.route('/<transaction_id>', methods=['GET'])
@payment_bp.route('/verify/<transaction_id>', methods=['GET'])
@require_merchant_key
def get_payment(transaction_id):
    """
    Retrieves the status and metadata of a payment.
    Secured by X-Merchant-Key.
    """
    response, status_code = PaymentService.verify_payment(transaction_id, g.merchant["id"])
    return jsonify(response), status_code

@payment_bp.route('/refund', methods=['POST'])
@payment_bp.route('/<transaction_id>/refund', methods=['POST'])
@require_merchant_key
def refund_payment(transaction_id=None):
    """
    Refunds a transaction. Can be a full or partial refund.
    Secured by X-Merchant-Key.
    Request body: { "amount": 50.00, "reason": "Customer cancellation" }
    """
    data = clean_request_data(request.get_json() or {})
    if transaction_id is None:
        transaction_id = data.get('transaction_id')
        
    if not transaction_id:
        return jsonify({"error": "INVALID_REQUEST", "message": "transaction_id is required"}), 400
        
    refund_amount = data.get('amount')
    reason = data.get('reason')

    response, status_code = PaymentService.process_refund(
        transaction_id=transaction_id,
        user_id=g.merchant["id"],
        refund_amount=refund_amount,
        reason=reason
    )
    return jsonify(response), status_code

@payment_bp.route('/history', methods=['GET'])
@require_merchant_key
def get_payment_history():
    """
    Retrieves the transaction logs for the authenticated merchant with optional filters.
    Secured by X-Merchant-Key.
    Query Params: status, start_date, end_date, limit, offset.
    """
    status = request.args.get('status')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    # Handle optional pagination
    try:
        limit = min(int(request.args.get('limit', 20)), 100) # Cap at 100 max
        offset = max(int(request.args.get('offset', 0)), 0)
    except ValueError:
        return jsonify({"error": "INVALID_REQUEST", "message": "Limit and offset must be integers"}), 400

    history, total_count = Transaction.get_history(
        user_id=g.merchant["id"],
        status=status,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset
    )
    
    has_more = (offset + limit) < total_count
    
    return jsonify({
        "object": "list",
        "count": len(history),
        "total_count": total_count,
        "has_more": has_more,
        "data": history
    }), 200
