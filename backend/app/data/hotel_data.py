"""Every fact about Halvora, a fictional hotel group.

The website, the knowledge base and the booking tools all read from here,
so they can never disagree. Money is in whole rupees.
"""

from decimal import Decimal

# --- Prices and tax ---------------------------------------------------------

CURRENCY = "INR"

# GST depends on the price of the room for that night
GST_THRESHOLD = 7500
GST_PERCENT_UP_TO_THRESHOLD = 5
GST_PERCENT_ABOVE_THRESHOLD = 18

FLEXIBLE_FREE_CANCEL_HOURS = 48
SAVER_DISCOUNT_PERCENT = 15
SAVER_HALF_FEE_DAYS = 7
SAVER_EARLY_FEE_PERCENT = 50
SAVER_LATE_FEE_PERCENT = 100

RATE_PLANS = [
    {
        "id": "flexible",
        "name": "Flexible",
        "discount_percent": 0,
        "summary": "Full price, with room to change your mind.",
        "cancellation": (
            f"Free until {FLEXIBLE_FREE_CANCEL_HOURS} hours before check-in. "
            "After that, the fee is the price of the first night with GST."
        ),
    },
    {
        "id": "saver",
        "name": "Saver",
        "discount_percent": SAVER_DISCOUNT_PERCENT,
        "summary": f"{SAVER_DISCOUNT_PERCENT}% off every night, for settled plans.",
        "cancellation": (
            f"The fee is {SAVER_EARLY_FEE_PERCENT}% of the total until "
            f"{SAVER_HALF_FEE_DAYS} days before check-in, "
            f"and {SAVER_LATE_FEE_PERCENT}% after that."
        ),
    },
]

# Dates are month-day, repeat every year, and include both ends.
# A night that is in no season uses the regular price.
REGULAR_MULTIPLIER = Decimal("1.00")
SEASONS = [
    {
        "id": "peak",
        "name": "Peak",
        "start": "12-20",
        "end": "01-05",
        "multiplier": Decimal("1.25"),
        "description": "Christmas and New Year, when every hotel is busiest.",
    },
    {
        "id": "monsoon",
        "name": "Monsoon",
        "start": "06-15",
        "end": "09-15",
        "multiplier": Decimal("0.85"),
        "description": "Green hills, full lakes and quieter hotels.",
    },
]

# One night in a room at 8,000 rupees outside the seasons, shown on the site
PRICE_EXAMPLE = {
    "base_price": 8000,
    "plans": [
        {"plan": "Flexible", "price": 8000, "gst_percent": 18, "gst": 1440, "total": 9440},
        {"plan": "Saver", "price": 6800, "gst_percent": 5, "gst": 340, "total": 7140},
    ],
}

# --- Hotels -----------------------------------------------------------------

CHECK_IN_TIME = "14:00"
CHECK_OUT_TIME = "11:00"

HOTELS = [
    {
        "id": "goa",
        "name": "Halvora Palm Bay",
        "city": "Goa",
        "state": "Goa",
        "tagline": "Coconut shade, a long beach, and nowhere to be.",
        "description": (
            "A low, white-walled house in South Goa, set among coconut palms a "
            "short walk from the sand. Mornings start with the tide and "
            "afternoons belong to the verandah."
        ),
        "amenities": [
            "Outdoor pool",
            "Beach path, five minutes on foot",
            "Bicycles to borrow",
            "Yoga deck, daily class at 7 am",
            "Children's play garden",
            "Free Wi-Fi",
            "Free parking",
        ],
        "dining": [
            {
                "name": "Tamarind Verandah",
                "cuisine": "Goan and coastal",
                "hours": "7:30 am to 10:30 pm",
                "description": "Fish curry rice, prawn balchao and vegetable xacuti under the tamarind tree.",
            },
            {
                "name": "Low Tide Bar",
                "cuisine": "Drinks and small plates",
                "hours": "4 pm to 11 pm",
                "description": "Kokum coolers, feni cocktails and grilled snacks by the pool.",
            },
        ],
        "check_in": CHECK_IN_TIME,
        "check_out": CHECK_OUT_TIME,
        "rooms": [
            {
                "id": "garden",
                "name": "Garden Room",
                "description": "Ground-floor room with a queen bed and a sit-out facing the palms.",
                "base_price": 5800,
                "max_guests": 2,
                "total_rooms": 8,
            },
            {
                "id": "sea-view",
                "name": "Sea View Room",
                "description": "Upstairs room with a king bed and a balcony that looks over the water.",
                "base_price": 8500,
                "max_guests": 2,
                "total_rooms": 6,
            },
            {
                "id": "family-suite",
                "name": "Family Suite",
                "description": "Two bedrooms and a shared sitting room, close to the pool.",
                "base_price": 12500,
                "max_guests": 4,
                "total_rooms": 3,
            },
        ],
    },
    {
        "id": "udaipur",
        "name": "Halvora Lakehouse",
        "city": "Udaipur",
        "state": "Rajasthan",
        "tagline": "Carved stone, still water, and a rooftop for the evening.",
        "description": (
            "A restored courtyard house in the old city, with carved windows, "
            "cool stone floors and a rooftop that faces the lake at sunset."
        ),
        "amenities": [
            "Rooftop terrace with lake views",
            "Courtyard plunge pool",
            "Spa with two treatment rooms",
            "Evening folk music on Fridays and Saturdays",
            "Guided old city walk, daily at 8 am",
            "Free Wi-Fi",
            "Valet parking",
        ],
        "dining": [
            {
                "name": "Jharokha",
                "cuisine": "Rajasthani",
                "hours": "7:30 am to 10:30 pm",
                "description": "Dal baati churma, gatte ki sabzi and laal maas on the rooftop.",
            },
            {
                "name": "Courtyard Tea Room",
                "cuisine": "Tea and light meals",
                "hours": "11 am to 7 pm",
                "description": "Masala chai, kachori and cakes beside the fountain.",
            },
        ],
        "check_in": CHECK_IN_TIME,
        "check_out": CHECK_OUT_TIME,
        "rooms": [
            {
                "id": "courtyard",
                "name": "Courtyard Room",
                "description": "A quiet room with a queen bed, opening on to the inner courtyard.",
                "base_price": 6500,
                "max_guests": 2,
                "total_rooms": 8,
            },
            {
                "id": "lake-view",
                "name": "Lake View Room",
                "description": "King bed and a window seat that looks across the lake.",
                "base_price": 9800,
                "max_guests": 2,
                "total_rooms": 5,
            },
            {
                "id": "heritage-suite",
                "name": "Heritage Suite",
                "description": "Painted ceilings, a sitting room and a private balcony above the water.",
                "base_price": 16000,
                "max_guests": 3,
                "total_rooms": 2,
            },
        ],
    },
    {
        "id": "munnar",
        "name": "Halvora Tea Hills",
        "city": "Munnar",
        "state": "Kerala",
        "tagline": "Mist in the morning, tea all the way to the ridge.",
        "description": (
            "Cottages and rooms on a hillside above the tea gardens. The air is "
            "cool, the paths are steep, and there is a fire in the lounge most "
            "evenings."
        ),
        "amenities": [
            "Guided tea garden walk, daily at 9 am",
            "Fireplace lounge and library",
            "Ayurvedic spa",
            "Heated indoor pool",
            "Walking trails from the door",
            "Free Wi-Fi",
            "Free parking",
        ],
        "dining": [
            {
                "name": "Cardamom Table",
                "cuisine": "Kerala",
                "hours": "7:30 am to 10 pm",
                "description": "Appam with stew, Kerala sadya on Sundays and pepper chicken.",
            },
            {
                "name": "The Leaf Room",
                "cuisine": "Tea and baking",
                "hours": "10 am to 6 pm",
                "description": "Tea from the hills around us, with banana bread and cutlets.",
            },
        ],
        "check_in": CHECK_IN_TIME,
        "check_out": CHECK_OUT_TIME,
        "rooms": [
            {
                "id": "valley",
                "name": "Valley Room",
                "description": "A snug room with a queen bed and a wide window over the valley.",
                "base_price": 4800,
                "max_guests": 2,
                "total_rooms": 10,
            },
            {
                "id": "tea-garden-cottage",
                "name": "Tea Garden Cottage",
                "description": "A cottage of your own with a king bed, a day bed and a porch among the tea.",
                "base_price": 7500,
                "max_guests": 3,
                "total_rooms": 6,
            },
            {
                "id": "plantation-villa",
                "name": "Plantation Villa",
                "description": "Two bedrooms, a fireplace and a small garden at the top of the hill.",
                "base_price": 11500,
                "max_guests": 4,
                "total_rooms": 3,
            },
        ],
    },
    {
        "id": "mumbai",
        "name": "Halvora Harbour",
        "city": "Mumbai",
        "state": "Maharashtra",
        "tagline": "South Mumbai at your door, quiet once it closes.",
        "description": (
            "A slim art deco building in South Mumbai, close to the galleries "
            "and the water. It suits a working week as well as a weekend."
        ),
        "amenities": [
            "Rooftop lounge",
            "Fitness room, open 24 hours",
            "Two meeting rooms",
            "Work desks in every room",
            "Same-day laundry",
            "Free Wi-Fi",
            "Paid valet parking",
        ],
        "dining": [
            {
                "name": "The Tiffin Room",
                "cuisine": "Mumbai classics",
                "hours": "7 am to 11 pm",
                "description": "Keema pav, bhel, thalis and a good filter coffee.",
            },
            {
                "name": "Ninth Floor",
                "cuisine": "Drinks and grills",
                "hours": "5 pm to 11:30 pm",
                "description": "Kebabs and cocktails on the roof, with a view of the harbour.",
            },
        ],
        "check_in": CHECK_IN_TIME,
        "check_out": CHECK_OUT_TIME,
        "rooms": [
            {
                "id": "city",
                "name": "City Room",
                "description": "A compact room with a queen bed, a desk and double glazing.",
                "base_price": 7200,
                "max_guests": 2,
                "total_rooms": 12,
            },
            {
                "id": "harbour",
                "name": "Harbour Room",
                "description": "A higher floor, a king bed and a view towards the harbour.",
                "base_price": 8000,
                "max_guests": 2,
                "total_rooms": 8,
            },
            {
                "id": "studio-suite",
                "name": "Studio Suite",
                "description": "A corner suite with a sofa bed, a dining table and deco windows.",
                "base_price": 13500,
                "max_guests": 3,
                "total_rooms": 4,
            },
        ],
    },
]

# --- Company ----------------------------------------------------------------

COMPANY = {
    "name": "Halvora Hotels & Retreats",
    "tagline": "Four small hotels, each at home in its place.",
    "email": "hello@halvora.example",
    "about": [
        (
            "Halvora is a group of four small hotels in Goa, Udaipur, Munnar and "
            "Mumbai. Each one is built around its place: the beach, the lake, the "
            "tea gardens and the harbour."
        ),
        (
            "The rooms are few, the food is local, and the people at the desk "
            "know the town."
        ),
    ],
    "disclaimer": (
        "Halvora is a fictional brand, made for a portfolio project. The hotels "
        "do not exist and no real booking can be made here."
    ),
}

POLICIES = [
    {
        "id": "cancellation",
        "title": "Cancellation",
        "text": " ".join(f"{plan['name']}: {plan['cancellation']}" for plan in RATE_PLANS),
    },
    {
        "id": "children",
        "title": "Children",
        "text": (
            "Children of all ages are welcome. Under 6, they stay free in the "
            "beds already in the room and don't count towards the guest limit. "
            "From 6 upwards, they count as guests."
        ),
    },
    {
        "id": "extra-beds",
        "title": "Extra beds",
        "text": (
            "One extra bed can be added to any suite, cottage or villa for "
            "₹1,500 a night, tax included, paid at the hotel. It doesn't raise "
            "the room's guest limit."
        ),
    },
    {
        "id": "pets",
        "title": "Pets",
        "text": (
            "Dogs and cats up to 15 kg are welcome in Goa and Munnar for ₹1,000 "
            "a stay, paid at the hotel. We can't host pets in Udaipur or Mumbai."
        ),
    },
    {
        "id": "payment",
        "title": "Payment",
        "text": (
            "You pay at the hotel by UPI, card or cash. We never ask for card "
            "details on this website or in a conversation with Aria."
        ),
    },
    {
        "id": "id",
        "title": "Identity documents",
        "text": (
            "Every adult needs a government photo ID at check-in, such as "
            "Aadhaar, a passport, a driving licence or a voter ID. Guests from "
            "other countries need their passport and visa."
        ),
    },
]

LOYALTY = {
    "name": "Halvora Circle",
    "summary": "Free to join at any front desk. Nights at all four hotels count.",
    "tiers": [
        {
            "name": "Neem",
            "nights": "From your first night",
            "benefits": ["Welcome drink", "Late check-out until 12 noon, when available"],
        },
        {
            "name": "Banyan",
            "nights": "From 5 nights a year",
            "benefits": ["Everything in Neem", "Room upgrade, when available", "Late check-out until 2 pm"],
        },
        {
            "name": "Sandalwood",
            "nights": "From 15 nights a year",
            "benefits": ["Everything in Banyan", "One free dinner for two each year", "Free airport pick-up"],
        },
    ],
}

# Packages are added to a room booking, at one price for each stay
PACKAGES = [
    {
        "id": "honeymoon",
        "name": "Lakeside Honeymoon",
        "hotel": "udaipur",
        "price": 9500,
        "min_nights": 2,
        "includes": ["Private rooftop dinner", "Sunset boat ride for two", "Flowers in the room"],
    },
    {
        "id": "wellness",
        "name": "Hill Wellness Retreat",
        "hotel": "munnar",
        "price": 12000,
        "min_nights": 3,
        "includes": ["Two Ayurvedic treatments each for two guests", "Daily yoga", "Vegetarian tasting dinner"],
    },
    {
        "id": "family-beach",
        "name": "Family Beach Days",
        "hotel": "goa",
        "price": 6500,
        "min_nights": 2,
        "includes": ["Dolphin-spotting boat trip", "Sandcastle kit", "Picnic lunch on the beach"],
    },
    {
        "id": "city-weekend",
        "name": "Mumbai Art Weekend",
        "hotel": "mumbai",
        "price": 5000,
        "min_nights": 2,
        "includes": ["Guided gallery walk", "Rooftop cocktails for two", "Late check-out until 3 pm"],
    },
]

# --- Local guide (these places are real) ------------------------------------

GUIDE = [
    {
        "hotel": "goa",
        "city": "Goa",
        "intro": "South Goa is slower than the north: long beaches, whitewashed churches and village roads.",
        "best_time": "November to February, for dry days and calm seas.",
        "getting_there": "Fly to Dabolim or Manohar International Airport at Mopa, or take a train to Madgaon.",
        "places": [
            {"name": "Palolem Beach", "note": "A sheltered, crescent-shaped bay with gentle water."},
            {"name": "Basilica of Bom Jesus", "note": "A 1605 church in Old Goa, part of a World Heritage Site."},
            {"name": "Fontainhas", "note": "Panaji's old Latin Quarter, with narrow lanes and painted houses."},
        ],
    },
    {
        "hotel": "udaipur",
        "city": "Udaipur",
        "intro": "A city of lakes and palaces, best seen on foot in the morning and by boat in the evening.",
        "best_time": "October to March, before the heat arrives.",
        "getting_there": "Fly to Maharana Pratap Airport, about 45 minutes by road, or take a train to Udaipur City.",
        "places": [
            {"name": "City Palace", "note": "Courtyards, mirrors and balconies above Lake Pichola."},
            {"name": "Lake Pichola", "note": "Take a boat in the last hour of light."},
            {"name": "Jagdish Temple", "note": "A carved 17th-century temple in the middle of the old city."},
        ],
    },
    {
        "hotel": "munnar",
        "city": "Munnar",
        "intro": "Tea covers the slopes here, at around 1,500 metres. Bring a jumper, even in April.",
        "best_time": "September to March, for clear mornings.",
        "getting_there": "Fly to Cochin International Airport, then drive for about four hours.",
        "places": [
            {"name": "Eravikulam National Park", "note": "Home of the Nilgiri tahr. It usually closes in February and March."},
            {"name": "Top Station", "note": "A high viewpoint over the Western Ghats. Go early, before the cloud."},
            {"name": "Tea Museum", "note": "Old machinery and tastings that tell the story of the estates."},
        ],
    },
    {
        "hotel": "mumbai",
        "city": "Mumbai",
        "intro": "South Mumbai packs art deco, street food and sea air into a few walkable streets.",
        "best_time": "November to February, when the air is drier and cooler.",
        "getting_there": "Chhatrapati Shivaji Maharaj International Airport is one to two hours away, depending on traffic.",
        "places": [
            {"name": "Gateway of India", "note": "The harbour arch, and the jetty for boats to Elephanta."},
            {"name": "Elephanta Caves", "note": "Rock-cut temples on an island. Closed on Mondays."},
            {"name": "Marine Drive", "note": "A three-kilometre curve of seafront, at its best after sunset."},
        ],
    },
]

# --- Questions and answers --------------------------------------------------

FAQS = [
    {
        "topic": "Booking",
        "question": "Is breakfast included?",
        "answer": "Yes. Breakfast is included for every guest at all four hotels, on both rate plans.",
    },
    {
        "topic": "Booking",
        "question": "What is the difference between Flexible and Saver?",
        "answer": (
            f"Flexible is full price and free to cancel until {FLEXIBLE_FREE_CANCEL_HOURS} hours "
            f"before check-in. Saver is {SAVER_DISCOUNT_PERCENT}% cheaper, but cancelling always has a fee."
        ),
    },
    {
        "topic": "Booking",
        "question": "Can I book more than one room?",
        "answer": "Yes. Each booking is for one room, so make a separate booking for each.",
    },
    {
        "topic": "Booking",
        "question": "How do I find my booking later?",
        "answer": "Keep your confirmation code, which starts with HLV. You need it and the last 4 digits of your phone number.",
    },
    {
        "topic": "Booking",
        "question": "How do I add a package?",
        "answer": f"Book your room first, then write to {COMPANY['email']} with your confirmation code.",
    },
    {
        "topic": "Prices",
        "question": "How much is GST on a room?",
        "answer": (
            f"{GST_PERCENT_UP_TO_THRESHOLD}% when the room costs up to ₹{GST_THRESHOLD:,} for the night, "
            f"and {GST_PERCENT_ABOVE_THRESHOLD}% above that. It is worked out separately for each night."
        ),
    },
    {
        "topic": "Prices",
        "question": "Why does the price change with the dates?",
        "answer": "Prices rise by 25% from 20 December to 5 January and fall by 15% from 15 June to 15 September.",
    },
    {
        "topic": "Prices",
        "question": "How do I pay?",
        "answer": "At the hotel, by UPI, card or cash. We never ask for card details online.",
    },
    {
        "topic": "Cancelling",
        "question": "Can I cancel a Flexible booking for free?",
        "answer": (
            f"Yes, until {FLEXIBLE_FREE_CANCEL_HOURS} hours before check-in. After that, "
            "the fee is the price of the first night with GST."
        ),
    },
    {
        "topic": "Cancelling",
        "question": "What does it cost to cancel a Saver booking?",
        "answer": (
            f"{SAVER_EARLY_FEE_PERCENT}% of the total until {SAVER_HALF_FEE_DAYS} days before check-in, "
            f"and {SAVER_LATE_FEE_PERCENT}% after that."
        ),
    },
    {
        "topic": "Your stay",
        "question": "What time are check-in and check-out?",
        "answer": "Check-in is from 2 pm and check-out is by 11 am, at all four hotels.",
    },
    {
        "topic": "Your stay",
        "question": "Can I check in early or leave late?",
        "answer": "Ask the front desk on the day. If a room is free, we'll say yes. Members of Halvora Circle get later check-out.",
    },
    {
        "topic": "Your stay",
        "question": "What ID do I need?",
        "answer": "Every adult needs a government photo ID. Guests from other countries need their passport and visa.",
    },
    {
        "topic": "Your stay",
        "question": "Can I bring my dog?",
        "answer": "Yes, in Goa and Munnar, for dogs and cats up to 15 kg. It costs ₹1,000 a stay. Udaipur and Mumbai can't host pets.",
    },
    {
        "topic": "Your stay",
        "question": "Do children stay free?",
        "answer": "Children under 6 stay free in the beds already in the room. From 6 upwards, they count as guests.",
    },
    {
        "topic": "Your stay",
        "question": "Can I get an extra bed?",
        "answer": "Yes, one in any suite, cottage or villa, for ₹1,500 a night with tax included.",
    },
    {
        "topic": "Your stay",
        "question": "Is smoking allowed?",
        "answer": "Not in the rooms or restaurants. Each hotel has an outdoor area for it.",
    },
    {
        "topic": "The hotels",
        "question": "Which hotels have a pool?",
        "answer": "Goa has an outdoor pool, Udaipur a courtyard plunge pool, and Munnar a heated indoor pool. Mumbai has no pool.",
    },
    {
        "topic": "The hotels",
        "question": "Is there vegetarian food?",
        "answer": "Yes, plenty at every restaurant. Tell us about Jain, vegan or allergy needs a day ahead and we'll plan for them.",
    },
    {
        "topic": "The hotels",
        "question": "Is parking available?",
        "answer": "Parking is free in Goa and Munnar. Udaipur has free valet parking, and Mumbai has paid valet parking.",
    },
]
