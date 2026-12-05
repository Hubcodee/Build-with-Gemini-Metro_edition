"""FastAPI application entrypoint for Saathi (API + WebSocket + offline-first PWA)."""

from __future__ import annotations

import html
import os
import re
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .auth import (
    clear_session_cookie,
    extract_token_from_request,
    get_current_user,
    get_ws_user,
    login_admin,
    request_mobile_otp,
    require_admin,
    revoke_session,
    set_session_cookie,
    verify_mobile_otp,
)

from .config import FRONTEND_DIR, settings
from .data_loader import (
    compute_metro_route,
    estimate_auto_fare_inr,
    find_nearest_station,
    get_all_stations,
    get_bootstrap_payload,
    get_exits_data,
    get_feeders_data,
    get_tourism_data,
    resolve_station_id,
)
from .db import (
    credit_ride_miles,
    get_aggregated_insights_data,
    get_anonymous_dashboard_analytics,
    get_or_create_wallet,
    get_pending_rides,
    get_ride,
    get_safety_session,
    get_safety_session_public,
    get_wallet_history,
    hash_ticket_id,
    init_db,
    redeem_reward,
    resolve_safety_sos,
    rides_today_count,
    save_ride,
    ticket_already_used,
    update_ride_status,
    upsert_safety_session,
)
from .gemini_client import (
    ask_multimodal,
    generate_carbon_story,
    generate_insights,
    live_ws_proxy,
    plan_last_mile_agent,
    validate_metro_map_image,
    verify_ticket_image,
)
from .miles import REWARD_CATALOG, calculate_green_miles, get_reward_by_id
from .models import (
    AdminAuthRequest,
    AdminAuthResponse,
    AdminLoginPayload,
    AskResponse,
    AuthLoginResponse,
    AuthMeResponse,
    AuthUserInfo,
    InsightsResponse,
    LastMileOption,
    MetroRouteSummary,
    MilesRequest,
    MilesResponse,
    OtpRequestPayload,
    OtpRequestResponse,
    OtpVerifyPayload,
    PendingRideItem,
    PlanRequest,
    PlanResponse,
    PoolJoinRequest,
    PoolJoinResponse,
    RedeemRewardRequest,
    RedeemRewardResponse,
    RewardCatalogItem,
    RideReviewRequest,
    RideReviewResponse,
    SafetyTrackRequest,
    SafetyTrackResponse,
    SyncRideItem,
    TicketInfo,
    TourismPlanRequest,
    VerifyResponse,
)
from .pool import get_active_pool_status, join_metro_pool


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Saathi — Pune Metro AI Co-Pilot",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "gemini_configured": bool(settings.gemini_api_key),
        "models": {
            "standard": settings.gemini_model,
            "live": settings.gemini_live_model,
        },
        "lines": ["PINK", "PURPLE", "AQUA"],
    }


@app.get("/api/data/bootstrap")
def bootstrap_data() -> dict[str, Any]:
    return get_bootstrap_payload()


@app.post("/api/auth/otp/request", response_model=OtpRequestResponse)
def api_auth_otp_request(payload: OtpRequestPayload) -> OtpRequestResponse:
    return request_mobile_otp(payload.phone, payload.name)


@app.post("/api/auth/otp/verify", response_model=AuthLoginResponse)
def api_auth_otp_verify(
    payload: OtpVerifyPayload, response: Response
) -> AuthLoginResponse:
    token, expires_at, user = verify_mobile_otp(
        payload.phone,
        payload.otp,
        challenge_id=payload.challenge_id,
        name=payload.name,
    )
    set_session_cookie(response, token)
    return AuthLoginResponse(access_token=token, expires_at=expires_at, user=user)


@app.post("/api/auth/admin/login", response_model=AuthLoginResponse)
def api_auth_admin_login(
    payload: AdminLoginPayload, request: Request, response: Response
) -> AuthLoginResponse:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    client_ip = forwarded or (request.client.host if request.client else "global")
    token, expires_at, user = login_admin(
        payload.username, payload.password, client_key=client_ip
    )
    set_session_cookie(response, token)
    return AuthLoginResponse(access_token=token, expires_at=expires_at, user=user)


@app.get("/api/auth/me", response_model=AuthMeResponse)
def api_auth_me(user: AuthUserInfo = Depends(get_current_user)) -> AuthMeResponse:
    return AuthMeResponse(authenticated=True, user=user)


@app.post("/api/auth/logout")
def api_auth_logout(request: Request, response: Response) -> dict[str, bool]:
    revoke_session(extract_token_from_request(request))
    clear_session_cookie(response)
    return {"authenticated": False}


@app.post("/api/validate-map")
async def api_validate_map(
    lang: str = Form("en"),
    image: UploadFile = File(...),
    _: AuthUserInfo = Depends(get_current_user),
) -> dict[str, Any]:
    img_bytes = await image.read()
    if len(img_bytes) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds 5 MB limit")
    valid, reason, detected_subject, used_gemini = validate_metro_map_image(
        img_bytes, mime_type=image.content_type or "image/jpeg", lang=lang
    )
    return {
        "valid": valid,
        "reason": reason,
        "detected_subject": detected_subject,
        "used_gemini": used_gemini,
    }


@app.post("/api/ask", response_model=AskResponse)
async def api_ask(
    lang: str = Form("en"),
    question_text: str = Form(""),
    source_id: str = Form(""),
    dest_id: str = Form(""),
    current_idx: int = Form(0),
    rider_mode: str = Form("standard"),
    image: UploadFile | None = File(None),
    audio: UploadFile | None = File(None),
    _: AuthUserInfo = Depends(get_current_user),
) -> AskResponse:
    img_bytes = await image.read() if image else None
    aud_bytes = await audio.read() if audio else None
    if img_bytes and len(img_bytes) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds 5 MB limit")
    if aud_bytes and len(aud_bytes) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Audio exceeds 5 MB limit")
    if not img_bytes and not aud_bytes and not question_text.strip():
        raise HTTPException(status_code=400, detail="Provide an image, audio clip, or question.")

    answer, used_gemini, image_accepted, rejection_reason, fallback_reason = ask_multimodal(
        image_bytes=img_bytes,
        image_mime=image.content_type if image else None,
        audio_bytes=aud_bytes,
        audio_mime=audio.content_type if audio else None,
        question_text=question_text,
        lang=lang,
        source_id=source_id or None,
        dest_id=dest_id or None,
        current_idx=current_idx,
        rider_mode=rider_mode,
    )
    if not image_accepted:
        raise HTTPException(status_code=400, detail=rejection_reason or answer)

    return AskResponse(
        answer_text=answer,
        language=lang,
        used_gemini=used_gemini,
        model_used=settings.gemini_model if used_gemini else None,
        image_accepted=True,
        fallback_reason=fallback_reason,
    )


@app.websocket("/ws/live")
async def ws_live(
    websocket: WebSocket,
    lang: str = "en",
    trip: str = "",
    source_id: str = "",
    dest_id: str = "",
    current_idx: int = 0,
    rider_mode: str = "standard",
) -> None:
    user = get_ws_user(websocket)
    if not user:
        await websocket.accept()
        await websocket.send_json(
            {"type": "error", "message": "Authentication required. Please log in."}
        )
        await websocket.close(code=4401)
        return
    await live_ws_proxy(
        websocket,
        lang=lang,
        trip=trip,
        source_id=source_id,
        dest_id=dest_id,
        current_idx=current_idx,
        rider_mode=rider_mode,
    )


@app.post("/api/plan", response_model=PlanResponse)
def api_plan(
    req: PlanRequest,
    _: AuthUserInfo = Depends(get_current_user),
) -> PlanResponse:
    exit_sid = resolve_station_id(req.exit_station)
    if not exit_sid:
        raise HTTPException(status_code=404, detail=f"Unknown station: {req.exit_station}")

    stations = get_all_stations()
    exit_station_obj = stations[exit_sid]
    exits_info = get_exits_data().get("exits", {}).get(exit_sid, {})
    gates = exits_info.get("gates", [])
    if req.accessibility_priority or req.rider_mode == "aaji":
        gates = sorted(gates, key=lambda g: (not g.get("lift", False), not g.get("escalator", False)))

    rec_coach = 1 if req.rider_mode == "ladies" else exits_info.get("recommended_coach", 2)

    metro_summary = None
    if req.source_station:
        route = compute_metro_route(req.source_station, exit_sid)
        if route:
            metro_summary = MetroRouteSummary(
                stations=route["station_names"],
                stops=route["stops"],
                distance_km=route["distance_km"],
                expected_duration_s=route["expected_duration_s"],
                fare_token_inr=route["fare_token_inr"],
                fare_card_inr=route["fare_card_inr"],
                interchange_at=route["interchange_at"],
                recommended_coach=rec_coach,
            )

    feeders = get_feeders_data().get("feeders", {}).get(exit_sid, [])
    walk_map = get_feeders_data().get("walk_estimates", {}).get(exit_sid, {})
    options: list[LastMileOption] = []

    for f in feeders:
        options.append(
            LastMileOption(
                mode=f["operator"],
                label=f"{f['operator']} ({f['route']}) → {f['destination_area']}",
                exit_id=f.get("exit_id"),
                fare_inr=int(f["fare_inr"]),
                eta_min=int(f["travel_min"]),
                notes=f"Every ~{f['frequency_min']} min from Exit {f.get('exit_id', 'A')}",
            )
        )

    solo_auto = estimate_auto_fare_inr(3.5)
    options.append(
        LastMileOption(
            mode="Metro Pool (Shared Auto)",
            label=f"Metro Pool shared auto → {req.destination}",
            exit_id=gates[0]["id"] if gates else "A",
            fare_inr=round(solo_auto / 3),
            eta_min=11,
            notes="Up to 3 co-riders • ×1.5 Green Miles bonus",
        )
    )
    options.append(
        LastMileOption(
            mode="Solo Auto",
            label=f"Metered / Rapido Auto → {req.destination}",
            exit_id=gates[0]["id"] if gates else "A",
            fare_inr=solo_auto,
            eta_min=10,
            notes="Estimated meter fare (~3.5 km)",
        )
    )
    for area, mins in walk_map.items():
        if any(w in req.destination.lower() for w in area.lower().split() if len(w) > 2):
            options.append(
                LastMileOption(
                    mode="Walk",
                    label=f"Walk to {area}",
                    exit_id=gates[0]["id"] if gates else "A",
                    fare_inr=0,
                    eta_min=int(mins),
                    notes="Zero emission last mile",
                )
            )

    if req.rider_mode == "student":
        options.sort(key=lambda o: (o.fare_inr, o.eta_min))

    summary, used_gemini, maps_grounded = plan_last_mile_agent(
        exit_station=exit_station_obj["name"]["en"],
        destination=req.destination,
        lang=req.language,
        exit_lat=exit_station_obj.get("lat"),
        exit_lng=exit_station_obj.get("lng"),
        rider_mode=req.rider_mode,
    )
    if not summary:
        top = options[0] if options else None
        gate_id = top.exit_id if top and top.exit_id else (gates[0]["id"] if gates else "A")
        st_name = exit_station_obj["name"].get(req.language, exit_station_obj["name"]["en"])
        mode_note = {
            "student": {
                "mr": " (विद्यार्थी पास सवलत ३०%: सर्वात स्वस्त पर्याय वर दाखवला आहे.)",
                "hi": " (छात्र पास छूट 30%: सबसे किफ़ायती विकल्प ऊपर दिखाया गया है।)",
                "en": " (Student Mode: 30% Vidyarthi Pass discount applies; lowest-cost option ranked first.)",
            },
            "ladies": {
                "mr": " (महिला मोड: लेडीज कोच १ आणि प्रकाशमान मुख्य एक्झिट वापरा.)",
                "hi": " (महिला मोड: लेडीज कोच 1 और रोशनी वाला मुख्य एग्ज़िट चुनें।)",
                "en": " (Ladies Mode: Board Ladies Coach 1; well-lit main exit & women-only pool enabled.)",
            },
            "aaji": {
                "mr": " (आजी मोड: लिफ्ट/एस्केलेटर एक्झिट प्राधान्याने.)",
                "hi": " (आजी मोड: लिफ्ट/एस्केलेटर एग्ज़िट प्राथमिकता।)",
                "en": " (Aaji Mode: Lift/escalator exit prioritized.)",
            },
        }.get(req.rider_mode, {}).get(req.language, "")

        if req.language == "mr":
            summary = (
                f"कोच {rec_coach} मध्ये बसा → {st_name} येथे एक्झिट {gate_id} घ्या. "
                f"शिफारस: {top.label} (₹{top.fare_inr}, ~{top.eta_min} मिनिटे).{mode_note}"
                if top
                else f"{st_name} येथील गेट {gate_id} मधून बाहेर पडा.{mode_note}"
            )
        elif req.language == "hi":
            summary = (
                f"कोच {rec_coach} में बैठें → {st_name} पर एग्ज़िट {gate_id} लें। "
                f"सुझाव: {top.label} (₹{top.fare_inr}, ~{top.eta_min} मिनट)।{mode_note}"
                if top
                else f"{st_name} के गेट {gate_id} से बाहर निकलें।{mode_note}"
            )
        else:
            summary = (
                f"Board Coach {rec_coach} → take Exit {gate_id} at {st_name}. "
                f"Recommended: {top.label} (₹{top.fare_inr}, ~{top.eta_min} min).{mode_note}"
                if top
                else f"Exit at {st_name} Gate {gate_id}.{mode_note}"
            )

    return PlanResponse(
        metro_route=metro_summary,
        recommended_summary=summary,
        options=options,
        exit_gates=gates,
        used_gemini=used_gemini,
        maps_grounded=maps_grounded,
    )


def _evaluate_ride_signals(
    source_name: str,
    dest_name: str,
    observed_stops: int,
    observed_duration_s: int,
    ticket: TicketInfo,
) -> tuple[str, str, int, int, float]:
    """Run 3-signal Proof-of-Ride check: ticket ID uniqueness, stop count, time consistency."""
    route = compute_metro_route(source_name, dest_name)
    if not route:
        return "rejected", "Could not resolve source/destination metro stations.", 0, 0, 0.0

    expected_stops = int(route["stops"])
    expected_duration_s = int(route["expected_duration_s"])
    distance_km = float(route["distance_km"])

    if not ticket.is_metro_ticket:
        return "rejected", "Uploaded image is not recognized as a Pune Metro ticket.", expected_stops, expected_duration_s, distance_km

    if ticket.ticket_id and ticket_already_used(ticket.ticket_id):
        return "rejected", "This ticket ID has already been redeemed for Green Miles.", expected_stops, expected_duration_s, distance_km

    stop_diff = abs(observed_stops - expected_stops)
    stop_ok = stop_diff <= max(2, round(expected_stops * 0.25))

    min_dur = max(60, round(expected_duration_s * 0.45))
    max_dur = max(300, round(expected_duration_s * 2.2))
    time_ok = min_dur <= observed_duration_s <= max_dur

    if ticket.confidence >= 0.7 and stop_ok and time_ok:
        return (
            "verified",
            "All 3 Proof-of-Ride signals passed (Ticket Vision + Motion Stops + Duration).",
            expected_stops,
            expected_duration_s,
            distance_km,
        )

    return (
        "pending",
        "Held in pending review (low ticket confidence or noisy train sensor trace).",
        expected_stops,
        expected_duration_s,
        distance_km,
    )


@app.post("/api/verify", response_model=VerifyResponse)
async def api_verify(
    rider_id: str = Form("aaji_demo"),
    source_station: str = Form(""),
    destination_station: str = Form(""),
    exit_destination: str = Form(""),
    observed_stops: int = Form(0),
    observed_duration_s: int = Form(0),
    manual_ticket_id: str = Form(""),
    off_peak: bool = Form(False),
    pooled_last_mile: bool = Form(False),
    ticket_image: UploadFile | None = File(None),
    user: AuthUserInfo = Depends(get_current_user),
) -> VerifyResponse:
    effective_rider_id = (
        user.rider_id if user.role == "user" else (rider_id or user.rider_id)
    )
    if rides_today_count(effective_rider_id) >= settings.daily_ride_cap:
        raise HTTPException(
            status_code=429,
            detail=f"Daily limit of {settings.daily_ride_cap} verified rides reached.",
        )

    used_gemini = False
    if ticket_image:
        img_bytes = await ticket_image.read()
        if len(img_bytes) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail="Ticket image exceeds 5 MB limit")
        ticket, used_gemini = verify_ticket_image(
            img_bytes, mime_type=ticket_image.content_type or "image/jpeg"
        )
        # Image bytes go out of scope immediately (never persisted to disk)
    else:
        clean_ticket_id = manual_ticket_id.strip()
        if clean_ticket_id:
            ticket = TicketInfo(
                is_metro_ticket=bool(source_station and destination_station),
                source_station=source_station or None,
                destination_station=destination_station or None,
                travel_datetime=datetime.now(timezone.utc).isoformat(),
                ticket_id=clean_ticket_id,
                confidence=0.88,
            )
        else:
            # No ticket image or manual ticket ID -> hold as pending (cannot auto-verify without evidence)
            ticket = TicketInfo(
                is_metro_ticket=bool(source_station and destination_station),
                source_station=source_station or None,
                destination_station=destination_station or None,
                travel_datetime=datetime.now(timezone.utc).isoformat(),
                ticket_id=None,
                confidence=0.45,
            )

    src = ticket.source_station or source_station
    dst = ticket.destination_station or destination_station
    status, reason, exp_stops, exp_dur, dist_km = _evaluate_ride_signals(
        src, dst, observed_stops, observed_duration_s, ticket
    )

    src_id = resolve_station_id(src) or src
    dst_id = resolve_station_id(dst) or dst
    ride_id = f"ride_{uuid.uuid4().hex[:10]}"
    ticket_hash = hash_ticket_id(ticket.ticket_id) if ticket.ticket_id and status != "rejected" else None

    if status != "rejected":
        save_ride(
            {
                "ride_id": ride_id,
                "rider_id": effective_rider_id,
                "ticket_hash": ticket_hash,
                "source_station": src_id,
                "destination_station": dst_id,
                "exit_destination": exit_destination,
                "distance_km": dist_km,
                "expected_stops": exp_stops,
                "observed_stops": observed_stops,
                "expected_duration_s": exp_dur,
                "observed_duration_s": observed_duration_s,
                "status": status,
                "confidence": ticket.confidence,
                "off_peak": off_peak,
                "pooled_last_mile": pooled_last_mile,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    return VerifyResponse(
        ride_id=ride_id,
        status=status,  # type: ignore[arg-type]
        reason=reason,
        ticket=ticket,
        expected_stops=exp_stops,
        observed_stops=observed_stops,
        expected_duration_s=exp_dur,
        observed_duration_s=observed_duration_s,
        distance_km=dist_km,
        used_gemini=used_gemini,
    )


@app.post("/api/miles", response_model=MilesResponse)
def api_miles(
    req: MilesRequest,
    user: AuthUserInfo = Depends(get_current_user),
) -> MilesResponse:
    ride = get_ride(req.ride_id)
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    if user.role == "user" and ride["rider_id"] != user.rider_id:
        raise HTTPException(status_code=403, detail="Cannot claim miles for another rider.")

    effective_rider_id = (
        user.rider_id if user.role == "user" else (req.rider_id or ride["rider_id"])
    )
    wallet = get_or_create_wallet(effective_rider_id, req.baseline_mode)
    if ride["status"] != "verified":
        return MilesResponse(
            ride_id=req.ride_id,
            rider_id=effective_rider_id,
            status=ride["status"],
            co2_saved_kg=0.0,
            miles_earned=0,
            multiplier=1.0,
            total_miles_balance=wallet["total_miles"],
            total_co2_saved_kg=wallet["total_co2_kg"],
            streak_days=wallet["streak_days"],
            carbon_story="Ride is pending verification; Green Miles will credit once confirmed.",
        )

    co2_kg, miles, mult = calculate_green_miles(
        distance_km=float(ride["distance_km"]),
        baseline_mode=req.baseline_mode,
        off_peak=req.off_peak,
        pooled=req.pooled_last_mile,
        streak_days=int(wallet["streak_days"]),
    )
    updated_wallet = credit_ride_miles(
        ride_id=req.ride_id,
        rider_id=effective_rider_id,
        co2_saved_kg=co2_kg,
        miles_earned=miles,
        off_peak=req.off_peak,
        pooled=req.pooled_last_mile,
    )
    stations = get_all_stations()
    src_name = stations.get(ride["source_station"], {}).get("name", {}).get("en", ride["source_station"])
    dst_name = stations.get(ride["destination_station"], {}).get("name", {}).get("en", ride["destination_station"])
    story = generate_carbon_story(co2_kg, miles, src_name, dst_name, req.language)

    return MilesResponse(
        ride_id=req.ride_id,
        rider_id=effective_rider_id,
        status="credited",
        co2_saved_kg=co2_kg,
        miles_earned=miles,
        multiplier=mult,
        total_miles_balance=updated_wallet["total_miles"],
        total_co2_saved_kg=updated_wallet["total_co2_kg"],
        streak_days=updated_wallet["streak_days"],
        carbon_story=story,
    )


@app.get("/api/wallet/{rider_id}")
def api_wallet(
    rider_id: str,
    user: AuthUserInfo = Depends(get_current_user),
) -> dict[str, Any]:
    if rider_id != user.rider_id:
        raise HTTPException(status_code=403, detail="Cannot view another commuter's wallet.")
    return get_wallet_history(rider_id)


@app.get("/api/rewards/catalog", response_model=list[RewardCatalogItem])
def api_rewards_catalog(_: AuthUserInfo = Depends(get_current_user)) -> list[RewardCatalogItem]:
    return [RewardCatalogItem(**item) for item in REWARD_CATALOG]


@app.post("/api/rewards/redeem", response_model=RedeemRewardResponse)
def api_rewards_redeem(
    req: RedeemRewardRequest,
    user: AuthUserInfo = Depends(get_current_user),
) -> RedeemRewardResponse:
    reward = get_reward_by_id(req.reward_id)
    if not reward:
        raise HTTPException(status_code=404, detail=f"Unknown reward: {req.reward_id}")
    effective_rider_id = (
        user.rider_id if user.role == "user" else (req.rider_id or user.rider_id)
    )
    try:
        result = redeem_reward(
            rider_id=effective_rider_id,
            reward_id=reward["reward_id"],
            reward_title=reward["title"],
            miles_cost=int(reward["miles_cost"]),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RedeemRewardResponse(**result)


@app.get("/api/admin/rides/pending", response_model=list[PendingRideItem])
def api_admin_pending_rides(
    _: AuthUserInfo = Depends(require_admin),
) -> list[PendingRideItem]:
    return [PendingRideItem(**item) for item in get_pending_rides()]


@app.post("/api/admin/rides/{ride_id}/review", response_model=RideReviewResponse)
def api_admin_review_ride(
    ride_id: str,
    req: RideReviewRequest,
    _: AuthUserInfo = Depends(require_admin),
) -> RideReviewResponse:
    ride = get_ride(ride_id)
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    if ride["status"] in {"verified", "rejected"}:
        return RideReviewResponse(
            ride_id=ride_id,
            status=ride["status"],
            miles_credited=0,
            co2_saved_kg=0.0,
            already_reviewed=True,
            message=f"Ride already marked {ride['status']}.",
        )

    if req.decision == "reject":
        update_ride_status(ride_id, "rejected")
        return RideReviewResponse(
            ride_id=ride_id,
            status="rejected",
            miles_credited=0,
            co2_saved_kg=0.0,
            already_reviewed=False,
            message=req.reason.strip() or "Ride rejected by admin moderation.",
        )

    wallet = get_or_create_wallet(ride["rider_id"])
    co2_kg, miles, _ = calculate_green_miles(
        distance_km=float(ride["distance_km"]),
        baseline_mode=wallet.get("baseline_mode", "cng_auto"),
        off_peak=bool(ride.get("off_peak", False)),
        pooled=bool(ride.get("pooled_last_mile", False)),
        streak_days=int(wallet.get("streak_days", 1)),
    )
    update_ride_status(ride_id, "verified")
    credit_ride_miles(
        ride_id=ride_id,
        rider_id=ride["rider_id"],
        co2_saved_kg=co2_kg,
        miles_earned=miles,
        off_peak=bool(ride.get("off_peak", False)),
        pooled=bool(ride.get("pooled_last_mile", False)),
    )
    return RideReviewResponse(
        ride_id=ride_id,
        status="verified",
        miles_credited=miles,
        co2_saved_kg=co2_kg,
        already_reviewed=False,
        message=f"Ride approved and +{miles} Green Miles credited.",
    )


@app.post("/api/pool/join", response_model=PoolJoinResponse)
def api_pool_join(
    req: PoolJoinRequest,
    user: AuthUserInfo = Depends(get_current_user),
) -> PoolJoinResponse:
    if user.role == "user":
        req = req.model_copy(update={"rider_id": user.rider_id})
    return join_metro_pool(req)


@app.get("/api/pool/status/{station_id}")
def api_pool_status(
    station_id: str,
    _: AuthUserInfo = Depends(get_current_user),
) -> dict[str, Any]:
    return {"station_id": station_id, "clusters": get_active_pool_status(station_id)}


@app.post("/api/admin/auth", response_model=AdminAuthResponse)
def api_admin_auth(
    req: AdminAuthRequest, request: Request, response: Response
) -> AdminAuthResponse:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    client_ip = forwarded or (request.client.host if request.client else "global")
    token, _, _ = login_admin(
        settings.admin_username, req.passcode, client_key=client_ip
    )
    set_session_cookie(response, token)
    return AdminAuthResponse(authenticated=True, message="Admin access granted.")


@app.get("/api/dashboard/analytics")
def api_dashboard_analytics(
    _: AuthUserInfo = Depends(require_admin),
) -> dict[str, Any]:
    """Return strictly aggregated, non-identifying analytics for admin dashboard."""
    return get_anonymous_dashboard_analytics(min_group_size=5)


@app.get("/api/insights", response_model=InsightsResponse)
def api_insights(
    report_type: str = Query("operator", alias="type", pattern="^(operator|employer)$"),
    _: AuthUserInfo = Depends(require_admin),
) -> InsightsResponse:
    aggregated = get_aggregated_insights_data(min_group_size=5)
    markdown, used_gemini = generate_insights(report_type, aggregated)
    stats = (
        aggregated["station_groups"]
        if report_type == "operator"
        else aggregated["employer_groups"]
    )
    return InsightsResponse(
        report_type=report_type,  # type: ignore[arg-type]
        markdown_report=markdown,
        total_verified_rides=aggregated["total_verified_rides"],
        total_co2_saved_kg=aggregated["total_co2_saved_kg"],
        station_stats=stats,
        k_anonymity_min_group=5,
        used_gemini=used_gemini,
    )


@app.post("/api/sync")
def api_sync(
    rides: list[SyncRideItem],
    user: AuthUserInfo = Depends(get_current_user),
) -> dict[str, Any]:
    """Sync offline-queued rides from IndexedDB when network returns, enforcing cap & ticket policy."""
    synced = []
    cap_tracker: dict[str, int] = {}
    for item in rides:
        effective_rider_id = (
            user.rider_id if user.role == "user" else (item.rider_id or user.rider_id)
        )
        if effective_rider_id not in cap_tracker:
            cap_tracker[effective_rider_id] = rides_today_count(effective_rider_id)

        raw_ticket = (item.ticket_id or "").strip()
        if raw_ticket and ticket_already_used(raw_ticket):
            synced.append({"client_ride_id": item.client_ride_id, "status": "duplicate"})
            continue

        if cap_tracker[effective_rider_id] >= settings.daily_ride_cap:
            synced.append(
                {
                    "client_ride_id": item.client_ride_id,
                    "status": "rejected",
                    "reason": f"Daily limit of {settings.daily_ride_cap} verified rides reached.",
                }
            )
            continue

        has_ticket = bool(raw_ticket)
        ticket = TicketInfo(
            is_metro_ticket=True,
            source_station=item.source_station,
            destination_station=item.destination_station,
            ticket_id=raw_ticket or None,
            confidence=0.85 if has_ticket else 0.45,
        )
        status, reason, exp_stops, exp_dur, dist_km = _evaluate_ride_signals(
            item.source_station,
            item.destination_station,
            item.observed_stops,
            item.observed_duration_s,
            ticket,
        )
        ride_id = f"ride_{uuid.uuid4().hex[:10]}"
        if status != "rejected":
            save_ride(
                {
                    "ride_id": ride_id,
                    "rider_id": effective_rider_id,
                    "ticket_hash": hash_ticket_id(raw_ticket) if raw_ticket else None,
                    "source_station": resolve_station_id(item.source_station) or item.source_station,
                    "destination_station": resolve_station_id(item.destination_station) or item.destination_station,
                    "exit_destination": item.exit_destination or "",
                    "distance_km": dist_km,
                    "expected_stops": exp_stops,
                    "observed_stops": item.observed_stops,
                    "expected_duration_s": exp_dur,
                    "observed_duration_s": item.observed_duration_s,
                    "status": status,
                    "confidence": ticket.confidence,
                    "off_peak": item.off_peak,
                    "pooled_last_mile": item.pooled_last_mile,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            )
        if status == "verified":
            cap_tracker[effective_rider_id] += 1
            wallet = get_or_create_wallet(effective_rider_id, item.baseline_mode)
            co2, miles, _ = calculate_green_miles(
                dist_km, item.baseline_mode, item.off_peak, item.pooled_last_mile, wallet["streak_days"]
            )
            credit_ride_miles(ride_id, effective_rider_id, co2, miles, item.off_peak, item.pooled_last_mile)
        synced.append({"client_ride_id": item.client_ride_id, "ride_id": ride_id, "status": status, "reason": reason})
    return {"synced": synced}


@app.post("/api/safety/track", response_model=SafetyTrackResponse)
def api_safety_track(
    req: SafetyTrackRequest,
    user: AuthUserInfo = Depends(get_current_user),
) -> SafetyTrackResponse:
    session_id = (req.session_id or "").strip() or f"trk_{uuid.uuid4().hex[:10]}"
    existing = get_safety_session(session_id)
    if existing and existing["rider_id"] != user.rider_id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Cannot modify another rider's safety session.")

    effective_rider_id = user.rider_id if user.role == "user" else (req.rider_id or user.rider_id)
    session = upsert_safety_session(
        {
            "session_id": session_id,
            "rider_id": effective_rider_id,
            "rider_name": req.rider_name,
            "mode": req.mode,
            "guardian_name": req.guardian_name,
            "guardian_phone": req.guardian_phone,
            "source_station": req.source_station,
            "destination_station": req.destination_station,
            "current_station": req.current_station,
            "stops_completed": req.stops_completed,
            "total_stops": req.total_stops,
            "lat": req.lat,
            "lng": req.lng,
            "sos_active": req.sos_active,
            "status_note": req.status_note,
        }
    )
    return SafetyTrackResponse(
        session_id=session_id,
        share_url=f"/live/{session['public_token']}",
        sos_active=bool(session["sos_active"]),
        updated_at=session["updated_at"],
        session=session,
    )


@app.get("/api/safety/track/{session_id}")
def api_get_safety_track(
    session_id: str,
    user: AuthUserInfo = Depends(get_current_user),
) -> dict[str, Any]:
    session = get_safety_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Tracking session not found")
    if session["rider_id"] != user.rider_id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to view this safety session.")
    return session


@app.post("/api/safety/sos/{session_id}/resolve")
def api_resolve_safety_sos(
    session_id: str,
    user: AuthUserInfo = Depends(get_current_user),
) -> dict[str, Any]:
    existing = get_safety_session(session_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Tracking session not found")
    if existing["rider_id"] != user.rider_id and user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to resolve another rider's SOS.")
    session = resolve_safety_sos(session_id)
    return {"resolved": True, "session": session}


@app.get("/api/live-share/{token}")
def api_public_live_share(token: str) -> dict[str, Any]:
    """Public live tracking JSON endpoint using unguessable token; strips all PII."""
    public_data = get_safety_session_public(token)
    if not public_data:
        raise HTTPException(status_code=404, detail="Live tracking link is invalid or expired.")
    return public_data


@app.get("/api/tourism/destinations")
def api_tourism_destinations() -> dict[str, Any]:
    return get_tourism_data()


@app.post("/api/tourism/plan")
def api_tourism_plan(req: TourismPlanRequest) -> dict[str, Any]:
    tourism = get_tourism_data()
    dest = next((d for d in tourism.get("destinations", []) if d["id"] == req.destination_id), None)
    if not dest:
        raise HTTPException(status_code=404, detail="Tourism destination not found")

    nearest = None
    src_id = resolve_station_id(req.source_station) if req.source_station else None
    if not src_id and req.lat is not None and req.lng is not None:
        nearest = find_nearest_station(req.lat, req.lng)
        if nearest:
            src_id = nearest["station_id"]
    if not src_id:
        src_id = "PINK_SPPU"

    route = compute_metro_route(src_id, dest["station_id"])
    stations = get_all_stations()
    route_station_ids = set(route["station_ids"]) if route else {src_id, dest["station_id"]}

    # Collect recommended cafes, restaurants & sights along the route + destination
    spots_seen: set[str] = set()
    recommended_spots: list[dict[str, Any]] = []
    for spot in dest.get("nearby_spots", []):
        if spot["name"] not in spots_seen:
            spots_seen.add(spot["name"])
            st_name = stations.get(spot["station_id"], {}).get("name", {}).get(req.language) or stations.get(spot["station_id"], {}).get("name", {}).get("en", spot["station_id"])
            recommended_spots.append({**spot, "station_name": st_name, "is_on_route": spot["station_id"] in route_station_ids})

    for spot in tourism.get("corridor_highlights", []):
        if spot["station_id"] in route_station_ids and spot["name"] not in spots_seen:
            spots_seen.add(spot["name"])
            st_name = stations.get(spot["station_id"], {}).get("name", {}).get(req.language) or stations.get(spot["station_id"], {}).get("name", {}).get("en", spot["station_id"])
            recommended_spots.append({**spot, "station_name": st_name, "is_on_route": True})

    # Also include nearby spots from other destinations whose station is on this route
    for other in tourism.get("destinations", []):
        if other["id"] == dest["id"]:
            continue
        for spot in other.get("nearby_spots", []):
            if spot["station_id"] in route_station_ids and spot["name"] not in spots_seen:
                spots_seen.add(spot["name"])
                st_name = stations.get(spot["station_id"], {}).get("name", {}).get(req.language) or stations.get(spot["station_id"], {}).get("name", {}).get("en", spot["station_id"])
                recommended_spots.append({**spot, "station_name": st_name, "is_on_route": True})

    return {
        "destination": dest,
        "source_station_id": src_id,
        "source_station_name": stations.get(src_id, {}).get("name", {}).get(req.language) or stations.get(src_id, {}).get("name", {}).get("en", src_id),
        "exit_station_name": stations.get(dest["station_id"], {}).get("name", {}).get(req.language) or stations.get(dest["station_id"], {}).get("name", {}).get("en", dest["station_id"]),
        "nearest_from_gps": nearest,
        "metro_route": route,
        "recommended_spots": recommended_spots,
    }


def _render_public_live_page(token: str) -> HTMLResponse:
    session = get_safety_session_public(token)
    if not session:
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;padding:24px;'><h2>Live tracking link is invalid or expired</h2></body></html>",
            status_code=404,
        )
    sos = bool(session["sos_active"])
    mode_label = "Student Mode" if session["mode"] == "student" else ("Ladies Mode" if session["mode"] == "ladies" else "Ride Share")
    cur = html.escape(str(session["current_station"] or session["source_station"] or "In Transit"))
    dst = html.escape(str(session["destination_station"] or "—"))
    note = html.escape(str(session["status_note"] or "On board Pune Metro"))
    maps_link = ""
    if session.get("lat") is not None and session.get("lng") is not None:
        maps_link = (
            f"<p><a href='https://maps.google.com/?q={session['lat']},{session['lng']}' "
            f"target='_blank' rel='noopener noreferrer'>Open GPS Location in Google Maps</a></p>"
        )
    banner_bg = "#b91c1c" if sos else "#0f766e"
    banner_txt = "🚨 SOS ALERT ACTIVE — Immediate Attention Needed" if sos else f"📍 Live {mode_label} Tracking"
    safe_token = html.escape(token, quote=True)
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Saathi Live Track</title>
</head>
<body style="font-family:system-ui,sans-serif;background:#f8fafc;color:#0f172a;margin:0;padding:20px;">
  <div style="max-width:520px;margin:0 auto;background:#fff;border-radius:12px;border:1px solid #e2e8f0;overflow:hidden;box-shadow:0 4px 16px rgba(15,23,42,.06);">
    <div id="liveBanner" style="background:{banner_bg};color:#fff;padding:16px 20px;font-weight:700;font-size:17px;">{banner_txt}</div>
    <div style="padding:20px;line-height:1.6;">
      <p><strong>Mode:</strong> {mode_label}</p>
      <p><strong>Current Station:</strong> <span id="liveCur">{cur}</span></p>
      <p><strong>Destination:</strong> <span id="liveDst">{dst}</span></p>
      <p><strong>Progress:</strong> <span id="liveProg">{session['stops_completed']} of {session['total_stops']}</span> stops</p>
      <p><strong>Status:</strong> <span id="liveNote">{note}</span></p>
      <div id="liveMaps">{maps_link}</div>
      <p style="font-size:12px;color:#64748b;">Last updated: <span id="liveUpd">{html.escape(str(session['updated_at']))}</span> • Live updates every 5s</p>
      <p style="font-size:13px;color:#475569;">Pune Metro Helpline: <strong>1800-270-5501</strong> • Emergency: <strong>112</strong></p>
    </div>
  </div>
  <script>
    setInterval(async () => {{
      try {{
        const r = await fetch("/api/live-share/{safe_token}");
        if (!r.ok) return;
        const d = await r.json();
        document.getElementById("liveCur").textContent = d.current_station || d.source_station || "In Transit";
        document.getElementById("liveDst").textContent = d.destination_station || "—";
        document.getElementById("liveProg").textContent = `${{d.stops_completed}} of ${{d.total_stops}}`;
        document.getElementById("liveNote").textContent = d.status_note || "On board Pune Metro";
        document.getElementById("liveUpd").textContent = d.updated_at || "";
        const b = document.getElementById("liveBanner");
        b.style.background = d.sos_active ? "#b91c1c" : "#0f766e";
        b.textContent = d.sos_active ? "🚨 SOS ALERT ACTIVE — Immediate Attention Needed" : "📍 Live {mode_label} Tracking";
        if (d.lat != null && d.lng != null) {{
          document.getElementById("liveMaps").innerHTML = `<p><a href="https://maps.google.com/?q=${{encodeURIComponent(d.lat)}},${{encodeURIComponent(d.lng)}}" target="_blank" rel="noopener noreferrer">Open GPS Location in Google Maps</a></p>`;
        }}
      }} catch {{}}
    }}, 5000);
  </script>
</body>
</html>"""
    return HTMLResponse(body)


@app.get("/live/{token}", response_class=HTMLResponse)
def live_share_page(token: str) -> HTMLResponse:
    return _render_public_live_page(token)


@app.get("/track/{token}", response_class=HTMLResponse)
def track_page(token: str) -> HTMLResponse:
    return _render_public_live_page(token)


@app.get("/sw.js")
def service_worker() -> FileResponse:
    return FileResponse(
        FRONTEND_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/"},
    )


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
