import razorpay
from flask import Blueprint, request, jsonify, render_template, current_app, redirect, url_for, session
from flask_login import login_required, current_user
import logging
import datetime
import uuid

# Import functions and data from your existing billing and auth modules
from billing import PLANS,get_razorpay_client, get_billing_details, initialize_user_billing, add_credits_to_user, create_payment_order, verify_payment_signature, record_successful_payment
from auth import User # User class might be used for current_user properties

logger = logging.getLogger(__name__)

payment_bp = Blueprint('payment', __name__, template_folder='templates')


@payment_bp.route('/create_order', methods=['POST'])
@login_required
def create_order():
    """
    API endpoint to create a Razorpay Order for one-time payments.
    """
    try:
        data = request.get_json()
        plan_id = data.get('plan_id')
        short_uuid = str(uuid.uuid4())[:20]
        if not plan_id or plan_id not in PLANS:
            return jsonify({"success": False, "error": "Invalid plan selected for payment."}), 400

        selected_plan = PLANS[plan_id]
        if selected_plan['price'] <= 0:
            return jsonify({"success": False, "error": "Cannot create order for a free plan."}), 400

        amount_in_paise = int(selected_plan['price'] * 100)

        client = get_razorpay_client()
        
        order_data = {
            "amount": amount_in_paise,
            "currency": "INR",
            "receipt": f"rcpt_{short_uuid}",
            "notes": {
                "user_id": str(current_user.id),
                "user_email": getattr(current_user, 'email_google', 'N/A'),
                "payment_type": "one-time-credits",
                "plan_id": plan_id
            }
        }

        order = client.order.create(data=order_data)
        logger.info(f"Created Razorpay Order {order['id']} for user {current_user.id} for amount {amount_in_paise} paise (Plan: {plan_id}).")

        return jsonify({
            "success": True,
            "order_id": order['id'],
            "razorpay_key_id": current_app.config['RAZORPAY_KEY_ID'],
            "amount": order['amount'],
            "currency": order['currency'],
            "user_name": current_user.username,
            "user_email": getattr(current_user, 'email_google', 'N/A'),
            "plan_id": plan_id
        })

    except Exception as e:
        logger.error(f"Error creating Razorpay order for user {current_user.id}: {e}", exc_info=True)
        return jsonify({"success": False, "error": "Could not create payment order. Please try again."}), 500


@payment_bp.route('/verify_payment', methods=['POST'])
@login_required
def verify_payment():
    """
    API endpoint to verify the Razorpay Order payment signature.
    This now returns explicit redirect URLs for success and failure.
    """
    try:
        data = request.get_json()
        razorpay_payment_id = data.get('razorpay_payment_id')
        razorpay_order_id = data.get('razorpay_order_id')
        razorpay_signature = data.get('razorpay_signature')
        plan_id = data.get('plan_id')
        amount_paid = data.get('amount')

        # ✨ FIX: Helper function to create a clean failure URL
        def get_failure_url(message):
            return url_for('main.payment_failure_page', message=message)

        if not all([razorpay_payment_id, razorpay_order_id, razorpay_signature, plan_id, amount_paid]):
            error_msg = "Missing payment verification details. Please contact support."
            return jsonify({"success": False, "redirect_url": get_failure_url(error_msg), "error": error_msg})

        if verify_payment_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
            logger.info(f"Payment verified for user {current_user.id}, Payment ID: {razorpay_payment_id}")
            
            if add_credits_to_user(current_user.id, amount_paid):
                record_successful_payment(current_user.id, plan_id, razorpay_order_id, razorpay_payment_id)
                session['payment_details'] = {'payment_id': razorpay_payment_id, 'order_id': razorpay_order_id}
                return jsonify({"success": True, "redirect_url": url_for('main.payment_success_page')})
            else:
                error_msg = "Payment verified, but failed to update your account. Please contact support."
                logger.error(f"Payment for user {current_user.id} was verified, but failed to add credits.")
                return jsonify({"success": False, "redirect_url": get_failure_url(error_msg), "error": error_msg})
        else:
            error_msg = "Payment verification failed. The signature was invalid."
            return jsonify({"success": False, "redirect_url": get_failure_url(error_msg), "error": error_msg})

    except razorpay.errors.SignatureVerificationError as e:
        error_msg = "Payment verification failed. This may happen if the payment is incomplete or fraudulent."
        logger.warning(f"Payment signature verification failed for user {current_user.id}. Error: {e}")
        return jsonify({"success": False, "redirect_url": get_failure_url(error_msg), "error": error_msg})
    except Exception as e:
        error_msg = "An unexpected error occurred while verifying the payment. Please try again."
        logger.error(f"An unexpected error occurred during payment verification for user {current_user.id}: {e}", exc_info=True)
        return jsonify({"success": False, "redirect_url": get_failure_url(error_msg), "error": error_msg})