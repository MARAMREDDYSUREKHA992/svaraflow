# auth.py

from flask import Blueprint, redirect, url_for, flash, request, jsonify, session, current_app
from flask_login import UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from google.cloud import storage
import logging

# Import billing functions
from billing import initialize_user_billing

auth_bp = Blueprint('auth', __name__)
logger = logging.getLogger(__name__)

class User(UserMixin):
    def __init__(self, id, username, password_hash=None, google_id=None, email_google=None, profile_pic_url=None):
        self.id = str(id)
        self.username = username
        self.password_hash = password_hash
        self.google_id = google_id
        self.email_google = email_google
        self.profile_pic_url = profile_pic_url

    def get_id(self):
        return str(self.id)

# --- Firestore User Functions ---

def get_user_from_db(user_id=None, google_id=None, email=None):
    db = current_app.db
    users_ref = db.collection('users')
    
    try:
        if user_id:
            doc = users_ref.document(str(user_id)).get()
            if doc.exists:
                return User(**doc.to_dict())
        
        query_ref = None
        if google_id:
            query_ref = users_ref.where('google_id', '==', google_id)
        elif email:
            query_ref = users_ref.where('email_google', '==', email)

        if query_ref:
            docs = query_ref.limit(1).stream()
            for doc in docs:
                return User(**doc.to_dict())

    except Exception as e:
        logger.error(f"Error fetching user from Firestore: {e}", exc_info=True)
    return None

def save_user_to_db(user):
    db = current_app.db
    user_doc_ref = db.collection('users').document(str(user.id))
    user_data = {
        'id': user.id,
        'username': user.username,
        'password_hash': user.password_hash,
        'google_id': user.google_id,
        'email_google': user.email_google,
        'profile_pic_url': user.profile_pic_url
    }
    user_doc_ref.set(user_data)
    logger.info(f"Saved user {user.id} ({user.username}) to Firestore.")

# --- Helper Functions ---

def flash_get_messages_with_categories():
    return session.pop('_flashed_messages', [])

def create_user_gcs_folder_placeholder(user_id_for_gcs_prefix: str, bucket_name: str):
    try:
        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        blob_name = f"{user_id_for_gcs_prefix}/.gcs_folder_placeholder"
        blob = bucket.blob(blob_name)
        if not blob.exists():
            blob.upload_from_string('')
            logger.info(f"Created GCS folder placeholder for user {user_id_for_gcs_prefix}")
    except Exception as e:
        logger.error(f"Error creating GCS folder placeholder for {user_id_for_gcs_prefix}: {e}", exc_info=True)

# --- Authentication Routes ---

@auth_bp.route('/login_email', methods=['POST'])
def login_email():
    if current_user.is_authenticated:
        return jsonify(success=True, redirect_url=url_for('main.home_page'))
    email = request.form['username']
    password = request.form['password']
    user = get_user_from_db(email=email)
    if user and user.password_hash and check_password_hash(user.password_hash, password):
        login_user(user)
        initialize_user_billing(user.id)
        flash('Logged in successfully!', 'success')
        return jsonify(success=True, redirect_url=url_for('main.home_page'))
    else:
        flash('Login Unsuccessful. Please check email and password.', 'error')
        return jsonify(success=False, error='Invalid credentials')

@auth_bp.route('/google_login', methods=['POST'])
def google_login():
    if current_user.is_authenticated:
        return jsonify(success=True, redirect_url=url_for('main.home_page'))
    token = request.json.get('token')
    if not token:
        return jsonify(success=False, error='No Google ID token provided'), 400
    try:
        client_id = current_app.config.get('GOOGLE_CLIENT_ID')
        idinfo = id_token.verify_oauth2_token(token, google_requests.Request(), client_id)
        userid = idinfo['sub']
        email = idinfo.get('email')
        name = idinfo.get('name', email.split('@')[0] if email else 'Google User')
        picture = idinfo.get('picture')
        user = get_user_from_db(google_id=userid)
        if not user and email:
            user = get_user_from_db(email=email)
        if user:
            user.google_id = userid
            user.username = name
            user.profile_pic_url = picture
            save_user_to_db(user)
            flash(f'Welcome back, {user.username}!', 'success')
        else:
            new_user_id = userid
            user = User(id=new_user_id, username=name, google_id=userid, email_google=email, profile_pic_url=picture)
            save_user_to_db(user)
            initialize_user_billing(user.id)
            if email:
                 create_user_gcs_folder_placeholder(email, current_app.config['GCS_BUCKET_NAME'])
            flash(f'Welcome, {name}! Your account has been created.', 'success')
        login_user(user)
        session['google_jwt'] = token
        return jsonify(success=True, redirect_url=url_for('main.home_page'))
    except ValueError as e:
        logger.error(f"Google ID token verification failed: {e}")
        return jsonify(success=False, error=f'Invalid Google ID token: {e}'), 401
    except Exception as e:
        logger.error(f"Unexpected error during Google login: {e}", exc_info=True)
        return jsonify(success=False, error='An unexpected error occurred.'), 500

@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    session.pop('google_jwt', None)
    flash('You have been logged out.', 'info')
    return jsonify(success=True, redirect_url=url_for('main.intro_page'))

@auth_bp.route('/check_login', methods=['GET'])
def check_login():
    flashed_messages = flash_get_messages_with_categories()
    if current_user.is_authenticated:
        user_info = {
            'is_authenticated': True,
            'user_id': current_user.id,
            'username': current_user.email_google or current_user.username,
            'display_name': current_user.username,
            'email': current_user.email_google,
            'profile_pic_url': current_user.profile_pic_url
        }
        return jsonify(is_authenticated=True, user_info=user_info, flashed_messages=flashed_messages)
    else:
        return jsonify(is_authenticated=False, flashed_messages=flashed_messages)