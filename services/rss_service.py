import feedparser
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import time

def fetch_and_parse_rss(feed_url):
    print(f"DEBUG: Fetching RSS feed from {feed_url}...")
    
    # 1. Setup Headers to look like a real browser (prevents 403 Forbidden errors)
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }
    
    try:
        # 2. Fetch the Raw RSS XML
        response = requests.get(feed_url, headers=headers, timeout=10)
        response.raise_for_status() # Raise error if network fails
        
        # 3. Parse XML with Feedparser
        feed = feedparser.parse(response.content)
        
        articles = []
        
        # 4. Set Time Filter (Last 24 hours to ensure we catch the articles in your feed)
        time_threshold = datetime.now() - timedelta(hours=24)
        print(f"DEBUG: Filtering articles published after {time_threshold}")

        for entry in feed.entries:
            try:
                # 5. Parse Published Date
                if hasattr(entry, 'published_parsed') and entry.published_parsed:
                    published_time = datetime.fromtimestamp(time.mktime(entry.published_parsed))
                else:
                    published_time = datetime.now()

                # 6. Check if article is new enough
                if published_time > time_threshold:
                    print(f"DEBUG: Processing: {entry.title}")
                    
                    # 7. Extract Image (Specific logic for The Hacker News enclosures)
                    image_url = None
                    if hasattr(entry, 'enclosures'):
                        for enclosure in entry.enclosures:
                            # Check if the enclosure is an image
                            if 'type' in enclosure and 'image' in enclosure.type:
                                image_url = enclosure.href
                                break
                    
                    # 8. Scrape the ACTUAL Full Text from the website
                    # (The RSS description is usually too short for good AI summaries)
                    full_text = scrape_full_text(entry.link)
                    
                    if full_text:
                        articles.append({
                            "title": entry.title,
                            "link": entry.link,
                            "published": published_time,
                            "image": image_url, # The image URL found in XML
                            "full_text": full_text
                        })
                else:
                    # Article is too old, skip it
                    pass

            except Exception as e:
                print(f"ERROR processing individual entry: {e}")
                continue
                
        print(f"DEBUG: Total valid articles found: {len(articles)}")
        return articles

    except Exception as e:
        print(f"CRITICAL ERROR fetching feed: {e}")
        return []

def scrape_full_text(url):
    """
    Visits the article URL and extracts the main text body.
    """
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # LOGIC: Attempt to find the main content container
        # 'The Hacker News' usually uses <div id="articlebody">
        content_div = soup.find('div', {'id': 'articlebody'}) 
        
        # Fallback: If specific ID not found, just grab all paragraphs
        if content_div:
            paragraphs = content_div.find_all('p')
        else:
            paragraphs = soup.find_all('p')
            
        # Combine paragraphs into one string
        article_content = " ".join([p.get_text() for p in paragraphs])
        
        # Cleaning: Strip extra whitespace and limit length for AI
        clean_text = article_content.strip()
        
        return clean_text[:6000] # Limit to 6000 chars to fit Gemini Context Window
        
    except Exception as e:
        print(f"ERROR scraping full text from {url}: {e}")
        return ""