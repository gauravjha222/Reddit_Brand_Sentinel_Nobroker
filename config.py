
import os
from dotenv import load_dotenv

load_dotenv()


# Cities used to build city+service search query combinations
CITIES = [
    "Bangalore", "Bengaluru", "Mumbai", "Pune", "Delhi", "Gurgaon", "Gurugram",
    "Noida", "Hyderabad", "Chennai",
]

# City-specific subreddits to search (subreddit-restricted pass).
# Site-wide search is run separately in the scraper with "nobroker" forced
# into the query text, so we don't need city subs to be exhaustive here.
SUBREDDITS = [
    "india", "bangalore", "bengaluru", "mumbai", "pune", "delhi", "gurgaon",
    "noida", "hyderabad", "chennai", "IndianRealEstate", "developersIndia",
    "GatedCommunitiesIndia", "bangalorerentals", "PuneClassifieds",
    "bangloreflatsflatmate", "ChennaiRentalStays", "indianrealestate",
    "Nobrokersupport", "nobroker",
]


CATEGORIES = {
    "interior": {
        "display_name": "Interior Design",
        "keywords": [
            "interior design", "interior decor", "interior decorator",
            "home interior", "modular kitchen", "false ceiling",
            "wardrobe design", "home renovation", "civil work", "woodwork",
        ],
        "search_phrases": [
            "interior design review", "interior decor experience",
            "modular kitchen cost", "home interior design",
        ],
        "reference_sentence": (
            "Interior design, home decor, modular kitchen, false ceiling, "
            "wardrobe, or home renovation and civil work service."
        ),
    },
    "packers_movers": {
        "display_name": "Packers & Movers",
        "keywords": [
            "packers and movers", "packers & movers", "movers and packers",
            "shifting service", "relocation service", "house shifting",
            "home shifting", "moving company", "packing and moving",
        ],
        "search_phrases": [
            "packers and movers review", "packers movers experience",
            "house shifting service", "relocation service cost",
        ],
        "reference_sentence": (
            "Packers and movers service for house shifting, relocation, "
            "or moving household items from one home to another."
        ),
    },
    "painting": {
        "display_name": "Painting",
        "keywords": [
            "home painting", "painting service", "house painter",
            "wall painting", "painting contractor", "painting cost",
            "waterproofing", "exterior painting", "interior painting",
        ],
        "search_phrases": [
            "home painting service review", "house painter experience",
            "painting service cost", "wall painting contractor",
        ],
        "reference_sentence": (
            "Home or house painting service, including wall painting, "
            "exterior painting, or a painting contractor."
        ),
    },
    "cleaning": {
        "display_name": "Home Cleaning",
        "keywords": [
            "home cleaning", "deep cleaning", "sofa cleaning",
            "house cleaning service", "cleaning service", "pest control",
            "bathroom cleaning", "kitchen cleaning",
        ],
        "search_phrases": [
            "home cleaning service review", "deep cleaning experience",
            "house cleaning service cost", "sofa cleaning service",
        ],
        "reference_sentence": (
            "Home or house deep cleaning service, sofa cleaning, bathroom "
            "or kitchen cleaning, or professional cleaning service."
        ),
    },
    "rent": {
        "display_name": "Rent",
        "keywords": [
            "flat for rent", "rent a flat", "rental agreement",
            "looking for rent", "pg for rent", "rent apartment",
            "tenant", "rental flat", "house for rent",
        ],
        "search_phrases": [
            "flat for rent nobroker review", "renting flat experience",
            "rental agreement nobroker", "house for rent experience",
        ],
        "reference_sentence": (
            "Renting a flat, apartment, PG, or house as a tenant, or "
            "signing a rental agreement without a broker."
        ),
    },
    "buy": {
        "display_name": "Buy / Purchase Property",
        "keywords": [
            "buy a flat", "buy property", "purchase property",
            "flat for sale", "buying a house", "property purchase",
            "home loan", "first home", "buying flat",
        ],
        "search_phrases": [
            "buying flat nobroker review", "property purchase experience",
            "flat for sale nobroker", "buying a house experience",
        ],
        "reference_sentence": (
            "Buying or purchasing a flat, house, or property, including "
            "flats for sale and first-time home buying."
        ),
    },
}

# NoBroker hard-gate regex (catches nobroker / no broker / no-broker etc.)
NOBROKER_REGEX_PATTERN = r"no[\s\-]?broker"

# Classifier thresholds
# Minimum combined confidence (0-1) required to accept a category assignment.
# Anything below this is discarded rather than force-assigned.
MIN_CONFIDENCE_THRESHOLD = 0.45

# Minimum gap required between the best-scoring category and the
# second-best. If the top two categories are within this margin of each
# other, the post is ambiguous and is discarded instead of guessed at.
MIN_CONFIDENCE_MARGIN = 0.06

# Embedding model (fine-tune later on your own data the same way you did
# for the SEO clustering pipeline, if you want even tighter accuracy).
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"

# Scraping pacing / safety

MIN_DELAY_SECONDS = 3
MAX_DELAY_SECONDS = 7
MAX_PAGES_PER_QUERY = 5
REQUEST_TIMEOUT = 15
MAX_RETRIES = 4

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 "
    "Firefox/125.0",
]

