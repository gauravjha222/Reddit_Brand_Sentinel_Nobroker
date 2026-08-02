
import random
import time
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright

import reddit_client
from classifier import classify, has_nobroker_mention
from config import CATEGORIES, SUBREDDITS, MIN_DELAY_SECONDS, MAX_DELAY_SECONDS


_sentiment_analyzer = None


def _get_sentiment_analyzer():
    global _sentiment_analyzer
    if _sentiment_analyzer is None:
        print("[init] Loading sentiment analysis model...")
        from transformers import pipeline
        _sentiment_analyzer = pipeline("sentiment-analysis", model="gaurav458jha/reddit-sentiment-roberta")
    return _sentiment_analyzer


def _analyze_sentiment(text: str) -> tuple:
    if not text:
        return "Neutral", 1.0
    try:
        analyzer = _get_sentiment_analyzer()
        res = analyzer(text[:2000])[0]
        return res["label"], round(float(res["score"]), 4)
    except Exception as e:
        print(f"[sentiment] Error: {e}")
        return "Neutral", 1.0


def _log(msg: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}")


STATS = {
    "unique_urls": 0,
    "scanned": 0,
    "gate_failed": 0,
    "no_confident_category": 0,
    "duplicate": 0,
    "date_filtered": 0,
    "scrape_failed": 0,
    "inserted_posts": 0,
    "inserted_comments": 0,
}


def run_scraper():
    _log("=========================================")
    _log("Starting Daily Reddit Scraper for NoBroker")
    _log("=========================================")

    yesterday_ist = (datetime.now() + timedelta(hours=5, minutes=30) - timedelta(days=1)).date()
    _log(f"Target date (IST): {yesterday_ist}")

    # --- Phase 1: Load existing post IDs for deduplication ---
    _log("Loading existing post IDs from Google Sheets...")
    existing_ids = reddit_client.fetch_all_existing_post_ids(list(CATEGORIES.keys()))

    # Initialize container to accumulate scraped data by category for batch posting
    category_scraped_data = {}

    # --- Phase 2: Collect post URLs from multiple searches ---
    all_links = set()

    with sync_playwright() as p:
        _log("Launching Chromium (headless)...")
        browser = p.chromium.launch(headless=True)

        # 2a. Site-wide search for "nobroker"
        site_wide_links = reddit_client.search_reddit(browser, "nobroker")
        all_links.update(site_wide_links)

        # 2b. Per-subreddit search
        for sub in SUBREDDITS:
            delay = random.uniform(MIN_DELAY_SECONDS, MAX_DELAY_SECONDS)
            time.sleep(delay)
            sub_links = reddit_client.search_subreddit(browser, sub, "nobroker")
            all_links.update(sub_links)

        STATS["unique_urls"] = len(all_links)
        _log(f"Collected {len(all_links)} unique post URLs across all searches.")

        # --- Phase 3: Process each post ---
        links = list(all_links)
        for idx, link in enumerate(links):
            STATS["scanned"] += 1
            _log(f"[{idx+1}/{len(links)}] Processing: {link}")

            # Extract post ID from URL
            parts = link.split("/comments/")
            post_id = parts[1].split("/")[0] if len(parts) > 1 else "unknown"

            # Dedup check against existing sheet data
            if post_id in existing_ids:
                STATS["duplicate"] += 1
                _log(f"  -> Skip: Already exists in sheets (post_id={post_id})")
                continue

            # Rate limit between post scrapes
            time.sleep(random.uniform(2, 4))

            # Scrape post details
            post_data = reddit_client.scrape_post_details(browser, link)
            if not post_data or not post_data["title"]:
                STATS["scrape_failed"] += 1
                _log("  -> Skip: Failed to load post details.")
                continue

            # Date filter: only yesterday's posts in IST
            post_created_ist = post_data["created_utc"] + timedelta(hours=5, minutes=30)
            post_date_ist = post_created_ist.date()

            if post_date_ist != yesterday_ist:
                STATS["date_filtered"] += 1
                _log(f"  -> Skip: Created {post_date_ist} IST, need {yesterday_ist}")
                continue

            # NoBroker gate check on title + body
            full_text = f"{post_data['title']} {post_data['selftext']}"
            if not has_nobroker_mention(full_text):
                STATS["gate_failed"] += 1
                _log("  -> Skip: Does not mention 'NoBroker'.")
                continue

            # Classify into a service category
            result = classify(post_data["title"], post_data["selftext"])
            if result is None:
                STATS["no_confident_category"] += 1
                _log("  -> Skip: Fails confidence thresholds / ambiguous.")
                continue

            # Sentiment analysis on post
            s_label, s_score = _analyze_sentiment(full_text)

            # Sentiment analysis on comments
            comments_list = []
            for comment in post_data.get("comments", []):
                c_label, c_score = _analyze_sentiment(comment["body"])
                comments_list.append({
                    "comment_id": comment["comment_id"],
                    "author": comment["author"],
                    "body": comment["body"],
                    "score": comment["score"],
                    "created_utc": comment["created_utc"],
                    "sentiment": c_label,
                    "sentiment_score": c_score,
                })

            post_dict = {
                "post_id": post_data["post_id"],
                "subreddit": post_data["subreddit"],
                "title": post_data["title"],
                "selftext": post_data["selftext"],
                "url": post_data["url"],
                "permalink": post_data["permalink"],
                "author": post_data["author"],
                "created_utc": post_data["created_utc"],
                "score": post_data["score"],
                "num_comments": post_data["num_comments"],
                "search_source": "playwright_search",
                "sentiment": s_label,
                "sentiment_score": s_score,
                "comments": comments_list,
            }

            # Queue for batch posting at the end
            if result["category"] not in category_scraped_data:
                category_scraped_data[result["category"]] = []
            category_scraped_data[result["category"]].append(post_dict)

            existing_ids.add(post_id)
            STATS["inserted_posts"] += 1
            STATS["inserted_comments"] += len(comments_list)
            _log(
                f"  + Queued for [{result['category'].upper()}] "
                f"(conf={result['confidence']}, method={result['match_method']}): "
                f"{post_data['title'][:60]}..."
            )

        _log("Closing browser...")
        browser.close()

    # --- Phase 4: Post accumulated data in batches ---
    if category_scraped_data:
        _log("")
        _log("=========================================")
        _log("Posting all accumulated data in batches...")
        _log("=========================================")
        for category, posts_list in category_scraped_data.items():
            _log(f"Posting batch of {len(posts_list)} posts to [{category.upper()}]...")
            reddit_client.post_to_google_sheet(category, posts_list)
        _log("All batches posted successfully.")
        _log("=========================================")

    _log("")
    _log("================ Run Summary ================")
    for key, value in STATS.items():
        _log(f"  {key}: {value}")
    _log("=============================================")


if __name__ == "__main__":
    run_scraper()
