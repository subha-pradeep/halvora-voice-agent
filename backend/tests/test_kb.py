import pytest

from app import kb
from app.data import hotel_data
from app.tools import run_tool


def titles(question):
    return [chunk.title for chunk in kb.search(question)]


@pytest.mark.parametrize(
    ("question", "title"),
    [
        ("What's the refund policy?", "Can I cancel a Flexible booking for free?"),
        ("How much does it cost to cancel a Saver booking?", "What does it cost to cancel a Saver booking?"),
        ("Are pets allowed in Mumbai?", "Pets"),
        ("Do kids stay for free?", "Do children stay free?"),
        ("Is aadhaar ok?", "Identity documents"),
        ("How much tax will I pay?", "How much is GST on a room?"),
        ("Can I use UPI?", "How do I pay?"),
        ("Is there a gym in Mumbai?", "Amenities at Halvora Harbour, Mumbai"),
        ("Do you have wi-fi?", "Amenities at Halvora Palm Bay, Goa"),
        ("Which hotel has a swimming pool?", "Which hotels have a pool?"),
        ("Where can I eat in Udaipur?", "Jharokha, restaurant at Halvora Lakehouse, Udaipur"),
        ("honeymoon", "Lakeside Honeymoon package at Halvora Lakehouse, Udaipur"),
        ("What do Sandalwood members get?", "Sandalwood tier of Halvora Circle"),
        ("Is it cheaper in the rainy season?", "Monsoon season"),
        ("Price of the heritage suite", "Heritage Suite at Halvora Lakehouse, Udaipur"),
        ("Nearest airport to Udaipur", "Getting to Udaipur"),
        ("Is this a real hotel?", "About Halvora Hotels & Retreats"),
    ],
)
def test_a_guests_question_finds_the_right_fact(question, title):
    assert title in titles(question)


@pytest.mark.parametrize("faq", hotel_data.FAQS, ids=lambda faq: faq["question"])
def test_every_faq_can_be_found(faq):
    assert faq["question"] in titles(faq["question"])


@pytest.mark.parametrize("query", ["", "   ", "!!!", "the", "नमस्ते", "capital of France"])
def test_no_match_gives_no_results(query):
    assert kb.search(query) == []


def test_weak_matches_are_left_out():
    # The Munnar guide says "Bring a jumper", which has nothing to do with dogs
    assert titles("Can I bring my dog?") == ["Can I bring my dog?", "Pets"]


def test_results_are_limited_and_best_first():
    assert len(kb.search("room in Goa")) == 4
    assert kb.search("room in Goa", limit=2) == kb.search("room in Goa")[:2]


def test_chunks_follow_the_hotel_data():
    chunks = {chunk.title: chunk for chunk in kb.CHUNKS}

    assert len(chunks) == len(kb.CHUNKS)
    assert "From 20 December to 5 January, room prices are 25% higher" in chunks["Peak season"].text
    assert "From 15 June to 15 September, room prices are 15% lower" in chunks["Monsoon season"].text
    room = chunks["Harbour Room at Halvora Harbour, Mumbai"]
    assert "₹8,000 a night before GST" in room.text
    assert room.path == "/hotels/mumbai"


async def test_search_tool_returns_short_results(session):
    result = await run_tool("search_hotel_info", {"query": "Can I bring my dog?"}, session)

    assert result["results"][0]["title"] == "Can I bring my dog?"
    assert result["results"][0].keys() == {"title", "text"}


async def test_search_tool_tells_aria_not_to_guess(session):
    result = await run_tool("search_hotel_info", {"query": "helicopter"}, session)

    assert result["results"] == []
    assert "Don't guess" in result["next"]


@pytest.mark.parametrize("arguments", [{}, {"query": " "}, {"query": "x" * 201}])
async def test_search_tool_checks_its_input(session, arguments):
    assert "query" in (await run_tool("search_hotel_info", arguments, session))["error"]
