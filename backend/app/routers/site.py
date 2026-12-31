"""Website content: read-only facts about the hotels."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.data import hotel_data

router = APIRouter(prefix="/api/site", tags=["site"])


class Room(BaseModel):
    id: str
    name: str
    description: str
    base_price: int
    max_guests: int
    total_rooms: int


class Restaurant(BaseModel):
    name: str
    cuisine: str
    hours: str
    description: str


class Hotel(BaseModel):
    id: str
    name: str
    city: str
    state: str
    tagline: str
    description: str
    amenities: list[str]
    dining: list[Restaurant]
    check_in: str
    check_out: str
    rooms: list[Room]


class Policy(BaseModel):
    id: str
    title: str
    text: str


class LoyaltyTier(BaseModel):
    name: str
    nights: str
    benefits: list[str]


class Loyalty(BaseModel):
    name: str
    summary: str
    tiers: list[LoyaltyTier]


class Package(BaseModel):
    id: str
    name: str
    hotel: str
    price: int
    min_nights: int
    includes: list[str]


class Company(BaseModel):
    name: str
    tagline: str
    email: str
    about: list[str]
    disclaimer: str
    policies: list[Policy]
    loyalty: Loyalty
    packages: list[Package]


class RatePlan(BaseModel):
    id: str
    name: str
    discount_percent: int
    summary: str
    cancellation: str


class Season(BaseModel):
    id: str
    name: str
    start: str
    end: str
    multiplier: Decimal
    description: str


class Gst(BaseModel):
    threshold: int
    percent_up_to_threshold: int
    percent_above_threshold: int


class ExamplePlan(BaseModel):
    plan: str
    price: int
    gst_percent: int
    gst: int
    total: int


class PriceExample(BaseModel):
    base_price: int
    plans: list[ExamplePlan]


class Pricing(BaseModel):
    currency: str
    rate_plans: list[RatePlan]
    seasons: list[Season]
    gst: Gst
    example: PriceExample


class Place(BaseModel):
    name: str
    note: str


class CityGuide(BaseModel):
    hotel: str
    city: str
    intro: str
    best_time: str
    getting_there: str
    places: list[Place]


class Faq(BaseModel):
    topic: str
    question: str
    answer: str


@router.get("/company")
async def get_company() -> Company:
    return Company(
        **hotel_data.COMPANY,
        policies=hotel_data.POLICIES,
        loyalty=hotel_data.LOYALTY,
        packages=hotel_data.PACKAGES,
    )


@router.get("/hotels")
async def list_hotels() -> list[Hotel]:
    return hotel_data.HOTELS


@router.get("/hotels/{hotel_id}")
async def get_hotel(hotel_id: str) -> Hotel:
    for hotel in hotel_data.HOTELS:
        if hotel["id"] == hotel_id:
            return hotel
    raise HTTPException(status_code=404, detail="Hotel not found")


@router.get("/pricing")
async def get_pricing() -> Pricing:
    return Pricing(
        currency=hotel_data.CURRENCY,
        rate_plans=hotel_data.RATE_PLANS,
        seasons=hotel_data.SEASONS,
        gst=Gst(
            threshold=hotel_data.GST_THRESHOLD,
            percent_up_to_threshold=hotel_data.GST_PERCENT_UP_TO_THRESHOLD,
            percent_above_threshold=hotel_data.GST_PERCENT_ABOVE_THRESHOLD,
        ),
        example=hotel_data.PRICE_EXAMPLE,
    )


@router.get("/guide")
async def get_guide() -> list[CityGuide]:
    return hotel_data.GUIDE


@router.get("/faqs")
async def get_faqs() -> list[Faq]:
    return hotel_data.FAQS
