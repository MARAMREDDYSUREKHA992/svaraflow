from flask import Blueprint, render_template, request, jsonify, current_app, url_for, flash, session, redirect
from flask_login import login_required, current_user
import os
import io
import base64
import tempfile
import datetime

from pydub import AudioSegment
from pydub.exceptions import CouldntDecodeError


# Import GCS utility functions
from storage_utils import (
    upload_audio_to_gcs,
    list_user_audio_files,
    generate_download_signed_url,
    delete_file_from_gcs,
    download_file_to_bytes
)

# Import local text extraction and TTS utilities
from utils import synthesize_text_to_audio, extract_text_from_pdf, extract_text_from_docx

# Import billing functions and PLANS
from billing import (
    PLANS,
    get_billing_details,
    update_user_plan,
    check_and_update_usage,
    get_upgrade_plans,
    create_payment_order,
    verify_payment_signature,
    record_successful_payment,
    calculate_all_plan_bills,
)

main_bp = Blueprint('main', __name__)

def get_gcs_user_prefix():
    """Returns a consistent user identifier for GCS storage based on the authenticated user."""
    if not current_user.is_authenticated:
        return None
    if hasattr(current_user, 'email_google') and current_user.email_google:
        return current_user.email_google
    return current_user.username


# --- Core Application Routes ---
# In routes.py, add the following route function:

# In routes.py, add the following route function:

# In routes.py, add the following route function:

@main_bp.route('/documentation', methods=['GET'])
@login_required
def documentation_page():
    # Get user details for the template
    user_info_for_template = {
        'user_id': current_user.id,
        'username': get_gcs_user_prefix(),
        'display_name': current_user.username,
        'email': current_user.email_google if hasattr(current_user, 'email_google') else current_user.username,
        'profile_pic_url': current_user.profile_pic_url if hasattr(current_user, 'profile_pic_url') else None
    }
    
    # Render the documentation template
    return render_template('documentation.html', user_info=user_info_for_template)
@main_bp.route('/login', methods=['GET'])
def login_page():
    if current_user.is_authenticated:
        return redirect(url_for('main.home_page'))
    return render_template('login.html', google_client_id=current_app.config['GOOGLE_CLIENT_ID'])

@main_bp.route('/home', methods=['GET'])
@login_required
def home_page():
    user_id = current_user.id
    billing_info = get_billing_details(user_id)
    current_plan_id = billing_info.get('current_plan_id', 'trial')
    plan_details = PLANS.get(current_plan_id, PLANS['trial'])
    usage_dict = billing_info.get('usage', {})
    characters_used = billing_info.get('characters_used', 0)
    one_time_credits = billing_info.get('one_time_credits', 0)

    pro_rated_cost = 0.0

    upgrade_plans = get_upgrade_plans(current_plan_id)

    user_info_for_template = {
        'user_id': current_user.id, # Added user_id for client-side use
        'username': get_gcs_user_prefix(),
        'display_name': current_user.username,
        'email': current_user.email_google if hasattr(current_user, 'email_google') else current_user.username,
        'profile_pic_url': current_user.profile_pic_url if hasattr(current_user, 'profile_pic_url') else None
    }

    # --- Default Stories dictionary is REMOVED as per your request ---
    # Each voice entry will now need its own 'story' key with the specific text.

    # --- Sample Voice Data for Each Language ---
    # IMPORTANT:
    # 1. REPLACE "YOUR_UNIQUE_PUBLIC_GCS_AUDIO_URL_HERE" with your actual, unique, public GCS URLs for each generated audio file.
    # 2. REPLACE "YOUR_UNIQUE_STORY_FOR_THIS_VOICE_HERE" with the specific story text that audio file speaks.
    # 3. Ensure the voice names (e.g., "te-IN-Chirp3-HD-Aoede") are correct for your GCP project.

 # TELUGU VOICES
    telugu_voices_data = [
        {"name": "Gangadhar", "gender": "MALE", "language_code": "te-IN", "image_url": "https://static.vecteezy.com/system/resources/previews/048/985/265/large_2x/stylish-male-model-in-casual-suit-with-rose-gold-elegant-portrait-of-modern-fashion-and-lifestyle-free-photo.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/Gangadhar.mp3", "story": "నమస్కారం! తెలుగులో వాయిస్ జనరేషన్ కు స్వాగతం. మీ కథను పంచుకోండి."},
        {"name": "Prasanthi", "gender": "FEMALE", "language_code": "te-IN", "image_url": "https://i.pinimg.com/736x/af/0d/7c/af0d7c8ce434deb503432cc5fce2c326.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/Prasanthi-telugu.mp3", "story": "ఈ వాయిస్ తో మీ సందేశాలు మరింత స్పష్టంగా ఉంటాయి."},
        {"name": "Ramya", "gender": "FEMALE", "language_code": "te-IN", "image_url": "https://i.pinimg.com/736x/b3/ca/e4/b3cae4941c024f102bd063648dbfb6ff.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/Ramy-telugu.mp3", "story": "అద్భుతమైన తెలుగు వాయిస్ తో మీ ప్రేక్షకులను ఆకర్షించండి."},
        {"name": "Swetha", "gender": "FEMALE", "language_code": "te-IN", "image_url": "https://i.pinimg.com/736x/93/ff/a5/93ffa59d939344ddb423245aa0d34c97.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/Swetha-telugu.mp3", "story": "మా అధునాతన AI వాయిస్ తో ఆడియోను సులభంగా సృష్టించండి."},
        {"name": "Vaishnavi", "gender": "FEMALE", "language_code": "te-IN", "image_url": "https://png.pngtree.com/png-vector/20250531/ourlarge/pngtree-modern-girl-with-phone-in-hand-png-image_16431254.png", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/Vaishnavi-telugu.mp3", "story": "వ్యాపార అవసరాలకు తెలుగు వాయిస్ ఓవర్లు అందుబాటులో ఉన్నాయి."},
        {"name": "Chamundeswari", "gender": "FEMALE", "language_code": "te-IN", "image_url": "https://www.shutterstock.com/image-vector/young-girl-anime-style-character-600nw-2307465093.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/chamu.mp3", "story": "మీ కంటెంట్ కు సరికొత్త రూపాన్ని ఇవ్వడానికి మా వాయిస్ లను ప్రయత్నించండి."},
        {"name": "chand", "gender": "MALE", "language_code": "te-IN", "image_url": "https://i.redd.it/xg8w4gh218681.png", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/chand-telugu.mp3", "story": "తెలుగులో ప్రొఫెషనల్ వాయిస్ ఓవర్ కోసం ఇది సరైన ఎంపిక."},
        {"name": "Sudharshan", "gender": "MALE", "language_code": "te-IN", "image_url": "https://easy-peasy.ai/cdn-cgi/image/quality=80,format=auto,width=700/https://media.easy-peasy.ai/2f5c43fe-9a03-4da4-afee-e78e91b10a93/087c0ffc-dfd1-409a-bc8d-2594f3b2c579.png", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/sudharshan-telugu.mp3", "story": "విద్య మరియు వినోదం కోసం స్పష్టమైన తెలుగు వాయిస్."},
        {"name": "Surekha", "gender": "FEMALE", "language_code": "te-IN", "image_url": "https://i.pinimg.com/736x/07/ee/a8/07eea8995e18c02beb88afa0d9c68024.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/surekha.mp3", "story": "మీ ప్రాజెక్టులకు ఉత్తమ తెలుగు వాయిస్ ను ఎంచుకోండి."},
        {"name": "Yugendar", "gender": "MALE", "language_code": "te-IN", "image_url": "https://media.gettyimages.com/id/973481674/photo/stylish-man-posing-on-grey-background.jpg?s=612x612&w=gi&k=20&c=OvIh_aPZ2xgyXuBRLG-eGAfm5nbGqY_hL4oSFlaE5Q8=", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Audio-voices-telugu/Yugendra-telugu.mp3", "story": "తెలుగు వాయిస్ సింథసిస్ లో మా నాణ్యతను అనుభవించండి."}
    ]

    # URDU VOICES
    urdu_voices_data = [
        {"name": "Aman", "gender": "MALE", "language_code": "ur-PK", "image_url": "https://i.pinimg.com/236x/a5/00/cc/a500cc73ee0625881b86d4b947bf993c.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/Aman-urdu.mp3", "story": "سلام! اردو آواز کی پیداوار میں خوش آمدید۔ اپنی کہانی شیئر کریں۔"},
        {"name": "Amrutha", "gender": "FEMALE", "language_code": "ur-PK", "image_url": "https://i.pinimg.com/736x/46/f9/d4/46f9d4ba0baa53c2357db4584728b9d8.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/Amrutha-urdu.mp3", "story": "اپنی آواز میں مزید طاقت حاصل کرنے کے لیے اردو کی بہترین آوازیں استعمال کریں۔"},
        {"name": "Geetha", "gender": "FEMALE", "language_code": "ur-PK", "image_url": "https://i.pinimg.com/236x/79/ce/8b/79ce8bf430ffeaa3250b271951f254f0.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/Geetha-urdu.mp3", "story": "اپنے کاروبار کے لیے پیشہ ورانہ اردو وائس اوورز حاصل کریں۔"},
        {"name": "Rakesh", "gender": "MALE", "language_code": "ur-PK", "image_url": "https://i.pinimg.com/736x/65/70/95/6570958b2b1eece81a1864b0e4c33222.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/Rakesh-urdu.mp3", "story": "کہانی سنانے، ای لرننگ اور اشتہارات کے لیے بہترین۔"},
        {"name": "Ravi", "gender": "MALE", "language_code": "ur-PK", "image_url": "https://cdn.vectorstock.com/i/1000v/39/12/cute-happy-muslim-boy-cartoon-vector-53003912.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/Ravi-urdu.mp3", "story": "اردو کے لیے قدرتی اور خوبصورت آوازوں کا تجربہ کریں۔"},
        {"name": "Venky", "gender": "MALE", "language_code": "ur-PK", "image_url": "https://media.istockphoto.com/id/1436391457/photo/young-man-smiling-confident-standing-with-arms-crossed-gesture-at-street.jpg?s=612x612&w=0&k=20&c=09YIXit6jXgzZ2T4IH2CEBcksn4O9hdWYQEjqxHdCK0=", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/Venky-urdu.mp3", "story": "وضاحت اور جذبے کے ساتھ اپنے پیغام کو پہنچائیں۔"},
        {"name": "Kalyani", "gender": "FEMALE", "language_code": "ur-PK", "image_url": "https://i.pinimg.com/236x/8d/56/00/8d5600f71c1b2ef09f449be498fe22c2.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/kalyani-urdu.mp3", "story": "ہر قسم کے مواد کے لیے بہترین اردو آوازیں۔"},
        {"name": "Sriram", "gender": "MALE", "language_code": "ur-PK", "image_url": "https://e1.pxfuel.com/desktop-wallpaper/439/164/desktop-wallpaper-muslim-boy-arabic-boy-thumbnail.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/sriram-urdu.mp3", "story": "آواز کا معیار جو آپ کے سامعین کو متاثر کرے گا۔"},
        {"name": "Surendra", "gender": "MALE", "language_code": "ur-PK", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQBvqzyx_zoi6q2c0Gd1XnE7wysD9PGOLe3-A&s", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/surendra-urdu.mp3", "story": "تازہ ترین اردو ٹیکسٹ ٹو اسپیچ ٹیکنالوجی کا لطف اٹھائیں۔"},
        {"name": "Swetha", "gender": "FEMALE", "language_code": "ur-PK", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTuvNrGX-15ocYgKRc2eSfQ8jEpijk5YQ2gdjIeSyfHk3mliyMT7vJOW7WWDfUnVcFALbo&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/urdu-voices/sweth-urdu.mp3", "story": "اردو کی منفرد آوازوں کے ساتھ اپنے مواد کو زندہ کریں۔"},
    ]

    # HINDI VOICES
    hindi_voices_data = [
        {"name": "Amruth", "gender": "MALE", "language_code": "hi-IN", "image_url": "https://static.vecteezy.com/system/resources/previews/022/715/778/non_2x/cute-cool-boy-dabbing-pose-cartoon-icon-illustration-people-fashion-icon-concept-isolated-generat-ai-free-photo.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/Amruth-hindi.mp3", "story": "अपने संदेश को प्रभावी ढंग से पहुंचाने के लिए सर्वश्रेष्ठ हिंदी आवाज़ें।"},
        {"name": "Rakesh", "gender": "MALE", "language_code": "hi-IN", "image_url": "https://www.psychalive.org/wp-content/uploads/2017/03/bigstock-Entrepreneur-Working-At-A-Lapt-120630872-300x200.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/Rakesh-hindi.mp3", "story": "उच्च गुणवत्ता वाली हिंदी ऑडियो बनाएं जो आपके श्रोताओं को आकर्षित करे।"},
        {"name": "Chamundeswari", "gender": "FEMALE", "language_code": "hi-IN", "image_url": "https://www.dpzone.in/wp-content/uploads/1/AI-DP-Images-3.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/chamu-hindi.mp3", "story": "ई-लर्निंग, पॉडकास्ट और विज्ञापनों के लिए आदर्श हिंदी आवाज़ें।"},
        {"name": "Kalyani", "gender": "FEMALE", "language_code": "hi-IN", "image_url": "https://img.freepik.com/premium-photo/there-is-little-girl-with-big-smile-her-face-generative-ai_974539-14067.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/kalyani-hindi.mp3", "story": "आपके कंटेंट को नया जीवन देने के लिए प्राकृतिक और स्पष्ट हिंदी आवाज़ें।"},
        {"name": "Meena", "gender": "FEMALE", "language_code": "hi-IN", "image_url": "https://i.pinimg.com/736x/f1/ca/43/f1ca439f2cf4ddcf8d4da4b42c779e61.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/meena-hindi.mp3", "story": "अब हिंदी में अपनी कहानी बताएं, हमारी एआई आवाज के साथ।"},
        {"name": "Sandhya", "gender": "FEMALE", "language_code": "hi-IN", "image_url": "https://i.pinimg.com/736x/4d/51/43/4d514394ad02b6cdd5e07b576d7b5189.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/sandhya-hindi.mp3", "story": "पेशेवर हिंदी वॉयसओवर सेवाओं का उपयोग करके अपने ब्रांड को बढ़ावा दें।"},
        {"name": "Sudharshan", "gender": "MALE", "language_code": "hi-IN", "image_url": "https://static.vecteezy.com/system/resources/thumbnails/028/794/707/small/cartoon-cute-school-boy-photo.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/sudharshan-hindi.mp3", "story": "हिंदी में कहानियों, व्याख्यानों और प्रस्तुतियों के लिए श्रेष्ठ आवाज़ें।"},
        {"name": "Swetha", "gender": "FEMALE", "language_code": "hi-IN", "image_url": "https://img.freepik.com/premium-photo/cartoon-girl-with-big-bow-big-smile-generative-ai_958138-62102.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/swetha-hindi.mp3", "story": "उच्चारण की सटीकता और सुनने में सुखद हिंदी आवाज़ें।"},
        {"name": "Vaishnavi", "gender": "FEMALE", "language_code": "hi-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQJdvXoei2SZXbVQCXekMEti0hMr-rumg3UkUPSmMZOTdpK_MvOYOva3LbArAqurFsUYAg&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/vaishnavi-hindi.mp3", "story": "अपनी सामग्री को वैश्विक दर्शकों तक पहुंचाने के लिए हिंदी आवाज़ें।"},
        {"name": "Vamsi", "gender": "MALE", "language_code": "hi-IN", "image_url": "https://i.pinimg.com/236x/3c/e2/45/3ce2457a9880b2ad120ada30e06a725c.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Hindi-voices/vamsi-hindi.mp3", "story": "हिंदी में और अधिक आवाज विकल्पों का अन्वेषण करें."},
    ]

    # ENGLISH VOICES
    english_voices_data = [
        {"name": "Harsha", "gender": "MALE", "language_code": "en-US", "image_url": "https://i.pinimg.com/564x/bd/da/b7/bddab779c1b5e0bded2f6e4face72dfd.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/Harsha-English.mp3", "story": "Experience crystal-clear English audio with our advanced AI voices."},
        {"name": "Chand", "gender": "MALE", "language_code": "en-US", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQ1g1c7p3FXFt85qjESChoVycel3Zbg_y_a1e8njWMzgmReSKjimSuiSr-w5gMftQrRs38&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/chand-english.mp3", "story": "Transform your text into engaging speech effortlessly."},
        {"name": "Kalyani", "gender": "FEMALE", "language_code": "en-US", "image_url": "https://i.pinimg.com/474x/ee/af/33/eeaf332912b0e2fed25e819ef7a16d8d.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/kalyani-english.mp3", "story": "Perfect for narrations, e-learning, and professional presentations."},
        {"name": "Meena", "gender": "FEMALE", "language_code": "en-US", "image_url": "https://i.pinimg.com/736x/54/6d/8e/546d8e952e2f91a2a7a459190fc7d1c8.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/meena-english.mp3", "story": "Choose from a variety of natural-sounding English accents."},
        {"name": "Prasanthi", "gender": "FEMALE", "language_code": "en-US", "image_url": "https://pics.craiyon.com/2023-07-14/093e2b49e3a14befaca8d06a6f568ebc.webp", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/prasanthi-english.mp3", "story": "Enhance your content with high-fidelity English voiceovers."},
        {"name": "Shyam", "gender": "MALE", "language_code": "en-US", "image_url": "https://play-lh.googleusercontent.com/-gQlRSL8c_ekb1c5b2ftwVQgtoNde70KI4CDO36gdxl9RDcjrg864_Wj4JvYjAVZU7PM", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/shyam-English.mp3", "story": "Quickly convert any written English text into spoken words."},
        {"name": "Sriram", "gender": "MALE", "language_code": "en-US", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQEUBXC2fkhQ3KlgcEyNNYnvOAX2Uxp_pGwgiZNl2hVJqksiKfJcTc6Tj2gkxxkGoiQTo4&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/sriram-english.mp3", "story": "Our English voices are ideal for podcasts, audiobooks, and customer service."},
        {"name": "Vaishnavi", "gender": "FEMALE", "language_code": "en-US", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcReyqbj8YnU3IMIOJC9n2c75LN9slS-v0bn2tyC2Zk1hfGndTVqlj_h4b3oz9nUGOqM2jY&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/vaishanavi-english.mp3", "story": "Enjoy seamless and accurate English text-to-speech conversion."},
        {"name": "Venky", "gender": "MALE", "language_code": "en-US", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRsQYPIfFcN-O_tnnFtZilPhjiTmWtijjjXfJ9VzkjmqWz4gYlWuyUnE-MX38jN6c2P8S4&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/venky-english.mp3", "story": "Bring your stories to life with diverse English voice options."},
        {"name": "Yugendra", "gender": "MALE", "language_code": "en-US", "image_url": "https://static.vecteezy.com/system/resources/previews/030/683/431/non_2x/boy-2d-cartoon-illustraton-on-white-background-high-qualit-free-photo.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/English%20voices/yugendra-english.mp3", "story": "Explore more English voices for advanced projects."}
    ]

    # MARATHI VOICES
    marathi_voices_data = [
        {"name": "Amruth", "gender": "MALE", "language_code": "mr-IN", "image_url": "https://img.freepik.com/premium-photo/3d-cartoon-boy-character_894067-16846.jpg?w=360", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/083cb8e2-6363-4df9-9869-ab7cfb368cde.mp3", "story": "नमस्कार! मराठी आवाज निर्मितीमध्ये आपले स्वागत आहे. आपली कथा सांगा."},
        {"name": "Geetha", "gender": "FEMALE", "language_code": "mr-IN", "image_url": "https://i.pinimg.com/736x/74/44/41/7444414d63f2f1400a7b590eff189efa.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/geetha-marathi.mp3", "story": "नैसर्गिक आणि स्पष्ट मराठी आवाजांसह आपले संदेश प्रभावीपणे पोहोचवा."},
        {"name": "Harsha", "gender": "MALE", "language_code": "mr-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSiccmkfzaWr4o9_XG7l30Ymb9DDLsq8ly-PMK4-eyXvOfkJEaY_15BUptIApN7pjA5SZE&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/harsha-marathi.mp3", "story": "उच्च-गुणवत्तेचे मराठी ऑडिओ सहजपणे तयार करा."},
        {"name": "Kalyani", "gender": "FEMALE", "language_code": "mr-IN", "image_url": "https://thumbs.dreamstime.com/z/cute-little-girl-cartoon-character-ai-generative-cute-little-girl-cartoon-character-288463999.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/kalyani-marathi.mp3", "story": "ई-लर्निंग, पॉडकास्ट आणि जाहिरातींसाठी आदर्श मराठी आवाज."},
        {"name": "Meena", "gender": "FEMALE", "language_code": "mr-IN", "image_url": "https://i.pinimg.com/736x/fb/e8/f9/fbe8f92308efe8a97995fd42f535ac9f.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/meena-marathi.mp3", "story": "तुमच्या कंटेटला नवीन जीवन देण्यासाठी नैसर्गिक आणि स्पष्ट मराठी आवाज वापरा."},
        {"name": "Rakesh", "gender": "MALE", "language_code": "mr-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQ678d8ViMCDU4oD5PLR74ew3floovIJ580hxrpP-i9Fb5BkJXWhdE_Mx-OGNHvGjnfFr8&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/rakesh-marathi.mp3", "story": "व्यावसायिक मराठी व्हॉईसओव्हर सेवा वापरून तुमच्या ब्रँडला प्रोत्साहन द्या."},
        {"name": "Shyam", "gender": "MALE", "language_code": "mr-IN", "image_url": "https://img.freepik.com/premium-photo/3d-cartoon-boy-cute-standing-isolated-blurred-city-background_758367-80501.jpg?w=360", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/shyam-marathi.mp3", "story": "मराठीतील कथा, व्याख्याने आणि सादरीकरणांसाठी उत्कृष्ट आवाज."},
        {"name": "Sriram", "gender": "MALE", "language_code": "mr-IN", "image_url": "https://i.pinimg.com/736x/3b/35/05/3b3505848229e5758dd7bcc709f65678.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/sriram-marathi.mp3", "story": "उच्चार अचूकता आणि ऐकायला आनंददायक मराठी आवाज."},
        {"name": "Swetha", "gender": "FEMALE", "language_code": "mr-IN", "image_url": "https://i.pinimg.com/originals/39/3b/f8/393bf82011e3d426dbf6290e0fc7af93.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/swetha-marathi.mp3", "story": "आपल्या सामग्रीला जागतिक प्रेक्षकांपर्यंत पोहोचवण्यासाठी मराठी आवाज."},
        {"name": "Vamsi", "gender": "MALE", "language_code": "mr-IN", "image_url": "https://i.pinimg.com/736x/86/73/c6/8673c6d2470be78518e56e9c40e6b4c6.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Marathi%20voices/vamsi-marathi.mp3", "story": "मराठीमध्ये अधिक आवाज पर्याय एक्सप्लोर करा."},
    ]

    # GUJARATI VOICES
    gujarati_voices_data = [
        {"name": "Meena", "gender": "FEMALE", "language_code": "gu-IN", "image_url": "https://img.freepik.com/free-photo/3d-cartoon-style-character_23-2151033967.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/Meena-gujarathi.mp3", "story": "નમસ્કાર! ગુજરાતી વૉઇસ જનરેશનમાં આપનું સ્વાગત છે. તમારી વાર્તા શેર કરો."},
        {"name": "Ravi", "gender": "MALE", "language_code": "gu-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcT4no17Whno599fh_XBT-MI-EXiepq3KXhIMtmjYsvH4Z1OuyS9E4NQcG-UXN8A_jnG4dc&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/Ravi-gujarathi.mp3", "story": "આ અવાજ સાથે તમારા સંદેશાઓ વધુ સ્પષ્ટ બનશે."},
        {"name": "Chamundeswari", "gender": "FEMALE", "language_code": "gu-IN", "image_url": "https://img.freepik.com/free-photo/celebration-labour-day-with-3d-cartoon-portrait-working-woman_23-2151306563.jpg?semt=ais_hybrid&w=740&q=80", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/chamu-gujarathi.mp3", "story": "ઉચ્ચ ગુણવત્તાવાળા ગુજરાતી ઑડિયો સરળતાથી બનાવો."},
        {"name": "Chand", "gender": "MALE", "language_code": "gu-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTwBSA3psnlX4YOViczaeObU0heieuKKlJhTw&s", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/chand-gujarathi.mp3", "story": "તમારી સામગ્રીને નવું જીવન આપવા માટે કુદરતી અને સ્પષ્ટ ગુજરાતી અવાજો."},
        {"name": "Harshitha", "gender": "FEMALE", "language_code": "gu-IN", "image_url": "https://img.freepik.com/free-photo/3d-cartoon-back-school_23-2151676705.jpg?semt=ais_hybrid&w=740&q=80", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/harshitha-gujarathi.mp3", "story": "વ્યાવસાયિક ગુજરાતી વૉઇસઓવર સેવાઓનો ઉપયોગ કરીને તમારી બ્રાન્ડને પ્રોત્સાહન આપો."},
        {"name": "Kaasi", "gender": "FEMALE", "language_code": "gu-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQ6FZxRREEMJdB9dzM75DaS3aKDmkD8hfGb5X4YejHWuUT8Pq1lKRxZkMORQYPx_dGzELE&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/kaasi-gujarathi.mp3", "story": "ઈ-લર્નિંગ, પોડકાસ્ટ અને જાહેરાતો માટે આદર્શ ગુજરાતી અવાજો."},
        {"name": "Ramya", "gender": "FEMALE", "language_code": "gu-IN", "image_url": "https://img.freepik.com/premium-vector/smiling-avatar-girl-stylish-dark-clothes-with-eyeglasses_1138841-20840.jpg?semt=ais_hybrid&w=740&q=80", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/ramya-gujarathi.mp3", "story": "ગુજરાતીમાં વાર્તાઓ, વ્યાખ્યાનો અને પ્રસ્તુતિઓ માટે શ્રેષ્ઠ અવાજો."},
        {"name": "Surendra", "gender": "MALE", "language_code": "gu-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRQd1PmsRXXCTpzX9F2iM2QV6HP2qJevx089uxUGiFG25UxOxarGnRVfHOK6o8UVZQA0fY&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/surendra-gujarathi.mp3", "story": "ઉચ્ચારની ચોકસાઈ અને સાંભળવામાં સુખદ ગુજરાતી અવાજો."},
        {"name": "Yugendra", "gender": "MALE", "language_code": "gu-IN", "image_url": "https://media.craiyon.com/2025-04-17/iaEiYZghTRGCqRybVcVF9Q.webp", "audio_link": "https://storage.googleapis.com/donotdeletechand1/gujarathi%20voices/yugendra-gujarathi.mp3", "story": "તમારી સામગ્રીને વૈશ્વિક દર્શકો સુધી પહોંચાડવા માટે ગુજરાતી અવાજો."},
    ]

    # BENGALI VOICES
    bengali_voices_data = [
        {"name": "Amruth", "gender": "MALE", "language_code": "bn-IN", "image_url": "https://i.pinimg.com/736x/71/7d/52/717d5209bb4a2452b1dd1fd935c1f0c3.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/Amruth-bengali.mp3", "story": "নমস্কার! বাংলা ভয়েস জেনারেশনে আপনাকে স্বাগতম। আপনার গল্প শেয়ার করুন।"},
        {"name": "Amrutha", "gender": "FEMALE", "language_code": "bn-IN", "image_url": "https://images.stockcake.com/public/1/c/0/1c0e1a0c-28d8-4afe-a210-bb12f1a7691b_large/cute-reading-character-stockcake.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/Amrutha-bengali.mp3", "story": "আপনার বার্তা কার্যকরভাবে পৌঁছে দিতে সেরা বাংলা কণ্ঠস্বর ব্যবহার করুন।"},
        {"name": "Mithra", "gender": "FEMALE", "language_code": "bn-IN", "image_url": "https://pics.craiyon.com/2023-10-04/15a729bf66ce43b7af598d34f4edb2f8.webp", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/Mithra-bengali.mp3", "story": "উচ্চ মানের বাংলা অডিও তৈরি করুন যা আপনার শ্রোতাদের মুগ্ধ করবে।"},
        {"name": "Rakesh", "gender": "MALE", "language_code": "bn-IN", "image_url": "https://image.lexica.art/md2_webp/c57d0be9-90d9-4248-a7e7-0ebc6de12064", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/Rakesh-bengali.mp3", "story": "ই-লার্নিং, পডকাস্ট এবং বিজ্ঞাপনের জন্য আদর্শ বাংলা কণ্ঠস্বর।"},
        {"name": "Ravi", "gender": "MALE", "language_code": "bn-IN", "image_url": "https://i.pinimg.com/564x/59/78/5b/59785ba5a9a43b0de11e4ea2596bde13.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/Ravi-bengali.mp3", "story": "আপনার বিষয়বস্তুকে নতুন জীবন দিতে প্রাকৃতিক এবং স্পষ্ট বাংলা কণ্ঠস্বর।"},
        {"name": "Chamundeswari", "gender": "FEMALE", "language_code": "bn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRxVb2W4jb6inxGNxP3DWNWMb08hdTMmQOM0Q&s", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/chamu-bengali.mp3", "story": "এখন বাংলায় আপনার গল্প বলুন, আমাদের এআই ভয়েসের সাথে।"},
        {"name": "Chand", "gender": "MALE", "language_code": "bn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQKeHuomPPiqvPFbjoPcLrvKlgBscJFg5nR0-VROuBBM4PMtIbbzDX4oPfbAe7QXN7-CTU&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/chand-bengali.mp3", "story": "পেশাদার বাংলা ভয়েসওভার পরিষেবাগুলি ব্যবহার করে আপনার ব্র্যান্ড প্রচার করুন।"},
        {"name": "Harshitha", "gender": "FEMALE", "language_code": "bn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRxVb2W4jb6inxGNxP3DWNWMb08hdTMmQOM0Q&s", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/harshitha-bengali.mp3", "story": "বাংলায় গল্প, বক্তৃতা এবং উপস্থাপনার জন্য সেরা কণ্ঠস্বর।"},
        {"name": "Surekha", "gender": "FEMALE", "language_code": "bn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQlpTEtjnKV3DL7QKChae5TF3FKgIZkuIc6MqaTeNnF1IXgAvs_ZarlE88Qlig_rFtV8wI&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/surekha-bengali.mp3", "story": "উচ্চারণের সঠিকতা এবং শুনতে মনোরম বাংলা কণ্ঠস্বর।"},
        {"name": "Vamsi", "gender": "MALE", "language_code": "bn-IN", "image_url": "https://i.pinimg.com/564x/db/9e/2a/db9e2af3eebcbd48745c73027fb70b34.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Bengali%20voices/vamsi-bengali.mp3", "story": "আপনার বিষয়বস্তুকে বিশ্বব্যাপী দর্শকদের কাছে পৌঁছানোর জন্য বাংলা কণ্ঠস্বর।"},
    ]

    # ARABIC VOICES
    arabic_voices_data = [
        {"name": "Amruth", "gender": "MALE", "language_code": "ar-XA", "image_url": "https://cdn.freepixel.com/preview/free-illustration-graphics-a-cartoon-boy-with-glasses-and-dark-hair-wearing-a-blue-shirt-and-black-pants-standing-in-front-of-a-preview-1004264444.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/Amruth-Arabic.mp3", "story": "مرحباً! أهلاً بكم في توليد الصوت العربي. شارك قصتك."},
        {"name": "Amrutha", "gender": "FEMALE", "language_code": "ar-XA", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSpsi1Ci99BDWpIro7VpJaZF7aEhflsbMFRGQ&s", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/Amrutha-Arabic.mp3", "story": "قم بإنشاء تعليقات صوتية عربية احترافية لمقاطع الفيديو والمحتوى الخاص بك."},
        {"name": "Harshitha", "gender": "FEMALE", "language_code": "ar-XA", "image_url": "https://media.craiyon.com/2025-04-09/qYbfqGZmQdunGcq7WlvoWg.webp", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/Harshitha-Arabic.mp3", "story": "اختر من بين مجموعة متنوعة من الأصوات العربية الطبيعية والجذابة."},
        {"name": "Ramya", "gender": "FEMALE", "language_code": "ar-XA", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTH1r0HLj9A3U-csDBm-OkvCSb4mvGN5r3zcxmn3_GPXOLGkr7E-3y1TyT654nZhxgVUzo&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/Ramya-Arabic.mp3", "story": "مثالي للكتب الصوتية والبودكاست وتطبيقات التواصل الصوتي."},
        {"name": "Chand", "gender": "MALE", "language_code": "ar-XA", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcQfFhBpmjmuPaUs2YlISqyfOo4Hca-uZtxYFujyXji05m7_c5itIgvDcoYoGNHQ7IPz7NM&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/chand-Arabic.mp3", "story": "استمتع بتحويل النصوص العربية إلى كلام واضح وعالي الجودة."},
        {"name": "Mithra", "gender": "FEMALE", "language_code": "ar-XA", "image_url": "https://img.pikbest.com/backgrounds/20241225/cute-girl-with-braids-and-a-butterfly-looking-curious_11300692.jpg!w700wp", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/mithra-Arabic.mp3", "story": "أصوات عربية قياسية تناسب احتياجاتك اليومية والمؤسسية."},
        {"name": "Shyam", "gender": "MALE", "language_code": "ar-XA", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcR6OjQgjDpwQpeIMmZJ_nZ4I5g1BvrVY7Fk9g&s", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/shyam-Arabic.mp3", "story": "قم بإنشاء محتوى صوتي عربي فريد وجذاب لجمهورك."},
        {"name": "Sudharshan", "gender": "MALE", "language_code": "ar-XA", "image_url": "https://i.pinimg.com/736x/af/00/ae/af00ae52c3621aab3e033ef054ff8e9c.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/sudharshan-Arabic.mp3", "story": "تقنية تحويل النص إلى كلام باللغة العربية في متناول يديك."},
        {"name": "Vaishnavi", "gender": "FEMALE", "language_code": "ar-XA", "image_url": "https://thumbs.dreamstime.com/b/young-girl-engrossed-storybook-seated-amidst-lush-meadow-filled-vibrant-flowers-as-dusk-falls-scene-illuminated-317263314.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/vaishanavi-Arabic.mp3", "story": "عزز تجربة المستخدم بأصوات عربية طبيعية."},
        {"name": "Vamsi", "gender": "MALE", "language_code": "ar-XA", "image_url": "https://img.freepik.com/premium-vector/drawing-boy-wearing-sunglasses-green-shirt-with-drink-it_1107171-3657.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Arabic/vamsi-Arabic.mp3", "story": "تحدث بوضوح وإقناع مع أصواتنا العربية المتطورة."},
    ]

    # KANNADA VOICES
    kannada_voices_data = [
        {"name": "Amruth", "gender": "MALE", "language_code": "kn-IN", "image_url": "https://i.pinimg.com/736x/09/1f/67/091f6738e3ae06fad984191c12b95211.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/amruth-kannada.mp3", "story": "ನಿಮ್ಮ ಸಂದೇಶಗಳನ್ನು ಕನ್ನಡದಲ್ಲಿ ಸ್ಪಷ್ಟವಾಗಿ ಮತ್ತು ಪರಿಣಾಮಕಾರಿಯಾಗಿ ತಲುಪಿಸಿ."},
        {"name": "Chamundeswari", "gender": "FEMALE", "language_code": "kn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTT8RpAWr2ZykoF5okvdwQ4Ux6EyhGVtsth3unKKPDAJyPUnYp5ulj0e2ntRI2Vg8VANAw&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/chamu-kannada.mp3", "story": "ಉನ್ನತ ಗುಣಮಟ್ಟದ ಕನ್ನಡ ಆಡಿಯೊವನ್ನು ಸುಲಭವಾಗಿ ರಚಿಸಿ."},
        {"name": "Chand", "gender": "MALE", "language_code": "kn-IN", "image_url": "https://img.freepik.com/premium-photo/cartoon-character-is-sitting-floor-with-laptop-front-him_786255-4200.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/chand-kannada.mp3", "story": "ನಿಮ್ಮ ಕಂಟೆಂಟ್‌ಗೆ ಹೊಸ ಆಯಾಮವನ್ನು ನೀಡಲು ನಮ್ಮ ಧ್ವನಿಗಳನ್ನು ಪ್ರಯತ್ನಿಸಿ."},
        {"name": "Harshitha", "gender": "FEMALE", "language_code": "kn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcS_zGkIBSBhVX1KXGFAa1J6OAK6Z8fak_9VlIdKu1_NGoiNyRidppvPH_46PNyN42Qr8fo&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/harshitha-kanada.mp3", "story": "ಕನ್ನಡದಲ್ಲಿ ವೃತ್ತಿಪರ ವಾಯ್ಸ್‌ಓವರ್‌ಗಳಿಗಾಗಿ ಇದು ಸರಿಯಾದ ಆಯ್ಕೆಯಾಗಿದೆ."},
        {"name": "Prasanthi", "gender": "FEMALE", "language_code": "kn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTXp7WVlb1_aD_0o8kwbIA9K7tgrGemQdjveOnw3Gprb_UKKi98x1gnKWKXSodUbVDwvso&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/prasanthi-kannada.mp3", "story": "ಕಥೆ ಹೇಳುವಿಕೆ, ಇ-ಲರ್ನಿಂಗ್ ಮತ್ತು ಜಾಹೀರಾತುಗಳಿಗೆ ಪರಿಪೂರ್ಣವಾಗಿದೆ."},
        {"name": "Ramya", "gender": "FEMALE", "language_code": "kn-IN", "image_url": "https://i.pinimg.com/736x/29/0d/12/290d1243f9a4b1a39d5a3bf08ce1ae58.jpg", "audio_link": "https://media.craiyon.com/2025-04-07/5xek8A1GRBqMhVq-p0NKyw.webp", "story": "ಕನ್ನಡ ಧ್ವನಿ ಸಂಶ್ಲೇಷಣೆಯಲ್ಲಿ ನಮ್ಮ ಗುಣಮಟ್ಟವನ್ನು ಅನುಭವಿಸಿ."},
        {"name": "Sandhya", "gender": "FEMALE", "language_code": "kn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSyKtA-DjOD1TharQl5bMm-0kg0KWaFXItSkABng6-MAbk9wkk5iyyGLoBEsCcaRy8NiOk&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/sandhya-kannada.mp3", "story": "ಕನ್ನಡ ಭಾಷೆಯಲ್ಲಿ ನಿಮ್ಮ ಸಂದೇಶವನ್ನು ಸ್ಪಷ್ಟ ಮತ್ತು ಅರ್ಥವಾಗುವಂತೆ ಮಾಡಿ."},
        {"name": "Sudharshan", "gender": "MALE", "language_code": "kn-IN", "image_url": "https://i.pinimg.com/736x/29/0d/12/290d1243f9a4b1a39d5a3bf08ce1ae58.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/sudhrashan-kannada.mp3", "story": "ಕನ್ನಡದ ಧ್ವನಿ ಆಯ್ಕೆಗಳೊಂದಿಗೆ ನಿಮ್ಮ ವಿಷಯವನ್ನು ವರ್ಧಿಸಿ."},
        {"name": "Surekha", "gender": "FEMALE", "language_code": "kn-IN", "image_url": "https://pics.craiyon.com/2023-10-23/a2ab635f94184dcba5c0f5a1a910f0b0.webp", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/surekha-kannada.mp3", "story": "ಕನ್ನಡದಲ್ಲಿ ಉತ್ತಮ ಗುಣಮಟ್ಟದ ಆಡಿಯೊ ಅನುಭವಕ್ಕಾಗಿ ನಮ್ಮನ್ನು ಆರಿಸಿ."},
        {"name": "Vamsi", "gender": "MALE", "language_code": "kn-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTjPgGpL7QBB300aRu3kaawYuFupUH8fzbZQw&s", "audio_link": "https://storage.googleapis.com/donotdeletechand1/kannada%20voices/vamsi-kannada.mp3", "story": "ಕನ್ನಡದಲ್ಲಿ ಇನ್ನಷ್ಟು ಧ್ವನಿ ಆಯ್ಕೆಗಳನ್ನು ಅನ್ವೇಷಿಸಿ."},
    ]

    # TAMIL VOICES
    tamil_voices_data = [
        {"name": "Aman", "gender": "MALE", "language_code": "ta-IN", "image_url": "https://img.freepik.com/free-photo/3d-cartoon-back-school_23-2151676640.jpg?semt=ais_hybrid&w=740&q=80", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/Aman-tamil.mp3", "story": "உங்கள் செய்தியை தமிழில் தெளிவாகவும் துல்லியமாகவும் தெரிவிக்க எங்கள் குரல்களைப் பயன்படுத்துங்கள்."},
        {"name": "Amrutha", "gender": "FEMALE", "language_code": "ta-IN", "image_url": "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wCEAAkGBxMTEhUTExMWFhUVFxgXFxgYFxoXHRsdHRgXFx0YHRcaHSggGBolHR0XITEhJSkrLi4uFx8zODMtNygtLisBCgoKDg0OGxAQGy8mICYvNS0tKy0tLSstLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLS0tLf/AABEIAOwA1QMBIgACEQEDEQH/xAAcAAACAwEBAQEAAAAAAAAAAAAFBgMEBwIBAAj/xAA/EAABAgQEAwUGBAUDBAMAAAABAhEAAwQhBRIxQQZRYRMicYGRMqGxwdHwB0JS4RQjYnLxkqKyFkNTghUkc//EABoBAAIDAQEAAAAAAAAAAAAAAAMEAQIFAAb/xAAvEQACAgEEAQMDAgYDAQAAAAABAgADEQQSITFBEyJRFGGBMnEFI0KRwfCx4fEV/9oADAMBAAIRAxEAPwBTnze6IZsJqcssGFWeO6IbsIoc0l3ZhCuo4WP08mMeCY6maCghiIXceW01xzjyjliW6op1c7Op4SB5MeRejL9PSrqB3RpDPh1CpKA4vAXAZ6pfdAd4Y5s2YztGZbYclB1GmBGDOkTUsQdRFWmU5YGO5WFlSConvGKKZRlXJvBxSxUZgC6gnEvzKzKoAxzic1KyLwPq6tMyWQB3ucD0lSd3gtbenxKmsOMxip0hwlEDsex2XThvaW1gPieQ+MC6zGhJQVak2A5nr/SN+enOEDEMSUtRUS6lFyTB6tElnubmAu1LJwIXxPiGbMU5WQNgLCB68VmHVZA8YEmZ6xGqYPGNJa1UYAiDWMTkmGpOJofvlJ/uP10h/wCDaOXM/myFZVo1TmdJHi5ynw9IyQeA9HixLqCgEJJTmDFlFD9DlZ4HdTvGBCVXbTzNe4s4uogpD/zZiNk87an4wsf9bF+7TyQP6u8fWM6mLII2EWRUgB9TsICNKg7GTCre3QOBNHpccp5hebIQD+qWtSSPWGCRRSJ4/lTmJ2UPmCYyOjr5uxA6ZQr4wbo8XmpY5ZaiNyhj6paA20r4EZrZj2YzYvwzOkl1ILHRQuD5iBM6lKdRGjfh/wASCpQZM1IcbXIbwLxPj+DIY2b4MdCITtQqu4deftGK9YQ3puOfn5mUs0WcPp1TFgAPE2KUakE2LOwLW9YmwqoyXGsDJ4zHc5HEt43huRII1EWuHMPlVEpXarylOmnreLOHVCVreaMyYIUeGyyV5AwUbDlHEjbuizsV9ufzO8DlEIISbAsI9gxQUaZaAkR9GeeTF3uyxmPz6NmgxJWRLYcoFnO7GCMuyWMemqcsPceYrYm3oSE1ACY5oO8u8WEUAUHipVSsigBC7AHIEbqzxDuHYlLlzLw1ipStLjeMwJLjxh0w9ZyhoVbSKOYSx8mNdMGlxn3E1esTbggCNOoKf+UPCEfjjCVqmJIT3dyGHkH3g9g9sDpXU2EGCaebmAIigvFgFKD91Opi3g8qZdKgAC4ADd3rmGrdST8YVOKqtEs9lLOmp68/HptFNKhZ9phtWyouZRxnFTMWWtt4DkIDma9h6xEXOgP1iUSTpp9/CNoAAYEwiSTkz4r2F46dg5jiw0uY+SjnrHZkAZnQmE9B7/IR6S2zdTcx67eMSU9MpZYfsP3iMiWCnOBKa0qOl/KOpdMrUg2hrosLCRcX1/fw6wUpcJYEkXUX+g9IoWzDCnESpVTl2i9TVj6v6tDDVYIlW0LeI4aqSXD5YGyAwwZlj/8AhpUAVaAbhYKdWIOoI9G841XFJBMsgNmQXFntfnH584er8qkkFiCGI+9Y33CcRFTTJm/mAKV+Lf4PnCjKPcpk3A5WwRamYKmpdUxZdOj3+O0L8zBGWG0e8NZTcxZkKl5SGdRhBcYwY+XK8iVZyJKJYQhIdrxWw1bG0eTpXevpENUop9kWjuG4lCuOYd/jkbqEfQCFIlQBMfQX/wCY3zFvUT7xGlzXvF6jppk1yA8DcBZUxIIcGNBp6ZMsd0M8dfcdO2B3D1qLU56ieFKQSNxEAkrmqsHMNlVg6VureI8JpwlxuDFTqxt3DuGRPEX1YNNZ8ukMmAyDl720EUTki0eichMLHVMRJK8xpw6cMoEQ43TBSC+jX++UDcLqQSCDHnGGLplyu8rKBcnXwDbnpDldu6vmZxqIuGJnXEleKcKloLzVi5/QnYdDv6Rn6kh3JvvzgnjuNGYo5EsCbklyep6/d4CmWs7iNHTJsXqRqn3t3JDMSNPrES5n2Y5XJbVXkBFGbnUbJIH3qYa5MTOBLqXO3mWEdCakb+Sb++KMunUdT8/2gtguFmasJGg9o6++KHA5MuhJOAJLhtAuce6khPPn5w3YdgmUAM3u+D/ERclUE0JCJOWUkBsyhmV5I0HiT5RWncLGZ7dYtR5MP+OaFzYI8tRA6hSRRpH37+Z83ixkhaPAagXTP9Uke8EwZwfCJsl868w21PxihsXwYRUPkSwuXA7EKQKSQRYwYmJhVruIilRHZKIB10+UWV8znUAcxXMsypqkHY28NRG0fhVX9pLWjmA/9w38xr4dYxvFqxE1aZiAQWZQLc+Y84f/AMK8YTKmjNZKmQvoSe4v17p/uTyMRaOQYuOUZRH6rlsojcFv3jmnkNcmLuOS8sx9lf5+LwDxGcoJLGMrUKVJAjdJNiDEJ1csEPFETXYKDgG8VsPrv5ZKzpHtLUhaXEJBmXkQ617cgwlPloLFJYR9CtViatRyuwtHsaa62zHUH9GnzEjCqyZLQAGYKcHcHlBipxqcWzEp30aFQ3DEtF6dWzJmUKVmKRlFvpGjqqFJ3GIaS1v0x2wviJBSyzfnHoq0qUSCwgJT4MrIFHXlA2pnrlqttqIzKtOthIQ8zSe30+WEsKxOamoUUqKg5DbN9YKy8TJGhhPVUKzFQsTB3AKpZlmWpikqBBOoO94f1OmUID8RDT3l3I+Y7cOyFhQUdIVPxNr1GaE/lSCR48/jDfhuIpzdmD3kpBI6QlfiPNQooAfOlweo19YQ04JtAI4jNuFBMzqZPL6x53zqSPj6bRYMsJ0Ddd/XWOcwEbeZl7c9zyVTge1f3x3MUlI9kdBEXb8vv945ALvudPDnHc+ZPHQkc2YSW0HIWhv4bxFCEhKJa1q3KU2HiYUxLdXQXMaZhkoBASAzWilpA4hdMhJJzKU3GZXZCbPDiYkKRKPs5ToVDRajr3rBwAHckfU48kJBNCgSzYZpLA+DpAPlBHCcPQF084pzFCEgpN2OUBwOYINupjvj6cF9mQCqXYKCGC0kEmxIJQSDqzd28VWtTyTC2WOvQ/Ms8PVKJ6SqSVSVD8oJUjwMs91v7cp6iD1PVFQUlQAWgsoDS9wof0kehBG0KfBErLmN9xcNskj0vfrFvF5BnTlZZsyWlCEpV2aspUXUoAkfpBdv64C1fuIh0syoI7hmdPAcksBrFGoxcJsEJH/6LEsnrlAUoeYBgPR000TexTOUsHLlK+8ZZVndT6qZKVMOZ84XJNKibNAMxxMXkSylFQJUlKVLDBGqtnfKrSxjl0+7nMrZqdvGJf4plOULUlCMxIeWc+bQvdKdPnBbhvCFJlzJgIWkJzJKSWWB7SbgFKmzAghwWPIlarQtpcuYS8sKy2eyi2r6d3kY0fh6SaZFLKKCvt1ZFgflcKJmcmSCx0e17AGl3ChfMlD7i/iOWDVv8VRi+aZKAvutIFiera9UkQJqC7wO/DqcqXULlvZh8P8APqYL4/MTLQpZsnfpCFy7yD5/3EJV/Kcr47gKpq5cpGaYWS8FZdFkSmYkgomJzJIPMQscTTaaZSIWmYCsqska9XEd4ZxDJkU8mVmUp/aa+V9bRcaMmvODnMs2q9+MjEIJrVIKgNHj6K04OolN0nQx9ACrRsFTEcSnSTH1GpiD1juXdCgNdYglA5wfyiPQ2LkNmefqbG3b3HvCCVgpKrtaF7EEJExSZjwSwGeFqIBZQDiPMTojNClmyxGLS3p2ENNp0DLmLQQCpho+sOCKSShAIUGSHMKEgsoPzi7iSiGlpck8uugjT1VRt2jOBMzS2Crc2OZ9h2JKFSJhXlClZSrkDz6aR7x1TFCgoqCio2AO3Pz+UGKzBQikEph2g76j1Z2fk3yhIxOqUogElR9kP9+HuECrsWwgp44/Eu6MgO/zz+YKmVJ0aKy5hMWalDFhEMqULk7Q6MRNgep9TozHpBenw9akFYS4PLUDwgWVslR6QS4d4i7JJlLBIYhKhtbQjl1itgYj2y+nasNh5zhdPnWpJGrD1tr6Q94es5EK/UkP0LQo4DidPKTNM5bFRLAAk+IYc3hs4eqkTpZy+ySSP/a9x45h5QvcTnOI7pduAAeZ0pXZkg2SSSk7AkuUk7d4kjxba8v8SrQmLiJDgg7WiBWFJ2BHRKlJHokiKC0eY36XxI1VeUOXJNgBqo8h9sNTaIJaSlN7qUSpR6n5AMB0Ai9Iw4JLgX0c3Pg5uYuy6AWcFTnQNbqYs1qgZg1p93MHUNOoEzUuCUgpLa9mVhQD6lphPggxzg/B4mVKMiVIUVZr2Cd8wDbbeUFqleRIQgkALzhtlAM48QQ/PLF7DMZnrmpZCCrQlyh/IJV7m8BEi4FcwT0tkmAMXwVH/wArNDNLk9klA8JMs+feJ8zB6mVmmLmksJaDJl9CplLV1ypCST1UNoUqoTqisqJiVhKVzC7zBlASAgEOATZIu2+kXZtQpSP4andamZawCEoSTe5vc6qOvnClxy5wf+hL1r/LGf8A2WuG6jvzp4sFzGT4OfkRDGiciplLBDpzKQfIkQs1CexEunl3UGJ6rPs+8P4JVyjrgysXTVC6KcxE26Sf1N8/iOsVFW/LA/tOtsCkcfvFHiDDDTzSnY3SekXeF8FM0maWyoPqYvfiKhpyUnUAxNw3MSmncqbUmHLbX+nBHZilVafUEeO5ar8VTJyhtXj6FOuVMqJilIBITYR9Fa9OuwbzzCWXsWOwcSmgX1g3RYSuZLDGxVcEaRU4fkJ7TtpgeWjbr4QereJEgZZaGD+EW1d9gbZWPzB6SlSN7H8TqTgwkETRMuNRziPFcSYuktmEFZKJc9CSd44rsHlKTlI0FoyvUBcep3NMD2nbEFcy/nBDCJh7dCswcF+9v0iguQSvILqfKPhDnW4DKlU6bd8MSrrGzq9QtahT/VMjS0NY+fgyXF69K5Jt3lC/mb/SMwqpvfHQt6m/nGhUM9JlqSeRY/e0I1TRd5T2Dk++EtAu3cI9rhgDEHVF1Fo5yEJi8UAaDzOkUKmo5XPP6RqATLYyvPNmjiWAnxiNahFuio1zfYT6xfqBxk8Skq94cOBaooD7OQfB3fyherMGqEB1SyQN0973C/ugvwwrKgdbwOwBkxC6clLATNQpCCSRcMPnF9EoQuYTOyi1wbkfSGKmnA6Rkng4m+DkZkc6elD5kqbmA492kDp2MStlN42+MHmeKNVhspWzHpHbiJasp/UJQoqpE0kAuel/hBnB0S0zQFFs7gMWOl28OfUQKqaiVSy1LUWSPUnYAbkwqYRjSp1Yias5RmASB+RL/bnf0ETtZhnxB3Ogyo8x7TwnQIJKJS1NdlrLeiWJ8zEtatFPKzsEyx7KEpCQ50DCxNjc8o0KTJQUiwY3hN4uwgrlmSNCpOVXIO58w3vibKSuGc8eZn1ajcSo78Zipwoe2mTJ6wcyT3RsH1L7nQdABFfjuSAETUuFghiPWD3DXD8+nUtC1gy1XDbnn08IrcXcOTZuUS1AJfvA/GKC5F1Gc8Qv6qivmIONYsqoUlS9QkAnn1iuKw9l2bbu/wAokxbDFyJhQvXUEaERNgeCTKlRShgEi5Onh4xrF6wm7PEzwthfHmOXC1ElFOkgF194kx9BThyknyZIlzVJOUslhoOT7x5GFbepc85mxXwoEyj+IWj2CQS320Eq6vVOIKgApgLBoiw+iXMSpSUlTWYB4klYZPCgeyX/AKTG5cAT+0zNMdo/eFuH5/ZulRvBvF6xSZJUhn68oD0tCvM6kK9IJ1spapJSEKJ8IxWQm0Eiaxxs4MRisi7lwXfrDjw3iC5spXbKBBPdtdoUBTqUvswO8SzQy0lFNAAyKDdDGnrxlAAJnaBfeSTPaymyezozmErEK0AsBmUdo0IU6mZQIGl7c/nAjB+EwlZnz2YOydX/AKj06QDSHGcxjW845iOmknzRmCVKAOiQT7hFaroZqElSpa0gfqSR8Y2YSwAAkADYAN7toimJ53++sPBzM4oDMOloKiAkOSWAjR8Dw4SpYB1Av84KHBJCVmYiWlKjuA3u2MeLDff3aIsbdxOqr2cmcq9/zP0ilU4eg3FlHfn1MWir9vrHiF7+nhzgBJXqNrhu5WpqhUosrTnDJS1IICkmA4AIc7/CIf4ZSby1FJ5aj02gFmH74MarJT7iHKni6TTkJnkpfRQBUPMC/uMRVvHdCEumYZhayUoUCejqAA8zCNjGDz50wFYdhYpIYeRYwEn0CpUwy1s4Y9CDoYLXp6yBk8xe3U2hjgYEv41jE6qmZ5lkj2ED2Uj5nmd/BgJsLmsRFCWMt7qHIW99/hBXDVBwZYCTsdS/Jz7PikCDsABjEXUknOeZvnC+L5qVTqdUleU+iVN7yPKDVUEzEpULuAfL7Mfn+nxiooypBBRmGh0PJQOhh1/DfiFbp7RboCcmU7AF3B5j4Qo4Yrg9SXpBJK99x6qAxttENT7JgtiNK6c6NRduYgAuYVRm3aZ0bBhKG3jI8TLuM65E2YkJvlcE+ekXeCsZRLAkkMVqPe+sQ8cYX2c3tB7Mz4xd4CwcKCp6v7U/Mxpulf0oHj/MlS3rk/7iMq6wEkZtI8gTUS1Bagz3j6MIgTXCDETKDHRK9hRS/SLo4vX/AOT/AGj6QpJSecWpdGotlIMexZj2QJ5dRngExjPFyj/3P9o+kff9WL/8v+0fSF2dTlFiBEP/AKxQWA9KIRq2XgkwxKr5aZnaBffd3gsOLZn/AJU+ghQlpJLBIgqvBVAPaOsuC/qEiuot+kxzwypXNT2i1Ok+yGF+vh9I7M4qQT+ouPAGw8wH84jkJySpSRskf8CY6lSCJKT/AEpDeUKPcMxxKTie9s8epmA2ikA6rkhrEc4nAEduMgqJLMSPvbx6ddoqVEp/H798XJCR+/OOFJvl6ODzH1EWzIxAs2WdIiPL1+kF6iQ/iIHlGvTWIPMleJylTlvP6CLCLnwislJB959YlQq3ifm0K2IY5U48y0jnGeY7VibULUkul8qfBIZ/MufOHeumns1ZdWIHpGbdmUHKYLpEPJMDrbBgKISpRFgKMpaZgDpe4+kUpSy35YkTMOmYGGooCBGfGcYRNpyggK3lq3SfvaKGB1hQgEFjmtAFSiO6ND7ouyJ4sBoIH6eBiE9Xc2ZvnD3EGZEhX9ISvkNvoYl4sr00pCuzdKtxsdW8Df0MI/4e1ZWVpZksG8Q5eHPibLUSCjkEpfkSCQfJSUmFFfGVfwZeyvDgp5iBxXjqKlKAEtlJJ+V2EWsA4rlU8lEpUokgahrvd4TakKQWW42bf3xVmVBJd26eFoeC1lcY4i5Lg5zzNKPGtKf+yr0H1j6MyK1c4+iPRo+J3q3fM4w9AMxzsDFzCqnKpRAtuIjoJTFZ6R1SpKUlXXSGTgwC5GIUpsImVTrSwS7Xiep4aXLlLUSLB4aeGAkSE5dIk4gP/wBeb/YYx2vYWbR1mbq0oa9x7I7mdYMgFd9g8M8yWpSO6gm1rQA4ckFayByhxo6lMlAQpeYjleCfxCzDALyfiK/w+rKEngfMvyacMl9QB8GjuoklSWBa8dS1hQChoQCPjFWdiSUEjUs/TfeMcGxn+80yEVPtK1fR5Wb1gamao3AsPU9R0iziU4zQUkkDpaKjlwgctRsB842Kg+0b+5m2Fd3tlulnZx3dObN5Xi+uXmSw1Gh5GKAWEgDyAG8EcNQpSglu8o2H0guQIMieSqZSgMoZyzNvoU+to9x7h2ZKuQ41ChcRoVFh0uUyGfRQ6E2UeerHo4iOqrk5SJoBCbH+69vBQuDzsWickdxb1snCjiZEpDHvBuu37R8Zev31gziaUKWooDJcs/LqOfOBa6cjS0TjMODK8xDiFnHaIMWF4apiT9/sIHVVL5xKcGRZyJnCUXi5JkA6iLOJ0ZlzDyMe06Ia3CJemepLIp076aPHVbRKkEXdJukxbpUgGOqwkAJN0fl6dIoWyYYJgTQ+B0y5clye8qxV4t7odKqVMp5YQkZwrvBXPx6xkuB4gQQDp0+kbXhTzKIBdi3d6fpP3tCCoN5zG7nwikddTGuMgSsOL3ingmDpmglT8g0GeOqchSX1cvBPgyjT/D5jqSfjDLWbKgYFa99vMTcQwVcpTJGYHSPo0ebS5mtH0B+uA7hDpVzwZn5lBleEB0rIttGo8L8HIrKXtRMKSpwCA4BBIuN79RCpxLwPV0hKlIzyh/3JfeA/uGqPMN1hqhjt5itwUPhTCuCmZLlMA41ERYtVTFyJj2tBjDJ6TJA5C8L+N1Y7NaEnW0ZAfdb15mqRYK8A8YgDAld5XhE0mqYl+Rj7A6curwaCYw0Zb2I0MP6i+sNiLabTWFeeIYp6hSZEsaEIQ/ol/nFE+2l9O+g+rj3CLoDoA5pHwihUb+IV/tA+ULAquSIyEZ8LPZskj2C3Q3H7eUcy5jB1e1y+AEeS1E9Y9zJUpJ1KT5jYiCLYDKPQy/eSSwoKzG72AH5fvnDrwIhKppzDvJGZB5bH4+6AUihTY3MGsLq0yFpW1g7gbuGgH1de4AfM6zTPsPzGTHq/sp0oqskpmA8zZ25jQQjYpiCpkxSyPasprBtNOfWGLjKYmbKl1EsvlJBG7HQN4uPOE1wW5fDdoZJBcxalAEBxz0f7zpd/r8D8j4x4RaInY39km3Q+HKJ0i76N9nxGloMDmQwxIVyYqTpP1gsZfKIJkpz962i0rFPGqALSrpp6PCfJqykkEaFo1CopsydIzziOhMqc7WXfzgiYPEFZkcidy8RB/J8IkVNzBgG++UUqZDwQlSx9/wCInCicGcw1wvSTO9OMhcyVKurKH9RqQNTtztGzcIY3Ln0wWoAHMUkP1t7jGXcGY2ulmpUkkpNlAmyh168jDFxQZdPOEymdMqoTnYWSFAkKYbHS2xMKWDnI7h8FwFP94V/EHhJc1pkkuRfIdVW0SdM3IFn5vaBvBtM9Mk8yfjD3w9WCZRy1TCzAAk/0lgfdADBJglpmBQyntJhbk61ED0IiLipQAStBYOc8kcSuC1o+iPEat1kgWj6M9quY4HOJF+D2OyxTLkKUApCyoA8lX+LwVxnjtCVKlpTmGjvGHYdOUlTpJB6RemVxe5jVuLA7QYnRVW3vaF8WxR1KKBkzflGkAZtQSXJi/Nlo1zAwOCkZwDZO5gSIIy1h/EMYWkgPBiUsbwVxfgxUmlRUyJnaIKUqUnkCzKSoap0+MK9RVZBceMKvQxfmOJqa/TyviHysN5WgOpK1KysX2hhw2nCkJVsQCPMPBbC5kmWrvM50Jiu3HEqLcHIEWEUq5KXWGzbxEmlzKdIGdmB6fSGDiPEUrISkecUsMQkAtrvEvYakyBIVfWf3S1QJUlACyCocos9oIoTpzHWPpU6Mskk5mkKuIz4WntUTJGVxMTqNiLgno7QkFOVakK3d+hBb78Ie+GO0SqWW/lLKrg6liGO9mtADjqh7OoUqwCmWB8feD6xqUKRUCZilx67J8/44gZJf7084kpiXy/6fgz+7z6RGNfEPHqwQyuUMhpxSMuB4SmZ3lZmIBDcnZ/FLh+h6RFiWHdmrmLsebFm6EGxG0FuHcQDEFhlSJrsHYuJgbcFirpnEScSEouQ6ZntDkoEgLHVmfnFt3GYrz6m2KE+Xvpe5gZjeDInyylQ2sRsdiOUHFi/SIsrG2jO30i/qYhPTzMtqaBchfZzB4EaKHMfSJJaRzh84nwnt5BCR3wMyDu428Dp5jlGaSVq3+nwgg93UEfZwRDdHOYxqlWBUYQFrAzSlJKS2pcI94PuEZHSAkhifCx+UbfLR2eHoFOS4yqUlV1Wupgd+mhgNgIMvkEDHyJWxGcqXJp5cq6HSSrmAkhvEkueTQPqKoCaATqA/iHT8AIYqHEkT5RzBJLOFJsFci3OEeomiatahpmIHgLP4WfzgAXn7QqHjBGDmX62YHtH0DpkwizR9HbMy+7EzaRNyx6pb3grQYIJ4eUsFX6T92iliWHTadfZzkFCmcPuOYIsRD5wT94ipIGJXzRZpKftCztHNDT51MNommyFyyCHEUJAOPMOFJXPiaH+H+KqRJnUkxWZCe8j+1ThSfBw//tCfXylLKkjmR6Fo5wnEzKzHUqAESCvSNd4C7HdkCFqrGDk8S/MqZgloAU2VCQw6Bogpq5ZLKcgF38xF7h2dTzJyUTlhIJGpYE8nh84m4MkokLmyHCkh8rukjQtu7HntEBGYE4nNciMFzERM6xe2VRHvce4iLlDNudidoFTZ4AJ5lKvVI+hicznZSTeB2171KwtT7GDYk9crvAnQa9Imp5gPsjN5s/hzgb2qmzP3jdj6CCmHoDpBLJcAnls8C9BVQBvEMdU5clfP/EfsJq0inkqk5smfKtJuQo/J2t1EVPxLlJ7KWoi7lPz19bR3iFMuRmXJ70qapKnH5SCFbczv19ZuOpJXSIOhC0/BQPlBsAIw+AJmLzarDyfzz8xBlBwl9xf5RMUfbGLNNQ2TfT5xJUyQNOXOFhcpOBNM1kdzzDKrItBZwykEcwQAR6PDDVVIVTgEuwlsCXYspJb/AEv6wsSh7Pn8rxMhZyjlb56+b+sED4gXqBOZ20cTLX5R08RTTYmOJlwJKlW40IJf0jMsTkhFTORsJiiPAnMB6ERpSSxDaG7eGvy9Yy3iWcf42e2mYD0QkfEQzpyW4iuowvMs05YgjnGk4diq1IQvunLZTG7NqR4t74yqQSdzD/wBg0iqJlqmTkTAH7vLmbEZXib6y2BOptRcnxCvB1HNKpyg+XMvKNtSWHjFXDaNctAStBSoWI+9oZOF8JrqKaqWQiZIc94rSPAgO46iGTFsPTMAKSlKt30+ERXUwBz3B26hS4x1M/dO8fQxzuFlKL55f+76R9E7GlvVr+ZgVNULlrC0KKVJLgjX9/CCeO8QTqtSFTsroBAyhtWc67sIGRy0OghjEmQqIV4emtNbZQPuv9YLYr3iphaFuknFCgoaiJqirWs9425CwgNlQL7ozTeyVlQJIpUcKU8RIjpJiMYMuDuE5UY0Ph7jGYaMyJhKsndCiblO3ppCaMMJTmiKRNUh0xLMGXHmDWoh+epfqah7baehLfGDWDUfaoY+RhbCoP4Tioly23hVgZoYGMCerWCpjqk26GCFC6tWZ2A+cC6UKmrVlAJVciC1AlmQLEBvDrEN1BDvE0PApapSMk3vSpkvOHu3MHqze6BvEGL9skS0pyoSX6lrC2wgpQYr/DyE/wAS4SfYUBmDNp0MLPFPE8maU9gjR8yiGfSwgF2414VvxK6Vc37mXP38fvI5ZaJVIcNAmlrlLLBMEZyylPWMwIwbE17MAZkK5eVhyBLiOVJt4H5ffrBORgymeaoISzB3Kju+UfNoIU2F0ymHarfnlAH35xpLWxEzmvQGLhjiZy5w31XCTB5as27aGFKvlmWsBQY6XiWRl7kV3JZ+kyBExktyLD5RldSvPPmK/UtR/wBxjSq1bJWRqASPIQucP8KKnKCldyU91bn+0bnrpB6GCAkwOoUuQBBFNJjavwxRKTSPLLrUSZtmY6BPVIAtrqfCAlBw9SU90yzOVsqdcDwQO75l4Z8BqSVqCjqmwFgGLMANNYuup92BBWU+zOIwLnEb/D6RTm16h+aJ1G0Aq+WL2ENpc2eop6QMvKxU/rT5qVHsKk+Ql9BH0Meo3xKekvzMWMTSanKDZyd4gmzATYNHiTAlWFezPAnabmLaqdkOY9oJDhSzoI6nTXTFHPuAEgcLzOKSVmCugeLfDdN2k7SyElR/4gep90R4Z7E3wg/wfT5ZClkXWpn5hP7k+kRZgZMJSScCX5MkXEBMVw3UjUBx5bQdlqZY62+/Nokny4U3bWzHdu5cREp1xaE4RRqE5VqHIke+Gjh/D5Yk9rNUA97lrbCHHQHmKVXMBtnvCWKoRPZf5gwPIi7ecH8UxmUkkoQCpW5Fvj8oR5oC6gmWGRmF20HODtTKCvZZx1gFyAdQ1Fm5stC+I40Jq5V1KQgB03A8G5tvDWcCk1yRNkqyqYBmDeY1BjPsNUlEwZxmH5k9IYk4+iTNBpVBGZLKcOPFjvCvp88xmxuP5ZwRHSVwbJloH8wg7qLNFij4bShZUFg/pto/nrCpTcWzFTBnJQk+K0+aSSCOljBamx6QSQSJVxl70xTjmCkhh0gm2vP6Yk31GOWzL2JYTNdwM3NjA/ssgc6wRn4xkQF9sJeYFkkdpme4Uk2LeOhBEKVVWkn2wRzdvJixfyi6qoPE5XcjBjBT8QrQdXHI+cEDU01YOzWnKosxs9r2MIhmK2v4fdh1i3htSpKwoFFi5UVJyhuZf72izSPTHY4MZpvAyCvMF90F8pDvbQ9N49q8HWgaOB+nT0gthOMoWhytBy+0UqsAALkFiAbwUUs2YOD7v2iporccQQ1NqHBmfTEt0ixg0wiaN3cE7aWEEsew8HLNAypVZSdGO4P3tAmlmd9LaZhtrf4dYR2lHGZpK4tryIyGbaBFYvWLUyZA2qXGsg5mcTKE43j2Ipirx9DgHEDmYoBDBhWFCdJV+oG0UMdlBNTNAFsz+rH4mG3hmWBJS28ZuuuNdQZe8zQ/htC2WkN1iCp+HGVSF9d/X6QtJmPGjYkkKkrB5RmyBeB6C9rgxbvM7+J6daWUL1iGcJT3Zg6Q4U8oS5KEaZU38Tc+94UsGHfSNiQ8MlXOJB8/nB7WycQVCYGZW/igVMDpBKonjJmfZ4SkTSC8GKBRmBKVEsTeKCvcRmFazapIgZcsrWVEWJeLUxSprJTZItBDGpCZYASGjykkgAEcoZss2jiKVVbzzO6WnKBlS2jknnF9FCtaM4Tmu3d26xANfKGn8Ow6Zj372kJO57joUCLK0XYjTnuYjSr8wAPIQ+Yrhst1d3Uh4powWU5sehiBZJ2/EVRM2so9dB5R0ohm1P36CIFliroSPQmPpSXD7neCgQZMsmsUQEEm2l3b/McdsX17wFjo4+oiBSdBsfvWO2c+H+IkCdukn8Q/dUbbGPhOv3m6ERGwOwjiVcqSRYR2JGYTosRWhThQCtt9eYOo6Q98E46uZ2iFrK1BlMS7XCVX2F0mM3zbbCGfgiaUzFs15K3/ANL/ABEV88SLAGQ5jFxTjaQUyxYuc4172jdbOfMQAGMgjRuoBHvhfqJ6ipyb94+94q01WrpFlAbkyuNgwI1ycVY6uk28OsW5s4GFZS3STBGlmnKIYrEE8tLVHsQFUfQ2IGf/2Q==", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/amrutha-tamil.mp3", "story": "தமிழ் ஆடியோ உள்ளடக்கத்தை விரைவாகவும், உயர்தரமாகவும் உருவாக்கவும்."},
        {"name": "Gangadhar", "gender": "MALE", "language_code": "ta-IN", "image_url": "https://img.freepik.com/free-photo/3d-cartoon-back-school_23-2151676620.jpg?semt=ais_hybrid&w=740&q=80", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/gangadhar-tamil.mp3", "story": "உங்கள் திட்டங்களுக்கான தனிப்பயனாக்கப்பட்ட தமிழ் குரல் சேவைகள் இங்கு கிடைக்கும்."},
        {"name": "Harshitha", "gender": "FEMALE", "language_code": "ta-IN", "image_url": "https://i.pinimg.com/736x/49/79/0a/49790a25b182b01f0cd10d4658eaef75.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/harshitha-tamil.mp3", "story": "தமிழ் பேச்சு உருவாக்கத்தில் எங்களின் மேம்பட்ட தொழில்நுட்பத்தை அனுபவிக்கவும்."},
        {"name": "Mithra", "gender": "FEMALE", "language_code": "ta-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcSjLm_ZdrGDqndXZNKovlc2IwzV7dkRQJt036oPYN-3YFWwsTP0nJzcyYjxtHRhB88ncq8&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/mithra-tamil.mp3", "story": "கற்றல், கதைகள் மற்றும் விளம்பரங்களுக்கு தமிழ் குரல்கள் ஏற்றது."},
        {"name": "Sandhya", "gender": "FEMALE", "language_code": "ta-IN", "image_url": "https://i.pinimg.com/736x/1a/1c/6c/1a1c6cb83313a7a2ab0310c029ddcb5d.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/sandhya-tamil.mp3", "story": "தமிழ் மொழியில் இயற்கையான மற்றும் தெளிவான குரல் வெளிப்பாடுகளை உருவாக்குங்கள்."},
        {"name": "Vaishnavi", "gender": "FEMALE", "language_code": "ta-IN", "image_url": "https://cdn.vectorstock.com/i/1000v/65/16/cute-anime-girl-with-glasses-and-a-hat-vector-39706516.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/vaishanavi-tamil.mp3", "story": "உங்கள் தமிழ் ஆடியோ திட்டங்களுக்கு சரியான குரலைத் தேர்ந்தெடுங்கள்."},
        {"name": "Vasu", "gender": "MALE", "language_code": "ta-IN", "image_url": "https://img.freepik.com/free-photo/close-up-cartoon-character-man-with-phone_23-2150964413.jpg?semt=ais_items_boosted&w=740", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/vasu-tamil.mp3", "story": "தமிழ் குரல் தொகுப்புக்கான புதுமையான அம்சங்களை இங்கே காணலாம்."},
        {"name": "Venky", "gender": "MALE", "language_code": "ta-IN", "image_url": "https://img.freepik.com/premium-photo/3d-beautiful-boy-cartoon-style_894067-16041.jpg", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/venky-tamil.mp3", "story": "உயர் தரமான தமிழ் ஆடியோ உள்ளடக்கத்தை எளிதாக அணுகவும்."},
        {"name": "Yugendra", "gender": "MALE", "language_code": "ta-IN", "image_url": "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTKjUt5NQ4IopZWtuo7RSvAzx3JK_MhwXYDXPC2LpQoGCnKo2NY8cPK7CqPVaK1v4lYRGw&usqp=CAU", "audio_link": "https://storage.googleapis.com/donotdeletechand1/Tamil%20vopices/yugendra-tamil.mp3", "story": "மேம்பட்ட தமிழ் குரல் மாதிரிகளை இப்போது முயற்சிக்கவும்."}
    ]

    # Helper function to format voice data into sample format for template
    def format_samples(voices_data):
        samples = []
        for voice_data in voices_data:
            audio_link = voice_data.get("audio_link", "https://via.placeholder.com/1_second_silent_audio.mp3")
            image_url = voice_data.get("image_url", "https://via.placeholder.com/150x100/A0A0A0/000000?text=Placeholder")
            
            samples.append({
                "name": f"{voice_data['name']} ({voice_data['language_code'].split('-')[0].upper()} - {voice_data['gender']})",
                "audio_url": audio_link,
                "image_url": image_url,
                "default_story": voice_data.get("story", "Sample story not provided.")
            })
        return samples

    sample_audios_structured = []

    # Popular Indian Language Voices section
    sample_audios_structured.append({"heading": "Popular Indian Language Voices", "samples": [
        {"name": "Zephyr (Bengali)", "audio_url": "https://storage.googleapis.com/static_files_svaraflow/Audio%20Files/Audios/Indian-Audios%202/Bengali-Zephyr.mp3", "image_url": "https://easy-peasy.ai/cdn-cgi/image/quality=80,format=auto,width=700/https://media.easy-peasy.ai/03161798-d57c-48ca-b8bf-1ca22575c0ef/894c70cf-94f4-49c4-a556-4ce34e42585c.png", "default_story": "Here is a sample in Bengali."},
        {"name": "Gacrux (Gujarati)", "audio_url": "https://storage.googleapis.com/static_files_svaraflow/Audio%20Files/Audios/Indian-Audios%202/Gujarati-Gacrux.mp3", "image_url": "https://img.freepik.com/premium-vector/tiny-indian-boy-enjoys-childrens-day-cartoon-style_1238364-7824.jpg", "default_story": "અહીં ગુજરાતીમાં એક નમૂના છે."},
        {"name": "Puck (Hindi)", "audio_url": "https://storage.googleapis.com/static_files_svaraflow/Audio%20Files/Audios/Indian-Audios%202/Hindi-Puck.mp3", "image_url": "https://img.freepik.com/premium-vector/young-indian-boy-celebrates-childrens-day-cartoon-style_1238364-9018.jpg", "default_story": "यहाँ हिंदी में एक नमूना है।"},
        {"name": "Despina (Kannada)", "audio_url": "https://storage.googleapis.com/static_files_svaraflow/Audio%20Files/Audios/Indian-Audios%202/Kannada-Despina.mp3", "image_url": "https://img.freepik.com/premium-vector/young-indian-boy-celebrates-childrens-day-cartoon-style_1238364-9008.jpg", "default_story": "ಇಲ್ಲಿ ಕನ್ನಡದಲ್ಲಿ ಒಂದು ಮಾದರಿ ಇದೆ."},
        {"name": "Achernar (Malayalam)", "audio_url": "https://storage.googleapis.com/static_files_svaraflow/Audio%20Files/Audios/Indian-Audios%202/Malayalam-Achernar.mp3", "image_url": "https://easy-peasy.ai/cdn-cgi/image/quality=70,format=auto,width=500/https://media.easy-peasy.ai/27feb2bb-aeb4-4a83-9fb6-8f3f2a15885e/f832141d-479d-4b3d-a82b-3c9289f727bc.png", "default_story": "ഇവിടെ മലയാളത്തിൽ ഒരു സാമ്പിൾ ഉണ്ട്."},
        {"name": "Umbriel (Marathi)", "audio_url": "https://storage.googleapis.com/static_files_svaraflow/Audio%20Files/Audios/Indian-Audios%202/Marathi-Umbriel.mp3", "image_url": "https://media.craiyon.com/2025-04-16/dnEccrHCT_iIs2dgIgWrlQ.webp", "default_story": "येथे मराठीमध्ये एक नमुना आहे."},
        {"name": "Sulafat (Tamil)", "audio_url": "https://storage.googleapis.com/static_files_svaraflow/Audio%20Files/Audios/Indian-Audios%202/Tamil-Sulafat.mp3", "image_url": "https://media.craiyon.com/2025-04-04/oRAHemeFSmivA1yBGC2hxA.webp", "default_story": "இங்கே தமிழில் ஒரு மாதிரி உள்ளது."},
        {"name": "Aoede (Telugu)", "audio_url": telugu_voices_data[0]["audio_link"], "image_url": "https://t4.ftcdn.net/jpg/09/14/56/05/360_F_914560543_X7MHkkXSrtw3k0mLsy9GfPpBVS6RWhKf.jpg", "default_story": telugu_voices_data[0]["story"]}
    ]})

    # Add all other language sections
    sample_audios_structured.append({"heading": "Telugu Voices", "samples": format_samples(telugu_voices_data)})
    sample_audios_structured.append({"heading": "Urdu Voices", "samples": format_samples(urdu_voices_data)})
    sample_audios_structured.append({"heading": "Hindi Voices", "samples": format_samples(hindi_voices_data)})
    sample_audios_structured.append({"heading": "English Voices", "samples": format_samples(english_voices_data)})
    sample_audios_structured.append({"heading": "Marathi Voices", "samples": format_samples(marathi_voices_data)})
    sample_audios_structured.append({"heading": "Bengali Voices", "samples": format_samples(bengali_voices_data)})
    sample_audios_structured.append({"heading": "Gujarathi Voices", "samples": format_samples(gujarati_voices_data)})
    sample_audios_structured.append({"heading": "Arabic Voices", "samples": format_samples(arabic_voices_data)})
    sample_audios_structured.append({"heading": "Kannada Voices", "samples": format_samples(kannada_voices_data)})
    sample_audios_structured.append({"heading": "Tamil Voices", "samples": format_samples(tamil_voices_data)})

    return render_template('home.html',
                           user_info=user_info_for_template,
                           plan=plan_details,
                           characters_used=characters_used,
                           pro_rated_cost=pro_rated_cost,
                           plan_limit=plan_details.get('limit', 0),
                           upgrade_plans=upgrade_plans,
                           sample_audios_structured=sample_audios_structured,
                           one_time_credits=one_time_credits
                          )


@main_bp.route('/select_plan', methods=['GET', 'POST'])
@login_required
def select_plan_page():
    user_id = current_user.id

    if request.method == 'POST':
        data = request.get_json()
        plan_id = data.get('plan_id')

        if not plan_id or plan_id not in PLANS:
            return jsonify({"success": False, "error": "Invalid plan selected."}), 400

        selected_plan = PLANS[plan_id]

        if selected_plan['price'] == 0:
            if update_user_plan(user_id, plan_id):
                flash(f"Successfully switched to the '{selected_plan['name']}' plan.", "success")
                return jsonify({"success": True, "redirect_url": url_for('main.home_page')})
            else:
                return jsonify({"success": False, "error": "An error occurred while updating your plan."}), 500
        else:
            try:
                order_result = create_payment_order(user_id, plan_id)
                if order_result.get("success"):
                    order = order_result['order']
                    return jsonify({
                        "success": True,
                        "order_id": order['id'],
                        "amount": order['amount'],
                        "currency": order['currency'],
                        "plan_id": plan_id,
                        "plan_name": selected_plan['name'],
                        "razorpay_key_id": current_app.config['RAZORPAY_KEY_ID'],
                        "user_name": current_user.username,
                        "user_email": getattr(current_user, 'email_google', current_user.username)
                    })
                else:
                    return jsonify({"success": False, "error": order_result.get("error", "Could not initiate payment order.")}), 400
            except ValueError as e:
                return jsonify({"success": False, "error": str(e)}), 500

    billing_info = get_billing_details(user_id)
    current_plan_id = billing_info.get('current_plan_id', 'trial')
    current_plan_info = PLANS.get(current_plan_id, PLANS['trial'])
    usage_dict = billing_info.get('usage', {})
    bill_calculations = calculate_all_plan_bills(user_id)
    plan_bills = bill_calculations['plan_bills']
    grand_total_bill = bill_calculations['grand_total_bill']
    one_time_credits = billing_info.get('one_time_credits', 0)

    JINJA_INFINITY = float('inf')

    razorpay_key_id_for_template = current_app.config['RAZORPAY_KEY_ID']
    user_name_for_template = current_user.username
    user_email_for_template = current_user.email_google if hasattr(current_user, 'email_google') and current_user.email_google else current_user.username

    return render_template('select_plan.html',
                           plans=PLANS,
                           usage_dict=usage_dict,
                           selected_plan_id=billing_info.get('current_plan_id'),
                           plan_bills=plan_bills,
                           grand_total_bill=grand_total_bill,
                           current_plan=current_plan_info,
                           JINJA_INFINITY=JINJA_INFINITY,
                           razorpay_key_id=razorpay_key_id_for_template,
                           user_name=user_name_for_template,
                           user_email=user_email_for_template,
                           one_time_credits=one_time_credits
                           )


@main_bp.route('/api/verify_payment', methods=['POST'])
@login_required
def verify_payment_endpoint():
    data = request.get_json()
    razorpay_payment_id = data.get('razorpay_payment_id')
    razorpay_order_id = data.get('razorpay_order_id')
    razorpay_signature = data.get('razorpay_signature')
    plan_id = data.get('plan_id')
    amount_paid = data.get('amount')

    if not all([razorpay_payment_id, razorpay_order_id, razorpay_signature, plan_id, amount_paid]):
        session['payment_error'] = "Missing payment verification data."
        return jsonify({"success": False, "redirect_url": url_for('main.payment_failure_page')})

    if verify_payment_signature(razorpay_order_id, razorpay_payment_id, razorpay_signature):
        if add_credits_to_user(current_user.id, amount_paid):
            record_successful_payment(current_user.id, plan_id, razorpay_order_id, razorpay_payment_id)
            session['payment_details'] = {'payment_id': razorpay_payment_id, 'order_id': razorpay_order_id}
            flash("Payment successful! Credits have been added to your account.", "success")
            return jsonify({"success": True, "redirect_url": url_for('main.payment_success_page')})
        else:
            session['payment_error'] = "Payment was verified, but we failed to add credits to your account. Please contact support."
            return jsonify({"success": False, "redirect_url": url_for('main.payment_failure_page')})
    else:
        session['payment_error'] = "Payment verification failed. The signature was invalid."
        return jsonify({"success": False, "redirect_url": url_for('main.payment_failure_page')})
@main_bp.route('/intro', methods=['GET'])
def intro_page():
    # If a user somehow lands on the intro page while authenticated,
    # redirect them to the main home page.
    if current_user.is_authenticated:
        return redirect(url_for('main.home_page'))
    # Otherwise, render the intro page for unauthenticated users.
    return render_template('login.html')

@main_bp.route('/payment/success')
@login_required
def payment_success_page():
    payment_details = session.pop('payment_details', {})
    return render_template('payment_success.html',
                           payment_id=payment_details.get('payment_id', 'N/A'),
                           order_id=payment_details.get('order_id', 'N/A'))

@main_bp.route('/payment/failure')
@login_required
def payment_failure_page():
    error_message = session.pop('payment_error', 'An unknown error occurred.')
    return render_template('payment_failure.html', message=error_message)


@main_bp.route('/', methods=['GET'])
def root():
    if current_user.is_authenticated:
        return redirect(url_for('main.home_page'))
    else:
        return redirect(url_for('main.login_page'))

# --- API ENDPOINTS ---

@main_bp.route('/api/extract_text_from_file', methods=['POST'])
@login_required
def extract_text_from_file_endpoint():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    file_storage = request.files['file']
    if file_storage.filename == '':
        return jsonify({"error": "No selected file"}), 400
    file_extension = os.path.splitext(file_storage.filename)[1].lower()
    try:
        file_stream = io.BytesIO(file_storage.read())
        if file_extension == '.txt':
            text_to_extract = file_stream.read().decode('utf-8', 'ignore')
        elif file_extension == '.pdf':
            text_to_extract = extract_text_from_pdf(file_stream)
        elif file_extension in ['.doc', '.docx']:
            text_to_extract = extract_text_from_docx(file_stream)
        else:
            return jsonify({"error": "Unsupported file type"}), 400
        return jsonify({"success": True, "extracted_text": text_to_extract})
    except Exception as e:
        return jsonify({"error": f"Failed to extract text: {e}"}), 500

@main_bp.route('/api/synthesize_audio', methods=['POST'])
@login_required
def synthesize_audio_endpoint():
    user_id_for_gcs = get_gcs_user_prefix()
    text_to_synthesize = ""
    temp_output_audio_path = None
    try:
        if 'file' in request.files and request.files['file'].filename != '':
            file_storage = request.files['file']
            file_extension = os.path.splitext(file_storage.filename)[1].lower()
            file_stream = io.BytesIO(file_storage.read())
            if file_extension == '.txt':
                text_to_synthesize = file_stream.read().decode('utf-8', 'ignore')
            elif file_extension == '.pdf':
                text_to_synthesize = extract_text_from_pdf(file_stream)
            elif file_extension in ['.doc', '.docx']:
                text_to_synthesize = extract_text_from_docx(file_stream)
            else:
                return jsonify({"error": "Unsupported file type"}), 400
            voice_param = request.form.get('voice')
            lang_code = request.form.get('language_code')
            rate = float(request.form.get('speaking_rate', '1.0'))
        else:
            data = request.get_json()
            if not data or 'text' not in data:
                return jsonify({"error": "Missing text"}), 400
            text_to_synthesize = data.get('text')
            voice_param = data.get('voice')
            lang_code = data.get('language_code')
            rate = float(data.get('speaking_rate', '1.0'))

        if not text_to_synthesize.strip():
            return jsonify({"error": "No text provided for synthesis"}), 400

        usage_result = check_and_update_usage(current_user.id, len(text_to_synthesize))
        if not usage_result['success']:
            return jsonify({"error": usage_result['error']}), 403

        # Construct full voice name based on convention
        # Ensure this matches the actual voice names available via Google Cloud TTS
        full_voice_name = f"{lang_code}-Chirp3-HD-{voice_param}" 
        # If Chirp3-HD isn't always applicable, you might need a more dynamic way
        # to select the full voice name based on the voice_param and language_code
        # from a list of available voices. For now, assuming this convention.

        tts_response = synthesize_text_to_audio(text=text_to_synthesize, voice_name=full_voice_name, language_code=lang_code, speaking_rate=rate)

        if not tts_response or not tts_response.get('audio_content_base64'):
            return jsonify({"error": "Failed to generate audio from Google TTS."}), 500

        audio_b64 = tts_response['audio_content_base64']
        audio_bytes = base64.b64decode(audio_b64)

        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as temp_audio:
            temp_audio.write(audio_bytes)
            temp_output_audio_path = temp_audio.name

        # Generate filename with username and timestamp
        timestamp_str = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
        # Use a more descriptive name for synthesized audio
        filename_for_gcs = f"synthesized_audio_{timestamp_str}.mp3"

        gcs_path = upload_audio_to_gcs(temp_output_audio_path, user_id_for_gcs, current_app.config['GCS_BUCKET_NAME'], filename_override=filename_for_gcs)
        if not gcs_path:
            return jsonify({"error": "Could not save audio to cloud storage after synthesis."}), 500

        return jsonify({
            "audio_content_base64": audio_b64,
            "newCharsUsed": f"{usage_result['new_total_usage']}",
            "newProRatedCost": f"{usage_result['new_pro_rated_cost']:.2f}"
        })
    except Exception as e:
        current_app.logger.error(f"An unexpected error occurred during synthesis: {e}", exc_info=True)
        return jsonify({"error": f"An unexpected error occurred during synthesis: {e}"}), 500
    finally:
        if temp_output_audio_path and os.path.exists(temp_output_audio_path):
            os.unlink(temp_output_audio_path)

@main_bp.route('/api/synthesize_gcs_file', methods=['POST'])
@login_required
async def synthesize_gcs_file_endpoint():
    user_id_for_gcs = get_gcs_user_prefix()
    temp_output_audio_path = None
    try:
        if request.is_json:
            data = request.get_json()
            file_name_to_synthesize = data.get('fileNameToSynthesize')
            voice_param = data.get('voice')
            lang_code = data.get('language_code')
            rate = float(data.get('speaking_rate', '1.0'))
        else:
            file_name_to_synthesize = request.form.get('fileNameToSynthesize')
            voice_param = request.form.get('voice')
            lang_code = request.form.get('language_code')
            rate = float(request.form.get('speaking_rate', '1.0'))

        if not file_name_to_synthesize:
            return jsonify({"error": "No GCS file path provided."}), 400

        if not file_name_to_synthesize.startswith(f"{user_id_for_gcs}/"):
            return jsonify({"error": "Forbidden: You do not own this file."}), 403

        file_bytes = download_file_to_bytes(file_name_to_synthesize, current_app.config['GCS_BUCKET_NAME'])
        if not file_bytes:
            return jsonify({"error": "Failed to retrieve file from cloud storage."}), 500

        gcs_file_extension = os.path.splitext(file_name_to_synthesize)[1].lower()
        file_stream = io.BytesIO(file_bytes)
        text_to_synthesize = ""
        if gcs_file_extension == '.txt':
            text_to_synthesize = file_stream.read().decode('utf-8', 'ignore')
        elif gcs_file_extension == '.pdf':
            text_to_synthesize = extract_text_from_pdf(file_stream)
        elif gcs_file_extension in ['.doc', '.docx']:
            text_to_synthesize = extract_text_from_docx(file_stream)
        else:
            return jsonify({"error": "Unsupported file type for text extraction from GCS file."}), 400

        if not text_to_synthesize.strip():
            return jsonify({"error": "Extracted no text from the GCS file."}), 400

        usage_result = check_and_update_usage(current_user.id, len(text_to_synthesize))
        if not usage_result['success']:
            return jsonify({"error": usage_result['error']}), 403

        full_voice_name = f"{lang_code}-Chirp3-HD-{voice_param}"
        tts_response = synthesize_text_to_audio(text=text_to_synthesize, voice_name=full_voice_name, language_code=lang_code, speaking_rate=rate)

        if not tts_response or not tts_response.get('audio_content_base64'):
            return jsonify({"error": "Failed to generate audio from GCS file via Google TTS."}), 500

        audio_b64 = tts_response['audio_content_base64']
        audio_bytes = base64.b64decode(audio_b64)

        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as temp_audio:
            temp_audio.write(audio_bytes)
            temp_output_audio_path = temp_audio.name

        # Filename for GCS: synthesized_from_originalfilename_timestamp.mp3
        original_filename_base = os.path.splitext(os.path.basename(file_name_to_synthesize))[0]
        timestamp_str = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
        synthesized_gcs_filename = f"synthesized_from_{original_filename_base}_{timestamp_str}.mp3"

        gcs_path = upload_audio_to_gcs(temp_output_audio_path, user_id_for_gcs, current_app.config['GCS_BUCKET_NAME'], filename_override=synthesized_gcs_filename)
        if not gcs_path:
            return jsonify({"error": "Could not save synthesized audio from GCS file to cloud."}), 500

        return jsonify({
            "audio_content_base64": audio_b64,
            "newCharsUsed": f"{usage_result['new_total_usage']}",
            "newProRatedCost": f"{usage_result['new_pro_rated_cost']:.2f}"
        })
    except Exception as e:
        current_app.logger.error(f"An unexpected error occurred during GCS file synthesis: {e}", exc_info=True)
        return jsonify({"error": f"An unexpected error occurred during GCS file synthesis: {e}"}), 500
    finally:
        if temp_output_audio_path and os.path.exists(temp_output_audio_path):
            os.unlink(temp_output_audio_path)

# NEW: API endpoint for general file uploads (e.g., saving generated audio)
@main_bp.route('/api/upload_file', methods=['POST'])
@login_required
def upload_file_endpoint():
    user_id_for_gcs = get_gcs_user_prefix()
    temp_file_path = None
    try:
        if 'file' not in request.files:
            return jsonify({"success": False, "error": "No file part in the request."}), 400

        file_storage = request.files['file']
        if file_storage.filename == '':
            return jsonify({"success": False, "error": "No selected file for upload."}), 400

        # Get the desired filename from the frontend (e.g., from formData.append('filename', ...))
        # If not provided, fallback to a secure version of the uploaded filename
        filename_override = request.form.get('filename_override')

        # Save the incoming file to a temporary location
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file_storage.filename)[1]) as temp_f:
            file_storage.save(temp_f.name)
            temp_file_path = temp_f.name

        gcs_path = upload_audio_to_gcs(temp_file_path, user_id_for_gcs, current_app.config['GCS_BUCKET_NAME'], filename_override=filename_override)

        if gcs_path:
            return jsonify({"success": True, "message": "File uploaded successfully!", "gcs_path": gcs_path})
        else:
            return jsonify({"success": False, "error": "Failed to upload file to cloud storage."}), 500

    except Exception as e:
        current_app.logger.error(f"Error during file upload: {e}", exc_info=True)
        return jsonify({"success": False, "error": f"An unexpected error occurred during file upload: {e}"}), 500
    finally:
        if temp_file_path and os.path.exists(temp_file_path):
            os.unlink(temp_file_path)


@main_bp.route('/api/list_files', methods=['POST'])
@login_required
def list_files_endpoint():
    # Security Improvement: Do not trust the userId sent from the frontend.
    # Instead, derive the user identifier directly from the authenticated session.
    authenticated_gcs_prefix = get_gcs_user_prefix()
    
    # Check if the prefix is valid before proceeding
    if not authenticated_gcs_prefix:
        current_app.logger.warning("Security Alert: Attempted to list files without a valid GCS prefix from an authenticated user.")
        return jsonify({"success": False, "error": "Authentication required for file listing."}), 403

    files = list_user_audio_files(authenticated_gcs_prefix, current_app.config['GCS_BUCKET_NAME'])
    
    if files is not None:
        # If the list is empty, it's still a success, just with no files
        return jsonify({"success": True, "files": files})
    else:
        # An error occurred on the server while retrieving files
        return jsonify({"success": False, "error": "Could not retrieve files from cloud storage."}), 500


@main_bp.route('/api/delete_file', methods=['POST'])
@login_required
def delete_file_endpoint():
    data = request.json
    files_to_delete = data.get('fileName') # Can be a string or a list

    user_gcs_prefix = get_gcs_user_prefix()

    if not files_to_delete:
        return jsonify({"error": "No file(s) provided for deletion."}), 400

    if not isinstance(files_to_delete, list):
        files_to_delete = [files_to_delete]

    results = []
    success_count = 0
    fail_count = 0

    for file_name in files_to_delete:
        if not file_name or not file_name.startswith(f"{user_gcs_prefix}/"):
            results.append({"file": file_name, "success": False, "error": "Forbidden: You can only delete your own files."})
            fail_count += 1
            continue

        success = delete_file_from_gcs(file_name, current_app.config['GCS_BUCKET_NAME'])
        if success:
            results.append({"file": file_name, "success": True, "message": "File deleted successfully."})
            success_count += 1
        else:
            results.append({"file": file_name, "success": False, "error": "Failed to delete file from GCS."})
            fail_count += 1

    if success_count > 0 and fail_count == 0:
        return jsonify({"message": "All selected files deleted successfully.", "results": results})
    elif success_count > 0 and fail_count > 0:
        return jsonify({"message": f"Successfully deleted {success_count} file(s), failed to delete {fail_count} file(s).", "results": results}), 200
    else:
        return jsonify({"error": "Failed to delete any of the selected files.", "results": results}), 500

@main_bp.route('/api/generate_public_url', methods=['POST'])
@login_required
def generate_public_url_endpoint():
    file_name = request.json.get('fileName')
    user_gcs_prefix = get_gcs_user_prefix()
    if not file_name or not file_name.startswith(f"{user_gcs_prefix}/"):
        return jsonify({"error": "Forbidden: You can only generate links for your own files."}), 403
    url = generate_download_signed_url(file_name, current_app.config['GCS_BUCKET_NAME'])
    if url:
        return jsonify({"publicUrl": url})
    else:
        return jsonify({"error": "Failed to generate link."}), 500

# NEW: Endpoint for merging audio files
@main_bp.route('/api/merge_audio_files', methods=['POST'])
@login_required
def merge_audio_files_endpoint():
    data = request.json
    file_names = data.get('fileNames')
    user_id_for_gcs = get_gcs_user_prefix()

    if not file_names or not isinstance(file_names, list) or len(file_names) < 2:
        return jsonify({"success": False, "error": "Please provide at least two audio files to merge."}), 400

    merged_audio = None
    total_characters_merged = 0 # Track total characters for billing if needed for merge operations

    try:
        # Loop through files, download, and combine
        for i, file_name in enumerate(file_names):
            if not file_name.startswith(f"{user_id_for_gcs}/"):
                return jsonify({"success": False, "error": f"Forbidden: You do not own file '{file_name.split('/')[-1]}'."}), 403

            file_bytes = download_file_to_bytes(file_name, current_app.config['GCS_BUCKET_NAME'])
            if not file_bytes:
                return jsonify({"success": False, "error": f"Failed to download audio file '{file_name.split('/')[-1]}' from cloud storage."}), 500

            # Determine file type for pydub (assuming MP3 for simplicity, but can extend)
            file_extension = os.path.splitext(file_name)[1].lower().lstrip('.')
            if file_extension not in ['mp3', 'wav', 'flac', 'ogg']: # Add more supported types as needed
                current_app.logger.warning(f"Unsupported audio format for merging: {file_extension} for file {file_name}")
                # Attempt to load as mp3 as a fallback, or return error
                # For a more robust solution, use mime type from GCS blob metadata
                pass


            try:
                audio_segment = AudioSegment.from_file(io.BytesIO(file_bytes), format=file_extension if file_extension else 'mp3')
            except CouldntDecodeError as e:
                current_app.logger.error(f"Could not decode audio file {file_name}: {e}")
                return jsonify({"success": False, "error": f"Could not decode audio file '{file_name.split('/')[-1]}'. Ensure it's a valid audio format."}), 400
            except Exception as e:
                current_app.logger.error(f"Error loading audio file {file_name} into pydub: {e}", exc_info=True)
                return jsonify({"success": False, "error": f"Error processing audio file '{file_name.split('/')[-1]}': {e}"}), 500


            if merged_audio is None:
                merged_audio = audio_segment
            else:
                # Add a small silent pause between tracks for better listening experience
                merged_audio += AudioSegment.silent(duration=500) # 500ms pause
                merged_audio += audio_segment

            # You might track character equivalents for merging here if your billing covers it
            # For simplicity, if merging is just a utility, you might not bill for it directly
            # unless the original files were unbilled or you are generating new content.
            # total_characters_merged += len(audio_segment) # This would be if audio length converts to chars

        if merged_audio is None:
            return jsonify({"success": False, "error": "No valid audio segments found to merge."}), 500

        # Export merged audio to a BytesIO object
        merged_output_buffer = io.BytesIO()
        merged_audio.export(merged_output_buffer, format="mp3")
        merged_output_buffer.seek(0)

        # Upload the merged audio to GCS
        timestamp_str = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
        merged_filename_gcs = f"merged_audio_{timestamp_str}.mp3"
        
        # Save to a temporary file before uploading, as upload_audio_to_gcs expects a path
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as temp_merged_file:
            temp_merged_file.write(merged_output_buffer.getvalue())
            temp_merged_file_path = temp_merged_file.name

        gcs_path = upload_audio_to_gcs(temp_merged_file_path, user_id_for_gcs, current_app.config['GCS_BUCKET_NAME'], filename_override=merged_filename_gcs)
        
        # Clean up the temporary file immediately
        if os.path.exists(temp_merged_file_path):
            os.unlink(temp_merged_file_path)


        if not gcs_path:
            return jsonify({"success": False, "error": "Failed to upload merged audio to cloud storage."}), 500

        # Generate a signed URL for the newly merged audio file for direct download/playback
        merged_public_url = generate_download_signed_url(gcs_path, current_app.config['GCS_BUCKET_NAME'])
        if not merged_public_url:
             return jsonify({"success": False, "error": "Merged audio saved but failed to generate public URL."}), 500

        return jsonify({
            "success": True,
            "message": "Audios merged successfully!",
            "merged_audio_gcs_path": gcs_path,
            "merged_audio_url": merged_public_url
        })

    except Exception as e:
        current_app.logger.error(f"An unexpected error occurred during audio merge: {e}", exc_info=True)
        return jsonify({"success": False, "error": f"An unexpected server error occurred during audio merge: {str(e)}"}), 500