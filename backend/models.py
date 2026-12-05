"""Pydantic schemas for Saathi API requests, responses, and Gemini structured outputs."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


LanguageCode = Literal["en", "mr", "hi"]
BaselineMode = Literal["petrol_car", "cng_auto", "two_wheeler"]
RiderMode = Literal["standard", "aaji", "student", "ladies"]


class MapValidationResult(BaseModel):
    """Structured check confirming uploaded photo is a metro/transit map."""

    is_metro_map: bool
    detected_subject: str = ""
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)


class TicketInfo(BaseModel):
    """Structured ticket details extracted by Gemini Vision."""

    is_metro_ticket: bool
    source_station: str | None = None
    destination_station: str | None = None
    travel_datetime: str | None = None
    ticket_id: str | None = None
    confidence: float = Field(ge=0.0, le=1.0, default=0.0)


class DestinationCluster(BaseModel):
    """Normalized destination area cluster returned by Gemini."""

    cluster_id: str
    cluster_label: str
    area_keywords: list[str] = Field(default_factory=list)


class AskResponse(BaseModel):
    answer_text: str
    language: str
    used_gemini: bool
    model_used: str | None = None
    image_accepted: bool = True
    rejection_reason: str | None = None
    fallback_reason: str | None = None


class PlanRequest(BaseModel):
    source_station: str | None = None
    exit_station: str
    destination: str
    language: LanguageCode = "en"
    accessibility_priority: bool = False
    rider_mode: RiderMode = "standard"


class LastMileOption(BaseModel):
    mode: str
    label: str
    exit_id: str | None = None
    fare_inr: int
    eta_min: int
    notes: str = ""


class MetroRouteSummary(BaseModel):
    stations: list[str]
    stops: int
    distance_km: float
    expected_duration_s: int
    fare_token_inr: int
    fare_card_inr: int
    interchange_at: str | None = None
    recommended_coach: int | None = None


class PlanResponse(BaseModel):
    metro_route: MetroRouteSummary | None = None
    recommended_summary: str
    options: list[LastMileOption] = Field(default_factory=list)
    exit_gates: list[dict] = Field(default_factory=list)
    used_gemini: bool = False
    maps_grounded: bool = False


class VerifyResponse(BaseModel):
    ride_id: str
    status: Literal["verified", "pending", "rejected"]
    reason: str
    ticket: TicketInfo
    expected_stops: int
    observed_stops: int
    expected_duration_s: int
    observed_duration_s: int
    distance_km: float
    used_gemini: bool


class MilesRequest(BaseModel):
    ride_id: str
    rider_id: str = "aaji_demo"
    baseline_mode: BaselineMode = "cng_auto"
    off_peak: bool = True
    pooled_last_mile: bool = False
    language: LanguageCode = "en"


class MilesResponse(BaseModel):
    ride_id: str
    rider_id: str
    status: str
    co2_saved_kg: float
    miles_earned: int
    multiplier: float
    total_miles_balance: int
    total_co2_saved_kg: float
    streak_days: int
    carbon_story: str


class PoolJoinRequest(BaseModel):
    rider_id: str = "rider_demo"
    rider_name: str = "Commuter"
    station_id: str
    destination: str
    window_minutes: int = 5
    women_only: bool = False
    simulate_demo_match: bool = False


class PoolCoRider(BaseModel):
    rider_id: str
    rider_name: str
    destination: str
    women_only: bool = False


class PoolJoinResponse(BaseModel):
    matched: bool
    match_id: str | None = None
    station_id: str = ""
    station_name: str = ""
    cluster_id: str
    cluster_label: str
    meeting_point: str
    pickup_window: str = ""
    pool_id_details: str = ""
    seats_filled: int = 1
    max_seats: int = 3
    savings_inr: int = 0
    estimated_solo_fare_inr: int
    estimated_pooled_fare_inr: int
    co_riders: list[PoolCoRider] = Field(default_factory=list)
    used_gemini: bool = False


class AdminAuthRequest(BaseModel):
    passcode: str


class AdminAuthResponse(BaseModel):
    authenticated: bool
    message: str


class InsightsResponse(BaseModel):
    report_type: Literal["operator", "employer"]
    markdown_report: str
    total_verified_rides: int
    total_co2_saved_kg: float
    station_stats: list[dict] = Field(default_factory=list)
    k_anonymity_min_group: int = 5
    used_gemini: bool = False


class SyncRideItem(BaseModel):
    client_ride_id: str
    rider_id: str = "aaji_demo"
    source_station: str
    destination_station: str
    observed_stops: int
    observed_duration_s: int
    ticket_id: str | None = None
    baseline_mode: BaselineMode = "cng_auto"
    off_peak: bool = True
    pooled_last_mile: bool = False
    exit_destination: str | None = None


UserRole = Literal["user", "admin"]


class SafetyTrackRequest(BaseModel):
    session_id: str | None = None
    rider_id: str = "student_demo"
    rider_name: str = "Rider"
    mode: Literal["student", "ladies", "general"] = "student"
    guardian_name: str = ""
    guardian_phone: str = ""
    source_station: str = ""
    destination_station: str = ""
    current_station: str = ""
    stops_completed: int = 0
    total_stops: int = 0
    lat: float | None = None
    lng: float | None = None
    sos_active: bool = False
    status_note: str = ""


class SafetyTrackResponse(BaseModel):
    session_id: str
    share_url: str
    sos_active: bool
    updated_at: str
    session: dict


class OtpRequestPayload(BaseModel):
    phone: str
    name: str = ""


class OtpRequestResponse(BaseModel):
    challenge_id: str
    phone_masked: str
    expires_in_seconds: int
    demo_otp: str | None = None
    message: str


class OtpVerifyPayload(BaseModel):
    phone: str
    otp: str
    challenge_id: str | None = None
    name: str = ""


class AdminLoginPayload(BaseModel):
    username: str
    password: str


class AuthUserInfo(BaseModel):
    id: str
    role: UserRole
    name: str
    phone: str | None = None
    rider_id: str


class AuthLoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: str
    user: AuthUserInfo


class AuthMeResponse(BaseModel):
    authenticated: bool = True
    user: AuthUserInfo


class TourismPlanRequest(BaseModel):
    source_station: str | None = None
    destination_id: str
    lat: float | None = None
    lng: float | None = None
    language: LanguageCode = "en"


class RewardCatalogItem(BaseModel):
    reward_id: str
    title: str
    partner: str
    miles_cost: int
    description: str


class RedeemRewardRequest(BaseModel):
    reward_id: str
    rider_id: str | None = None


class RedeemRewardResponse(BaseModel):
    redemption_id: str
    rider_id: str
    reward_id: str
    reward_title: str
    miles_cost: int
    voucher_code: str
    remaining_miles: int
    created_at: str


class PendingRideItem(BaseModel):
    ride_id: str
    source_station: str
    destination_station: str
    distance_km: float
    expected_stops: int
    observed_stops: int
    expected_duration_s: int
    observed_duration_s: int
    confidence: float
    off_peak: bool = False
    pooled_last_mile: bool = False
    created_at: str


class RideReviewRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = ""


class RideReviewResponse(BaseModel):
    ride_id: str
    status: Literal["verified", "rejected"]
    miles_credited: int
    co2_saved_kg: float
    already_reviewed: bool = False
    message: str
