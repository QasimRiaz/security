import requests
import os
import json
import mimetypes
from dotenv import load_dotenv

load_dotenv()

CALLBACK_SECRET = os.getenv("WP_CALLBACK_SECRET")

# This is: https://noviintgration.wpenginepowered.com/wp-json/w1/v1/upload
# We construct it dynamically based on the Import URL usually, or set in .env
# For now, let's assume we derive it from the webhook URL passed.

def submit_to_wordpress(payload, webhook_url):
    """
    Sends JSON data to: /wp-json/w1/v1/import
    """
    print(f"DEBUG: Sending Data to: {webhook_url}")
    
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
        "X-Callback-Secret": CALLBACK_SECRET 
    }
    
    try:
        response = requests.post(webhook_url, json=payload, headers=headers, verify=True)
        if response.status_code in [200, 201]:
            print(f"SUCCESS: Post created.")
            return True
        else:
            print(f"ERROR: Data rejected. {response.text[:200]}")
            return False
    except Exception as e:
        print(f"EXCEPTION: {e}")
        return False

def upload_media(file_path):
    """
    Uploads MP3 to: /wp-json/w1/v1/upload
    Uses Custom Secret Key Auth.
    """
    if not file_path or not os.path.exists(file_path):
        return None

    # Derive Upload URL from Env or hardcode for now based on your setup
    # If API is .../w1/v1/import, upload is .../w1/v1/upload
    base_api = "https://noviintgration.wpenginepowered.com/wp-json/w1/v1/upload" 
    
    print(f"DEBUG: Uploading Audio to: {base_api}")

    headers = {
        "X-Callback-Secret": CALLBACK_SECRET,
        "User-Agent": "Mozilla/5.0"
    }
    
    files = {
        'file': open(file_path, 'rb')
    }

    try:
        response = requests.post(base_api, files=files, headers=headers, verify=True)
        
        if response.status_code == 201:
            data = response.json()
            return { "id": data['id'], "url": data['url'] }
        else:
            print(f"ERROR Uploading: {response.text}")
            return None
    except Exception as e:
        print(f"EXCEPTION Upload: {e}")
        return None
    

def send_job_status_update(webhook_url, job_id, status, count):
    """
    Sends the final Job Status to WordPress.
    Converts '.../import' URL to '.../job-update' URL automatically.
    """
    # Logic: Replace /import with /job-update
    update_url = webhook_url.replace("/import", "/job-update")
    
    print(f"DEBUG: Updating Job #{job_id} status at: {update_url}")
    
    payload = {
        "job_id": job_id,
        "status": status,   # 'completed'
        "count": count      # Number of posts created
    }
    
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
        "X-Callback-Secret": os.getenv("WP_CALLBACK_SECRET")
    }
    
    try:
        response = requests.post(update_url, json=payload, headers=headers, verify=True)
        if response.status_code == 200:
            print("SUCCESS: Job status updated in WordPress.")
        else:
            print(f"ERROR updating job status: {response.text}")
    except Exception as e:
        print(f"EXCEPTION updating job: {e}")