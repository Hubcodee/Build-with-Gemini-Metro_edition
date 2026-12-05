"""CO2 avoided and Green Miles rewards calculation."""

from __future__ import annotations

from .data_loader import get_emission_factors


def calculate_green_miles(
    distance_km: float,
    baseline_mode: str = "cng_auto",
    off_peak: bool = False,
    pooled: bool = False,
    streak_days: int = 1,
) -> tuple[float, int, float]:
    """Return (co2_saved_kg, green_miles, applied_multiplier) using cited emission factors."""
    factors = get_emission_factors()["factors"]
    if baseline_mode not in factors:
        baseline_mode = "cng_auto"

    baseline_ef = float(factors[baseline_mode]["kg_co2_per_pkm"])
    metro_ef = float(factors["metro"]["kg_co2_per_pkm"])
    co2_saved = max(0.0, distance_km * (baseline_ef - metro_ef))

    multiplier = 1.0
    if off_peak:
        multiplier *= 2.0
    if pooled:
        multiplier *= 1.5
    if streak_days >= 5:
        multiplier *= 1.2

    miles = round(co2_saved * 10 * multiplier)
    return round(co2_saved, 2), miles, round(multiplier, 2)


REWARD_CATALOG: list[dict] = [
    {
        "reward_id": "smart_card_10",
        "title": "₹10 Pune Metro Smart Card Top-Up",
        "partner": "Maha Metro / Puneri Metro",
        "miles_cost": 25,
        "description": "Instant ₹10 credit voucher for Maha Metro & Line 3 smart cards.",
    },
    {
        "reward_id": "pmpml_feeder_free",
        "title": "Free PMPML Feeder Shuttle Pass",
        "partner": "PMPML",
        "miles_cost": 40,
        "description": "1 complimentary feeder bus ride (F-101 / F-305 / F-201).",
    },
    {
        "reward_id": "metro_pool_25",
        "title": "₹25 Metro Pool Auto Voucher",
        "partner": "Saathi Metro Pool",
        "miles_cost": 60,
        "description": "₹25 off your next shared last-mile auto from any metro exit.",
    },
    {
        "reward_id": "eco_day_pass",
        "title": "1-Day Pune Metro Unlimited Eco Pass",
        "partner": "Pune Metro",
        "miles_cost": 100,
        "description": "Unlimited rides for 1 day across Pink, Purple & Aqua lines.",
    },
]


def get_reward_by_id(reward_id: str) -> dict | None:
    for item in REWARD_CATALOG:
        if item["reward_id"] == reward_id:
            return item
    return None
