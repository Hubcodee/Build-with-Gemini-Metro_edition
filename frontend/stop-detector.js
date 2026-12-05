// On-device offline stop detector using DeviceMotion accelerometer variance + timetable fallback
import { saveRecordedTrace } from "./db.js";

const WINDOW = 50;          // ~1s of samples at ~50Hz
const STILL_VAR = 0.02;     // Tune on moving Pune Metro train (m/s^2)^2
const MIN_STILL_MS = 12000; // Typical station dwell > 12s
const MIN_GAP_MS = 60000;   // Ignore stops closer than 60s apart

let activeCleanup = null;

export async function startStopDetector({
  expectedStops,
  avgSegmentSeconds = 105,
  onStop,
  onSensorSample,
  onStatusChange,
}) {
  stopDetector();

  let motionPermissionGranted = false;
  let motionStatus = "active";

  if (
    typeof DeviceMotionEvent !== "undefined" &&
    typeof DeviceMotionEvent.requestPermission === "function"
  ) {
    try {
      const perm = await DeviceMotionEvent.requestPermission();
      if (perm === "granted") {
        motionPermissionGranted = true;
      } else {
        motionStatus = "permission_denied";
      }
    } catch {
      // Previously denied or called outside gesture: fall back cleanly instead of failing
      motionStatus = "permission_denied";
    }
  } else if ("ondevicemotion" in window) {
    // Android Chrome / desktop browsers expose devicemotion without iOS requestPermission()
    if (navigator.permissions && typeof navigator.permissions.query === "function") {
      try {
        const res = await navigator.permissions.query({ name: "accelerometer" });
        motionPermissionGranted = res.state !== "denied";
        if (res.state === "denied") motionStatus = "permission_denied";
      } catch {
        motionPermissionGranted = true;
      }
    } else {
      motionPermissionGranted = true;
    }
  } else {
    motionStatus = "unsupported";
  }

  if (onStatusChange) {
    onStatusChange(motionStatus);
  }

  let buf = [];
  let stillSince = null;
  let lastStopAt = 0;
  let stops = 0;
  const startedAt = Date.now();
  const traceEvents = [];

  const recordStop = (source) => {
    if (stops >= expectedStops) return;
    stops += 1;
    const now = Date.now();
    traceEvents.push({ t_offset_ms: now - startedAt, stops, source });
    saveRecordedTrace({
      recorded_at: new Date().toISOString(),
      expected_stops: expectedStops,
      events: traceEvents,
    }).catch(() => {});
    onStop({
      stops,
      elapsedSeconds: Math.max(1, Math.round((now - startedAt) / 1000)),
      source,
    });
  };

  const motionHandler = (e) => {
    const a = e.acceleration || e.accelerationIncludingGravity || { x: 0, y: 0, z: 0 };
    const mag = Math.hypot(a.x || 0, a.y || 0, a.z || 0);
    buf.push(mag);
    if (buf.length > WINDOW) buf.shift();
    const mean = buf.reduce((s, v) => s + v, 0) / buf.length;
    const variance = buf.reduce((s, x) => s + (x - mean) ** 2, 0) / buf.length;

    if (onSensorSample) onSensorSample(variance);

    const now = Date.now();
    if (buf.length >= 20 && variance < STILL_VAR) {
      stillSince ??= now;
      if (now - stillSince > MIN_STILL_MS && now - lastStopAt > MIN_GAP_MS) {
        lastStopAt = now;
        recordStop("accelerometer");
      }
    } else {
      stillSince = null;
    }
  };

  const attachMotion = motionPermissionGranted && "ondevicemotion" in window;
  if (attachMotion) {
    window.addEventListener("devicemotion", motionHandler);
  }

  // Timetable fusion backup if device lacks accelerometer, denies permission, or is stationary indoors
  const timetableInterval = setInterval(() => {
    const now = Date.now();
    if (now - lastStopAt >= avgSegmentSeconds * 1000 && stops < expectedStops) {
      lastStopAt = now;
      recordStop("timetable");
    }
  }, 5000);

  activeCleanup = () => {
    if (attachMotion) window.removeEventListener("devicemotion", motionHandler);
    clearInterval(timetableInterval);
  };

  return {
    motionStatus,
    manualNextStop: () => recordStop("manual"),
    getStats: () => ({
      stops,
      elapsedSeconds: Math.max(1, Math.round((Date.now() - startedAt) / 1000)),
      traceEvents,
    }),
  };
}

export function replayRecordedTrace({ expectedStops, trace, onStop, onComplete }) {
  stopDetector();
  const count = Math.max(1, expectedStops);
  const events =
    trace?.events?.length > 0
      ? trace.events
      : Array.from({ length: count }, (_, idx) => ({
          t_offset_ms: (idx + 1) * 1600,
          stops: idx + 1,
          source: "replay",
        }));

  let idx = 0;
  const timer = setInterval(() => {
    if (idx >= Math.min(events.length, count)) {
      clearInterval(timer);
      if (onComplete) onComplete();
      return;
    }
    const ev = events[idx];
    idx += 1;
    onStop({
      stops: idx,
      elapsedSeconds: idx * 105,
      source: `replay (${ev.source || "train"})`,
    });
  }, 1400);

  activeCleanup = () => clearInterval(timer);
}

export function stopDetector() {
  if (activeCleanup) {
    activeCleanup();
    activeCleanup = null;
  }
}
