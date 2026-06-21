import json
from models.transaction import Transaction
from models.refund import Refund
from models.user import User
from utils.helpers import generate_id, is_valid_email, logger, log_structured
from services.webhook_service import WebhookService

class PaymentService:
    @staticmethod
    def initiate_payment(user_id: int, data: dict, simulation_header: str = None) -> tuple:
        """
        Validates the request data, runs duplicate prevention checks,
        simulates payment processor response, saves the transaction,
        and triggers a webhook.
        """
        amount = data.get('amount')
        currency = data.get('currency', 'INR').upper()
        payment_method = data.get('payment_method')
        customer_email = data.get('customer_email')
        customer_phone = data.get('customer_phone')
        description = data.get('description', '')
        metadata = data.get('metadata', {})
        
        # 1. Validation Checks
        if amount is None or not isinstance(amount, (int, float)) or amount <= 0:
            return {"error": "INVALID_REQUEST", "message": "Amount must be a positive number"}, 400
            
        if not payment_method or payment_method not in ['CARD', 'UPI', 'NETBANKING']:
            return {"error": "INVALID_REQUEST", "message": "Payment method must be 'CARD', 'UPI', or 'NETBANKING'"}, 400
            
        if not customer_email or not is_valid_email(customer_email):
            return {"error": "INVALID_REQUEST", "message": "A valid customer email is required"}, 400

        # Extract card number if present for CARD payment method
        card_number = None
        if payment_method == 'CARD':
            card_details = data.get('card_details')
            if card_details and isinstance(card_details, dict):
                card_number = card_details.get('card_number')

        # 2. Duplicate Transaction Prevention Check
        duplicate = Transaction.check_duplicate(
            user_id=user_id,
            amount=amount,
            customer_email=customer_email,
            payment_method=payment_method,
            window_seconds=120
        )
        if duplicate:
            return {
                "error": "DUPLICATE_TRANSACTION",
                "message": "An identical transaction was processed recently. Please wait 2 minutes to retry.",
                "original_transaction": {
                    "transaction_id": duplicate["transaction_id"],
                    "status": duplicate["status"],
                    "created_at": duplicate["created_at"]
                }
            }, 409

        # 3. Transaction Simulation Logic
        status = "SUCCESS"
        failure_reason = None
        
        # Priority 1: FORCE failure cases
        if amount > 5000:
            status = "FAILED"
            failure_reason = "AMOUNT_LIMIT_EXCEEDED"
        elif payment_method == 'CARD' and card_number and str(card_number).endswith('0000'):
            status = "FAILED"
            failure_reason = "CARD_DECLINED"
        # Priority 2: Custom simulation via headers
        elif simulation_header:
            sim_status = simulation_header.upper()
            if sim_status in ['SUCCESS', 'PENDING', 'FAILED']:
                status = sim_status
                if status == 'FAILED':
                    failure_reason = "SIMULATED_FAILURE"
            elif sim_status == 'INSUFFICIENT_BALANCE':
                status = "FAILED"
                failure_reason = "INSUFFICIENT_BALANCE"
            elif sim_status == 'DECLINED':
                status = "FAILED"
                failure_reason = "CARD_DECLINED"
        # Priority 3: Fallback simulation rules
        else:
            amount_str = f"{amount:.2f}"
            if amount_str.endswith(".99"):
                status = "FAILED"
                failure_reason = "INSUFFICIENT_BALANCE"
            elif amount_str.endswith(".50"):
                status = "PENDING"
            elif amount_str.endswith(".44"):
                status = "FAILED"
                failure_reason = "GATEWAY_TIMEOUT"
            elif payment_method == 'CARD' and card_number:
                if str(card_number).endswith('1111'):
                    status = "FAILED"
                    failure_reason = "INSUFFICIENT_FUNDS"
                elif str(card_number).endswith('2222'):
                    status = "FAILED"
                    failure_reason = "EXPIRED_CARD"

        # Generate IDs
        transaction_id = generate_id('tx')
        gateway_reference = generate_id('gw')
        metadata_json = json.dumps(metadata) if metadata else None
        
        # Log payment request
        log_structured(
            'info',
            "Payment request processed",
            {
                "merchant_id": user_id,
                "transaction_id": transaction_id,
                "amount": amount,
                "currency": currency,
                "payment_method": payment_method,
                "status": status,
                "failure_reason": failure_reason,
                "event": "payment_request"
            }
        )

        # Save to DB
        txn = Transaction.create(
            transaction_id=transaction_id,
            user_id=user_id,
            amount=amount,
            currency=currency,
            status=status,
            payment_method=payment_method,
            description=description,
            customer_email=customer_email,
            customer_phone=customer_phone,
            gateway_reference=gateway_reference,
            failure_reason=failure_reason,
            metadata_json=metadata_json
        )
        
        # 4. Trigger Webhook Callback (Non-blocking background thread)
        merchant = User.get_by_id(user_id)
        if merchant and merchant.get('webhook_url'):
            event_type = f"payment.{status.lower()}"
            payload = {
                "event": event_type,
                "transaction_id": txn["transaction_id"],
                "amount": txn["amount"],
                "status": txn["status"]
            }
            WebhookService.dispatch_webhook_async(
                user_id=user_id,
                webhook_url=merchant['webhook_url'],
                transaction_id=transaction_id,
                event_type=event_type,
                payload=payload
            )
            
        return txn, 201

    @staticmethod
    def verify_payment(transaction_id: str, user_id: int) -> tuple:
        """
        Retrieves current payment status.
        If payment is PENDING, we simulate updates if checked again.
        (Transitions PENDING payments to SUCCESS to represent async bank confirmation)
        """
        txn = Transaction.get_by_id(transaction_id, user_id)
        if not txn:
            return {"error": "TRANSACTION_NOT_FOUND", "message": "Transaction not found"}, 404
            
        # Simulate final confirmation for pending transactions:
        # When merchant queries a PENDING transaction, simulate 80% chance it succeeds, 20% fails.
        if txn["status"] == "PENDING":
            import random
            new_status = "SUCCESS" if random.random() < 0.8 else "FAILED"
            failure_reason = "AUTHENTICATION_FAILED" if new_status == "FAILED" else None
            
            Transaction.update_status(transaction_id, new_status, failure_reason)
            txn = Transaction.get_by_id(transaction_id, user_id)
            
            log_structured(
                'info',
                "Transaction status updated (async bank confirmation)",
                {
                    "merchant_id": user_id,
                    "transaction_id": transaction_id,
                    "old_status": "PENDING",
                    "new_status": new_status,
                    "failure_reason": failure_reason,
                    "event": "transaction_status_updated"
                }
            )

            # Fire webhook about transition
            merchant = User.get_by_id(user_id)
            if merchant and merchant.get('webhook_url'):
                event_type = f"payment.{new_status.lower()}"
                payload = {
                    "event": event_type,
                    "transaction_id": txn["transaction_id"],
                    "amount": txn["amount"],
                    "status": txn["status"]
                }
                WebhookService.dispatch_webhook_async(
                    user_id=user_id,
                    webhook_url=merchant['webhook_url'],
                    transaction_id=transaction_id,
                    event_type=event_type,
                    payload=payload
                )

        return txn, 200

    @staticmethod
    def process_refund(transaction_id: str, user_id: int, refund_amount: float, reason: str = None) -> tuple:
        """
        Processes a full or partial refund for a successful payment.
        Validates refund bounds, updates original transaction status, and triggers webhook.
        """
        # Validate input
        if refund_amount is None or refund_amount <= 0:
            return {"error": "INVALID_REQUEST", "message": "Refund amount must be a positive number"}, 400
            
        # 1. Fetch original transaction
        txn = Transaction.get_by_id(transaction_id, user_id)
        if not txn:
            return {"error": "TRANSACTION_NOT_FOUND", "message": "Transaction not found"}, 404
            
        if txn["status"] not in ["SUCCESS", "PARTIALLY_REFUNDED"]:
            return {
                "error": "INVALID_TRANSACTION_STATUS", 
                "message": f"Cannot refund transaction with status '{txn['status']}'. Only successful payments can be refunded."
            }, 400
            
        # 2. Check bounds (avoid total refunds > original amount)
        total_refunded = Refund.get_total_refunded(transaction_id)
        original_amount = txn["amount"]
        
        if total_refunded + refund_amount > original_amount:
            return {
                "error": "REFUND_LIMIT_EXCEEDED",
                "message": f"Refund limit exceeded. Original amount: {original_amount}, already refunded: {total_refunded}, requested: {refund_amount}."
            }, 400

        # 3. Simulate refund processing (always succeed unless simulation header forces fail)
        refund_id = generate_id('rf')
        status = "SUCCESS"
        
        # Log refund request
        log_structured(
            'info',
            "Refund request processed",
            {
                "merchant_id": user_id,
                "transaction_id": transaction_id,
                "refund_id": refund_id,
                "amount": refund_amount,
                "reason": reason,
                "status": status,
                "event": "refund_request"
            }
        )

        # Save refund
        ref = Refund.create(
            refund_id=refund_id,
            transaction_id=transaction_id,
            amount=refund_amount,
            reason=reason or "Merchant initiated",
            status=status
        )
        
        # 4. Update parent transaction status
        new_total_refunded = total_refunded + refund_amount
        if new_total_refunded >= original_amount:
            Transaction.update_status(transaction_id, "FULLY_REFUNDED")
        else:
            Transaction.update_status(transaction_id, "PARTIALLY_REFUNDED")
            
        # Fetch updated transaction state
        updated_txn = Transaction.get_by_id(transaction_id, user_id)
            
        # 5. Trigger Webhook callback
        merchant = User.get_by_id(user_id)
        if merchant and merchant.get('webhook_url'):
            event_type = "payment.refunded"
            payload = {
                "event": event_type,
                "transaction_id": ref["transaction_id"],
                "amount": ref["amount"],
                "status": updated_txn["status"]
            }
            WebhookService.dispatch_webhook_async(
                user_id=user_id,
                webhook_url=merchant['webhook_url'],
                transaction_id=transaction_id,
                event_type=event_type,
                payload=payload
            )

        return ref, 201
