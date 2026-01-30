from gtts import gTTS
import os

def text_to_audio(text, post_id):
    """
    Generates Audio using the free gTTS library (Google Translate API).
    No API Key required.
    """
    try:
        print(f"DEBUG: Generating Audio via gTTS for Post ID {post_id}...")

        # 1. Initialize gTTS
        # lang='en' -> English
        # tld='com' -> US Accent (use 'co.uk' for British, 'com.au' for Australian)
        tts = gTTS(text=text, lang='en', tld='com', slow=False)

        # 2. Define Path
        filename = f"audio_assets/summary_{post_id}.mp3"
        os.makedirs('audio_assets', exist_ok=True)

        # 3. Save File
        tts.save(filename)
        
        print(f"DEBUG: Audio saved successfully to {filename}")
        return filename

    except Exception as e:
        print(f"ERROR in TTS Service: {e}")
        return None