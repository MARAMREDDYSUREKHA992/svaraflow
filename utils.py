# utils.py

import PyPDF2
import docx
import io
import os
import base64 # Keep base64 for synthesize_text_to_audio return value
# import json # Removed, no longer needed for credentials
from google.cloud import texttospeech_v1beta1 as texttospeech
from google.api_core.client_options import ClientOptions
# from google.oauth2 import service_account # Removed, no longer explicitly creating service_account.Credentials
import logging
from google.cloud import translate

# Configure logging for the module
logger = logging.getLogger(__name__)

_tts_client = None
# _gcp_credentials = None # Removed, no longer needed

# --- SIMPLIFIED GCP Credential Loading Logic (Relies SOLELY on ADC) ---
# This function now does nothing but log, as credentials will be picked up automatically by SDKs.
def _load_gcp_credentials():
    logger.info("Relying SOLELY on Application Default Credentials (ADC) for Google Cloud authentication.")

# Call the simplified credential loading function immediately when utils.py is imported
_load_gcp_credentials()

# --- Text-to-Speech Client Initialization ---

def init_tts_client(project_id: str = None):
    """
    Initializes the Google Cloud Text-to-Speech client.
    Now explicitly relies on Application Default Credentials (ADC) via IAM roles.
    """
    global _tts_client
    if _tts_client is None: # Ensure it's initialized only once
        try:
            client_options = ClientOptions(api_endpoint="texttospeech.googleapis.com")
            # The client is initialized WITHOUT a 'credentials' argument.
            # The Google Cloud client library will automatically look for ADC
            # based on the service account attached to Cloud Run.
            _tts_client = texttospeech.TextToSpeechClient(client_options=client_options)
            logger.info("Google Cloud Text-to-Speech client initialized successfully via ADC.")

        except Exception as e:
            logger.error(f"Error initializing Google Cloud Text-to-Speech client via ADC: {e}", exc_info=True)
            _tts_client = None
            raise ConnectionError(f"CRITICAL ERROR: Text-to-Speech client could not be initialized. Check service account permissions: {e}")

def get_tts_client():
    """
    Returns the initialized TTS client.
    Attempts to initialize it if not already done.
    """
    if _tts_client is None:
        logger.warning("TTS client requested before initialization. Attempting auto-initialization from get_tts_client().")
        init_tts_client()
        if _tts_client is None: # Check again if initialization failed
            raise ConnectionError("Text-to-Speech client not initialized. This is critical. Check server logs for details on credential or network issues.")
    return _tts_client

# --- Text-to-Speech Synthesis Function ---

def synthesize_text_to_audio(text: str, voice_name: str, language_code: str,
                             speaking_rate: float = 1.0) -> dict:
    client = get_tts_client() # This will ensure the client is initialized via ADC

    synthesis_input = texttospeech.SynthesisInput(text=text)
    voice = texttospeech.VoiceSelectionParams(
        name=voice_name,
        language_code=language_code,
    )
    audio_config = texttospeech.AudioConfig(
        audio_encoding=texttospeech.AudioEncoding.MP3,
        speaking_rate=speaking_rate
    )
    try:
        response = client.synthesize_speech(
            input=synthesis_input,
            voice=voice,
            audio_config=audio_config,
        )

        return {
            "audio_content_base64": base64.b64encode(response.audio_content).decode('utf-8'),
            "original_text": text,
            "word_timings": [] # Placeholder for future word timings
        }
    except Exception as e:
        logger.error(f"Google Text-to-Speech API error during synthesis: {e}", exc_info=True)
        raise ValueError(f"Google Text-to-Speech API error: {e}")

# --- Document Text Extraction Functions ---

def extract_text_from_pdf(pdf_file_stream) -> str:
    """Extracts text from a PDF file stream."""
    try:
        reader = PyPDF2.PdfReader(pdf_file_stream)
        text = ""
        for page in reader.pages:
            text += page.extract_text() or ""
        return text
    except Exception as e:
        logger.error(f"Error extracting text from PDF: {e}", exc_info=True)
        raise IOError(f"Error extracting text from PDF: {e}")

def extract_text_from_docx(docx_file_stream) -> str:
    """Extracts text from a DOCX file stream."""
    try:
        document = docx.Document(docx_file_stream)
        text = ""
        for paragraph in document.paragraphs:
            text += paragraph.text + "\n"
        return text
    except Exception as e:
        logger.error(f"Error extracting text from DOCX: {e}", exc_info=True)
        raise IOError(f"Error extracting text from DOCX: {e}")
    
def get_translate_client():
    """Initializes and returns the Google Cloud Translation client."""
    # The client will automatically pick up Application Default Credentials (ADC)
    return translate.Client()

async def translate_text(text: str, project_id: str, target_language: str = "en") -> dict:
    """
    Translates text into the target language using Google Cloud Translation.
    """
    try:
        client = get_translate_client()
        # Assuming basic text translation, not advanced models
        # The translate_v2 client is typically synchronous, so wrapping in to_thread is good for async contexts.
        result = await asyncio.to_thread(client.translate,
            text,
            target_language=target_language,
            source_language="auto" # Auto-detect source language
        )

        translated_text = result['translatedText']
        logger.info(f"Translated text: '{text[:50]}...' to '{translated_text[:50]}...' ({target_language})")

        return {"success": True, "translated_text": translated_text}
    except Exception as e:
        logger.error(f"Error translating text '{text[:50]}...': {e}", exc_info=True)
        return {"success": False, "error": f"Text translation failed: {e}"}
