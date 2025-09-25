# app.py

from flask import Flask, redirect, url_for, render_template, jsonify, request, session, flash, abort, Blueprint
from flask_login import LoginManager, current_user, login_required
from dotenv import load_dotenv
import os
import logging
import asyncio 

from google.cloud import firestore 

# Load environment variables from .env file FIRST
load_dotenv(override=True)

# Local imports that DO NOT depend on the Flask app can stay at the top
from config import Config
from utils import init_tts_client, translate_text 
from image_generation import init_vertexai_client, divide_text_into_sentences, generate_image_with_imagen, image_bp 

# FIX: Move payment_bp import to the top level
from multispeaker_tts import multispeaker_bp 
from payment import payment_bp 

# --- Application Factory Function ---
def create_app():
    """
    Application factory function.
    Initializes and configures the Flask app.
    """
    app = Flask(__name__, static_folder='static', template_folder='templates')

    app.config.from_object(Config)

    # Configure logging for the app
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    app.logger.setLevel(logging.INFO)

    # --- Initialize Login Manager ---
    login_manager = LoginManager()
    login_manager.init_app(app)

    login_manager.login_view = 'auth.login_page'
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "info"

    # --- Initialize Firestore Client and attach to app ---
    try:
        app.db = firestore.Client(project=app.config['GOOGLE_CLOUD_PROJECT_ID'], database="svaraflow-datastore")
        app.logger.info("Firestore client initialized successfully and attached to app.db.")
    except Exception as e:
        app.logger.critical(f"Failed to initialize Firestore client: {e}. User management will fail.")
        raise RuntimeError(f"Firestore initialization failed: {e}")


    # --- Blueprint imports and user loader inside the factory ---
    # These imports should happen AFTER 'app' is created to avoid circular imports
    # and AFTER app.db is initialized.
    from auth import auth_bp, get_user_from_db 
    from routes import main_bp
    from billing import initialize_user_billing, get_billing_details, PLANS, get_upgrade_plans 

    @login_manager.user_loader
    def user_loader_callback(user_id):
        user = get_user_from_db(user_id=user_id) 
        
        if user:
            initialize_user_billing(user.id) 
        return user

    @login_manager.unauthorized_handler
    def unauthorized_callback():
        if request.accept_mimetypes.accept_json and request.accept_mimetypes.best == 'application/json':
            return jsonify(error="Authentication required. Your session may have expired."), 401
        flash("You need to log in to access this page.", "info")
        return redirect(url_for('auth.login_page'))

    # --- Register Blueprints ---
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(main_bp) # This is the correct registration
    app.register_blueprint(image_bp, url_prefix='/api/image') 
    app.register_blueprint(multispeaker_bp, url_prefix='/api/multispeaker')
    app.register_blueprint(payment_bp, url_prefix='/payment') 

    app.logger.info("Blueprints registered successfully.")

    
    @app.route('/')
    def root():
        if current_user.is_authenticated:
            return redirect(url_for('main.home_page'))
        else:
            # Change this redirect to your new intro page
            return redirect(url_for('main.intro_page'))

    # --- Initialize Google Cloud Services (ensure this is after Firestore if it depends on app.db) ---
    with app.app_context():
        try:
            init_tts_client(project_id=app.config['GOOGLE_CLOUD_PROJECT_ID'])
            app.logger.info("Google Cloud Text-to-Speech client initialized successfully.")

            init_vertexai_client(project_id=app.config['GOOGLE_CLOUD_PROJECT_ID'], location="us-central1")
            app.logger.info("Google Cloud Vertex AI client initialized successfully.")
        except Exception as e:
            app.logger.critical(f"Failed to initialize Google Cloud services: {e}. Core functionalities may not work.")

    return app

# --- Gunicorn Entry Point ---
app = create_app()

# --- Local Development Server ---
if __name__ == '__main__':
    print("Running local development server...")
    app.run(debug=True, host='0.0.0.0', port=os.environ.get('PORT', 5000))