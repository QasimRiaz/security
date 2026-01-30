from fastapi import FastAPI, BackgroundTasks
import uuid
import os

import re
import glob

# Services Imports
from services.rss_service import fetch_and_parse_rss
# FIX: Import the new unified function
from services.gemini_service import generate_ai_content 
from services.tts_service import text_to_audio
from services.wp_service import submit_to_wordpress, upload_media, send_job_status_update # Add import

import sys


import yt_dlp 



app = FastAPI()


# --- HELPER: CLEAN VTT SUBTITLES ---
def clean_vtt_text(vtt_content):
    lines = vtt_content.split('\n')
    cleaned_lines = []
    seen = set()
    
    # Regex to match timestamp lines (e.g., 00:00:00.000 --> 00:00:02.000)
    time_pattern = re.compile(r'\d{2}:\d{2}:\d{2}\.\d{3}\s-->\s\d{2}:\d{2}:\d{2}\.\d{3}')
    
    for line in lines:
        line = line.strip()
        # Skip empty lines, 'WEBVTT' header, timestamps, and metadata
        if not line or line == 'WEBVTT' or time_pattern.match(line) or 'align:start' in line:
            continue
        # Remove HTML-like tags (e.g., <c.colorE5E5E5>)
        text = re.sub(r'<[^>]+>', '', line)
        # Simple deduplication
        if text not in seen:
            cleaned_lines.append(text)
            seen.add(text)
            
    return " ".join(cleaned_lines)

# --- JOB FUNCTION ---
def process_video_job(video_url: str, callback_url: str, job_id: str, content_type: str):
    print(f"\n========== VIDEO JOB STARTED (ID: {job_id}) ==========")
    
    try:
        # 1. Get Metadata & Transcript via yt-dlp
        video_title = "YouTube Content"
        thumbnail_url = None
        publish_date = None
        transcript_text = ""
        
        # Temp filename for subtitles
        temp_id = str(uuid.uuid4())[:8]
        output_template = f"temp_sub_{temp_id}"
        
        ydl_opts = {
            'quiet': True,
            'skip_download': True,        # Don't download video
            'writeautomaticsub': True,    # Download auto-generated subs
            'writesub': True,             # Download manual subs (if any)
            'subtitleslangs': ['en'],     # English only
            'outtmpl': output_template    # Filename template
        }

        print(f"Processing URL: {video_url}")
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(video_url, download=True) # download=True needed for subs
                
                video_title = info.get('title', 'YouTube Content')
                thumbnail_url = info.get('thumbnail')
                publish_date = info.get('upload_date')
                print(f"Metadata Found: {video_title}")
                
        except Exception as e:
            raise ValueError(f"yt-dlp failed to fetch info: {str(e)}")

        # 2. Read and Parse the Subtitle File
        # yt-dlp adds extensions like .en.vtt or .en-orig.vtt
        downloaded_subs = glob.glob(f"{output_template}*.vtt")
        
        if downloaded_subs:
            sub_file = downloaded_subs[0]
            print(f"Reading transcript from: {sub_file}")
            with open(sub_file, 'r', encoding='utf-8') as f:
                raw_vtt = f.read()
                transcript_text = clean_vtt_text(raw_vtt)
            
            # Cleanup temp files
            for f in downloaded_subs:
                try: os.remove(f)
                except: pass
        else:
            raise ValueError("No English transcripts found (yt-dlp did not save a .vtt file).")

        if not transcript_text:
            raise ValueError("Transcript text was empty after parsing.")
            
        print("Transcript extraction successful.")

        # 3. AI Generation
        ai_result = generate_ai_content(transcript_text)
        new_ai_title = ai_result.get('ai_title', video_title)
        summary_text = ai_result.get('summary', 'Summary failed.')
        
        # 4. Audio Generation & Upload
        wp_audio_url = None
        audio_uuid = str(uuid.uuid4())[:8]
        local_audio_path = text_to_audio(summary_text, audio_uuid) 
        
        if local_audio_path and os.path.exists(local_audio_path):
            upload_result = upload_media(local_audio_path)
            if upload_result and 'url' in upload_result:
                wp_audio_url = upload_result['url']
                try: os.remove(local_audio_path)
                except: pass
        
        # 5. Construct Payload
        payload = {
            "title": video_title,
            "ai_title": new_ai_title,
            "magazine_name": "YouTube " + content_type.capitalize(),
            "description": summary_text,
            "image_url": thumbnail_url,
            "audio_url": wp_audio_url,
            "source_link": video_url,
            "published_at": publish_date,
            "content_type": content_type
        }

        # 6. Submit and Update
        if submit_to_wordpress(payload, callback_url):
            send_job_status_update(callback_url, job_id, "completed", 1)
        else:
            raise Exception("Failed to submit the final post to WordPress.")

    except Exception as e:
        print(f"FATAL ERROR processing video: {e}")
        send_job_status_update(callback_url, job_id, "failed", 0)

# --- API ENDPOINTS ---
@app.post("/process-video")
async def trigger_video_processing(
    video_url: str, 
    callback_url: str,
    job_id: str,
    content_type: str,
    background_tasks: BackgroundTasks
):
    background_tasks.add_task(process_video_job, video_url, callback_url, job_id, content_type)
    return {"message": "Video processing job has been started"}

@app.post("/process-feed")
async def trigger_feed_processing(
    feed_url: str, 
    callback_url: str,
    job_id: str,
    feed_name: str, 
    background_tasks: BackgroundTasks
):
    background_tasks.add_task(process_magazine_job, feed_url, callback_url, job_id, feed_name)
    return {"message": "Feed Job started"}


# --- BACKGROUND JOBS (RSS AUTOMATION) ---
def process_magazine_job(feed_url: str, callback_url: str, job_id: str, feed_name:str):
    print(f"\n========== JOB STARTED (ID: {job_id}) ==========")
    print(f"Source Feed: {feed_url}")
    print(f"Target Callback: {callback_url}")
    print(f"Magazine: {feed_name}")
    
    # 1. Fetch RSS & Filter
    articles = fetch_and_parse_rss(feed_url)
    
    success_count = 0 # Counter for successful posts

    if not articles:
        print("DEBUG: No new articles found.")
        # Report back to WordPress that the job is done with 0 posts
        send_job_status_update(callback_url, job_id, "completed", 0)
        return

    for article in articles:
        print(f"\nProcessing: {article['title']}...")
        
        # 2. AI Generation (Returns Dict: {'ai_title': '...', 'summary': '...'})
        ai_result = generate_ai_content(article['full_text'])
        
        new_ai_title = ai_result['ai_title']
        summary_text = ai_result['summary']
        
        print(f"Original Title: {article['title']}")
        print(f"New AI Title:   {new_ai_title}")

        # 3. Audio Generation (Uses the Summary)
        # Use a unique ID for each audio file to prevent overwrites
        audio_uuid = str(uuid.uuid4())[:8]
        local_audio_path = text_to_audio(summary_text, audio_uuid)
        
        # 4. Upload Audio to WordPress
        wp_audio_url = None
        if local_audio_path and os.path.exists(local_audio_path):
            upload_result = upload_media(local_audio_path)
            if upload_result and 'url' in upload_result:
                wp_audio_url = upload_result['url']
                # Cleanup local file
                try: os.remove(local_audio_path)
                except: pass
        
        # 5. Construct Payload
        payload = {
            "title": article['title'],       # ORIGINAL RSS Title
            "ai_title": new_ai_title,   
            "magazine_name": feed_name, # <-- NEW FIELD     # NEW AI Title (Added here)
            "description": summary_text,     # AI Summary
            "image_url": article['image'], 
            "audio_url": wp_audio_url,
            "source_link": article['link'],
            "published_at": str(article['published'])
        }

        # 6. Submit and Count Success
        if submit_to_wordpress(payload, callback_url):
            success_count += 1
        
    print(f"\n--- JOB FINISHED ---")
    print(f"Total posts successfully processed: {success_count}")

    # --- FINAL STEP: UPDATE JOB LOG IN WORDPRESS ---
    send_job_status_update(callback_url, job_id, "completed", success_count)

# --- API ENDPOINTS ---

@app.post("/process-feed") # <--- CHECK THIS LINE
async def trigger_feed_processing(
    feed_url: str, 
    callback_url: str,
    job_id: str,
    feed_name: str, # <-- NEW PARAMETER
    background_tasks: BackgroundTasks
):
    """
    Receives a Feed URL, a Callback URL, and a Job ID from WordPress.
    Starts a background task to process the feed.
    """
    # Pass all 3 arguments to the background function
    background_tasks.add_task(process_magazine_job, feed_url, callback_url, job_id, feed_name)
    
    return {
        "message": "Job started in background", 
        "job_id": job_id
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)