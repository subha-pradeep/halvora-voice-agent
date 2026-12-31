"""Aria's knowledge base: finds the hotel facts that answer a question.

The facts are cut into short chunks and ranked with BM25, which scores a chunk
by how many of the question's words it has, and counts rare words for more.
"""

import re
from dataclasses import dataclass
from datetime import date

from rank_bm25 import BM25Okapi

from app.data import hotel_data as data

DEFAULT_LIMIT = 4
MAX_QUERY_LENGTH = 200

# Leave out results that score far below the best one
MIN_SHARE_OF_BEST = 0.4


@dataclass(frozen=True)
class Chunk:
    title: str
    text: str
    source: str  # the part of the website it comes from
    path: str


# --- Cutting the facts into chunks ------------------------------------------


def month_day(value: str) -> str:
    """'12-20' -> '20 December'"""
    # Any leap year works here, so that 29 February is allowed
    day = date.fromisoformat(f"2028-{value}")
    return f"{day.day} {day:%B}"


def hotel_chunks(hotel: dict) -> list[Chunk]:
    name, city = hotel["name"], hotel["city"]
    source, path = f"{name}, {city}", f"/hotels/{hotel['id']}"

    facts = [
        (f"{name} in {city}", hotel["description"]),
        (f"Amenities at {name}, {city}", f"{'. '.join(hotel['amenities'])}."),
    ]
    for place in hotel["dining"]:
        facts.append(
            (
                f"{place['name']}, restaurant at {name}, {city}",
                f"{place['cuisine']}. Open {place['hours']}. {place['description']}",
            )
        )
    for room in hotel["rooms"]:
        facts.append(
            (
                f"{room['name']} at {name}, {city}",
                f"{room['description']} For up to {room['max_guests']} guests. "
                f"The regular price is ₹{room['base_price']:,} a night before GST.",
            )
        )
    return [Chunk(title, text, source, path) for title, text in facts]


def season_chunk(season: dict) -> Chunk:
    change = int((season["multiplier"] - 1) * 100)
    direction = "higher" if change > 0 else "lower"
    return Chunk(
        f"{season['name']} season",
        f"{season['description']} From {month_day(season['start'])} to "
        f"{month_day(season['end'])}, room prices are {abs(change)}% {direction}.",
        "Prices",
        "/pricing",
    )


def package_chunk(package: dict, hotel: dict) -> Chunk:
    return Chunk(
        f"{package['name']} package at {hotel['name']}, {hotel['city']}",
        f"{'. '.join(package['includes'])}. ₹{package['price']:,} for the stay, added to a "
        f"room booking of at least {package['min_nights']} nights.",
        "Packages",
        "/#packages",
    )


def guide_chunks(guide: dict) -> list[Chunk]:
    city = guide["city"]
    places = " ".join(f"{place['name']}: {place['note']}" for place in guide["places"])
    facts = [
        (f"Things to see in {city}", f"{guide['intro']} {places}"),
        (f"Best time to visit {city}", guide["best_time"]),
        (f"Getting to {city}", guide["getting_there"]),
    ]
    return [Chunk(title, text, "Local guide", f"/guide#{guide['hotel']}") for title, text in facts]


def build_chunks() -> list[Chunk]:
    hotels = {hotel["id"]: hotel for hotel in data.HOTELS}
    company, loyalty = data.COMPANY, data.LOYALTY

    chunks = [Chunk(f["question"], f["answer"], "Questions", "/faq") for f in data.FAQS]
    chunks += [Chunk(p["title"], p["text"], "House rules", "/faq") for p in data.POLICIES]
    for hotel in data.HOTELS:
        chunks += hotel_chunks(hotel)
    chunks += [season_chunk(season) for season in data.SEASONS]
    chunks += [package_chunk(p, hotels[p["hotel"]]) for p in data.PACKAGES]
    for guide in data.GUIDE:
        chunks += guide_chunks(guide)

    about = f"{' '.join(company['about'])} {company['disclaimer']} Write to {company['email']}."
    chunks.append(Chunk(f"About {company['name']}", about, "About", "/about"))
    chunks.append(
        Chunk(f"{loyalty['name']} loyalty programme", loyalty["summary"], "About", "/about")
    )
    for tier in loyalty["tiers"]:
        text = f"{tier['nights']}. {'. '.join(tier['benefits'])}."
        chunks.append(Chunk(f"{tier['name']} tier of {loyalty['name']}", text, "About", "/about"))
    return chunks


# --- Turning text into words ------------------------------------------------

STOP_WORDS = frozenset(
    """a about all am an and any are as at be by can could do does for from get
    give have how i if in is it its me my of on or our please so some tell
    than that the their them there these they this to us want was we what when
    where which who will with would you your""".split()
)

# Words guests use, and the word the hotel facts use for the same thing
SAME_MEANING = {
    "cancellation": "cancel",
    "cancellations": "cancel",
    "cancelled": "cancel",
    "cancelling": "cancel",
    "canceling": "cancel",
    "refund": "cancel",
    "refundable": "cancel",
    "cat": "pet",
    "cats": "pet",
    "dog": "pet",
    "dogs": "pet",
    "puppy": "pet",
    "baby": "children",
    "child": "children",
    "kid": "children",
    "kids": "children",
    "toddler": "children",
    "internet": "wifi",
    "gym": "fitness",
    "workout": "fitness",
    "swim": "pool",
    "swimming": "pool",
    "tax": "gst",
    "taxes": "gst",
    "veg": "vegetarian",
    "food": "restaurant",
    "eat": "restaurant",
    "dinner": "restaurant",
    "lunch": "restaurant",
    "dining": "restaurant",
    "massage": "spa",
    "ayurveda": "ayurvedic",
    "car": "parking",
    "membership": "loyalty",
    "rewards": "loyalty",
    "points": "loyalty",
    "aadhar": "aadhaar",
    "cost": "price",
    "costs": "price",
    "rate": "price",
    "rates": "price",
    "rain": "monsoon",
    "rainy": "monsoon",
    "smoke": "smoking",
    "airport": "fly",
    "reach": "getting",
    "sightseeing": "see",
}


def stem(word: str) -> str:
    """Drops common endings, so that 'rooms' finds 'room'."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def words_in(text: str) -> list[str]:
    text = text.lower().replace("wi-fi", "wifi").replace("’", "'")
    text = re.sub(r"(?<=\d),(?=\d)", "", text)  # 7,500 -> 7500
    words = re.findall(r"[^\W_]+", text)
    return [stem(SAME_MEANING.get(word, word)) for word in words if word not in STOP_WORDS]


# --- Searching --------------------------------------------------------------

CHUNKS = build_chunks()
INDEX = BM25Okapi([words_in(f"{chunk.title} {chunk.text}") for chunk in CHUNKS])


def search(query: str, limit: int = DEFAULT_LIMIT) -> list[Chunk]:
    """The best chunks for a question, best first. Empty if nothing matches."""
    scores = INDEX.get_scores(words_in(query))
    best = scores.max()
    if best <= 0:
        return []
    ranked = sorted(range(len(CHUNKS)), key=lambda n: scores[n], reverse=True)
    return [CHUNKS[n] for n in ranked[:limit] if scores[n] >= best * MIN_SHARE_OF_BEST]
