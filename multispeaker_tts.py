# multispeaker_tts.py

from flask import Blueprint, request, jsonify, send_file, current_app
from google.cloud import texttospeech_v1beta1 as texttospeech
from pydub import AudioSegment
import io
import logging
import tempfile
import os
import base64
import datetime

from utils import get_tts_client
from storage_utils import upload_audio_to_gcs
from billing import check_and_update_usage
from flask_login import current_user
from routes import get_gcs_user_prefix


logger = logging.getLogger(__name__)

multispeaker_bp = Blueprint('multispeaker', __name__)

# --- Utility Function to Filter Chirp 3 HD and Studio Voices ---
def get_chirp3_voices():
    """Lists and filters Chirp 3 HD and Studio MultiSpeaker voices."""
    client = get_tts_client()
    voices = client.list_voices().voices
    chirp3_voices_data = []
    processed_voice_names = set()

    for voice in voices:
        is_chirp3_hd = "Chirp3-HD" in voice.name
        is_studio_multispeaker = "Studio-MultiSpeaker" in voice.name

        if not (is_chirp3_hd or is_studio_multispeaker):
            continue
        
        if voice.name not in processed_voice_names:
            chirp3_voices_data.append({
                "name": voice.name,
                "language_codes": list(voice.language_codes),
                "ssml_gender": texttospeech.SsmlVoiceGender(voice.ssml_gender).name,
                "natural_sample_rate_hertz": voice.natural_sample_rate_hertz
            })
            processed_voice_names.add(voice.name)
    
    chirp3_voices_data.sort(key=lambda x: x['name'])
    return chirp3_voices_data

# --- Flask Routes ---

@multispeaker_bp.route('/voices', methods=['GET'])
def list_available_voices():
    """API endpoint to list available Chirp 3 HD and Studio voices for multi-speaker TTS."""
    logger.info("DEBUG: /multispeaker/voices route hit!")
    try:
        voices_data = get_chirp3_voices()
        return jsonify(voices_data)
    except Exception as e:
        logger.error(f"Error listing voices: {e}", exc_info=True)
        return jsonify({"error": "Failed to list voices", "details": str(e)}), 500

@multispeaker_bp.route('/synthesize', methods=['POST'])
def synthesize_multi_speaker():
    """API endpoint to synthesize multi-speaker audio from segments."""
    logger.info("DEBUG: /multispeaker/synthesize route hit!")
    
    # Initialize temp_output_audio_path outside the main try block
    # This ensures it's always defined for the final 'finally' cleanup.
    temp_output_audio_path = None 

    try: # This is the main try block for the entire function logic
        try: # Inner try block for JSON parsing
            data = request.json
            logger.debug(f"DEBUG: Raw JSON data received from frontend: {data}")
        except Exception as e:
            logger.error(f"ERROR: Failed to parse JSON from request: {e}", exc_info=True)
            return jsonify({"error": f"Invalid JSON in request: {str(e)}"}), 400

        speaker_segments = data.get('segments', [])
        logger.debug(f"DEBUG: Extracted speaker_segments: {speaker_segments}")

        if not isinstance(speaker_segments, list) or not speaker_segments:
            logger.warning(f"DEBUG: speaker_segments is empty or not a list: {speaker_segments}")
            return jsonify({"error": "No speaker segments provided or invalid format"}), 400
        
        pause_duration_ms = int(data.get('pause_duration_ms', 750))

        # --- Billing Integration: Calculate total characters and check usage ---
        total_characters = 0
        for segment in speaker_segments:
            text = segment.get("text", "")
            if text:
                total_characters += len(text)
        
        if not current_user.is_authenticated:
            return jsonify({"error": "Authentication required for multi-speaker synthesis."}), 401
            
        usage_result = check_and_update_usage(current_user.id, total_characters)
        if not usage_result['success']:
            logger.warning(f"Multi-speaker synthesis failed usage check for user {current_user.id}: {usage_result['error']}")
            return jsonify({"error": usage_result['error']}), 403
        # --- End Billing Integration ---

        combined_audio = AudioSegment.empty()
        debug_segment_counter = 0

        tts_client = get_tts_client() # Get the initialized TTS client

        for i, segment in enumerate(speaker_segments):
            text = segment.get("text", "")
            voice_name = segment.get("voice_name")
            language_code = segment.get("language_code")

            if not text or not voice_name or not language_code:
                logger.warning(f"DEBUG: Skipping incomplete segment {i+1}: text='{text[:50]}...', voice='{voice_name}', lang='{language_code}'")
                continue

            synthesis_input = texttospeech.SynthesisInput(text=text)
            voice_params = texttospeech.VoiceSelectionParams(
                language_code=language_code,
                name=voice_name
            )
            audio_config = texttospeech.AudioConfig(
                audio_encoding=texttospeech.AudioEncoding.MP3
            )

            try: # Inner try block for individual segment synthesis
                logger.info(f"DEBUG: Synthesizing segment {i+1}: '{text[:50]}...' with voice {voice_name}")
                response = tts_client.synthesize_speech(
                    input=synthesis_input, voice=voice_params, audio_config=audio_config
                )

                logger.debug(f"DEBUG: Response audio_content length for segment {i+1}: {len(response.audio_content)} bytes")

                if not response.audio_content:
                    logger.warning(f"WARNING: Google TTS returned empty audio for segment {i+1}. Text: '{text[:50]}...'")
                    continue

                audio_segment = AudioSegment.from_file(io.BytesIO(response.audio_content), format="mp3")
                logger.debug(f"DEBUG: pydub audio_segment length for segment {i+1}: {len(audio_segment)} ms")

                combined_audio += audio_segment

                if i < len(speaker_segments) - 1:
                    combined_audio += AudioSegment.silent(duration=pause_duration_ms)
                debug_segment_counter += 1

            except Exception as e:
                logger.error(f"ERROR: During synthesis or pydub processing for segment '{text[:50]}...': {e}", exc_info=True)
                check_and_update_usage(current_user.id, -total_characters)
                return jsonify({"error": f"Failed to synthesize speech for a segment: {str(e)}"}), 500

        logger.info(f"DEBUG: Total segments processed: {debug_segment_counter}. Combined audio length: {len(combined_audio)} ms")

        if not combined_audio.duration_seconds > 0:
            logger.error("ERROR: Combined audio is empty after processing all segments.")
            check_and_update_usage(current_user.id, -total_characters)
            return jsonify({"error": "Generated audio is empty. Check input text or voice availability."}), 500

        output_buffer = io.BytesIO()
        combined_audio.export(output_buffer, format="mp3")
        output_buffer.seek(0)

        logger.debug(f"DEBUG: Output buffer size before sending: {output_buffer.getbuffer().nbytes} bytes")

        # --- GCS Upload for Multi-speaker Audio ---
        user_id_for_gcs = get_gcs_user_prefix()
        timestamp_str = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
        filename_for_gcs = f"multispeaker_podcast_{timestamp_str}.mp3"

        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as temp_audio_file:
            temp_audio_file.write(output_buffer.getvalue())
            temp_output_audio_path = temp_audio_file.name

        gcs_path = upload_audio_to_gcs(temp_output_audio_path, user_id_for_gcs, current_app.config['GCS_BUCKET_NAME'], filename_override=filename_for_gcs)
        if not gcs_path:
            logger.error("Failed to upload multi-speaker audio to GCS.")
            check_and_update_usage(current_user.id, -total_characters)
            return jsonify({"error": "Failed to save multi-speaker audio to cloud storage, but audio generated.", "audio_content_base64": base64.b64encode(output_buffer.getvalue()).decode('utf-8')}), 500

        audio_b64 = base64.b64encode(output_buffer.getvalue()).decode('utf-8')

        return jsonify({
            "audio_content_base64": audio_b64,
            "newCharsUsed": f"{usage_result['new_total_usage']}",
            "newProRatedCost": f"{usage_result['new_pro_rated_cost']:.2f}",
            "gcs_path": gcs_path
        })
    except Exception as e: # This is the outer exception handler for the entire function logic
        logger.error(f"An unexpected error occurred in synthesize_multi_speaker: {e}", exc_info=True)
        # Ensure usage is reverted if an error occurs outside the segment loop but before final return
        # This might double-count if an error already happened in the loop, but ensures a revert.
        # For a production system, a more sophisticated transaction management would be ideal.
        check_and_update_usage(current_user.id, -total_characters) # Revert characters on overall failure
        return jsonify({"error": f"An unexpected server error occurred during multi-speaker synthesis: {str(e)}"}), 500
    finally: # This finally block is correctly aligned with the outermost 'try'
        if temp_output_audio_path and os.path.exists(temp_output_audio_path):
            os.unlink(temp_output_audio_path)
