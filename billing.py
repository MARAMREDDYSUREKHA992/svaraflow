import razorpay
import os
from flask import current_app
import datetime
import logging
from google.cloud import firestore # Import Firestore

logger = logging.getLogger(__name__)

# --- Plan Configuration ---
# For one-time payments, razorpay_plan_id is not directly used for subscriptions.
# Price is in INR, will be converted to paise for Razorpay Orders.
PLANS = {
    "trial": {"name": "Free Trial", "limit": 10000, "price": 0},
    "lite": {"name": "Lite", "limit": 50000, "price": 799},
    "basic": {"name": "Basic", "limit": 100000, "price": 1600},
    "pro": {"name": "Pro", "limit": 500000, "price": 12000},
    "max": {"name": "Max", "limit": 3000000, "price": 45000}
}

# --- Firestore Client Access ---
def get_firestore_db():
    """Returns the Firestore client from the current Flask app context."""
    if not hasattr(current_app, 'db'):
        raise RuntimeError("Firestore client not initialized on Flask app. Ensure app.db is set.")
    return current_app.db

# --- Razorpay Client Initialization ---
def get_razorpay_client():
    """Initializes and returns the Razorpay client."""
    key_id = current_app.config.get('RAZORPAY_KEY_ID')
    key_secret = current_app.config.get('RAZORPAY_KEY_SECRET')
    if not key_id or not key_secret or 'YOUR_RAZORPAY' in key_id or 'YOUR_RAZORPAY' in key_secret:
        logger.error("Razorpay keys are not configured properly in the application.")
        raise ValueError("Payment gateway is not configured.")
    return razorpay.Client(auth=(key_id, key_secret))

# --- User Billing Management (Firestore-backed) ---
def initialize_user_billing(user_id):
    """
    Initializes billing data for a new user in Firestore if they don't exist.
    Sets default trial plan and usage, and initializes one_time_credits.
    """
    db = get_firestore_db()
    billing_doc_ref = db.collection('billing_profiles').document(str(user_id))
    
    billing_doc = billing_doc_ref.get()

    if not billing_doc.exists:
        initial_data = {
            "current_plan_id": "trial", # Trial plan is still the default for new users
            "usage": {plan_id: 0 for plan_id in PLANS}, # Usage per plan still tracked
            "payment_history": [],
            "one_time_credits": 0, # Key for one-time payment credits
            # Removed subscription-specific fields: razorpay_subscription_id, subscription_status
        }
        billing_doc_ref.set(initial_data)
        logger.info(f"Initialized new billing profile for user {user_id} in Firestore.")
        return initial_data
    else:
        logger.info(f"Billing profile for user {user_id} already exists in Firestore.")
        # Ensure existing profiles have one_time_credits field
        user_data = billing_doc.to_dict()
        if 'one_time_credits' not in user_data:
            billing_doc_ref.update({'one_time_credits': 0})
            user_data['one_time_credits'] = 0
            logger.info(f"Added 'one_time_credits' field to existing profile for user {user_id}.")
        return user_data

def get_billing_details(user_id):
    """Retrieves all comprehensive billing details for a user from Firestore."""
    db = get_firestore_db()
    billing_doc_ref = db.collection('billing_profiles').document(str(user_id))
    billing_doc = billing_doc_ref.get()

    if not billing_doc.exists:
        logger.warning(f"Billing profile for user {user_id} not found. Initializing it.")
        return initialize_user_billing(user_id) # Initialize if not found
    
    user_billing_data = billing_doc.to_dict()
    current_plan_id = user_billing_data.get('current_plan_id', 'trial')
    current_plan_info = PLANS.get(current_plan_id, PLANS['trial'])

    # Ensure 'usage' dictionary has all plans, initializing new ones to 0 if they don't exist
    for plan_id in PLANS:
        user_billing_data['usage'].setdefault(plan_id, 0)
    
    characters_used_for_current_plan = user_billing_data.get('usage', {}).get(current_plan_id, 0)

    return {
        "user_id": user_id,
        "current_plan_id": current_plan_id,
        "plan": current_plan_info,
        "plan_limit": current_plan_info.get('limit', 0),
        "characters_used": characters_used_for_current_plan,
        "usage": user_billing_data.get('usage', {}),
        "one_time_credits": user_billing_data.get('one_time_credits', 0), # Include one-time credits
        # Removed subscription-specific fields: razorpay_subscription_id, subscription_status
    }

def update_user_plan(user_id, new_plan_id):
    """Updates a user's current plan ID in Firestore. (Less critical for one-time payment model)"""
    db = get_firestore_db()
    billing_doc_ref = db.collection('billing_profiles').document(str(user_id))

    if new_plan_id not in PLANS:
        logger.error(f"Attempted to set invalid plan_id '{new_plan_id}' for user {user_id}.")
        return False

    try:
        billing_doc_ref.update({
            'current_plan_id': new_plan_id,
            f'usage.{new_plan_id}': firestore.Increment(0) # Ensure usage field exists for new plan
        })
        logger.info(f"User {user_id} switched to plan '{new_plan_id}' in Firestore.")
        return True
    except Exception as e:
        logger.error(f"Error updating user {user_id} plan to '{new_plan_id}' in Firestore: {e}", exc_info=True)
        return False

# Removed subscription-specific functions
# def update_user_subscription_status(user_id, subscription_id, status): ...
# def cancel_user_plan(user_id): ...

# --- Usage Tracking (Now Firestore-backed, primarily using one_time_credits) ---
def check_and_update_usage(user_id, char_count):
    """
    Checks usage against available one_time_credits and updates character count in Firestore.
    If no credits, checks against trial plan limit.
    """
    db = get_firestore_db()
    billing_doc_ref = db.collection('billing_profiles').document(str(user_id))

    try:
        # Use a transaction to ensure atomicity for read-modify-write
        transaction = db.transaction()

        @firestore.transactional
        def update_in_transaction(transaction, doc_ref, char_count_to_add):
            snapshot = doc_ref.get(transaction=transaction)
            if not snapshot.exists:
                raise ValueError(f"Billing profile for user {user_id} not found during transaction.")
            
            user_billing_data = snapshot.to_dict()
            current_plan_id = user_billing_data.get('current_plan_id', 'trial')
            plan_info = PLANS.get(current_plan_id, PLANS['trial'])
            current_usage_for_plan = user_billing_data.get('usage', {}).get(current_plan_id, 0)
            one_time_credits = user_billing_data.get('one_time_credits', 0)

            # Priority 1: Use one_time_credits if available
            if one_time_credits >= char_count_to_add:
                new_one_time_credits = one_time_credits - char_count_to_add
                transaction.update(doc_ref, {'one_time_credits': new_one_time_credits})
                logger.info(f"User {user_id} used {char_count_to_add} from one-time credits. Remaining: {new_one_time_credits:,.0f}.")
                # Return usage for the current plan, but indicate credits were used
                return {"success": True, "new_total_usage": current_usage_for_plan, "new_pro_rated_cost": 0, "used_credits": True}

            # Priority 2: If no one_time_credits, check trial plan limit
            elif current_plan_id == 'trial':
                remaining_chars_in_trial = plan_info['limit'] - current_usage_for_plan
                if char_count_to_add > remaining_chars_in_trial:
                    logger.warning(f"Trial plan limit exceeded for user {user_id}. Attempted {char_count_to_add}, remaining {remaining_chars_in_trial}.")
                    return {"success": False, "error": f"Your Trial plan limit of {plan_info['limit']:,} characters has been exceeded. Please upgrade or purchase credits."}
                else:
                    # Update usage for the trial plan
                    new_total_usage_for_plan = current_usage_for_plan + char_count_to_add
                    transaction.update(doc_ref, {f'usage.{current_plan_id}': new_total_usage_for_plan})
                    logger.info(f"User {user_id} used {char_count_to_add} on trial plan. New usage: {new_total_usage_for_plan}.")
                    return {"success": True, "new_total_usage": new_total_usage_for_plan, "new_pro_rated_cost": 0, "used_credits": False}

            # Priority 3: If on a paid plan (not trial) but no credits, and not unlimited
            elif plan_info['limit'] != float('inf'): # Check if it's a limited paid plan
                remaining_chars_in_plan = plan_info['limit'] - current_usage_for_plan
                if char_count_to_add > remaining_chars_in_plan:
                    logger.warning(f"Paid plan limit exceeded for user {user_id}. Attempted {char_count_to_add}, remaining {remaining_chars_in_plan}.")
                    return {"success": False, "error": f"Your '{plan_info['name']}' plan limit of {plan_info['limit']:,} characters has been exceeded. Please purchase more credits."}
                else:
                    # Update usage for the paid plan
                    new_total_usage_for_plan = current_usage_for_plan + char_count_to_add
                    transaction.update(doc_ref, {f'usage.{current_plan_id}': new_total_usage_for_plan})
                    new_cost = (new_total_usage_for_plan / plan_info['limit']) * plan_info['price'] if plan_info.get('price', 0) > 0 else 0.0
                    logger.info(f"User {user_id} used {char_count_to_add} on paid plan '{plan_info['name']}'. New usage: {new_total_usage_for_plan}, New cost: {new_cost:.2f}.")
                    return {"success": True, "new_total_usage": new_total_usage_for_plan, "new_pro_rated_cost": new_cost, "used_credits": False}
            
            # Priority 4: Unlimited paid plan
            elif plan_info['limit'] == float('inf'):
                new_total_usage_for_plan = current_usage_for_plan + char_count_to_add
                transaction.update(doc_ref, {f'usage.{current_plan_id}': new_total_usage_for_plan})
                logger.info(f"User {user_id} on unlimited plan '{plan_info['name']}'. Usage tracked: {new_total_usage_for_plan}.")
                return {"success": True, "new_total_usage": new_total_usage_for_plan, "new_pro_rated_cost": 0, "used_credits": False}

            # Fallback for unexpected scenarios (shouldn't be reached if logic is comprehensive)
            return {"success": False, "error": "Could not determine usage policy for your current plan. Please contact support."}

        return update_in_transaction(transaction, billing_doc_ref, char_count)

    except Exception as e:
        logger.error(f"Error checking/updating usage for user {user_id} in Firestore: {e}", exc_info=True)
        return {"success": False, "error": f"Failed to update usage: {e}"}


# --- Payment Processing (One-Time Order based) ---
def create_payment_order(user_id, plan_id):
    """Creates a Razorpay Order for a selected plan (one-time payment)."""
    # This function is now used for all paid plans, as they are one-time credit purchases.
    plan = PLANS[plan_id]
    amount_in_paise = int(plan['price'] * 100) # Price from PLANS is in INR, convert to paise

    try:
        client = get_razorpay_client()
        order_data = {
            "amount": amount_in_paise,
            "currency": "INR",
            "receipt": f"receipt_user_{user_id}_{plan_id}_{os.urandom(4).hex()}",
            "notes": {"user_id": str(user_id), "plan_id": plan_id, "payment_type": "one-time"}
        }
        order = client.order.create(data=order_data)
        logger.info(f"Razorpay order created for user {user_id}, plan {plan_id}. Order ID: {order['id']}")
        return {"success": True, "order": order}
    except Exception as e:
        logger.error(f"Error creating Razorpay order for user {user_id}, plan {plan_id}: {e}", exc_info=True)
        return {"success": False, "error": f"Payment gateway error: {e}"}

def verify_payment_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
    """Verifies the payment signature for a Razorpay Order."""
    try:
        client = get_razorpay_client()
        params_dict = {
            'razorpay_order_id': razorpay_order_id,
            'razorpay_payment_id': razorpay_payment_id,
            'razorpay_signature': razorpay_signature
        }
        client.utility.verify_payment_signature(params_dict)
        logger.info(f"Payment signature verified for order {razorpay_order_id}, payment {razorpay_payment_id}.")
        return True
    except Exception as e:
        logger.error(f"Payment signature verification FAILED for order {razorpay_order_id}, payment {razorpay_payment_id}: {e}", exc_info=True)
        return False

# Removed subscription-specific payment functions
# def create_razorpay_subscription_order(user_id, plan_id): ...
# def verify_subscription_payment_signature(razorpay_payment_id, razorpay_subscription_id, razorpay_signature): ...
# def cancel_razorpay_subscription(user_id, subscription_id): ...


# --- Misc Functions (Firestore-backed) ---
def record_successful_payment(user_id, plan_id, order_id, payment_id):
    """Records the details of a successful one-time payment in Firestore."""
    db = get_firestore_db()
    billing_doc_ref = db.collection('billing_profiles').document(str(user_id))
    
    payment_record = {
        "plan_id": plan_id,
        "order_id": order_id, # Changed from subscription_id
        "payment_id": payment_id,
        "amount": PLANS[plan_id]['price'], # Amount in INR
        "date": datetime.datetime.utcnow().isoformat(),
        "type": "one-time" # Added type for clarity
    }
    try:
        billing_doc_ref.update({
            'payment_history': firestore.ArrayUnion([payment_record])
        })
        logger.info(f"Recorded successful one-time payment for user {user_id}, plan {plan_id}, payment {payment_id} in Firestore.")
        return True
    except Exception as e:
        logger.error(f"Error recording successful payment for user {user_id} in Firestore: {e}", exc_info=True)
        return False

def get_upgrade_plans(current_plan_id):
    """Returns a dictionary of plans that are an upgrade from the current plan."""
    if current_plan_id not in PLANS:
        return {}
    current_plan_price = PLANS[current_plan_id]['price']
    return {
        pid: pinfo for pid, pinfo in PLANS.items()
        if pinfo['price'] > current_plan_price and pid != 'trial'
    }

def calculate_all_plan_bills(user_id):
    """Calculates the bill for each individual plan based on usage and a grand total from Firestore."""
    details = get_billing_details(user_id) # Get fresh details from Firestore
    usage_dict = details.get('usage', {})
    plan_bills = {}
    grand_total_bill = 0.0
    for plan_id, plan_details in PLANS.items():
        usage = usage_dict.get(plan_id, 0)
        bill = 0.0
        # For one-time payments, bill is typically 0 for usage, as payment is upfront for credits.
        # This function might be less relevant if only one-time credits are used.
        # However, if you want to show "cost per plan" based on usage of *those plans*, keep this logic.
        # If the price is 0 (like trial), bill is 0.
        if plan_details.get('price', 0) > 0 and plan_details.get('limit', 0) > 0 and plan_details.get('limit') != float('inf') and usage > 0:
            bill = (usage / plan_details['limit']) * plan_details['price']
        plan_bills[plan_id] = bill
        grand_total_bill += bill # This will sum up costs based on "plan usage", not credit usage.
    
    # Add one-time credit balance to the return, though not part of "bill"
    return {"plan_bills": plan_bills, "grand_total_bill": grand_total_bill, "one_time_credits": details.get('one_time_credits', 0)}

def add_credits_to_user(user_id, amount_paid):
    """
    Adds credits to a user's account in Firestore after a successful one-time payment.
    """
    db = get_firestore_db()
    billing_doc_ref = db.collection('billing_profiles').document(str(user_id))
    
    inr_amount = amount_paid / 100
    credits_to_add = inr_amount * 1000 # Assuming 1 INR = 1000 characters/credits per Rupee

    try:
        billing_doc_ref.update({
            'one_time_credits': firestore.Increment(credits_to_add)
        })
        logger.info(f"Successfully added {credits_to_add:,.0f} credits to user {user_id} in Firestore. New balance: {firestore.Increment(credits_to_add)}")
        return True
    except Exception as e:
        logger.error(f"Error adding one-time credits to user {user_id} in Firestore: {e}", exc_info=True)
        return False
