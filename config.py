# config.py
import os
import datetime

class Config:
    SECRET_KEY = os.environ.get('FLASK_SECRET_KEY', 'fe3a02f34b8540d47ca6a89abc8dcf9592587269e66a4992bb72e62498d6e2de')

    # Google Cloud and OAuth Configuration
    GOOGLE_CLOUD_PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT_ID", "svaraflow")
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "32681899180-k5v1830i0ufvspph8kv2p67n0q0hjob8.apps.googleusercontent.com")
    GCS_BUCKET_NAME = os.environ.get("GCS_BUCKET_NAME", "svaraflow-audio-output")

    # --- Razorpay Configuration ---
    # IMPORTANT: For security, store these as environment variables in production!
    RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "rzp_test_WprqVAEObL47N8")
    RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "ry9HrZPWRGdxKWGCHCZA0TqO")
    RAZORPAY_WEBHOOK_SECRET = os.environ.get('RAZORPAY_WEBHOOK_SECRET', 'your_super_secret_webhook_key_12345')

    # Built-in datetime for mocking or consistent access
    __builtin_datetime = datetime