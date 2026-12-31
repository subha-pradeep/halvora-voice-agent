import pytest
from fastapi.testclient import TestClient

from app.data import hotel_data
from app.main import app

client = TestClient(app)


@pytest.mark.parametrize(
    "path", ["company", "hotels", "hotels/goa", "pricing", "guide", "faqs"]
)
def test_every_content_endpoint_works(path):
    response = client.get(f"/api/site/{path}")

    assert response.status_code == 200
    assert response.json()


def test_hotels_match_the_data_file():
    assert client.get("/api/site/hotels").json() == hotel_data.HOTELS


@pytest.mark.parametrize("hotel_id", ["goa", "udaipur", "munnar", "mumbai"])
def test_each_hotel_can_be_opened(hotel_id):
    assert client.get(f"/api/site/hotels/{hotel_id}").json()["id"] == hotel_id


def test_unknown_hotel_is_a_404():
    response = client.get("/api/site/hotels/paris")

    assert response.status_code == 404
    assert response.json() == {"detail": "Hotel not found"}


def test_company_says_it_is_fictional():
    company = client.get("/api/site/company").json()

    assert "fictional" in company["disclaimer"]
    assert company["policies"] and company["loyalty"] and company["packages"]


def test_pricing_has_plans_seasons_and_gst():
    pricing = client.get("/api/site/pricing").json()

    assert [plan["id"] for plan in pricing["rate_plans"]] == ["flexible", "saver"]
    assert [season["multiplier"] for season in pricing["seasons"]] == ["1.25", "0.85"]
    assert pricing["gst"] == {
        "threshold": 7500,
        "percent_up_to_threshold": 5,
        "percent_above_threshold": 18,
    }
