// frontend/src/analytics.js
import posthog from "posthog-js";

const KEY = import.meta.env.VITE_POSTHOG_KEY;
const HOST = import.meta.env.VITE_POSTHOG_HOST || "https://us.i.posthog.com";
let started = false;

export function initAnalytics() {
  if (!KEY || started) return;
  try {
    if (localStorage.getItem("analytics_optout") === "1") return;
  } catch {
    // Storage blocked: continue without the opt-out check.
  }
  posthog.init(KEY, {
    api_host: HOST,
    autocapture: false,
    capture_pageview: true,
    disable_session_recording: true,
    person_profiles: "identified_only",
  });
  started = true;
}

// Never pass emails, dataset names or data values here.
export function track(event, props = {}) {
  if (!started) return;
  try {
    posthog.capture(event, props);
  } catch {
    // Analytics must never break the app.
  }
}