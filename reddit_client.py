"""
Playwright-based Reddit search and scraper client.

Does not require any official API credentials or OAuth2 app registration.
Uses a real headless browser context to bypass Cloudflare gates.
"""

import os
import requests
from datetime import datetime
from playwright.sync_api import Browser



def search_reddit(browser: Browser, query: str) -> list:
    """
    Search all of Reddit for a query, sorted by new.
    Returns a list of clean, absolute post URLs.
    """
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    page = context.new_page()

    url = f"https://www.reddit.com/search/?q={query}&sort=new&t=day"
    print(f"[search] Site-wide search for: '{query}'")

    post_links = set()
    for attempt in range(1, 4):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(5000)

            links = page.locator("a").all()

            for link in links:
                href = link.get_attribute("href")
                if href and "/comments/" in href:
                    if href.startswith("/"):
                        href = "https://www.reddit.com" + href
                    if "?" in href:
                        href = href.split("?")[0]
                    post_links.add(href)

            if len(post_links) > 0:
                break

            print(f"  Attempt {attempt}: No post links found, retrying...")
            page.wait_for_timeout(3000)
        except Exception as e:
            print(f"  Attempt {attempt} error: {e}")
            page.wait_for_timeout(3000)

    context.close()
    print(f"  Found {len(post_links)} unique post links.")
    return list(post_links)


def search_subreddit(browser: Browser, subreddit: str, query: str) -> list:
    """
    Search within a specific subreddit for a query, sorted by new.
    Returns a list of clean, absolute post URLs.
    """
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    page = context.new_page()

    url = f"https://www.reddit.com/r/{subreddit}/search/?q={query}&sort=new&t=day&restrict_sr=1"
    print(f"[search] r/{subreddit} for: '{query}'")

    post_links = set()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(4000)

        links = page.locator("a").all()
        for link in links:
            href = link.get_attribute("href")
            if href and "/comments/" in href:
                if href.startswith("/"):
                    href = "https://www.reddit.com" + href
                if "?" in href:
                    href = href.split("?")[0]
                post_links.add(href)
    except Exception as e:
        print(f"  Error searching r/{subreddit}: {e}")
    finally:
        context.close()

    if post_links:
        print(f"  Found {len(post_links)} post links in r/{subreddit}.")
    return list(post_links)



def scrape_post_details(browser: Browser, url: str) -> dict:
    """
    Navigate to a post page, scrape title, selftext, author, date, score,
    and all top-level comment threads.
    """
    context = browser.new_context(
        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    page = context.new_page()
    
    # Set default viewport
    page.set_viewport_size({"width": 1280, "height": 800})
    
    result = None
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=20000)
        # Give page 5 seconds to load dynamically
        page.wait_for_timeout(5000)
        
        # 1. Parse post ID and Subreddit from URL
        parts = url.split("/comments/")
        if len(parts) > 1:
            post_id = parts[1].split("/")[0]
            subreddit = url.split("/r/")[1].split("/comments/")[0]
        else:
            post_id = "unknown"
            subreddit = "unknown"
            
        # 2. Extract Post Title
        title_elem = page.locator("h1")
        title = title_elem.first.inner_text().strip() if title_elem.count() > 0 else ""
        
        # 3. Extract Post Body (Selftext)
        selftext_elem = page.locator("div[slot='text-body']")
        selftext = selftext_elem.first.inner_text().strip() if selftext_elem.count() > 0 else ""
        
        # 4. Extract Post Author
        author_elem = page.locator("shreddit-post")
        author = "unknown"
        if author_elem.count() > 0:
            author = author_elem.first.get_attribute("author") or "unknown"
        else:
            user_link = page.locator("a[href*='/user/']")
            if user_link.count() > 0:
                author = user_link.first.inner_text().replace("u/", "").strip()
                
        # 5. Extract Post Created Time
        # IMPORTANT: do NOT use page.locator("time") unscoped — that grabs the
        # first <time> tag anywhere on the page, which is frequently a
        # recommended/related post in the sidebar, not the actual post being
        # scraped. This was silently producing wrong dates and causing almost
        # every post to fail the "is this yesterday" filter.
        created_utc = None

        def _parse_iso(dt_str):
            if not dt_str:
                return None
            try:
                if dt_str.endswith("Z"):
                    dt_str = dt_str[:-1] + "+00:00"
                return datetime.fromisoformat(dt_str).replace(tzinfo=None)
            except Exception:
                return None

        # Preferred: shreddit-post carries its own created-timestamp attribute.
        if author_elem.count() > 0:
            created_utc = _parse_iso(author_elem.first.get_attribute("created-timestamp"))

        # Fallback: a <time> element scoped INSIDE shreddit-post only.
        if not created_utc and author_elem.count() > 0:
            post_time_elem = author_elem.first.locator("time")
            if post_time_elem.count() > 0:
                created_utc = _parse_iso(post_time_elem.first.get_attribute("datetime"))

        # Last resort fallback: page-wide <time>, only if nothing else worked.
        if not created_utc:
            time_elem = page.locator("time")
            if time_elem.count() > 0:
                created_utc = _parse_iso(time_elem.first.get_attribute("datetime"))

        if not created_utc:
            print(f"  Warning: could not extract post timestamp for {url}, defaulting to now().")
            created_utc = datetime.now()
            
        # 6. Extract Post Score
        score_attr = None
        if author_elem.count() > 0:
            score_attr = author_elem.first.get_attribute("score")
        score = int(score_attr) if score_attr and score_attr.isdigit() else 0
        
        # 7. Extract Comments
        comments_list = []
        # Find both <shreddit-comment> tags and fallback comment divs
        shreddit_comments = page.locator("shreddit-comment").all()
        for comment in shreddit_comments:
            c_author = comment.get_attribute("author") or "[deleted]"
            c_score = comment.get_attribute("score") or "0"
            c_id = comment.get_attribute("thingid") or comment.get_attribute("id")
            
            body_elem = comment.locator("div[slot='comment']")
            c_body = body_elem.first.inner_text().strip() if body_elem.count() > 0 else ""
            if not c_body:
                p_elems = comment.locator("p")
                if p_elems.count() > 0:
                    c_body = "\n".join([p.inner_text().strip() for p in p_elems.all()])
            
            # Skip empty or deleted comments
            if not c_body or c_author == "[deleted]":
                continue
                
            c_time_elem = comment.locator("time")
            c_created_utc = None
            if c_time_elem.count() > 0:
                c_dt_str = c_time_elem.first.get_attribute("datetime")
                if c_dt_str:
                    try:
                        if c_dt_str.endswith("Z"):
                            c_dt_str = c_dt_str[:-1] + "+00:00"
                        c_created_utc = datetime.fromisoformat(c_dt_str).replace(tzinfo=None)
                    except Exception:
                        pass
            if not c_created_utc:
                c_created_utc = datetime.now()
                
            comments_list.append({
                "comment_id": c_id or "unknown",
                "author": c_author,
                "body": c_body,
                "score": int(c_score) if c_score.isdigit() or (c_score.startswith("-") and c_score[1:].isdigit()) else 0,
                "created_utc": c_created_utc
            })
            
        result = {
            "post_id": post_id,
            "subreddit": subreddit,
            "title": title,
            "selftext": selftext,
            "url": url,
            "permalink": url,
            "author": author,
            "created_utc": created_utc,
            "score": score,
            "num_comments": len(comments_list),
            "comments": comments_list
        }
    except Exception as e:
        print(f"Error scraping post {url}: {e}")
    finally:
        context.close()
        
    return result


def post_to_google_sheet(category: str, posts_data):
    """Send the post(s) and comments to the Google Sheets Apps Script API."""
    url = os.getenv("APPS_SCRIPT_URL")
    if not url or "your_new_web_app_id" in url:
        print("Warning: APPS_SCRIPT_URL is not configured in your .env file. Skipping Sheets post.")
        return
        
    if isinstance(posts_data, dict):
        posts = [posts_data]
    else:
        posts = posts_data

    rows = []
    
    def clean_text(text):
        if not text:
            return ""
        # Replace newlines and carriage returns with spaces for clean spreadsheet rows
        return " ".join(text.replace("\r", " ").replace("\n", " ").split())

    for post_dict in posts:
        # Separate title and description with ' ||| ' for distinct parsing and styling in Apps Script
        post_title_clean = clean_text(post_dict["title"])
        post_body_clean = clean_text(post_dict["selftext"])
        combined_body = post_title_clean + " ||| " + post_body_clean if post_body_clean else post_title_clean
        post_time = post_dict["created_utc"].isoformat() if isinstance(post_dict["created_utc"], datetime) else str(post_dict["created_utc"])
        rows.append([
            "Post",
            post_dict["post_id"],
            "",
            "",
            post_dict["author"],
            combined_body,
            post_time,
            post_dict.get("sentiment", "Neutral"),
            post_dict["url"],
            post_dict["subreddit"]
        ])
        
        # 2. Format Comments Rows (10 columns matching Apps Script headers)
        for comment in post_dict.get("comments", []):
            comment_time = comment["created_utc"].isoformat() if isinstance(comment["created_utc"], datetime) else str(comment["created_utc"])
            rows.append([
                "Comment",
                comment["comment_id"],
                post_dict["post_id"],
                clean_text(post_dict["title"]),
                comment["author"],
                clean_text(comment["body"]),
                comment_time,
                comment.get("sentiment", "Neutral"),
                post_dict["url"],
                post_dict["subreddit"]
            ])
        
    payload = {
        "action": "append_data",
        "category": category,
        "rows": rows
    }
    
    try:
        print(f"Posting {len(rows)} rows to Google Sheet (tab: {category}_data)...")
        resp = requests.post(url, json=payload, timeout=30)
        result = resp.json()
        if result.get("status") == "success":
            print("SUCCESS: Google Sheet updated and email sent.")
        else:
            print(f"FAILED: Google Sheet Apps Script returned: {result.get('message')}")
    except Exception as e:
        print(f"Error posting to Google Sheets Web App: {e}")


def fetch_data_from_google_sheet(category: str, days: int) -> tuple:
    """Fetch posts and comments for the category and days window from Google Sheets."""
    url = os.getenv("APPS_SCRIPT_URL")
    if not url or "your_new_web_app_id" in url:
        print("Warning: APPS_SCRIPT_URL is not configured in your .env. Returning empty list.")
        return [], []
        
    payload = {
        "action": "fetch_data",
        "category": category,
        "days": days
    }
    
    try:
        resp = requests.post(url, json=payload, timeout=30)
        result = resp.json()
        if result.get("status") == "success":
            posts = result.get("posts", [])
            comments = result.get("comments", [])
            return posts, comments
        else:
            print(f"FAILED: Fetching data from Google Sheets returned: {result.get('message')}")
            return [], []
    except Exception as e:
        print(f"Error fetching from Google Sheets Web App: {e}")
        return [], []


def sheet_post_exists(category: str, post_id: str) -> bool:
    """Check if a post already exists in Google Sheets by searching the tab."""
    posts, _ = fetch_data_from_google_sheet(category, days=90)
    return any(p["post_id"] == post_id for p in posts)


def fetch_all_existing_post_ids(categories: list) -> set:
    """Fetch all post IDs from all category sheets for deduplication.
    Call once at scraper startup to avoid repeated API calls."""
    seen = set()
    for cat in categories:
        try:
            posts, _ = fetch_data_from_google_sheet(cat, days=90)
            for p in posts:
                pid = p.get("post_id")
                if pid:
                    seen.add(pid)
        except Exception as e:
            print(f"  Warning: could not fetch existing IDs for {cat}: {e}")
    print(f"[dedup] Loaded {len(seen)} existing post IDs from sheets.")
    return seen

