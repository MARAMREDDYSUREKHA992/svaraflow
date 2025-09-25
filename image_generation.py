import os
import logging
import re
import base64
import asyncio
from typing import List, Dict, Any
from datetime import datetime # Added for merged audio filename

# Import the Google Cloud Vertex AI Client Library (higher-level)
import vertexai
from vertexai.preview.vision_models import ImageGenerationModel

# Import Flask components
from flask import Blueprint, request, jsonify, current_app, session, url_for, render_template
from flask_login import login_required, current_user

# --- FIX: Import necessary functions/constants from billing.py ---
from billing import PLANS, get_billing_details, get_upgrade_plans, calculate_all_plan_bills

logger = logging.getLogger(__name__)

_vertexai_initialized = False
def init_vertexai_client(project_id: str, location: str = "us-central1"):
    """
    Initializes the Google Cloud Vertex AI client.
    """
    global _vertexai_initialized
    try:
        vertexai.init(project=project_id, location=location)
        logger.info(f"Google Cloud Vertex AI client initialized for project '{project_id}' in region '{location}'.")
        _vertexai_initialized = True
    except Exception as e:
        logger.error(f"Failed to initialize Google Cloud Vertex AI client: {e}", exc_info=True)
        _vertexai_initialized = False
        raise ConnectionError(f"Failed to initialize Google Cloud Vertex AI client: {e}")

# Define the Blueprint - THIS IS THE CORRECT AND ONLY PLACE TO DEFINE IT
image_bp = Blueprint('image', __name__)

def divide_text_into_sentences(text: str) -> List[str]:
    """
    Divides a given text into a list of sentences using a more robust pattern.
    Handles common sentence endings, optional punctuation, and cleans up whitespace.
    """
    if not text or not text.strip():
        return []

    # Pattern to split by common sentence-ending punctuation (. ! ?)
    # followed by optional quotes/brackets, and then one or more whitespace characters or end of string.
    # It attempts to keep the punctuation with the sentence.
    # The regex allows for multiple punctuation marks like ... or !!!
    sentences = re.split(r'(?<=[.!?])(?:\s*[\'"”’)\]}]*[\s\n]*|$)+', text.strip())

    # Filter out any empty strings that might result from splitting (e.g., from double spaces)
    # And ensure proper stripping of leading/trailing whitespace for each sentence.
    cleaned_sentences = [s.strip() for s in sentences if s.strip()]

    # Edge case: if text was just one sentence without common ending punctuation (e.g., a title or short phrase)
    # or if splitting results in no sentences after cleaning (very short input), treat the whole thing as one.
    if not cleaned_sentences and text.strip():
        return [text.strip()]
              
    return cleaned_sentences


async def generate_image_with_imagen(prompt: str, project_id: str, location: str = "us-central1") -> Dict[str, Any]:
    """
    Generates an image using the Imagen model (imagen-3.0-generate-002)
    from Google Cloud Vertex AI using the vertexai client.

    Args:
        prompt (str): The text prompt for image generation.
        project_id (str): Your Google Cloud project ID.
        location (str): The region where the Imagen model is deployed (e.g., "us-central1").

    Returns:
        Dict[str, Any]: A dictionary containing success status, image_base64 (if successful),
                        and any error messages.
    """
    if not _vertexai_initialized:
        logger.error("Vertex AI client not initialized. Cannot generate image.")
        return {"success": False, "error": "Vertex AI client not initialized. Please check server setup and logs."}

    try:
        logger.info(f"Attempting to generate image for prompt: '{prompt}' using Imagen 3.0 model via vertexai.")

        # Re-initialize Vertex AI context here for robustness, though global init in app.py should handle it.
        # This is fine, as vertexai.init is idempotent.
        vertexai.init(project=project_id, location=location)

        model = ImageGenerationModel.from_pretrained("imagen-3.0-generate-002")
          
        response = await asyncio.to_thread(model.generate_images,
            prompt=prompt,
            number_of_images=1,
            guidance_scale=9.0, # Controls adherence to prompt (higher = more strict)
        )
          
        if response.images:
            image_obj = response.images[0]
              
            image_bytes = image_obj._image_bytes # Access raw bytes

            if not image_bytes:
                logger.error(f"Image object returned no bytes for prompt: '{prompt}'")
                return {"success": False, "error": "Generated image has no content. Might be filtered for safety."}

            base64_image = base64.b64encode(image_bytes).decode('utf-8')

            logger.info(f"Image successfully generated for prompt: '{prompt}'")
            return {
                "success": True,
                "image_base64": base64_image,
                "generated_prompt": prompt  # Return the prompt for display
            }
        else:
            logger.warning(f"Imagen model returned no generated images for prompt: '{prompt}'")
            return {"success": False, "error": "No images generated. Model might have filtered content or encountered an issue. Try a different prompt."}

    except Exception as e:
        logger.error(f"Error generating image for prompt '{prompt}' with Vertex AI: {e}", exc_info=True)
          
        error_message_lower = str(e).lower()
        if "blocked by safety system" in error_message_lower or "safety_ratings" in error_message_lower:
            return {"success": False, "error": f"Image generation blocked by safety filters for prompt: '{prompt}'. Please try a different or less sensitive prompt."}
        elif "quota" in error_message_lower or "resource exhausted" in error_message_lower:
            return {"success": False, "error": f"Image generation failed due to quota limits or resource exhaustion. Check your Vertex AI quotas or try again later. Error: {e}"}
        elif "authentication" in error_message_lower or "credentials" in error_message_lower or "permission denied" in error_message_lower:
            return {"success": False, "error": f"Authentication/Permission issue with Google Cloud. Ensure your service account/ADC is configured and has 'Vertex AI User' role. Error: {e}"}
        elif "not found" in error_message_lower and "model" in error_message_lower:
             return {"success": False, "error": f"Imagen model 'imagen-3.0-generate-002' not found or not available in '{location}' for your project. Check model ID and region. Error: {e}"}
          
        return {"success": False, "error": f"An unexpected error occurred during image generation: {e}. Check backend logs for more details."}

# --- Image Generation Routes ---

@image_bp.route('/generate', methods=['POST'])
@login_required
async def generate_images_main_endpoint():
    """
    Main endpoint for initiating image generation from text input.
    Receives text, divides into sentences, stores in session, and redirects to results page.
    """
    print(f"\n--- DEBUG: Received request to /api/image/generate ---")
    print(f"DEBUG: Request Headers: {request.headers}")
    print(f"DEBUG: Request Content-Type: {request.content_type}")
    print(f"DEBUG: Raw Request Data: {request.data}") # Print raw data for inspection

    data = None
    try:
        data = request.get_json() # Attempt to parse JSON
        print(f"DEBUG: Parsed JSON Data: {data}")
    except Exception as e:
        print(f"DEBUG: Failed to parse JSON: {e}")
        return jsonify({"success": False, "error": f"Invalid JSON in request: {e}"}), 400

    if not data:
        print("DEBUG: Request data is empty after JSON parse.")
        return jsonify({"success": False, "error": "Empty request data."}), 400

    # Frontend sends 'text', so retrieve it using 'text' key
    prompt_text_input = data.get('text')
    print(f"DEBUG: Extracted 'text' from payload: '{prompt_text_input}' (type: {type(prompt_text_input)})")

    if not prompt_text_input or not isinstance(prompt_text_input, str) or not prompt_text_input.strip():
        print("DEBUG: Prompt text is empty or not a string after stripping.")
        return jsonify({"success": False, "error": "No prompt provided for image generation."}), 400

    # Divide into sentences
    prompts = divide_text_into_sentences(prompt_text_input)
    print(f"DEBUG: Divided into sentences (prompts): {prompts}")

    if not prompts:
        print("DEBUG: No valid sentences extracted from prompt text.")
        return jsonify({"success": False, "error": "No valid sentences extracted from the provided text."}), 400

    # Store prompts in session to pass to the results page
    session['generated_prompts'] = prompts # Using 'session' object now, correctly imported
    print(f"DEBUG: Stored {len(prompts)} prompts in session. Redirecting to /image_results.")

    # Redirect to the image_results_page, using url_for correctly
    return jsonify({"success": True, "redirect_url": url_for('image.image_results_page')})


@image_bp.route('/image_results', methods=['GET'])
@login_required
def image_results_page():
    """
    Renders the image results page.
    Retrieves prompts from session to display on the client-side.
    Also fetches user_info and billing details for the sidebar.
    """
    prompts = session.pop('generated_prompts', []) # Retrieve and clear from session

    # --- Fetch user_info and billing details for the template sidebar ---
    user_id = current_user.id
    billing_info = get_billing_details(user_id)
    current_plan_id = billing_info.get('current_plan_id', 'trial')
    plan_details = PLANS.get(current_plan_id, PLANS['trial'])
    usage_dict = billing_info.get('usage', {})
    characters_used = usage_dict.get(current_plan_id, 0)
    pro_rated_cost = 0
    if plan_details.get('price', 0) > 0 and plan_details.get('limit', 0) > 0:
        pro_rated_cost = (characters_used / plan_details['limit']) * plan_details['price']

    upgrade_plans = get_upgrade_plans(current_plan_id) # Ensure this function is in billing.py
    subscription_status = billing_info.get('subscription_status', 'inactive')

    # Construct user_info dictionary as expected by the HTML template
    user_info_for_template = {
        'username': current_user.email_google if hasattr(current_user, 'email_google') and current_user.email_google else current_user.username,
        'display_name': current_user.username, # The user's preferred name for display
        'email': current_user.email_google if hasattr(current_user, 'email_google') else None,
        'profile_pic_url': current_user.profile_pic_url if hasattr(current_user, 'profile_pic_url') else None
    }
    # --- END Fetch ---

    print(f"DEBUG: image_results_page loaded. Retrieved prompts from session: {prompts}")
    return render_template(
        'image_results.html',
        prompts=prompts,
        # --- Pass the fetched data to the template ---
        user_info=user_info_for_template,
        plan=plan_details,
        characters_used=characters_used,
        pro_rated_cost=pro_rated_cost,
        plan_limit=plan_details.get('limit', 0),
        upgrade_plans=upgrade_plans,
        subscription_status=subscription_status
        # --- END Pass ---
    )


@image_bp.route('/generate_images_single', methods=['POST'])
@login_required
async def generate_images_single_endpoint():
    """
    API endpoint to generate a single image for a given prompt (called asynchronously from frontend).
    """
    print(f"\n--- DEBUG: Received request to /api/image/generate_images_single ---")
    print(f"DEBUG: Request Headers: {request.headers}")
    print(f"DEBUG: Request Content-Type: {request.content_type}")
    print(f"DEBUG: Raw Request Data: {request.data}")

    data = None
    try:
        data = request.get_json()
        print(f"DEBUG: Parsed JSON Data: {data}")
    except Exception as e:
        print(f"DEBUG: Failed to parse JSON for single image generation: {e}")
        return jsonify({"success": False, "error": f"Invalid JSON for single image: {e}"}), 400

    if not data:
        print("DEBUG: Empty request data for single image generation.")
        return jsonify({"success": False, "error": "Empty request data for single image generation."}), 400

    prompt = data.get('text') # Frontend sends 'text'
    print(f"DEBUG: Extracted prompt for single image: '{prompt}'")

    if not prompt or not isinstance(prompt, str) or not prompt.strip():
        print("DEBUG: Prompt for single image is empty or not a string after stripping.")
        return jsonify({"success": False, "error": "Prompt for single image generation is missing or invalid."}), 400

    project_id = current_app.config['GOOGLE_CLOUD_PROJECT_ID']
    location = "us-central1" # Or retrieve from config if dynamic

    result = await generate_image_with_imagen(prompt, project_id, location)
    print(f"DEBUG: Result from generate_image_with_imagen for '{prompt}': {result['success']}")

    if result["success"]:
        return jsonify({"success": True, "image_base64": result["image_base64"], "generated_prompt": result["generated_prompt"]})
    else:
        # Pass the specific error message from generate_image_with_imagen
        return jsonify({"success": False, "error": result["error"]}), 500 # Use 500 for server-side errors