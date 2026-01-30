import google.generativeai as genai
import os
import json
from dotenv import load_dotenv

load_dotenv()

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

def generate_ai_content(article_text):
    """
    Generates a New Title and a 100-word Summary in JSON format.
    Used for both Manual and RSS flows.
    """
    model = genai.GenerativeModel('gemini-2.5-pro')
    
    prompt = f"""
    You are a cybersecurity news editor.
    Analyze the text below and generate a JSON object with exactly these two keys:
    1. "new_title": A catchy, professional headline (max 10 words).
    2. "summary": A 100-word executive summary.

    Output STRICT JSON only. No markdown.

    Article Text: 
    {article_text[:6000]}
    """
    
    try:
        response = model.generate_content(prompt)
        raw_text = response.text.strip()
        
        # Cleanup Markdown
        clean_text = raw_text.replace('```json', '').replace('```', '').strip()
        
        data = json.loads(clean_text)
        
        # Robust check for keys
        title = data.get("new_title") or data.get("title") or "Cybersecurity Update"
        summary = data.get("summary") or "Summary generation failed."
        
        return {
            "ai_title": title,
            "summary": summary
        }
        
    except Exception as e:
        print(f"AI Error: {e}")
        return {
            "ai_title": "AI Title Generation Failed",
            "summary": f"Error: {str(e)}"
        }