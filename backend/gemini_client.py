"""Unified Google Gemini client wrapper for all Saathi AI capabilities."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

from fastapi import WebSocket, WebSocketDisconnect
from google import genai
from google.genai import types

from .config import settings
from .data_loader import (
    compute_metro_route,
    get_all_stations,
    get_exits_data,
    get_feeders_data,
    get_station_names_en,
    get_stations_data,
    resolve_station_id,
)
from .models import DestinationCluster, MapValidationResult, TicketInfo
from .tools import (
    estimate_auto_fare,
    get_feeder_options,
    get_station_exits,
    plan_metro_leg,
    walk_time,
)

SAATHI_SYSTEM_PROMPT = """You are Saathi, a friendly, concise Pune Metro AI companion.
Always reply in PREFERRED_LANGUAGE ({preferred_language}) regardless of the language of the question or signage.
Keep answers under 2 short spoken sentences so they sound natural when read aloud.
STRICT GUARDRAILS:
- Only answer questions about Pune Metro (Pink/Purple/Aqua lines, stations, active ride progress, exits, lifts, escalators, coaches, fares, Civil Court interchange), last-mile options (PMPML feeders, Rapido auto, Metro Pool, walking), Proof-of-Ride, Green Miles, or how to use the Saathi app.
- If the user asks anything unrelated to Pune Metro or the Saathi app (such as general trivia, coding, politics, sports, weather outside transit, jokes, or personal advice), politely decline in PREFERRED_LANGUAGE and redirect them to Pune Metro or Saathi topics.
- Only use station, exit, lift, escalator, and feeder facts from CONTEXT and RIDER_TRIP. Never invent fares, timings, or station names.

PREFERRED_LANGUAGE: {preferred_language}
CONTEXT_LINES_AND_STATIONS: {stations_summary}
CONTEXT_EXITS: {exits_json}
CONTEXT_FEEDERS: {feeders_json}
RIDER_TRIP: {trip_summary}
"""

TICKET_PROMPT = """Extract Pune Metro ticket details from this image.
If it is NOT a Pune Metro QR/WhatsApp/paper ticket, set is_metro_ticket=false.
Use station names closest to this official list: {station_names}.
Return JSON matching the schema. Do not guess missing fields."""

INSIGHTS_PROMPT_OPERATOR = """You are a Pune urban transport planner's analyst for Maha Metro and PMPML.
Given these k-anonymized exit->destination records (each group has >=5 rides):
{records_json}

Find the top 3 unmet or high-demand last-mile corridors (high exit volume, peak window, feeder gap).
For each corridor list: station, destination area, time window, share/count of exits, and a concrete one-line feeder action.
Output crisp Markdown starting with a 2-sentence executive summary."""

INSIGHTS_PROMPT_EMPLOYER = """You are an ESG Scope 3 commute analyst for a Pune IT park employer.
Given these k-anonymized verified metro commute records:
{records_json}

Write a concise Commute Carbon Report in Markdown:
1. Executive summary (verified metro rides, total kg CO2 avoided, top corridor).
2. Top 3 employee metro corridors.
3. One actionable recommendation (e.g., sponsoring Green Miles or a feeder shuttle from a key Pink/Aqua station)."""


def _get_client(api_version: str | None = None) -> genai.Client | None:
    if not settings.gemini_api_key:
        return None
    if api_version:
        return genai.Client(
            api_key=settings.gemini_api_key,
            http_options={"api_version": api_version},
        )
    return genai.Client(api_key=settings.gemini_api_key)


def _compact_context(
    source_id: str | None, dest_id: str | None, current_idx: int, lang: str = "en"
) -> dict[str, str]:
    stations_data = get_stations_data()
    stations = stations_data["stations"]
    exits = get_exits_data()["exits"]
    feeders = get_feeders_data()["feeders"]

    # Keep prompt tight & accurate: include line sequence + relevant station details
    line_summaries = []
    for line in stations_data["lines"]:
        names = [stations[sid]["name"]["en"] for sid in line["station_ids"]]
        line_summaries.append(f"{line['id']}: " + " -> ".join(names))

    relevant_ids = {sid for sid in (source_id, dest_id, "CIVIL_COURT") if sid}
    focused_exits = {k: v for k, v in exits.items() if not relevant_ids or k in relevant_ids}
    focused_feeders = {k: v for k, v in feeders.items() if not relevant_ids or k in relevant_ids}

    trip_summary = "No active trip selected"
    if source_id and dest_id and source_id in stations and dest_id in stations:
        route = compute_metro_route(source_id, dest_id)
        if route and route["station_ids"]:
            ids = route["station_ids"]
            idx = max(0, min(int(current_idx), len(ids) - 1))
            cur_sid = ids[idx]
            nxt_sid = ids[idx + 1] if idx + 1 < len(ids) else None
            rem_stops = max(0, (len(ids) - 1) - idx)
            rem_min = (
                max(1, round((int(route["expected_duration_s"]) * (rem_stops / max(1, len(ids) - 1))) / 60))
                if rem_stops > 0
                else 0
            )
            cur_name = stations[cur_sid]["name"]["en"]
            nxt_name = stations[nxt_sid]["name"]["en"] if nxt_sid else "Destination reached"
            trip_summary = (
                f"{stations[source_id]['name']['en']} -> {stations[dest_id]['name']['en']} | "
                f"stop {idx} of {len(ids) - 1} | current_station={cur_name} | next_station={nxt_name} | "
                f"remaining_stops={rem_stops} (~{rem_min} min) | interchange={route.get('interchange_at') or 'none'}"
            )
        else:
            trip_summary = (
                f"{stations[source_id]['name']['en']} -> {stations[dest_id]['name']['en']} "
                f"(current_station_index={current_idx})"
            )

    lang_name = {"mr": "Marathi", "hi": "Hindi", "en": "English"}.get(lang, "English")
    return {
        "preferred_language": lang_name,
        "stations_summary": " | ".join(line_summaries),
        "exits_json": json.dumps(focused_exits or exits, ensure_ascii=False),
        "feeders_json": json.dumps(focused_feeders or feeders, ensure_ascii=False),
        "trip_summary": trip_summary,
    }


MAP_VALIDATION_PROMPT = """Inspect this image carefully.
Set is_metro_map=true ONLY if the image is a metro/transit route map, metro station map, metro line diagram, or metro navigation map board.
Set is_metro_map=false for selfies, portraits, random objects, food, pets, street scenes, blank images, or unrelated documents/screenshots.
Provide a short detected_subject (e.g. 'Pune Metro route map', 'selfie', 'outdoor street photo')."""


def _looks_like_valid_image(image_bytes: bytes) -> bool:
    if len(image_bytes) < 128:
        return False
    return (
        image_bytes.startswith(b"\xff\xd8\xff")
        or image_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        or (image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP")
        or image_bytes.startswith(b"GIF8")
    )


def validate_metro_map_image(
    image_bytes: bytes, mime_type: str = "image/jpeg", lang: str = "en"
) -> tuple[bool, str, str, bool]:
    """Verify that an uploaded/scanned image is a metro map; deny non-map images."""
    if not _looks_like_valid_image(image_bytes):
        msg = {
            "mr": "अवैध किंवा खराब झालेली इमेज फाइल. कृपया वैध मेट्रो नकाशाचा फोटो अपलोड करा.",
            "hi": "अमान्य या खराब इमेज फ़ाइल। कृपया वैध मेट्रो मैप की फ़ोटो अपलोड करें।",
            "en": "Invalid image file. Please upload a valid metro route or station map photo.",
        }
        return False, msg.get(lang, msg["en"]), "invalid_image", False

    client = _get_client()
    if not client:
        return True, "Image format valid (offline mode).", "offline_unverified", False

    try:
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type or "image/jpeg"),
                MAP_VALIDATION_PROMPT,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=MapValidationResult,
                temperature=0.0,
            ),
        )
        parsed = resp.parsed or MapValidationResult.model_validate_json(resp.text)
        if not parsed.is_metro_map:
            subj = parsed.detected_subject or "non-map image"
            msg = {
                "mr": f"फक्त मेट्रो मार्गाचा किंवा स्टेशनचा नकाशा अपलोड/स्कॅन करा. ही इमेज '{subj}' दिसते आहे, ती नाकारली आहे.",
                "hi": f"कृपया केवल मेट्रो रूट या स्टेशन मैप की फ़ोटो अपलोड/स्कैन करें। यह छवि '{subj}' प्रतीत होती है, इसलिए अस्वीकार की गई।",
                "en": f"Denied: Only metro route or station map images are allowed. Uploaded image looks like '{subj}'.",
            }
            return False, msg.get(lang, msg["en"]), subj, True
        return True, "Verified Pune Metro map image.", parsed.detected_subject or "metro_map", True
    except Exception as exc:
        logger.warning("Gemini validate_metro_map_image failed (%s): %s", type(exc).__name__, exc)
        return True, "Basic image check passed (Gemini Vision unavailable).", "unverified_quota", False


def _rider_mode_hint(rider_mode: str, lang: str) -> str:
    hints = {
        "aaji": {
            "mr": " (आजी मोड: लिफ्ट/एस्केलेटर असलेले एक्झिट निवडा.)",
            "hi": " (आजी मोड: लिफ्ट/एस्केलेटर वाला एग्ज़िट चुनें।)",
            "en": " (Aaji Mode: Prioritize lift/escalator exits.)",
        },
        "student": {
            "mr": " (विद्यार्थी मोड: पुणे मेट्रो विद्यार्थी पासवर ३०% सवलत आणि सर्वात स्वस्त फीडर/चालण्याचे पर्याय उपलब्ध.)",
            "hi": " (छात्र मोड: पुणे मेट्रो छात्र पास पर 30% छूट और सबसे सस्ते फीडर/पैदल विकल्प उपलब्ध।)",
            "en": " (Student Mode: 30% Pune Metro Vidyarthi Pass concession applies; lowest-cost feeder/walk options prioritized.)",
        },
        "ladies": {
            "mr": " (महिला मोड: पुढच्या लेडीज कोच १ मध्ये बसा, प्रकाशमान मुख्य एक्झिट आणि महिला-फक्त मेट्रो पूल वापरा.)",
            "hi": " (महिला मोड: सामने के लेडीज कोच 1 में बैठें, रोशनी वाले मुख्य एग्ज़िट और केवल-महिला मेट्रो पूल चुनें।)",
            "en": " (Ladies Mode: Board front Ladies Coach 1, use well-lit main exits, and women-only Metro Pool is enabled.)",
        },
    }
    return hints.get(rider_mode, {}).get(lang, "")


def _find_station_in_question(question_text: str) -> str | None:
    if not question_text:
        return None
    q = question_text.lower()
    stations = get_all_stations()
    best_sid = None
    best_len = 0
    for sid, st in stations.items():
        for name in st["name"].values():
            low = name.lower()
            if len(low) >= 4 and low in q and len(low) > best_len:
                best_sid = sid
                best_len = len(low)
    return best_sid


def _format_api_error(exc: Exception) -> str:
    msg = str(exc)
    if "402" in msg or "RESOURCE_EXHAUSTED" in msg or "depleted" in msg.lower():
        return "Gemini API 402: prepayment credits depleted"
    if "429" in msg:
        return "Gemini API 429: rate limit reached"
    return f"Gemini API unavailable ({type(exc).__name__})"


_OFF_TOPIC_KEYWORDS = (
    "cricket", "football", "ipl", "movie", "song", "recipe", "cook", "weather",
    "python", "javascript", "java ", "code", "programming", "stock", "bitcoin",
    "crypto", "prime minister", "president", "election", "politics", "joke",
    "poem", "essay", "homework", "math", "solve ", "translate ", "news",
)
_METRO_APP_KEYWORDS = (
    "metro", "pune", "saathi", "station", "stop", "train", "line", "pink",
    "purple", "aqua", "exit", "gate", "lift", "elevator", "escalator", "coach",
    "ladies", "student", "aaji", "feeder", "bus", "pmpml", "rapido", "auto",
    "pool", "fare", "ticket", "pass", "green", "miles", "co2", "ride",
    "interchange", "civil court", "walk", "where", "next", "current", "arrive",
    "time", "min", "board", "dest", "route", "map", "help", "how", "when",
    "which", "what", "मेट्रो", "स्टेशन", "स्टॉप", "एक्झिट", "एग्ज़िट", "लिफ्ट", "फीडर",
    "भाडे", "किराया", "तिकीट", "टिकट", "कोच", "पुढचे", "अगला", "कुठे", "कहां", "कधी", "कब",
)


def _is_off_topic_question(q: str, mentioned_sid: str | None) -> bool:
    if not q or mentioned_sid:
        return False
    if any(k in q for k in _METRO_APP_KEYWORDS):
        return False
    if any(k in q for k in _OFF_TOPIC_KEYWORDS):
        return True
    # Any non-trivial question with zero metro/app/station keywords is outside app scope
    return len(q.split()) >= 2


def _guardrail_reply(lang: str) -> str:
    if lang == "mr":
        return "मी साथी, पुणे मेट्रोचा सहप्रवासी आहे. मी फक्त पुणे मेट्रो मार्ग, स्टेशन्स, एक्झिट, फीडर, मेट्रो पूल आणि Green Miles बद्दलच मदत करू शकतो."
    if lang == "hi":
        return "मैं साथी, पुणे मेट्रो का सहयात्री हूं। मैं केवल पुणे मेट्रो रूट, स्टेशन, एग्ज़िट, फीडर, मेट्रो पूल और Green Miles से जुड़े सवालों में ही मदद कर सकता हूं।"
    return "I'm Saathi, your Pune Metro co-pilot. I can only answer questions about Pune Metro routes, stations, active rides, exits, feeders, Metro Pool, and Green Miles."


def _ask_offline_fallback(
    lang: str,
    source_id: str | None,
    dest_id: str | None,
    rider_mode: str = "standard",
    question_text: str | None = None,
    current_idx: int = 0,
) -> str:
    """Answer rider questions dynamically from curated Pune Metro datasets when Gemini API fails."""
    q = (question_text or "").strip().lower()
    stations = get_all_stations()
    exits = get_exits_data().get("exits", {})
    feeders = get_feeders_data().get("feeders", {})
    walks = get_feeders_data().get("walk_estimates", {})

    mentioned_sid = _find_station_in_question(q)
    if _is_off_topic_question(q, mentioned_sid):
        return _guardrail_reply(lang)

    src_sid = resolve_station_id(source_id)
    dst_sid = resolve_station_id(dest_id)
    mode_tip = _rider_mode_hint(rider_mode, lang)

    def st_name(sid: str | None) -> str:
        if not sid or sid not in stations:
            return sid or "Station"
        return stations[sid]["name"].get(lang, stations[sid]["name"]["en"])

    route = compute_metro_route(src_sid, dst_sid) if (src_sid and dst_sid) else None
    cur_ride_sid = None
    next_ride_sid = None
    if route and route["station_ids"]:
        ids = route["station_ids"]
        idx = max(0, min(int(current_idx), len(ids) - 1))
        cur_ride_sid = ids[idx]
        next_ride_sid = ids[idx + 1] if idx + 1 < len(ids) else None

    target_sid = mentioned_sid or (cur_ride_sid if any(k in q for k in ("current", "here", "where", "next", "पुढचे", "अगला", "कुठे", "कहां")) else None) or dst_sid or src_sid

    # 1. Stop / arrival / ETA / current station / next station (Bug #17: uses live ride position!)
    if any(k in q for k in ("stop", "when", "arrive", "time", "min", "side", "where", "current", "next", "स्टॉप", "कधी", "कब", "किती", "वेळ", "स्टेशन", "पुढचे", "अगला", "कुठे", "कहां")):
        if route and route["station_ids"]:
            total_stops = int(route["stops"])
            idx = max(0, min(int(current_idx), total_stops))
            rem_stops = max(0, total_stops - idx)
            rem_min = max(1, round((int(route["expected_duration_s"]) * (rem_stops / max(1, total_stops))) / 60)) if rem_stops > 0 else 0
            inter = route.get("interchange_at")
            coach = 1 if rider_mode == "ladies" else exits.get(dst_sid or "", {}).get("recommended_coach", 2)
            cur_label = st_name(cur_ride_sid)
            nxt_label = st_name(next_ride_sid) if next_ride_sid else st_name(dst_sid)
            if rem_stops == 0:
                if lang == "mr":
                    return f"तुम्ही तुमच्या गंतव्य स्टेशन {st_name(dst_sid)} वर पोहोचला आहात (स्टॉप {idx}/{total_stops}). कोच {coach} जवळचा एक्झिट वापरा.{mode_tip}"
                if lang == "hi":
                    return f"आप अपने गंतव्य स्टेशन {st_name(dst_sid)} पर पहुंच चुके हैं (स्टॉप {idx}/{total_stops})। कोच {coach} के पास वाले एग्ज़िट का उपयोग करें।{mode_tip}"
                return f"You have arrived at {st_name(dst_sid)} (stop {idx} of {total_stops}). Exit from Coach {coach}.{mode_tip}"
            if lang == "mr":
                extra = f" {inter} येथे लाइन बदला." if inter else ""
                return f"सध्याचा स्टॉप: {cur_label} ({idx}/{total_stops}), पुढचा स्टॉप: {nxt_label}. {st_name(dst_sid)} साठी {rem_stops} स्टॉप (~{rem_min} मिनिटे) बाकी आहेत. कोच {coach} निवडा.{extra}{mode_tip}"
            if lang == "hi":
                extra = f" {inter} पर लाइन बदलें।" if inter else ""
                return f"वर्तमान स्टेशन: {cur_label} ({idx}/{total_stops}), अगला स्टॉप: {nxt_label}। {st_name(dst_sid)} तक {rem_stops} स्टॉप (~{rem_min} मिनट) बाकी हैं। कोच {coach} चुनें।{extra}{mode_tip}"
            extra = f" Change lines at {inter}." if inter else ""
            return f"Currently at {cur_label} (stop {idx} of {total_stops}); next stop is {nxt_label}. {rem_stops} stops remaining to {st_name(dst_sid)} (~{rem_min} min); use Coach {coach}.{extra}{mode_tip}"

    # 2. Lift / escalator / accessibility question
    if any(k in q for k in ("lift", "elevator", "escalator", "wheelchair", "लिफ्ट", "एस्केलेटर", "जिना")):
        info = exits.get(target_sid or "", {})
        gates = info.get("gates", [])
        lift_gates = [g for g in gates if g.get("lift")]
        esc_gates = [g for g in gates if g.get("escalator")]
        chosen = lift_gates or esc_gates or gates
        if chosen:
            desc = "; ".join(
                f"Exit {g['id']} ({g['landmark']}{' - Lift' if g.get('lift') else ''}{', Escalator' if g.get('escalator') else ''})"
                for g in chosen[:2]
            )
            if lang == "mr":
                return f"{st_name(target_sid)} येथे लिफ्ट/एस्केलेटर: {desc}.{mode_tip}"
            if lang == "hi":
                return f"{st_name(target_sid)} पर लिफ्ट/एस्केलेटर: {desc}।{mode_tip}"
            return f"Lift/escalator access at {st_name(target_sid)}: {desc}.{mode_tip}"

    # 3. Interchange / Civil Court question
    if any(k in q for k in ("interchange", "change", "civil court", "transfer", "इंटरचेंज", "सिव्हिल", "सिविल", "लाइन")):
        cc_gates = exits.get("CIVIL_COURT", {}).get("gates", [])
        gate_hint = f"Exit {cc_gates[0]['id']} ({cc_gates[0]['landmark']})" if cc_gates else "Main Concourse"
        if lang == "mr":
            return f"सिव्हिल कोर्ट हे पिंक (लाइन ३), पर्पल आणि अ‍ॅक्वा लाइनचे इंटरचेंज स्टेशन आहे (~३ मिनिटे चालणे). मुख्य मार्ग: {gate_hint}.{mode_tip}"
        if lang == "hi":
            return f"सिविल कोर्ट पिंक (लाइन 3), पर्पल और एक्वा लाइन का इंटरचेंज स्टेशन है (~3 मिनट पैदल)। मुख्य मार्ग: {gate_hint}।{mode_tip}"
        return f"Civil Court (District Court) connects Pink (Line 3), Purple, and Aqua lines (~3 min concourse transfer, {gate_hint}).{mode_tip}"

    # 4. Fare / ticket / student discount question
    if any(k in q for k in ("fare", "ticket", "cost", "price", "pass", "discount", "student", "भाडे", "तिकीट", "किराया", "टिकट", "छूट", "सवलत")):
        if src_sid and dst_sid:
            route = compute_metro_route(src_sid, dst_sid)
            if route:
                tok = route["fare_token_inr"]
                crd = route["fare_card_inr"]
                stu = max(7, round(tok * 0.7))
                if lang == "mr":
                    return f"{st_name(src_sid)} → {st_name(dst_sid)} भाडे: टोकन ₹{tok}, स्मार्ट कार्ड ₹{crd}, विद्यार्थी पास (३०% सवलत) ₹{stu}."
                if lang == "hi":
                    return f"{st_name(src_sid)} → {st_name(dst_sid)} किराया: टोकन ₹{tok}, स्मार्ट कार्ड ₹{crd}, छात्र पास (30% छूट) ₹{stu}।"
                return f"Fare from {st_name(src_sid)} to {st_name(dst_sid)}: Token ₹{tok}, Smart Card ₹{crd}, Student Pass (30% off) ₹{stu}."

    # 5. Feeder / bus / auto question
    if any(k in q for k in ("feeder", "bus", "auto", "pmpml", "rapido", "pool", "फीडर", "बस", "ऑटो", "रिक्शा")):
        f_list = feeders.get(target_sid or "", [])
        if f_list:
            summary = " | ".join(
                f"{f['operator']} ({f['route']}) → {f['destination_area']} (₹{f['fare_inr']}, every {f['frequency_min']} min, Exit {f.get('exit_id', 'A')})"
                for f in f_list[:2]
            )
            if lang == "mr":
                return f"{st_name(target_sid)} फीडर पर्याय: {summary}.{mode_tip}"
            if lang == "hi":
                return f"{st_name(target_sid)} फीडर विकल्प: {summary}।{mode_tip}"
            return f"Feeder options at {st_name(target_sid)}: {summary}.{mode_tip}"

    # 6. Ladies coach / safety question
    if any(k in q for k in ("ladies", "women", "coach", "safe", "लेडीज", "महिला", "कोच")):
        if lang == "mr":
            return f"पुणे मेट्रोचा पुढचा कोच १ महिला प्रवाशांसाठी राखीव आहे. {st_name(target_sid)} येथे मुख्य एक्झिट आणि महिला-फक्त मेट्रो पूल वापरा."
        if lang == "hi":
            return f"पुणे मेट्रो का सामने का कोच 1 महिलाओं के लिए आरक्षित है। {st_name(target_sid)} पर मुख्य एग्ज़िट और केवल-महिला मेट्रो पूल चुनें।"
        return f"Coach 1 (front coach) is reserved for Ladies on Pune Metro. At {st_name(target_sid)}, use the main well-lit exit and enable Women-only Metro Pool."

    # 7. Walking / nearby station info
    if any(k in q for k in ("walk", "near", "nearby", "चालत", "पैदल", "जवळ")):
        w_map = walks.get(target_sid or "", {})
        if w_map:
            walk_str = ", ".join(f"{area} ({mins} min)" for area, mins in list(w_map.items())[:3])
            if lang == "mr":
                return f"{st_name(target_sid)} पासून चालत पोहोचता येणारी ठिकाणे: {walk_str}.{mode_tip}"
            if lang == "hi":
                return f"{st_name(target_sid)} से पैदल दूरी: {walk_str}।{mode_tip}"
            return f"Walkable from {st_name(target_sid)}: {walk_str}.{mode_tip}"

    # 8. General station overview tailored to mentioned/active station
    if target_sid and target_sid in exits:
        info = exits[target_sid]
        gates = info.get("gates", [])
        coach = 1 if rider_mode == "ladies" else info.get("recommended_coach", 2)
        gate_text = f"Exit {gates[0]['id']} ({gates[0]['landmark']})" if gates else "Main Exit"
        f_list = feeders.get(target_sid, [])
        feeder_text = (
            f" Feeder: {f_list[0]['operator']} ({f_list[0]['route']}) → {f_list[0]['destination_area']}, ₹{f_list[0]['fare_inr']}."
            if f_list
            else ""
        )
        if lang == "mr":
            return f"{st_name(target_sid)} माहिती: कोच {coach} आणि {gate_text} वापरा.{feeder_text}{mode_tip}"
        if lang == "hi":
            return f"{st_name(target_sid)} जानकारी: कोच {coach} और {gate_text} उपयोग करें।{feeder_text}{mode_tip}"
        return f"{st_name(target_sid)} info: Board Coach {coach} for {gate_text}.{feeder_text}{mode_tip}"

    fallback = {
        "mr": "पुणे मेट्रो मदत: कृपया चढण्याचे व उतरण्याचे स्टेशन निवडा किंवा लिफ्ट, फीडर बस, भाडे अथवा स्टॉपबद्दल विचारा.",
        "hi": "पुणे मेट्रो सहायता: कृपया बोर्डिंग और गंतव्य स्टेशन चुनें या लिफ्ट, फीडर बस, किराया या स्टॉप के बारे में पूछें।",
        "en": "Pune Metro Guide: Select your boarding and destination stations or ask about lifts, feeders, fares, or stops.",
    }
    return fallback.get(lang, fallback["en"]) + mode_tip


def ask_multimodal(
    image_bytes: bytes | None,
    image_mime: str | None,
    audio_bytes: bytes | None,
    audio_mime: str | None,
    question_text: str | None,
    lang: str,
    source_id: str | None,
    dest_id: str | None,
    current_idx: int,
    rider_mode: str = "standard",
) -> tuple[str, bool, bool, str | None, str | None]:
    """Point & Ask using Gemini multimodal generateContent with metro map verification."""
    if image_bytes:
        is_valid, reason, _, _ = validate_metro_map_image(
            image_bytes, mime_type=image_mime or "image/jpeg", lang=lang
        )
        if not is_valid:
            return reason, False, False, reason, None

    client = _get_client()
    if not client:
        return (
            _ask_offline_fallback(lang, source_id, dest_id, rider_mode, question_text, current_idx),
            False,
            True,
            None,
            "GEMINI_API_KEY not configured",
        )

    ctx = _compact_context(resolve_station_id(source_id), resolve_station_id(dest_id), current_idx, lang=lang)
    parts: list[Any] = []
    if image_bytes:
        parts.append(types.Part.from_bytes(data=image_bytes, mime_type=image_mime or "image/jpeg"))
    if audio_bytes:
        parts.append(types.Part.from_bytes(data=audio_bytes, mime_type=audio_mime or "audio/webm"))

    lang_hint = {"mr": "Marathi", "hi": "Hindi", "en": "English"}.get(lang, "English")
    prompt_text = (
        f"[Respond strictly in {lang_hint}] {question_text.strip()}"
        if question_text and question_text.strip()
        else f"Answer the rider's spoken question about this metro map strictly in {lang_hint}."
    )
    parts.append(prompt_text)

    mode_sys = ""
    if rider_mode == "student":
        mode_sys = "\nRIDER_MODE: School/College Student — prioritize lowest-cost feeders/walking and mention student pass savings where relevant."
    elif rider_mode == "ladies":
        mode_sys = "\nRIDER_MODE: Ladies Mode — recommend Ladies Coach 1, well-lit exits, and safety desks."
    elif rider_mode == "aaji":
        mode_sys = "\nRIDER_MODE: Aaji (Elderly) Mode — prioritize lift/escalator exits and simple step-by-step guidance."

    try:
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=parts,
            config=types.GenerateContentConfig(
                system_instruction=SAATHI_SYSTEM_PROMPT.format(**ctx) + mode_sys,
                temperature=0.3,
            ),
        )
        return (resp.text or "").strip(), True, True, None, None
    except Exception as exc:
        logger.warning("Gemini ask_multimodal failed (%s): %s", type(exc).__name__, exc)
        err_reason = _format_api_error(exc)
        return (
            _ask_offline_fallback(lang, source_id, dest_id, rider_mode, question_text, current_idx),
            False,
            True,
            None,
            err_reason,
        )


def verify_ticket_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> tuple[TicketInfo, bool]:
    """Extract Pune Metro ticket fields with Gemini Vision structured output."""
    client = _get_client()
    if not client:
        return TicketInfo(is_metro_ticket=False, confidence=0.0), False

    station_names = ", ".join(get_station_names_en())
    prompt = TICKET_PROMPT.format(station_names=station_names)
    try:
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                prompt,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=TicketInfo,
                temperature=0.1,
            ),
        )
        if resp.parsed:
            return resp.parsed, True
        return TicketInfo.model_validate_json(resp.text), True
    except Exception as exc:
        logger.warning("Gemini verify_ticket_image failed (%s): %s", type(exc).__name__, exc)
        return TicketInfo(is_metro_ticket=False, confidence=0.0), False


def plan_last_mile_agent(
    exit_station: str,
    destination: str,
    lang: str,
    exit_lat: float | None = None,
    exit_lng: float | None = None,
    rider_mode: str = "standard",
) -> tuple[str, bool, bool]:
    """Run Gemini agent with function calling (and optional Google Maps grounding)."""
    client = _get_client()
    if not client:
        return "", False, False

    lang_name = {"mr": "Marathi", "hi": "Hindi", "en": "English"}.get(lang, "English")
    mode_note = {
        "student": "Prioritize lowest-cost feeder/walk options for a school/college student.",
        "ladies": "Prioritize Ladies Coach 1, well-lit exits, and women-only Metro Pool.",
        "aaji": "Prioritize lift/escalator exits and easy walking access.",
    }.get(rider_mode, "")
    prompt = (
        f"Rider exits Pune Metro at {exit_station}, heading to '{destination}'. {mode_note} "
        f"Use the provided tools to compare PMPML/Rapido feeders, 3-way Metro Pool auto, solo auto, and walking. "
        f"Recommend the best single option clearly in {lang_name} in 2-3 concise sentences."
    )

    tools_list: list[Any] = [
        get_feeder_options,
        estimate_auto_fare,
        walk_time,
        get_station_exits,
        plan_metro_leg,
    ]
    tool_config = None
    maps_used = False

    if settings.enable_maps_grounding and exit_lat is not None and exit_lng is not None:
        try:
            tools_with_maps = [*tools_list, types.Tool(google_maps=types.GoogleMaps())]
            tool_config = types.ToolConfig(
                retrieval_config=types.RetrievalConfig(
                    lat_lng=types.LatLng(latitude=exit_lat, longitude=exit_lng)
                )
            )
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=tools_with_maps, tool_config=tool_config
                ),
            )
            maps_used = True
            return (resp.text or "").strip(), True, maps_used
        except Exception:
            # Fall back cleanly to pure function calling if Maps grounding isn't enabled on key
            pass

    try:
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(tools=tools_list),
        )
        return (resp.text or "").strip(), True, False
    except Exception as exc:
        logger.warning("Gemini plan_last_mile_agent failed (%s): %s", type(exc).__name__, exc)
        return "", False, False


def cluster_destination(station_name: str, destination_text: str) -> tuple[DestinationCluster, bool]:
    """Normalize free-text destination into a canonical Metro Pool cluster."""
    client = _get_client()
    if not client:
        return _deterministic_cluster(station_name, destination_text), False

    prompt = (
        f"Normalize this Pune last-mile destination near {station_name} Metro station into a short, "
        f"reusable neighborhood/IT-park cluster so nearby riders match into a shared auto.\n"
        f"Destination text: '{destination_text}'\n"
        f"Return lowercase snake_case cluster_id (e.g. 'kothrud_depot', 'hinjawadi_phase2_wipro', 'balewadi_high_st') "
        f"and a clean human label."
    )
    try:
        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=DestinationCluster,
                temperature=0.1,
            ),
        )
        if resp.parsed:
            return resp.parsed, True
        return DestinationCluster.model_validate_json(resp.text), True
    except Exception:
        return _deterministic_cluster(station_name, destination_text), False


def _deterministic_cluster(station_name: str, destination_text: str) -> DestinationCluster:
    text = destination_text.lower()
    known_clusters = [
        (["kothrud", "karishma", "mit", "paud"], "kothrud_depot", "Kothrud Depot / MIT Road"),
        (["wipro", "infosys", "phase 2", "phase ii", "blue ridge"], "hinjawadi_phase2", "Hinjawadi Phase 2 / Wipro Circle"),
        (["phase 1", "phase i", "persistent", "xion", "marunji"], "hinjawadi_phase1", "Hinjawadi Phase 1"),
        (["pimple saudagar", "vishal nagar", "pimple nilakh", "wakad"], "wakad_pimple_saudagar", "Wakad / Pimple Saudagar"),
        (["balewadi", "pancard", "high street"], "balewadi_high_st", "Balewadi High Street"),
        (["baner", "sus", "pashan"], "baner_sus", "Baner / Sus Road"),
        (["eon", "kharadi", "wtc"], "kharadi_eon", "Kharadi / EON IT Park"),
        (["viman", "symbi", "airport", "phoenix"], "viman_nagar", "Viman Nagar / Airport Road"),
    ]
    for keywords, cid, label in known_clusters:
        if any(kw in text for kw in keywords):
            return DestinationCluster(cluster_id=cid, cluster_label=label, area_keywords=keywords)
    slug = "_".join("".join(ch if ch.isalnum() else " " for ch in text).split()[:3]) or "station_vicinity"
    return DestinationCluster(cluster_id=slug, cluster_label=destination_text.strip().title()[:40])


def generate_carbon_story(
    co2_kg: float, miles: int, source_name: str, dest_name: str, lang: str
) -> str:
    """Create short personalized Carbon Story share text."""
    client = _get_client()
    if client:
        try:
            lang_name = {"mr": "Marathi", "hi": "Hindi", "en": "English"}.get(lang, "English")
            prompt = (
                f"Write a warm, 1-sentence celebratory WhatsApp/Instagram Carbon Story in {lang_name} "
                f"for a Pune Metro rider who travelled {source_name} to {dest_name}, "
                f"saved {co2_kg} kg CO2, and earned +{miles} Green Miles."
            )
            resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
            if resp.text:
                return resp.text.strip()
        except Exception:
            pass

    if lang == "mr":
        return f"आज पुणे मेट्रोने प्रवास करून {co2_kg} kg CO₂ वाचवला आणि +{miles} Green Miles मिळवले! 🌱🚇"
    if lang == "hi":
        return f"आज पुणे मेट्रो से सफर करके {co2_kg} kg CO₂ बचाई और +{miles} Green Miles कमाए! 🌱🚇"
    return f"Saved {co2_kg} kg CO₂ on Pune Metro ({source_name} → {dest_name}) and earned +{miles} Green Miles! 🌱🚇"


def generate_insights(report_type: str, aggregated: dict[str, Any]) -> tuple[str, bool]:
    """Generate Operator Feeder-Gap or Employer ESG report using Gemini long-context."""
    client = _get_client()
    groups = (
        aggregated["station_groups"]
        if report_type == "operator"
        else aggregated["employer_groups"]
    )
    if client and groups:
        try:
            template = (
                INSIGHTS_PROMPT_OPERATOR
                if report_type == "operator"
                else INSIGHTS_PROMPT_EMPLOYER
            )
            prompt = template.format(records_json=json.dumps(aggregated, ensure_ascii=False))
            resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
            if resp.text:
                return resp.text.strip(), True
        except Exception:
            pass

    # Deterministic fallback report when GEMINI_API_KEY is unset
    if report_type == "operator":
        lines = [
            "### Maha Metro & PMPML Feeder-Gap Summary (k-anonymized, k ≥ 5)",
            f"Analyzed **{aggregated['total_verified_rides']} verified rides** saving **{aggregated['total_co2_saved_kg']} kg CO₂**.",
            "",
            "| Station | Post-Exit Area | Peak Hour | Rides | Recommended Action |",
            "| :--- | :--- | :---: | :---: | :--- |",
        ]
        for g in groups[:5]:
            lines.append(
                f"| {g['destination_station']} | {g['area']} | {g['ride_hour']}:00 | {g['ride_count']} | Add/tighten feeder shuttle frequency |"
            )
        return "\n".join(lines), False

    lines = [
        "### Employer Scope 3 Commute Carbon Report (k-anonymized, k ≥ 5)",
        f"**{aggregated['total_verified_rides']} verified metro commutes** avoided **{aggregated['total_co2_saved_kg']} kg CO₂**.",
        "",
        "| Employer Hub | Corridor | Rides | CO₂ Avoided (kg) |",
        "| :--- | :--- | :---: | :---: |",
    ]
    for g in groups[:5]:
        lines.append(
            f"| {g['employer_tag']} | {g['source_station']} → {g['destination_station']} | {g['ride_count']} | {g['co2_kg']} |"
        )
    return "\n".join(lines), False


async def live_ws_proxy(
    websocket: WebSocket,
    lang: str = "en",
    trip: str = "",
    source_id: str = "",
    dest_id: str = "",
    current_idx: int = 0,
    rider_mode: str = "standard",
) -> None:
    """Bidirectional WebSocket proxy between PWA client and Gemini Live API (with voice fallback)."""
    await websocket.accept()
    ctx = _compact_context(
        resolve_station_id(source_id), resolve_station_id(dest_id), current_idx, lang=lang
    )
    if trip:
        ctx["trip_summary"] = trip

    lang_name = ctx["preferred_language"]
    client = _get_client(api_version="v1alpha")

    if client:
        config = {
            "response_modalities": ["AUDIO"],
            "output_audio_transcription": {},
            "input_audio_transcription": {},
            "system_instruction": SAATHI_SYSTEM_PROMPT.format(**ctx)
            + f"\nAlways speak in {lang_name}.",
        }
        try:
            async with client.aio.live.connect(
                model=settings.gemini_live_model, config=config
            ) as session:
                await websocket.send_json(
                    {
                        "type": "ready",
                        "mode": "gemini_live",
                        "model": settings.gemini_live_model,
                        "lang": lang,
                    }
                )

                async def client_to_gemini() -> None:
                    import base64

                    while True:
                        msg = await websocket.receive_json()
                        kind = msg.get("type")
                        if kind == "audio_pcm":
                            raw = base64.b64decode(msg["data"])
                            await session.send_realtime_input(
                                audio=types.Blob(data=raw, mime_type="audio/pcm;rate=16000")
                            )
                        elif kind == "image":
                            raw = base64.b64decode(msg["data"])
                            await session.send_realtime_input(
                                media=types.Blob(data=raw, mime_type="image/jpeg")
                            )
                        elif kind == "text":
                            await session.send_realtime_input(text=msg["text"])
                        elif kind == "ride_update":
                            upd_idx = int(msg.get("current_idx", 0))
                            upd_src = msg.get("source_id") or source_id
                            upd_dst = msg.get("dest_id") or dest_id
                            upd_ctx = _compact_context(
                                resolve_station_id(upd_src), resolve_station_id(upd_dst), upd_idx, lang=lang
                            )
                            await session.send_realtime_input(
                                text=f"[SYSTEM RIDE UPDATE: {upd_ctx['trip_summary']}]"
                            )

                async def gemini_to_client() -> None:
                    import base64

                    async for response in session.receive():
                        sc = getattr(response, "server_content", None)
                        if not sc:
                            continue
                        if getattr(sc, "interrupted", False):
                            await websocket.send_json({"type": "interrupted"})
                        if getattr(sc, "input_transcription", None) and getattr(sc.input_transcription, "text", None):
                            await websocket.send_json(
                                {"type": "user_transcript", "text": sc.input_transcription.text}
                            )
                        if getattr(sc, "output_transcription", None) and getattr(sc.output_transcription, "text", None):
                            await websocket.send_json(
                                {"type": "text", "text": sc.output_transcription.text}
                            )
                        if getattr(sc, "model_turn", None):
                            for part in sc.model_turn.parts:
                                if getattr(part, "inline_data", None):
                                    b64 = base64.b64encode(part.inline_data.data).decode("ascii")
                                    await websocket.send_json(
                                        {
                                            "type": "audio_pcm",
                                            "data": b64,
                                            "mime_type": "audio/pcm;rate=24000",
                                        }
                                    )
                                elif getattr(part, "text", None):
                                    await websocket.send_json(
                                        {"type": "text", "text": part.text}
                                    )
                        if getattr(sc, "turn_complete", False):
                            await websocket.send_json({"type": "turn_complete"})

                await asyncio.gather(client_to_gemini(), gemini_to_client())
                return
        except WebSocketDisconnect:
            return
        except Exception as exc:
            logger.warning("Gemini Live session failed (%s): %s", type(exc).__name__, exc)
            notice = f"{_format_api_error(exc)} — Live Voice switched to Station QA speech mode."
    else:
        notice = "GEMINI_API_KEY not set — Live Voice running in Station QA speech mode."

    # Keep Live Voice Beta operational via WebSocket text/speech turns + TTS in selected language
    try:
        await websocket.send_json(
            {"type": "ready", "mode": "voice_fallback", "notice": notice, "lang": lang}
        )
        latest_image: bytes | None = None
        cur_src = source_id
        cur_dst = dest_id
        cur_idx = int(current_idx)
        import base64

        while True:
            msg = await websocket.receive_json()
            kind = msg.get("type")
            if kind == "image" and msg.get("data"):
                latest_image = base64.b64decode(msg["data"])
            elif kind == "set_lang" and msg.get("lang") in {"en", "mr", "hi"}:
                lang = msg["lang"]
            elif kind == "ride_update":
                cur_src = msg.get("source_id") or cur_src
                cur_dst = msg.get("dest_id") or cur_dst
                cur_idx = int(msg.get("current_idx", cur_idx))
            elif kind == "text" and (msg.get("text") or "").strip():
                answer, used_gemini, accepted, rej, fb_reason = ask_multimodal(
                    image_bytes=latest_image,
                    image_mime="image/jpeg",
                    audio_bytes=None,
                    audio_mime=None,
                    question_text=msg["text"],
                    lang=lang,
                    source_id=cur_src or None,
                    dest_id=cur_dst or None,
                    current_idx=cur_idx,
                    rider_mode=rider_mode,
                )
                await websocket.send_json(
                    {
                        "type": "text",
                        "text": rej if not accepted else answer,
                        "used_gemini": used_gemini,
                        "fallback_reason": fb_reason,
                        "lang": lang,
                    }
                )
                await websocket.send_json({"type": "turn_complete"})
    except WebSocketDisconnect:
        return
    except Exception:
        try:
            await websocket.close()
        except Exception:
            pass
