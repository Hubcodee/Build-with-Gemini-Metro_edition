import {
  clearPendingRides,
  getPendingRides,
  loadBootstrap,
  loadRecordedTrace,
  queueOfflineRide,
  saveBootstrap,
} from "./db.js";
import {
  replayRecordedTrace,
  startStopDetector,
  stopDetector,
} from "./stop-detector.js";

const state = {
  lang: localStorage.getItem("saathi_lang") || "en",
  riderMode: localStorage.getItem("saathi_mode") || "standard",
  authToken: localStorage.getItem("saathi_auth_token") || null,
  authUser: null,
  otpChallengeId: null,
  demoOtp: null,
  authRoleTab: "user",
  bootstrap: null,
  camStream: null,
  capturedImageBlob: null,
  recordedAudioBlob: null,
  mediaRecorder: null,
  detectorHandle: null,
  liveWs: null,
  liveMode: null,
  liveMicCleanup: null,
  liveRecognition: null,
  liveAudioCtx: null,
  livePlayAt: 0,
  liveActiveSources: [],
  liveBargeCleanup: null,
  cachedVoices: [],
  lastQuestion: "",
  lastAnswer: "",
  lastAnswerLang: "en",
  lastPoolMatch: null,
  activeRoute: null,
  currentStopIdx: 0,
  rideElapsedSeconds: 0,
  safetySessionId: null,
  sosActive: false,
  currentStops: 0,
  currentStationName: "",
  speech: {
    active: false,
    paused: false,
    timerId: null,
    pendingNext: null,
    token: 0,
  },
  mapPickTarget: "source",
  ticketCamStream: null,
  verifyTicketBlob: null,
  rewardsCatalog: [],
  lastWalletData: null,
};

const $ = (id) => document.getElementById(id);

// ---- Internationalization (Issues #2 & #5) ----
const I18N = {
  en: {
    brand_subtitle: "Smart Transit Co-Pilot",
    mode_label: "Mode:",
    mode_standard: "Standard",
    mode_aaji: "👵 Aaji Mode",
    mode_student: "🎒 Student Mode",
    mode_ladies: "👩 Ladies Mode",
    live_title: "📷 Saathi Live — Point & Ask",
    live_desc:
      "Point your camera or upload a Pune Metro route/station map photo and ask in English, Marathi, or Hindi. Non-map images are automatically rejected.",
    cam_placeholder: "Camera off — start camera or upload a Pune Metro map photo",
    btn_start_cam: "Start Camera",
    btn_snap_cam: "Scan Map Frame",
    btn_upload_map: "Upload Metro Map",
    btn_clear_map: "Clear Photo",
    ask_label: "Question (speak via Push-to-Talk or type)",
    ask_placeholder: "e.g. When will my stop come? / Which exit has a lift?",
    btn_record: "🎙️ Hold / Tap to Record (5s)",
    btn_ask_saathi: "Ask Saathi",
    btn_live_ws: "⚡ Live Voice Beta",
    btn_read_aloud: "🔊 Read Aloud",
    ride_title: "🚇 On-Board Stop Counter (Works Offline)",
    ride_desc:
      "Uses your phone's accelerometer + timetable fusion to count stops underground even with zero internet.",
    lbl_boarding: "Boarding Station",
    lbl_destination: "Destination Station",
    btn_start_ride: "▶️ Start Stop Counter",
    btn_manual_stop: "+1 Manual Stop",
    btn_replay_trace: "🔁 Replay Train Trace (Indoor Demo)",
    btn_end_ride: "⏹ End Ride",
    btn_go_verify: "Proceed to Proof-of-Ride & Green Miles →",
    btn_share_trip: "📍 Share Live Trip Status",
    plan_title: "🛺 Last-Mile Planner & Metro Pool",
    lbl_exit_station: "Exit Station",
    lbl_final_dest: "Final Destination",
    plan_dest_placeholder: "e.g. Wipro Circle, Karishma Society",
    lbl_prioritize_lift: "Prioritize Lift / Escalator Exits",
    btn_compare_plan: "Compare Last-Mile Options",
    pool_title: "🤝 Metro Pool — Share Auto & Earn ×1.5 Miles",
    lbl_your_name: "Your Name",
    pool_name_placeholder: "Enter your name (e.g. Priya)",
    lbl_heading_to: "Heading To",
    pool_dest_placeholder: "e.g. Wipro Circle, Kothrud Depot",
    lbl_women_only: "Women-only pool",
    lbl_simulate_peers: "Simulate co-riders (demo)",
    btn_find_pool: "Find Metro Pool Match",
    miles_title: "🎟️ Proof-of-Ride & Green Miles",
    miles_desc:
      "3-signal verification: Gemini Vision Ticket + Motion Stop Count + Ride Duration. Works offline & syncs later.",
    lbl_rider_id: "Rider ID",
    lbl_baseline: "Usual Alternative Mode",
    lbl_obs_stops: "Observed Stops (from Ride tab)",
    lbl_obs_dur: "Observed Duration (sec)",
    lbl_ticket_file: "QR / WhatsApp Ticket Screenshot (optional for quick test)",
    lbl_off_peak: "Off-Peak (×2)",
    lbl_pooled: "Pooled Last Mile (×1.5)",
    btn_verify_earn: "Verify Ride & Earn Green Miles",
    btn_sync_offline: "🔄 Sync Offline Queue",
    wallet_title: "🌿 Green Miles Wallet",
    lbl_total_miles: "Total Miles",
    lbl_co2_avoided: "CO₂ Avoided",
    admin_gate_title: "🔒 Admin Portal — Insights Restricted",
    admin_gate_desc:
      "Feeder-gap analytics and Employer Scope 3 ESG reports are restricted to Maha Metro & Employer Admins.",
    lbl_admin_passcode: "Admin Passcode",
    admin_pass_placeholder: "Enter admin passcode (default: METRO2026)",
    btn_unlock_admin: "Unlock Admin Insights",
    insights_title: "📊 Feeder Gaps & ESG Insights",
    btn_lock_admin: "🔒 Lock Admin",
    insights_desc: "Aggregated, k-anonymized (k ≥ 5) trip insights generated with Gemini.",
    btn_ins_operator: "Maha Metro / PMPML Feeder Gaps",
    btn_ins_employer: "Employer Scope 3 ESG Report",
    lbl_verified_rides: "Verified Hackathon Rides",
    lbl_total_co2: "Total CO₂ Avoided",
    ins_prompt: "Click a report button above to generate insights.",
    nav_live: "Live",
    nav_ride: "Ride",
    nav_last_mile: "Last Mile",
    nav_miles: "Miles",
    nav_insights: "Insights",
    btn_logout: "Sign Out",
    auth_title: "Welcome to Saathi",
    auth_subtitle:
      "Sign in with your mobile number or admin account.",
    auth_role_user: "🚇 Commuter",
    auth_role_admin: "🛡️ Admin",
    lbl_login_name: "Your Name (optional)",
    login_name_placeholder: "e.g. Priya / Aaji",
    lbl_login_phone: "Mobile Number",
    btn_send_otp: "Send OTP",
    demo_otp_label: "Demo OTP:",
    btn_fill_otp: "Auto-fill OTP",
    lbl_enter_otp: "Enter 6-digit OTP",
    btn_verify_otp: "Verify & Sign In",
    btn_resend_otp: "Resend / Change",
    lbl_admin_user: "Admin Username",
    lbl_admin_pass: "Admin Password",
    admin_pass_input_placeholder: "Enter admin password",
    btn_admin_signin: "Sign In as Admin",
    admin_only_badge: "Admin Insights",
    map_title: "🗺️ Pune Metro Network Map (Offline)",
    map_pick_src: "Tap sets: Boarding",
    map_pick_dst: "Tap sets: Destination",
    map_hint:
      "Tap any station on Pink, Purple, or Aqua lines to set your trip. Civil Court connects all 3 lines.",
    btn_scan_ticket_cam: "📷 Scan Ticket with Camera",
    btn_capture_ticket: "📸 Capture Ticket",
    btn_share_carbon: "📣 Share Carbon Impact",
    rewards_title: "🎁 Redeem Green Miles",
    rewards_desc:
      "Spend your earned Green Miles on Pune Metro top-ups, PMPML feeders, and Metro Pool vouchers.",
    pending_title: "🛡️ Pending Proof-of-Ride Moderation",
    pending_desc:
      "Review low-confidence or noisy sensor rides held in pending status. Approving credits Green Miles automatically.",
    btn_refresh_pending: "🔄 Refresh Queue",
    online: "Online",
    offline: "Offline Ready",
    quick_questions: [
      { label: "When will my stop come?", q: "When will my stop come and which side should I exit?" },
      { label: "Which exit has a lift?", q: "Which exit has a lift or escalator?" },
      { label: "Which exit for feeder?", q: "Which exit for the Hinjawadi feeder bus?" },
      { label: "Civil Court interchange?", q: "Where is the interchange platform at Civil Court?" },
    ],
  },
  mr: {
    brand_subtitle: "पुणे मेट्रो AI सहप्रवासी • प्रत्येक प्रवासावर बक्षीस",
    mode_label: "मोड:",
    mode_standard: "सामान्य",
    mode_aaji: "👵 आजी मोड",
    mode_student: "🎒 विद्यार्थी मोड",
    mode_ladies: "👩 महिला मोड",
    live_title: "📷 साथी लाईव्ह — फोटो दाखवून विचारा",
    live_desc:
      "पुणे मेट्रो मार्गाचा किंवा स्टेशन नकाशाचा फोटो काढा/अपलोड करा आणि मराठी, हिंदी किंवा इंग्रजीत विचारा. नकाशा नसलेले फोटो नाकारले जातील.",
    cam_placeholder: "कॅमेरा बंद आहे — कॅमेरा सुरू करा किंवा मेट्रो नकाशाचा फोटो अपलोड करा",
    btn_start_cam: "कॅमेरा सुरू करा",
    btn_snap_cam: "नकाशा स्कॅन करा",
    btn_upload_map: "मेट्रो नकाशा अपलोड",
    btn_clear_map: "फोटो काढा",
    ask_label: "तुमचा प्रश्न (बोलून किंवा टाइप करून विचारा)",
    ask_placeholder: "उदा. माझा स्टॉप कधी येईल? / लिफ्ट कोणत्या एक्झिटला आहे?",
    btn_record: "🎙️ ५ सेकंद रेकॉर्ड करा",
    btn_ask_saathi: "साथीला विचारा",
    btn_live_ws: "⚡ लाईव्ह व्हॉइस बीटा",
    btn_read_aloud: "🔊 ऐका",
    ride_title: "🚇 प्रवासातील स्टॉप काउंटर (ऑफलाइन चालतो)",
    ride_desc:
      "इंटरनेट नसतानाही फोनच्या सेन्सर आणि वेळापत्रकावरून तुमचे स्टॉप मोजतो.",
    lbl_boarding: "चढण्याचे स्टेशन",
    lbl_destination: "उतरण्याचे स्टेशन",
    btn_start_ride: "▶️ स्टॉप काउंटर सुरू करा",
    btn_manual_stop: "+१ मॅन्युअल स्टॉप",
    btn_replay_trace: "🔁 ट्रेन ट्रेस रिप्ले (डेमो)",
    btn_end_ride: "⏹ प्रवास थांबवा",
    btn_go_verify: "तिकीट पडताळणी व Green Miles मिळवा →",
    btn_share_trip: "📍 लाईव्ह प्रवास शेअर करा",
    plan_title: "🛺 लास्ट-माइल प्लॅनर आणि मेट्रो पूल",
    lbl_exit_station: "बाहेर पडण्याचे स्टेशन",
    lbl_final_dest: "अंतिम ठिकाण",
    plan_dest_placeholder: "उदा. विप्रो सर्कल, करिष्मा सोसायटी",
    lbl_prioritize_lift: "लिफ्ट / एस्केलेटर एक्झिटला प्राधान्य द्या",
    btn_compare_plan: "लास्ट-माइल पर्याय पहा",
    pool_title: "🤝 मेट्रो पूल — शेअर्ड ऑटो आणि ×१.५ माइल्स",
    lbl_your_name: "तुमचे नाव",
    pool_name_placeholder: "तुमचे नाव लिहा (उदा. प्रिया)",
    lbl_heading_to: "कुठे जायचे आहे",
    pool_dest_placeholder: "उदा. विप्रो सर्कल, कोथरूड डेपो",
    lbl_women_only: "फक्त महिलांसाठी पूल",
    lbl_simulate_peers: "सहप्रवासी दाखवा (डेमो)",
    btn_find_pool: "मेट्रो पूल मॅच शोधा",
    miles_title: "🎟️ प्रवास पडताळणी आणि Green Miles",
    miles_desc:
      "३-सिग्नल पडताळणी: Gemini तिकीट स्कॅन + मोशन स्टॉप काउंट + प्रवास वेळ. ऑफलाइनही चालते.",
    lbl_rider_id: "रायडर आयडी",
    lbl_baseline: "नेहमीचे वाहन",
    lbl_obs_stops: "मोजलेले स्टॉप",
    lbl_obs_dur: "प्रवास वेळ (सेकंद)",
    lbl_ticket_file: "QR / WhatsApp तिकीट स्क्रीनशॉट (ऐच्छिक)",
    lbl_off_peak: "नॉन-पीक वेळ (×२)",
    lbl_pooled: "मेट्रो पूल (×१.५)",
    btn_verify_earn: "प्रवास तपासा आणि Miles मिळवा",
    btn_sync_offline: "🔄 ऑफलाइन राइड सिंक करा",
    wallet_title: "🌿 Green Miles वॉलेट",
    lbl_total_miles: "एकूण Miles",
    lbl_co2_avoided: "वाचवलेला CO₂",
    admin_gate_title: "🔒 अ‍ॅडमिन पोर्टल — प्रवेश मर्यादित",
    admin_gate_desc:
      "फीडर-गॅप विश्लेषण आणि एम्प्लॉयर ESG अहवाल फक्त महा मेट्रो आणि एम्प्लॉयर अ‍ॅडमिनसाठी आहेत.",
    lbl_admin_passcode: "अ‍ॅडमिन पासकोड",
    admin_pass_placeholder: "अ‍ॅडमिन पासकोड टाका (default: METRO2026)",
    btn_unlock_admin: "अ‍ॅडमिन इनसाइट्स उघडा",
    insights_title: "📊 फीडर कमतरता आणि ESG अहवाल",
    btn_lock_admin: "🔒 लॉक करा",
    insights_desc: "Gemini ने तयार केलेला k-अनामित (k ≥ 5) प्रवास डेटा.",
    btn_ins_operator: "महा मेट्रो / PMPML फीडर कमतरता",
    btn_ins_employer: "एम्प्लॉयर Scope 3 ESG अहवाल",
    lbl_verified_rides: "पडताळलेले प्रवास",
    lbl_total_co2: "एकूण वाचवलेला CO₂",
    ins_prompt: "अहवाल पाहण्यासाठी वरील बटणावर क्लिक करा.",
    nav_live: "लाईव्ह",
    nav_ride: "प्रवास",
    nav_last_mile: "लास्ट माइल",
    nav_miles: "माइल्स",
    nav_insights: "अहवाल",
    btn_logout: "बाहेर पडा",
    auth_title: "साथीमध्ये आपले स्वागत आहे",
    auth_subtitle:
      "तुमच्या मोबाईल नंबरने किंवा अ‍ॅडमिन खात्याने साइन इन करा.",
    auth_role_user: "🚇 प्रवासी",
    auth_role_admin: "🛡️ अ‍ॅडमिन",
    lbl_login_name: "तुमचे नाव (ऐच्छिक)",
    login_name_placeholder: "उदा. प्रिया / आजी",
    lbl_login_phone: "मोबाइल क्रमांक",
    btn_send_otp: "OTP पाठवा",
    demo_otp_label: "डेमो OTP:",
    btn_fill_otp: "OTP भरा",
    lbl_enter_otp: "६ अंकी OTP टाका",
    btn_verify_otp: "पडताळा आणि लॉगिन करा",
    btn_resend_otp: "पुन्हा पाठवा / बदला",
    lbl_admin_user: "अ‍ॅडमिन युझरनेम",
    lbl_admin_pass: "अ‍ॅडमिन पासवर्ड",
    admin_pass_input_placeholder: "अ‍ॅडमिन पासवर्ड टाका",
    btn_admin_signin: "अ‍ॅडमिन लॉगिन करा",
    admin_only_badge: "अ‍ॅडमिन अहवाल",
    map_title: "🗺️ पुणे मेट्रो नेटवर्क नकाशा (ऑफलाइन)",
    map_pick_src: "टॅप: चढण्याचे स्टेशन",
    map_pick_dst: "टॅप: उतरण्याचे स्टेशन",
    map_hint:
      "पिंक, पर्पल किंवा अ‍ॅक्वा लाइनवरील कोणत्याही स्टेशनवर टॅप करा. सिव्हिल कोर्ट तिन्ही लाइन्स जोडते.",
    btn_scan_ticket_cam: "📷 कॅमेराने तिकीट स्कॅन करा",
    btn_capture_ticket: "📸 तिकीट फोटो घ्या",
    btn_share_carbon: "📣 कार्बन इम्पॅक्ट शेअर करा",
    rewards_title: "🎁 Green Miles रिडीम करा",
    rewards_desc:
      "मिळवलेल्या Green Miles मधून मेट्रो टॉप-अप, PMPML फीडर पास आणि मेट्रो पूल व्हाउचर घ्या.",
    pending_title: "🛡️ प्रलंबित राइड पडताळणी (Admin)",
    pending_desc:
      "कमी विश्वासार्हता किंवा सेन्सर त्रुटीमुळे प्रलंबित असलेल्या राइड तपासा. मंजुरीनंतर Green Miles जमा होतील.",
    btn_refresh_pending: "🔄 यादी रिफ्रेश करा",
    online: "ऑनलाइन",
    offline: "ऑफलाइन तयार",
    quick_questions: [
      { label: "माझा स्टॉप कधी येईल?", q: "माझा स्टॉप कधी येईल आणि कोणत्या बाजूला उतरायचे?" },
      { label: "लिफ्ट कुठे आहे?", q: "लिफ्ट किंवा एस्केलेटर कोणत्या एक्झिटला आहे?" },
      { label: "फीडर बस कुठे मिळेल?", q: "हिंजवडी फीडर बससाठी कोणते एक्झिट घ्यायचे?" },
      { label: "सिव्हिल कोर्ट इंटरचेंज?", q: "सिव्हिल कोर्ट येथे लाइन कशी बदलायची?" },
    ],
  },
  hi: {
    brand_subtitle: "पुणे मेट्रो AI सहयात्री • हर सफर पर इनाम",
    mode_label: "मोड:",
    mode_standard: "सामान्य",
    mode_aaji: "👵 आजी मोड",
    mode_student: "🎒 छात्र मोड",
    mode_ladies: "👩 महिला मोड",
    live_title: "📷 साथी लाइव — फोटो दिखाकर पूछें",
    live_desc:
      "पुणे मेट्रो रूट या स्टेशन मैप की फोटो अपलोड/स्कैन करें और हिंदी, मराठी या अंग्रेज़ी में पूछें। बिना मैप वाली छवियां अस्वीकार की जाएंगी।",
    cam_placeholder: "कैमरा बंद है — कैमरा चालू करें या मेट्रो मैप फोटो अपलोड करें",
    btn_start_cam: "कैमरा चालू करें",
    btn_snap_cam: "मैप स्कैन करें",
    btn_upload_map: "मेट्रो मैप अपलोड",
    btn_clear_map: "फोटो हटाएं",
    ask_label: "आपका सवाल (बोलकर या लिखकर पूछें)",
    ask_placeholder: "उदा. मेरा स्टेशन कब आएगा? / लिफ्ट किस एग्ज़िट पर है?",
    btn_record: "🎙️ ५ सेकंड रिकॉर्ड करें",
    btn_ask_saathi: "साथी से पूछें",
    btn_live_ws: "⚡ लाइव वॉइस बीटा",
    btn_read_aloud: "🔊 सुनें",
    ride_title: "🚇 ऑन-बोर्ड स्टॉप काउंटर (ऑफलाइन चलता है)",
    ride_desc:
      "बिना इंटरनेट के भी फ़ोन के सेंसर और टाइमटेबल से स्टॉप गिनता है।",
    lbl_boarding: "चढ़ने का स्टेशन",
    lbl_destination: "उतरने का स्टेशन",
    btn_start_ride: "▶️ स्टॉप काउंटर शुरू करें",
    btn_manual_stop: "+१ मैन्युअल स्टॉप",
    btn_replay_trace: "🔁 ट्रेन ट्रेस रीप्ले (डेमो)",
    btn_end_ride: "⏹ सफर समाप्त करें",
    btn_go_verify: "टिकट सत्यापन और Green Miles पाएं →",
    btn_share_trip: "📍 लाइव यात्रा साझा करें",
    plan_title: "🛺 लास्ट-माइल प्लानर और मेट्रो पूल",
    lbl_exit_station: "एग्ज़िट स्टेशन",
    lbl_final_dest: "अंतिम गंतव्य",
    plan_dest_placeholder: "उदा. विप्रो सर्कल, करिश्मा सोसाइटी",
    lbl_prioritize_lift: "लिफ्ट / एस्केलेटर एग्ज़िट को प्राथमिकता दें",
    btn_compare_plan: "लास्ट-माइल विकल्प देखें",
    pool_title: "🤝 मेट्रो पूल — शेयर्ड ऑटो और ×१.५ माइल्स",
    lbl_your_name: "आपका नाम",
    pool_name_placeholder: "अपना नाम लिखें (उदा. प्रिया)",
    lbl_heading_to: "कहां जाना है",
    pool_dest_placeholder: "उदा. विप्रो सर्कल, कोथरूड डिपो",
    lbl_women_only: "केवल महिलाओं के लिए पूल",
    lbl_simulate_peers: "सहयात्री दिखाएं (डेमो)",
    btn_find_pool: "मेट्रो पूल मैच खोजें",
    miles_title: "🎟️ राइड सत्यापन और Green Miles",
    miles_desc:
      "३-सिग्नल जांच: Gemini टिकट स्कैन + मोशन स्टॉप काउंट + यात्रा अवधि। ऑफलाइन भी काम करता है।",
    lbl_rider_id: "राइडर आईडी",
    lbl_baseline: "सामान्य वाहन",
    lbl_obs_stops: "गिने गए स्टॉप",
    lbl_obs_dur: "अवधि (सेकंड)",
    lbl_ticket_file: "QR / WhatsApp टिकट स्क्रीनशॉट (वैकल्पिक)",
    lbl_off_peak: "ऑफ-पीक (×२)",
    lbl_pooled: "पूल्ड लास्ट-माइल (×१.५)",
    btn_verify_earn: "यात्रा सत्यापित करें और Miles पाएं",
    btn_sync_offline: "🔄 ऑफलाइन कतार सिंक करें",
    wallet_title: "🌿 Green Miles वॉलेट",
    lbl_total_miles: "कुल Miles",
    lbl_co2_avoided: "बचाई गई CO₂",
    admin_gate_title: "🔒 एडमिन पोर्टल — प्रवेश प्रतिबंधित",
    admin_gate_desc:
      "फीडर-गैप विश्लेषण और एम्प्लॉयर ESG रिपोर्ट केवल महा मेट्रो और एम्प्लॉयर एडमिन के लिए हैं।",
    lbl_admin_passcode: "एडमिन पासकोड",
    admin_pass_placeholder: "एडमिन पासकोड डालें (default: METRO2026)",
    btn_unlock_admin: "एडमिन इनसाइट्स खोलें",
    insights_title: "📊 फीडर गैप और ESG रिपोर्ट",
    btn_lock_admin: "🔒 लॉक करें",
    insights_desc: "Gemini द्वारा तैयार k-अनाम (k ≥ 5) यात्रा विश्लेषण।",
    btn_ins_operator: "महा मेट्रो / PMPML फीडर गैप",
    btn_ins_employer: "एम्प्लॉयर Scope 3 ESG रिपोर्ट",
    lbl_verified_rides: "सत्यापित यात्राएं",
    lbl_total_co2: "कुल बचाई गई CO₂",
    ins_prompt: "रिपोर्ट देखने के लिए ऊपर दिए गए बटन पर क्लिक करें।",
    nav_live: "लाइव",
    nav_ride: "सफर",
    nav_last_mile: "लास्ट माइल",
    nav_miles: "माइल्स",
    nav_insights: "इनसाइट्स",
    btn_logout: "लॉगआउट",
    auth_title: "साथी में आपका स्वागत है",
    auth_subtitle:
      "अपने मोबाइल नंबर या एडमिन खाते से साइन इन करें।",
    auth_role_user: "🚇 यात्री",
    auth_role_admin: "🛡️ एडमिन",
    lbl_login_name: "आपका नाम (वैकल्पिक)",
    login_name_placeholder: "उदा. प्रिया / आजी",
    lbl_login_phone: "मोबाइल नंबर",
    btn_send_otp: "OTP भेजें",
    demo_otp_label: "डेमो OTP:",
    btn_fill_otp: "OTP भरें",
    lbl_enter_otp: "6 अंकों का OTP दर्ज करें",
    btn_verify_otp: "सत्यापित करें और लॉगिन करें",
    btn_resend_otp: "पुनः भेजें / बदलें",
    lbl_admin_user: "एडमिन यूज़रनेम",
    lbl_admin_pass: "एडमिन पासवर्ड",
    admin_pass_input_placeholder: "एडमिन पासवर्ड दर्ज करें",
    btn_admin_signin: "एडमिन लॉगिन करें",
    admin_only_badge: "एडमिन इनसाइट्स",
    map_title: "🗺️ पुणे मेट्रो नेटवर्क मैप (ऑफलाइन)",
    map_pick_src: "टैप: चढ़ने का स्टेशन",
    map_pick_dst: "टैप: उतरने का स्टेशन",
    map_hint:
      "पिंक, पर्पल या एक्वा लाइन के किसी भी स्टेशन पर टैप करें। सिविल कोर्ट तीनों लाइनों को जोड़ता है।",
    btn_scan_ticket_cam: "📷 कैमरे से टिकट स्कैन करें",
    btn_capture_ticket: "📸 टिकट कैप्चर करें",
    map_hint_short: "",
    btn_share_carbon: "📣 कार्बन इम्पैक्ट साझा करें",
    rewards_title: "🎁 Green Miles रिडीम करें",
    rewards_desc:
      "अपने कमाए हुए Green Miles से मेट्रो टॉप-अप, PMPML फीडर पास और मेट्रो पूल वाउचर पाएं।",
    pending_title: "🛡️ लंबित राइड समीक्षा (Admin)",
    pending_desc:
      "कम कॉन्फिडेंस या सेंसर शोर वाली लंबित यात्राओं को जांचें। स्वीकृत करने पर Green Miles स्वतः जुड़ जाएंगे।",
    btn_refresh_pending: "🔄 सूची रिफ्रेश करें",
    online: "ऑनलाइन",
    offline: "ऑफलाइन तैयार",
    quick_questions: [
      { label: "मेरा स्टेशन कब आएगा?", q: "मेरा स्टेशन कब आएगा और किस तरफ उतरना है?" },
      { label: "लिफ्ट किस एग्ज़िट पर है?", q: "लिफ्ट या एस्केलेटर किस एग्ज़िट पर है?" },
      { label: "फीडर बस कहां मिलेगी?", q: "हिंजवडी फीडर बस के लिए कौन-सा एग्ज़िट लें?" },
      { label: "सिविल कोर्ट इंटरचेंज?", q: "सिविल कोर्ट पर लाइन कैसे बदलें?" },
    ],
  },
};

function t(key) {
  return (I18N[state.lang] && I18N[state.lang][key]) || I18N.en[key] || key;
}

function applyLanguage(lang) {
  state.lang = lang;
  localStorage.setItem("saathi_lang", lang);

  document.querySelectorAll("[data-lang]").forEach((b) => {
    b.classList.toggle("active", b.dataset.lang === lang);
  });

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.dataset.i18n;
    if (I18N[lang]?.[key]) {
      el.textContent = I18N[lang][key];
    }
  });

  $("askQuestionText").placeholder = t("ask_placeholder");
  $("planDest").placeholder = t("plan_dest_placeholder");
  $("poolRiderName").placeholder = t("pool_name_placeholder");
  $("poolDest").placeholder = t("pool_dest_placeholder");
  $("loginUserName").placeholder = t("login_name_placeholder");
  $("loginAdminPass").placeholder = t("admin_pass_input_placeholder");

  renderQuickQuestions();
  updateOnlineBadge();
  if (state.bootstrap) {
    populateStationSelects(true);
  }
  updateModeBanner();

  // Bug #11: Stop any prior-language TTS and sync active Live Voice / SpeechRecognition language
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  if (state.liveWs && state.liveWs.readyState === WebSocket.OPEN) {
    state.liveWs.send(JSON.stringify({ type: "set_lang", lang }));
    if (state.liveMode === "voice_fallback") {
      startFallbackSpeechRecognition();
    }
  }
}

function renderQuickQuestions() {
  const container = $("quickQuestionChips");
  const list = [...(I18N[state.lang]?.quick_questions || I18N.en.quick_questions)];
  if (state.riderMode === "student") {
    const sq = {
      en: { label: "🎒 Student pass fare?", q: "How much is the 30% student pass discount on this metro route?" },
      mr: { label: "🎒 विद्यार्थी पास सवलत?", q: "या मेट्रो प्रवासात विद्यार्थी पासवर ३०% सवलत कशी मिळेल?" },
      hi: { label: "🎒 छात्र पास छूट?", q: "इस मेट्रो रूट पर छात्र पास पर 30% छूट कैसे मिलेगी?" },
    }[state.lang];
    list.push(sq);
  } else if (state.riderMode === "ladies") {
    const lq = {
      en: { label: "👩 Ladies coach & safe exit?", q: "Which coach is the Ladies Coach and which exit is well-lit?" },
      mr: { label: "👩 लेडीज कोच आणि सुरक्षित एक्झिट?", q: "लेडीज कोच कोणता आहे आणि प्रकाशमान मुख्य एक्झिट कोणता?" },
      hi: { label: "👩 लेडीज कोच और सुरक्षित एग्ज़िट?", q: "लेडीज कोच कौन-सा है और रोशनी वाला मुख्य एग्ज़िट कौन-सा है?" },
    }[state.lang];
    list.push(lq);
  }

  container.innerHTML = "";
  list.forEach((item) => {
    const btn = document.createElement("button");
    btn.className = "chip quick-q";
    btn.type = "button";
    btn.textContent = item.label;
    btn.addEventListener("click", () => {
      $("askQuestionText").value = item.q;
    });
    container.appendChild(btn);
  });
}

// ---- Rider Modes (Issue #10: Standard / Aaji / Student / Ladies) ----
function applyRiderMode(mode) {
  state.riderMode = mode;
  localStorage.setItem("saathi_mode", mode);

  document.querySelectorAll("[data-mode]").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });

  document.body.classList.toggle("aaji-mode", mode === "aaji");
  if (mode === "aaji") {
    $("planAccessCheck").checked = true;
  }
  if (mode === "ladies") {
    $("poolWomenOnly").checked = true;
  } else if (mode === "standard") {
    $("poolWomenOnly").checked = false;
  }
  const safetyCard = $("safetyModeCard");
  if (safetyCard) {
    safetyCard.style.display = mode === "student" || mode === "ladies" ? "block" : "none";
  }
  const tourismCard = $("tourismCard");
  if (tourismCard) {
    tourismCard.style.display = mode === "tourism" ? "block" : "none";
  }
  if (mode === "tourism") {
    document.querySelector('.nav-btn[data-tab="tab-ride"]')?.click();
  }

  $("btnShareTripRide").style.display = mode === "ladies" || mode === "student" ? "inline-flex" : "none";
  $("btnShareTripPool").style.display = mode === "ladies" || mode === "student" ? "inline-flex" : "none";

  updateModeBanner();
  renderQuickQuestions();
  updateRouteSummary();
}

function updateModeBanner() {
  const banner = $("activeModeBanner");
  if (state.riderMode === "standard") {
    banner.style.display = "none";
    return;
  }
  const copy = {
    aaji: {
      cls: "mode-banner",
      en: "👵 <b>Aaji Mode Active:</b> Large text, high-contrast buttons &amp; lift/escalator exits prioritized.",
      mr: "👵 <b>आजी मोड सुरू:</b> मोठा मजकूर, सोपी बटणे आणि लिफ्ट/एस्केलेटर एक्झिटला प्राधान्य.",
      hi: "👵 <b>आजी मोड चालू:</b> बड़ा टेक्स्ट, बड़े बटन और लिफ्ट/एस्केलेटर एग्ज़िट को प्राथमिकता।",
    },
    student: {
      cls: "mode-banner student",
      en: "🎒 <b>Student Mode Active:</b> 30% Vidyarthi Pass metro fare shown &amp; lowest-cost feeder/walk options ranked first.",
      mr: "🎒 <b>विद्यार्थी मोड सुरू:</b> ३०% विद्यार्थी पास सवलत दर आणि सर्वात स्वस्त फीडर/चालण्याचे पर्याय वर.",
      hi: "🎒 <b>छात्र मोड चालू:</b> 30% विद्यार्थी पास किराया छूट और सबसे सस्ते फीडर/पैदल विकल्प ऊपर।",
    },
    ladies: {
      cls: "mode-banner ladies",
      en: "👩 <b>Ladies Mode Active:</b> Board front <b>Ladies Coach 1</b> • Women-only Metro Pool auto-enabled • Well-lit exits.",
      mr: "👩 <b>महिला मोड सुरू:</b> पुढच्या <b>लेडीज कोच १</b> मध्ये बसा • फक्त महिला मेट्रो पूल सुरू • सुरक्षित मुख्य एक्झिट.",
      hi: "👩 <b>महिला मोड चालू:</b> सामने के <b>लेडीज कोच 1</b> में बैठें • केवल-महिला मेट्रो पूल चालू • रोशनी वाले मुख्य एग्ज़िट।",
    },
    tourism: {
      cls: "mode-banner",
      en: "🗺️ <b>Tourism Mode Active:</b> Pick a Pune landmark for Metro route suggestions + most visited cafes, restaurants &amp; sights along the way.",
      mr: "🗺️ <b>टुरिझम मोड सुरू:</b> पुण्यातील प्रसिद्ध ठिकाण निवडा — मेट्रो मार्ग आणि मार्गावरील प्रसिद्ध कॅफे व रेस्टॉरंट्स पहा.",
      hi: "🗺️ <b>टूरिज्म मोड चालू:</b> पुणे का प्रसिद्ध स्थान चुनें — मेट्रो रूट और रास्ते के लोकप्रिय कैफे व रेस्तरां देखें।",
    },
  }[state.riderMode];

  banner.className = copy.cls;
  banner.innerHTML = copy[state.lang] || copy.en;
  banner.style.display = "flex";
}

document.querySelectorAll("[data-mode]").forEach((btn) => {
  btn.addEventListener("click", () => applyRiderMode(btn.dataset.mode));
});

// ---- Navigation & Global UI ----
function switchToTab(tabId) {
  if (tabId === "tab-insights" && state.authUser?.role !== "admin") {
    tabId = "tab-live";
  }
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabId);
  });
  document.querySelectorAll(".panel").forEach((p) => {
    p.classList.toggle("active", p.id === tabId);
  });
  if (tabId === "tab-miles") {
    refreshWallet();
    loadRewardsCatalog();
  }
  if (tabId === "tab-insights" && state.authUser?.role === "admin") {
    loadInsights("operator");
    loadPendingRides();
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchToTab(btn.dataset.tab));
});

document.querySelectorAll("[data-lang]").forEach((btn) => {
  btn.addEventListener("click", () => applyLanguage(btn.dataset.lang));
});

function updateOnlineBadge() {
  const badge = $("netBadge");
  if (navigator.onLine) {
    badge.textContent = t("online");
    badge.className = "status-badge status-online";
  } else {
    badge.textContent = t("offline");
    badge.className = "status-badge status-offline";
  }
}
window.addEventListener("online", () => {
  updateOnlineBadge();
  syncOfflineQueue();
});
window.addEventListener("offline", updateOnlineBadge);

// ---- Speech Synthesis Helper (Human-like pauses + Pause/Stop controls) ----
function refreshVoices() {
  if ("speechSynthesis" in window) {
    state.cachedVoices = window.speechSynthesis.getVoices() || [];
  }
}
if ("speechSynthesis" in window) {
  refreshVoices();
  window.speechSynthesis.onvoiceschanged = refreshVoices;
}

function pickHumanVoice(lang) {
  const voices = state.cachedVoices.length
    ? state.cachedVoices
    : window.speechSynthesis?.getVoices?.() || [];
  const targetLocale = { mr: "mr-in", hi: "hi-in", en: "en-in" }[lang] || "en-in";
  let langVoices = voices.filter((v) => (v.lang || "").toLowerCase().startsWith(lang));
  if (!langVoices.length && lang === "mr") {
    langVoices = voices.filter((v) => (v.lang || "").toLowerCase().startsWith("hi"));
  }
  if (!langVoices.length) return null;

  const scoreVoice = (v) => {
    const name = (v.name || "").toLowerCase();
    const vLang = (v.lang || "").toLowerCase();
    let score = 0;
    if (vLang === targetLocale) score += 40;
    if (name.includes("natural") || name.includes("neural")) score += 35;
    if (name.includes("google") || name.includes("microsoft")) score += 20;
    if (!v.localService) score += 10;
    return score;
  };
  return [...langVoices].sort((a, b) => scoreVoice(b) - scoreVoice(a))[0];
}

function splitIntoSpeechChunks(rawText) {
  const cleaned = rawText
    .replace(/[*_`#]+/g, " ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[•|]/g, ", ")
    .replace(/\s*\n+\s*/g, ". ")
    .replace(/\s{2,}/g, " ")
    .trim();

  if (!cleaned) return [];

  const parts = cleaned.match(/[^.!?\u0964,;:\u2014]+[.!?\u0964,;:\u2014]?/g) || [cleaned];
  const chunks = [];
  for (const part of parts) {
    const text = part.trim();
    if (!text) continue;
    const lastChar = text.slice(-1);
    let pauseMs = 220;
    if (".!?\u0964".includes(lastChar)) pauseMs = 420;
    else if (",;:\u2014".includes(lastChar)) pauseMs = 200;
    chunks.push({ text, pauseMs });
  }
  return chunks;
}

function updateSpeechControls() {
  const btnPause = $("btnPauseSpeech");
  const btnStop = $("btnStopSpeech");
  const btnRead = $("btnSpeakAgain");
  if (!btnPause || !btnStop) return;

  const { active, paused } = state.speech;
  btnPause.disabled = !active;
  btnStop.disabled = !active;
  btnPause.textContent = paused ? "▶ Resume" : "⏸ Pause";
  if (btnRead) btnRead.textContent = active ? "🔊 Restart Audio" : "🔊 Read Aloud";
}

function stopSpeaking() {
  state.speech.token += 1;
  if (state.speech.timerId) {
    clearTimeout(state.speech.timerId);
    state.speech.timerId = null;
  }
  state.speech.active = false;
  state.speech.paused = false;
  state.speech.pendingNext = null;
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  if (state.liveActiveSources.length) {
    state.liveActiveSources.forEach((src) => {
      try {
        src.stop();
      } catch {
        // Ignore already-stopped source
      }
    });
    state.liveActiveSources = [];
  }
  if (state.liveAudioCtx) {
    state.livePlayAt = state.liveAudioCtx.currentTime;
  }
  updateSpeechControls();
}

function stopSpeech() {
  stopSpeaking();
}

function pauseOrResumeSpeech() {
  if (!("speechSynthesis" in window) || !state.speech.active) return;
  if (state.speech.paused) {
    state.speech.paused = false;
    if (state.speech.pendingNext) {
      const fn = state.speech.pendingNext;
      state.speech.pendingNext = null;
      fn();
    } else {
      window.speechSynthesis.resume();
    }
  } else {
    state.speech.paused = true;
    if (state.speech.timerId) {
      clearTimeout(state.speech.timerId);
      state.speech.timerId = null;
    } else {
      window.speechSynthesis.pause();
    }
  }
  updateSpeechControls();
}

function speakText(text, langOverride = null) {
  if (!("speechSynthesis" in window) || !text) return;
  const targetLang = langOverride || state.lang;
  stopSpeaking();

  const chunks = splitIntoSpeechChunks(text);
  if (!chunks.length) return;

  const myToken = state.speech.token;
  const voiceLang = { mr: "mr-IN", hi: "hi-IN", en: "en-IN" }[targetLang] || "en-IN";
  const chosenVoice = pickHumanVoice(targetLang);

  state.speech.active = true;
  state.speech.paused = false;
  updateSpeechControls();

  let idx = 0;
  const speakNext = () => {
    if (myToken !== state.speech.token) return;
    if (idx >= chunks.length) {
      state.speech.active = false;
      state.speech.paused = false;
      updateSpeechControls();
      return;
    }

    const { text: chunkText, pauseMs } = chunks[idx++];
    const utter = new SpeechSynthesisUtterance(chunkText);
    utter.lang = chosenVoice ? chosenVoice.lang : voiceLang;
    if (chosenVoice) utter.voice = chosenVoice;
    utter.rate = state.riderMode === "aaji" ? 0.88 : 0.96;
    utter.pitch = 1.03;

    utter.onend = () => {
      if (myToken !== state.speech.token) return;
      state.speech.pendingNext = speakNext;
      state.speech.timerId = setTimeout(() => {
        state.speech.timerId = null;
        state.speech.pendingNext = null;
        speakNext();
      }, pauseMs);
    };
    utter.onerror = () => {
      if (myToken !== state.speech.token) return;
      state.speech.active = false;
      state.speech.paused = false;
      updateSpeechControls();
    };

    window.speechSynthesis.speak(utter);
  };

  speakNext();
}

// ---- Bootstrap Offline Datasets ----
async function initBootstrap() {
  let data = null;
  try {
    const res = await fetch("/api/data/bootstrap");
    if (res.ok) {
      data = await res.json();
      await saveBootstrap(data);
    }
  } catch {
    data = await loadBootstrap();
  }
  if (!data) data = await loadBootstrap();
  if (!data) return;
  state.bootstrap = data;
  populateStationSelects(false);
  await refreshOfflineCount();
}

function populateStationSelects(preserveSelection = false) {
  const stations = state.bootstrap.stations.stations;
  const lines = state.bootstrap.stations.lines;
  const selects = [$("rideSource"), $("rideDest"), $("planExitStation"), $("tourismSource")].filter(Boolean);
  const prevValues = selects.map((s) => s.value);

  selects.forEach((sel, idx) => {
    sel.innerHTML = "";
    lines.forEach((line) => {
      const grp = document.createElement("optgroup");
      grp.label = line.name[state.lang] || line.name.en;
      line.station_ids.forEach((sid) => {
        const st = stations[sid];
        const opt = document.createElement("option");
        opt.value = sid;
        const primary = st.name[state.lang] || st.name.en;
        opt.textContent =
          state.lang === "en" ? `${st.name.en} (${st.name.mr})` : `${primary} (${st.name.en})`;
        grp.appendChild(opt);
      });
      sel.appendChild(grp);
    });
    if (preserveSelection && prevValues[idx]) {
      sel.value = prevValues[idx];
    }
  });
  populateTourismDestinations();

  if (!preserveSelection) {
    $("rideSource").value = "PINK_SPPU";
    $("rideDest").value = "PINK_HINJAWADI_P2_C1";
    $("planExitStation").value = "PINK_HINJAWADI_P2_C1";
  }
  updateRouteSummary();
}

function computeClientRoute(srcId, dstId) {
  if (!state.bootstrap) return null;
  const stations = state.bootstrap.stations.stations;
  const lines = state.bootstrap.stations.lines;
  if (srcId === dstId) return { ids: [srcId], stops: 0, distance_km: 0, duration_s: 0 };

  const adj = {};
  Object.keys(stations).forEach((k) => (adj[k] = []));
  lines.forEach((l) => {
    for (let i = 0; i < l.station_ids.length - 1; i++) {
      const a = l.station_ids[i];
      const b = l.station_ids[i + 1];
      const d = stations[a].distance_to_next_km || 1.0;
      const tSec = stations[a].run_time_to_next_s || 110;
      adj[a].push([b, d, tSec]);
      adj[b].push([a, d, tSec]);
    }
  });

  const q = [[srcId, [srcId], 0, 0]];
  const seen = new Set([srcId]);
  while (q.length) {
    const [cur, path, dist, dur] = q.shift();
    for (const [nxt, d, tSec] of adj[cur] || []) {
      if (seen.has(nxt)) continue;
      const np = [...path, nxt];
      const nd = +(dist + d).toFixed(2);
      const nt = dur + tSec;
      if (nxt === dstId) {
        return { ids: np, stops: np.length - 1, distance_km: nd, duration_s: nt };
      }
      seen.add(nxt);
      q.push([nxt, np, nd, nt]);
    }
  }
  return null;
}

function estimateClientFare(distanceKm) {
  if (distanceKm <= 2) return 10;
  if (distanceKm <= 5) return 15;
  if (distanceKm <= 10) return 25;
  if (distanceKm <= 15) return 30;
  return 35;
}

function setMapPickTarget(target) {
  state.mapPickTarget = target;
  $("mapPickSrcBtn").classList.toggle("active", target === "source");
  $("mapPickDstBtn").classList.toggle("active", target === "dest");
}

$("mapPickSrcBtn").addEventListener("click", () => setMapPickTarget("source"));
$("mapPickDstBtn").addEventListener("click", () => setMapPickTarget("dest"));

function renderMetroMap() {
  const svg = $("metroMapSvg");
  if (!svg || !state.bootstrap) return;
  const stations = state.bootstrap.stations.stations;
  const lines = state.bootstrap.stations.lines;

  const coords = Object.values(stations).filter((s) => typeof s.lat === "number" && typeof s.lng === "number");
  if (!coords.length) return;

  const minLng = Math.min(...coords.map((s) => s.lng));
  const maxLng = Math.max(...coords.map((s) => s.lng));
  const minLat = Math.min(...coords.map((s) => s.lat));
  const maxLat = Math.max(...coords.map((s) => s.lat));
  const proj = (st) => {
    const x = 44 + ((st.lng - minLng) / Math.max(0.0001, maxLng - minLng)) * 592;
    const y = 326 - ((st.lat - minLat) / Math.max(0.0001, maxLat - minLat)) * 288;
    return [Math.round(x * 10) / 10, Math.round(y * 10) / 10];
  };

  const srcId = $("rideSource").value;
  const dstId = $("rideDest").value;
  const activeIds = state.activeRoute?.ids || [];
  const activeSet = new Set(activeIds);
  const currentSid = activeIds[Math.min(state.currentStopIdx || 0, Math.max(0, activeIds.length - 1))];

  const parts = [];
  // Draw base metro lines
  lines.forEach((line) => {
    const pts = line.station_ids
      .map((sid) => stations[sid])
      .filter(Boolean)
      .map(proj)
      .map(([x, y]) => `${x},${y}`)
      .join(" ");
    parts.push(
      `<polyline points="${pts}" fill="none" stroke="${line.color}" stroke-width="4" stroke-opacity="0.45" stroke-linecap="round" stroke-linejoin="round" />`
    );
  });

  // Highlight active route path
  if (activeIds.length > 1) {
    const activePts = activeIds
      .map((sid) => stations[sid])
      .filter(Boolean)
      .map(proj)
      .map(([x, y]) => `${x},${y}`)
      .join(" ");
    parts.push(
      `<polyline points="${activePts}" fill="none" stroke="#f8fafc" stroke-width="6.5" stroke-opacity="0.85" stroke-linecap="round" stroke-linejoin="round" />`
    );
  }

  const labelWhitelist = new Set([
    "PINK_MAAN",
    "PINK_HINJAWADI_P2_C1",
    "PINK_WAKAD_CHOWK",
    "PINK_SPPU",
    "CIVIL_COURT",
    "PURPLE_PCMC",
    "PURPLE_SWARGATE",
    "AQUA_VANAZ",
    "AQUA_RAMWADI",
    srcId,
    dstId,
    currentSid,
  ]);

  Object.entries(stations).forEach(([sid, st]) => {
    const [x, y] = proj(st);
    const lineId = st.lines[0];
    const lineColor =
      lineId === "PINK" ? "#ec4899" : lineId === "PURPLE" ? "#9333ea" : "#06b6d4";
    const isSrc = sid === srcId;
    const isDst = sid === dstId;
    const isCur = sid === currentSid && state.currentStopIdx > 0;
    const isHub = sid === "CIVIL_COURT";
    const r = isHub ? 8 : isSrc || isDst || isCur ? 7 : activeSet.has(sid) ? 5.2 : 4;
    const fill = isSrc
      ? "#22c55e"
      : isDst
      ? "#ef4444"
      : isCur
      ? "#f59e0b"
      : isHub
      ? "#f59e0b"
      : lineColor;
    const ring = st.underground
      ? `<circle cx="${x}" cy="${y}" r="${r + 2.6}" fill="none" stroke="#f8fafc" stroke-width="1.3" />`
      : "";
    const shortName = (st.name[state.lang] || st.name.en).split("(")[0].trim().slice(0, 18);
    const labelHtml = labelWhitelist.has(sid)
      ? `<text x="${x}" y="${y - r - 5}" text-anchor="middle">${escapeHtml(shortName)}</text>`
      : "";
    parts.push(
      `<g class="map-station" data-sid="${escapeHtml(sid)}">${ring}<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="#020617" stroke-width="1.5" />${labelHtml}</g>`
    );
  });

  svg.innerHTML = parts.join("");
  svg.querySelectorAll(".map-station").forEach((node) => {
    node.addEventListener("click", () => {
      const sid = node.dataset.sid;
      const st = stations[sid];
      if (!st) return;
      if (state.mapPickTarget === "source") {
        $("rideSource").value = sid;
        setMapPickTarget("dest");
      } else {
        $("rideDest").value = sid;
        $("planExitStation").value = sid;
        setMapPickTarget("source");
      }
      updateRouteSummary();
      const exits = state.bootstrap.exits?.exits?.[sid]?.gates || [];
      const liftCount = exits.filter((g) => g.lift).length;
      $("metroMapHoverLabel").textContent = `${st.name[state.lang] || st.name.en} (${st.lines.join("+")})${st.underground ? " • Underground" : ""}${liftCount ? ` • ${liftCount} Lift Gate(s)` : ""}`;
    });
  });
}

function renderRouteStepper(route, currentIdx = 0) {
  const container = $("routeStationStepper");
  if (!route || !state.bootstrap) {
    container.innerHTML = "";
    return;
  }
  const stations = state.bootstrap.stations.stations;
  container.innerHTML = route.ids
    .map((sid, idx) => {
      const name = stations[sid]?.name?.[state.lang] || stations[sid]?.name?.en || sid;
      const cls =
        idx < currentIdx ? "station-step done" : idx === currentIdx ? "station-step current" : "station-step";
      return `<span class="${cls}">${idx + 1}. ${escapeHtml(name)}</span>`;
    })
    .join("");
}

function updateLiveRideContextBar() {
  const bar = $("liveRideContextBar");
  if (!bar || !state.activeRoute || !state.bootstrap) return;
  const stations = state.bootstrap.stations.stations;
  const ids = state.activeRoute.ids || [];
  const total = Math.max(0, state.activeRoute.stops || 0);
  const idx = Math.max(0, Math.min(state.currentStopIdx || 0, Math.max(0, ids.length - 1)));
  const srcName = stations[$("rideSource").value]?.name?.[state.lang] || stations[$("rideSource").value]?.name?.en || "";
  const dstName = stations[$("rideDest").value]?.name?.[state.lang] || stations[$("rideDest").value]?.name?.en || "";
  const curName = stations[ids[idx]]?.name?.[state.lang] || stations[ids[idx]]?.name?.en || srcName;
  const nxtName = idx + 1 < ids.length ? (stations[ids[idx + 1]]?.name?.[state.lang] || stations[ids[idx + 1]]?.name?.en) : null;

  bar.innerHTML = nxtName
    ? `🚇 <b>Active Ride:</b> ${escapeHtml(srcName)} → ${escapeHtml(dstName)} • Stop <b>${idx}/${total}</b>: ${escapeHtml(curName)} (Next: ${escapeHtml(nxtName)})`
    : `🚇 <b>Active Ride:</b> ${escapeHtml(srcName)} → ${escapeHtml(dstName)} • Arrived at ${escapeHtml(curName)} (${idx}/${total})`;
  bar.style.display = "block";
}

function updateRouteSummary() {
  const srcId = $("rideSource").value;
  const dstId = $("rideDest").value;
  const route = computeClientRoute(srcId, dstId);
  state.activeRoute = route;
  state.currentStopIdx = 0;
  if (!route) return;

  const baseFare = estimateClientFare(route.distance_km);
  const mins = Math.round(route.duration_s / 60);
  let extra = "";
  if (state.riderMode === "student") {
    const studentFare = Math.max(7, Math.round(baseFare * 0.7));
    extra = ` • 🎒 Student Pass: ₹${studentFare} (30% off ₹${baseFare})`;
  } else if (state.riderMode === "ladies") {
    extra = " • 👩 Recommended: Ladies Coach 1";
  }

  $("routeSummaryBox").textContent =
    `Route: ${route.stops} stops • ~${route.distance_km} km • ~${mins} min${extra}`;
  $("stopCounterText").textContent = `Station 0 of ${route.stops}`;
  $("verifyStops").value = route.stops;
  $("verifyDuration").value = Math.max(60, route.duration_s);
  renderRouteStepper(route, 0);
  renderMetroMap();
  updateLiveRideContextBar();
  if (state.liveWs && state.liveWs.readyState === WebSocket.OPEN) {
    state.liveWs.send(
      JSON.stringify({ type: "ride_update", source_id: srcId, dest_id: dstId, current_idx: 0 })
    );
  }
}

$("rideSource").addEventListener("change", updateRouteSummary);
$("rideDest").addEventListener("change", () => {
  updateRouteSummary();
  $("planExitStation").value = $("rideDest").value;
});
$("btnSwapStations").addEventListener("click", () => {
  const s = $("rideSource").value;
  const d = $("rideDest").value;
  $("rideSource").value = d;
  $("rideDest").value = s;
  $("planExitStation").value = s;
  updateRouteSummary();
});

// ---- Tab 1: Point & Ask + Strict Metro Map Validation (Issues #2 & #3) ----
function showMapValidation(message, kind) {
  const banner = $("mapValidationBanner");
  banner.textContent = message;
  banner.className = `alert-banner ${kind}`;
  banner.style.display = "block";
}

function clearCapturedPhoto() {
  state.capturedImageBlob = null;
  $("capturedPreview").style.display = "none";
  $("capturedPreview").src = "";
  $("askImageInput").value = "";
  $("btnClearMap").style.display = "none";
  if (!state.camStream) {
    $("cameraPlaceholder").style.display = "block";
  } else {
    $("cameraVideo").style.display = "block";
  }
}

$("btnClearMap").addEventListener("click", () => {
  clearCapturedPhoto();
  $("mapValidationBanner").style.display = "none";
});

async function verifyUploadedOrCapturedMap(blob) {
  showMapValidation("🔍 Verifying metro map image...", "alert-warn");
  const fd = new FormData();
  fd.append("lang", state.lang);
  fd.append("image", blob, "map.jpg");

  try {
    const res = await authFetch("/api/validate-map", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok || !data.valid) {
      clearCapturedPhoto();
      showMapValidation(
        data.reason || data.detail || "Only Pune Metro map images are accepted.",
        "alert-error"
      );
      return false;
    }
    state.capturedImageBlob = blob;
    $("capturedPreview").src = URL.createObjectURL(blob);
    $("capturedPreview").style.display = "block";
    $("cameraVideo").style.display = "none";
    $("cameraPlaceholder").style.display = "none";
    $("btnClearMap").style.display = "inline-flex";
    showMapValidation(
      data.used_gemini ? `✅ ${data.reason}` : `ℹ️ ${data.reason}`,
      data.used_gemini ? "alert-success" : "alert-warn"
    );
    return true;
  } catch {
    // Offline: accept valid local image blob so offline demo still works
    state.capturedImageBlob = blob;
    $("capturedPreview").src = URL.createObjectURL(blob);
    $("capturedPreview").style.display = "block";
    $("cameraVideo").style.display = "none";
    $("cameraPlaceholder").style.display = "none";
    $("btnClearMap").style.display = "inline-flex";
    showMapValidation("ℹ️ Offline mode: image ready for local preview.", "alert-warn");
    return true;
  }
}

$("btnStartCam").addEventListener("click", async () => {
  try {
    state.camStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment" },
      audio: false,
    });
    $("cameraVideo").srcObject = state.camStream;
    $("cameraVideo").style.display = "block";
    $("capturedPreview").style.display = "none";
    $("cameraPlaceholder").style.display = "none";
    $("btnSnapCam").disabled = false;
  } catch (err) {
    showMapValidation("Camera unavailable: " + err.message + ". Use Upload Metro Map instead.", "alert-warn");
  }
});

$("btnSnapCam").addEventListener("click", () => {
  const video = $("cameraVideo");
  const canvas = $("captureCanvas");
  canvas.width = video.videoWidth || 640;
  canvas.height = video.videoHeight || 480;
  canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
  canvas.toBlob(
    async (blob) => {
      if (blob) await verifyUploadedOrCapturedMap(blob);
    },
    "image/jpeg",
    0.85
  );
});

$("askImageInput").addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  await verifyUploadedOrCapturedMap(file);
});

$("btnRecordAsk").addEventListener("click", async () => {
  if (state.mediaRecorder && state.mediaRecorder.state === "recording") {
    state.mediaRecorder.stop();
    $("btnRecordAsk").textContent = t("btn_record");
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = [];
    const mr = new MediaRecorder(stream);
    state.mediaRecorder = mr;
    mr.ondataavailable = (e) => chunks.push(e.data);
    mr.onstop = () => {
      state.recordedAudioBlob = new Blob(chunks, { type: mr.mimeType || "audio/webm" });
      stream.getTracks().forEach((tr) => tr.stop());
      $("btnRecordAsk").textContent = "✅ Audio Recorded (Tap to re-record)";
    };
    mr.start();
    $("btnRecordAsk").textContent = "⏹ Recording... (Tap to stop)";
    setTimeout(() => {
      if (mr.state === "recording") mr.stop();
    }, 5000);
  } catch (err) {
    showMapValidation("Microphone unavailable: " + err.message, "alert-warn");
  }
});

async function sendAskRequest({ speak = true } = {}) {
  const questionText = $("askQuestionText").value.trim();
  const fd = new FormData();
  fd.append("lang", state.lang);
  fd.append("question_text", questionText);
  fd.append("source_id", $("rideSource").value || "");
  fd.append("dest_id", $("rideDest").value || "");
  fd.append("current_idx", String(state.currentStopIdx || 0));
  fd.append("rider_mode", state.riderMode);
  if (state.capturedImageBlob) fd.append("image", state.capturedImageBlob, "map.jpg");
  if (state.recordedAudioBlob) fd.append("audio", state.recordedAudioBlob, "voice.webm");

  const btn = $("btnSendAsk");
  btn.disabled = true;
  const origText = btn.textContent;
  btn.textContent = "Asking...";

  try {
    const res = await authFetch("/api/ask", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) {
      clearCapturedPhoto();
      showMapValidation(data.detail || "Image rejected. Please upload a valid metro map.", "alert-error");
      return;
    }
    state.lastQuestion = questionText;
    state.lastAnswer = data.answer_text || "No response.";
    state.lastAnswerLang = data.language || state.lang;
    $("askSourceTag").textContent = data.used_gemini
      ? `Saathi (${data.model_used})`
      : data.fallback_reason
      ? `Saathi Station QA • ${data.fallback_reason}`
      : "Saathi Station QA";
    $("askAnswerText").textContent = state.lastAnswer;
    $("askResult").style.display = "block";
    if (speak) speakText(state.lastAnswer, state.lastAnswerLang);
  } catch {
    const offlineMsg = {
      mr: "नेटवर्क उपलब्ध नाही. कृपया ऑफलाइन राइड आणि लास्ट-माइल टॅब वापरा.",
      hi: "नेटवर्क उपलब्ध नहीं है। कृपया ऑफ़लाइन सफर और लास्ट-माइल टैब देखें।",
      en: "You are offline. Check the Ride & Last-Mile tabs for cached station info.",
    }[state.lang];
    state.lastAnswer = offlineMsg;
    state.lastAnswerLang = state.lang;
    $("askAnswerText").textContent = offlineMsg;
    $("askResult").style.display = "block";
    if (speak) speakText(offlineMsg, state.lang);
  } finally {
    btn.disabled = false;
    btn.textContent = origText;
  }
}

$("btnSendAsk").addEventListener("click", () => {
  if (state.liveWs && state.liveWs.readyState === WebSocket.OPEN && state.liveMode === "voice_fallback") {
    const q = $("askQuestionText").value.trim();
    if (q) {
      state.lastQuestion = q;
      state.liveWs.send(JSON.stringify({ type: "text", text: q }));
      return;
    }
  }
  sendAskRequest({ speak: true });
});

$("askQuestionText").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    $("btnSendAsk").click();
  }
});

$("btnSpeakAgain").addEventListener("click", async () => {
  if (state.lastAnswerLang !== state.lang && state.lastQuestion && navigator.onLine) {
    $("askQuestionText").value = state.lastQuestion;
    await sendAskRequest({ speak: true });
    return;
  }
  speakText(state.lastAnswer, state.lang);
});
$("btnPauseSpeech")?.addEventListener("click", pauseOrResumeSpeech);
$("btnStopSpeech")?.addEventListener("click", stopSpeech);

// ---- Live Voice Beta (Bug #13: PCM streaming + Web Speech fallback) ----
function setLiveStatus(msg, kind = "alert-warn") {
  const el = $("liveWsStatus");
  if (!msg) {
    el.style.display = "none";
    return;
  }
  el.textContent = msg;
  el.className = `alert-banner ${kind}`;
  el.style.display = "block";
}

function stopLiveVoiceSession() {
  stopSpeaking();
  if (state.liveBargeCleanup) {
    state.liveBargeCleanup();
    state.liveBargeCleanup = null;
  }
  if (state.liveMicCleanup) {
    state.liveMicCleanup();
    state.liveMicCleanup = null;
  }
  if (state.liveRecognition) {
    try {
      state.liveRecognition.onend = null;
      state.liveRecognition.stop();
    } catch {
      // Ignore
    }
    state.liveRecognition = null;
  }
  if (state.liveWs) {
    try {
      state.liveWs.close();
    } catch {
      // Ignore
    }
    state.liveWs = null;
  }
  state.liveMode = null;
  $("btnLiveWs").textContent = t("btn_live_ws");
}

function playPcm24kBase64(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const samples = new Int16Array(bytes.buffer);
  if (!state.liveAudioCtx) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    state.liveAudioCtx = new Ctx({ sampleRate: 24000 });
    state.livePlayAt = state.liveAudioCtx.currentTime;
  }
  const ctx = state.liveAudioCtx;
  if (ctx.state === "suspended") ctx.resume().catch(() => {});
  const buf = ctx.createBuffer(1, samples.length, 24000);
  const ch = buf.getChannelData(0);
  for (let i = 0; i < samples.length; i++) ch[i] = samples[i] / 32768;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  src.connect(ctx.destination);
  state.liveActiveSources.push(src);
  src.onended = () => {
    state.liveActiveSources = state.liveActiveSources.filter((s) => s !== src);
  };
  const startAt = Math.max(ctx.currentTime, state.livePlayAt);
  src.start(startAt);
  state.livePlayAt = startAt + buf.duration;
}

async function startLivePcmMic(ws) {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx({ sampleRate: 16000 });
    const source = ctx.createMediaStreamSource(stream);
    const proc = ctx.createScriptProcessor(4096, 1, 1);
    proc.onaudioprocess = (ev) => {
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      const input = ev.inputBuffer.getChannelData(0);
      let energy = 0;
      const pcm = new Int16Array(input.length);
      for (let i = 0; i < input.length; i++) {
        energy += input[i] * input[i];
        const s = Math.max(-1, Math.min(1, input[i]));
        pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      const rms = Math.sqrt(energy / Math.max(1, input.length));
      // Barge-in (Bug #16): interrupt speaking voice immediately when user speaks
      if (rms > 0.035 && (state.liveActiveSources.length > 0 || window.speechSynthesis?.speaking)) {
        stopSpeaking();
      }
      const bytes = new Uint8Array(pcm.buffer);
      let bin = "";
      for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
      ws.send(JSON.stringify({ type: "audio_pcm", data: btoa(bin) }));
    };
    source.connect(proc);
    proc.connect(ctx.destination);
    state.liveMicCleanup = () => {
      try {
        proc.disconnect();
        source.disconnect();
        ctx.close();
      } catch {
        // Ignore
      }
      stream.getTracks().forEach((tr) => tr.stop());
    };
    setLiveStatus(`🎙️ Gemini Live Audio active (${state.lang.toUpperCase()}) — speak anytime (interrupts automatically)!`, "alert-success");
  } catch (err) {
    setLiveStatus(`Live connected (mic unavailable: ${err.message}) — type a question below.`, "alert-warn");
  }
}

async function startSpeechBargeInMonitor() {
  if (state.liveBargeCleanup || !navigator.mediaDevices?.getUserMedia) return;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    const src = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 512;
    src.connect(analyser);
    const data = new Float32Array(analyser.fftSize);
    const timer = setInterval(() => {
      if (!window.speechSynthesis?.speaking) return;
      analyser.getFloatTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
      const rms = Math.sqrt(sum / data.length);
      if (rms > 0.04) {
        stopSpeaking();
      }
    }, 120);
    state.liveBargeCleanup = () => {
      clearInterval(timer);
      try {
        src.disconnect();
        ctx.close();
      } catch {
        // Ignore
      }
      stream.getTracks().forEach((tr) => tr.stop());
    };
  } catch {
    // Mic permission denied or unavailable; SpeechRecognition onspeechstart still cancels TTS
  }
}

function startFallbackSpeechRecognition() {
  if (state.liveRecognition) {
    try {
      state.liveRecognition.onend = null;
      state.liveRecognition.stop();
    } catch {
      // Ignore
    }
    state.liveRecognition = null;
  }
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const speechLang = { mr: "mr-IN", hi: "hi-IN", en: "en-IN" }[state.lang] || "en-IN";
  if (!SR) {
    setLiveStatus(
      `🔊 Live Voice QA active (${speechLang}) — type your question & press Ask Saathi for instant spoken answers.`,
      "alert-warn"
    );
    return;
  }
  startSpeechBargeInMonitor();
  const rec = new SR();
  rec.lang = speechLang;
  rec.interimResults = true;
  rec.continuous = true;
  rec.onspeechstart = () => {
    // Bug #16: interrupt speaking audio as soon as rider speaks
    stopSpeaking();
  };
  rec.onresult = (event) => {
    stopSpeaking();
    const last = event.results[event.results.length - 1];
    if (!last) return;
    const transcript = (last[0]?.transcript || "").trim();
    if (!transcript) return;
    $("askQuestionText").value = transcript;
    if (!last.isFinal || !state.liveWs || state.liveWs.readyState !== WebSocket.OPEN) return;
    state.lastQuestion = transcript;
    state.liveWs.send(JSON.stringify({ type: "text", text: transcript }));
  };
  rec.onerror = () => {
    setLiveStatus(
      `🔊 Live Voice QA ready (${speechLang}) — speak or type a question and tap Ask Saathi.`,
      "alert-warn"
    );
  };
  rec.onend = () => {
    if (state.liveWs && state.liveWs.readyState === WebSocket.OPEN && state.liveMode === "voice_fallback") {
      try {
        rec.start();
      } catch {
        // Ignore restart error if permissions blocked
      }
    }
  };
  try {
    rec.start();
    state.liveRecognition = rec;
    setLiveStatus(`🎙️ Live Voice listening (${speechLang}) — speak anytime to interrupt & ask!`, "alert-success");
  } catch {
    setLiveStatus(`🔊 Live Voice QA ready (${speechLang}) — type a question below.`, "alert-warn");
  }
}

$("btnLiveWs").addEventListener("click", () => {
  if (state.liveWs) {
    stopLiveVoiceSession();
    setLiveStatus("");
    return;
  }
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const params = new URLSearchParams({
    lang: state.lang,
    source_id: $("rideSource").value || "",
    dest_id: $("rideDest").value || "",
    current_idx: String(state.currentStopIdx || 0),
    rider_mode: state.riderMode,
  });
  if (state.authToken) {
    params.set("token", state.authToken);
  }
  setLiveStatus("⏳ Connecting Live Voice...", "alert-warn");
  const ws = new WebSocket(`${proto}//${location.host}/ws/live?${params.toString()}`);
  state.liveWs = ws;
  let liveTextBuf = "";

  ws.onopen = () => {
    $("btnLiveWs").textContent = "🔌 Live Connected (Tap to close)";
  };
  ws.onmessage = async (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "error") {
      setLiveStatus(msg.message, "alert-error");
      stopLiveVoiceSession();
    } else if (msg.type === "interrupted") {
      stopSpeaking();
    } else if (msg.type === "ready") {
      state.liveMode = msg.mode || "gemini_live";
      if (state.capturedImageBlob) {
        const buf = await state.capturedImageBlob.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let bin = "";
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        ws.send(JSON.stringify({ type: "image", data: btoa(bin) }));
      }
      if (state.liveMode === "gemini_live") {
        await startLivePcmMic(ws);
      } else {
        setLiveStatus(msg.notice || "Live Voice active.", "alert-warn");
        startFallbackSpeechRecognition();
      }
      const q = $("askQuestionText").value.trim();
      if (q) {
        state.lastQuestion = q;
        ws.send(JSON.stringify({ type: "text", text: q }));
      }
    } else if (msg.type === "user_transcript") {
      stopSpeaking();
      $("askQuestionText").value = msg.text;
      state.lastQuestion = msg.text;
    } else if (msg.type === "audio_pcm" && msg.data) {
      playPcm24kBase64(msg.data);
    } else if (msg.type === "text") {
      liveTextBuf += (liveTextBuf ? " " : "") + (msg.text || "");
      state.lastAnswer = liveTextBuf.trim();
      state.lastAnswerLang = msg.lang || state.lang;
      $("askSourceTag").textContent =
        state.liveMode === "gemini_live"
          ? "Saathi Live Voice (Gemini)"
          : msg.fallback_reason
          ? `Saathi Live QA • ${msg.fallback_reason}`
          : "Saathi Live QA";
      $("askAnswerText").textContent = state.lastAnswer;
      $("askResult").style.display = "block";
      if (state.liveMode === "voice_fallback") {
        speakText(state.lastAnswer, state.lastAnswerLang);
      }
    } else if (msg.type === "turn_complete") {
      liveTextBuf = "";
    }
  };
  ws.onerror = () => {
    setLiveStatus("WebSocket connection failed. Try Push-to-Talk or refresh.", "alert-error");
  };
  ws.onclose = () => {
    stopLiveVoiceSession();
  };
});

// ---- Tab 2: Offline Stop Counter (Issues #1 & #4) ----
function showMotionStatus(status) {
  const banner = $("motionStatusBanner");
  if (status === "active") {
    banner.style.display = "none";
    $("sensorVarText").textContent = "Sensor: active";
    return;
  }
  if (status === "permission_denied") {
    banner.textContent =
      "Motion sensor permission denied or unavailable — counter started in Timetable + Manual Stop mode. Tap '+1 Manual Stop' anytime or allow Motion & Orientation access in browser settings.";
    banner.style.display = "block";
    $("sensorVarText").textContent = "Sensor: timetable + manual";
    return;
  }
  banner.textContent =
    "Device accelerometer not detected — running in Timetable + Manual Stop mode.";
  banner.style.display = "block";
  $("sensorVarText").textContent = "Sensor: timetable + manual";
}

function handleStopProgress({ stops, elapsedSeconds, source }) {
  const route = state.activeRoute;
  if (!route) return;
  state.currentStopIdx = stops;
  state.rideElapsedSeconds = elapsedSeconds;
  const total = Math.max(1, route.stops);
  const pct = Math.min(100, Math.round((stops / total) * 100));
  $("stopProgressFill").style.width = `${pct}%`;

  const stations = state.bootstrap.stations.stations;
  const currentSid = route.ids[Math.min(stops, route.ids.length - 1)];
  const currentName = stations[currentSid]?.name?.[state.lang] || stations[currentSid]?.name?.en || "";

  $("stopCounterText").textContent = `Station ${stops} of ${total} — ${currentName} (${source})`;
  state.currentStops = stops;
  state.currentStationName = currentName;
  if (state.safetySessionId) {
    syncSafetySession(state.sosActive, `At ${currentName} (${stops}/${total} stops)`);
  }
  $("verifyStops").value = stops;
  $("verifyDuration").value = elapsedSeconds;
  renderRouteStepper(route, stops);
  renderMetroMap();
  updateLiveRideContextBar();
  if (state.liveWs && state.liveWs.readyState === WebSocket.OPEN) {
    state.liveWs.send(
      JSON.stringify({
        type: "ride_update",
        source_id: $("rideSource").value,
        dest_id: $("rideDest").value,
        current_idx: stops,
      })
    );
  }

  const alerts = state.bootstrap.stations.offline_alerts;
  const destSid = route.ids[total];
  const destExits = state.bootstrap.exits?.exits?.[destSid]?.gates || [];
  const bestGate = destExits.find((g) => g.lift) || destExits[0];
  const gateHint = bestGate
    ? ` Exit ${bestGate.id} (${bestGate.landmark}${bestGate.lift ? " • Lift" : ""})`
    : "";

  const uniqueLines = new Set(
    route.ids.flatMap((id) => stations[id]?.lines || [])
  );
  const isInterchangeRoute = route.ids.includes("CIVIL_COURT") && uniqueLines.size > 1;

  if (currentSid === "CIVIL_COURT" && isInterchangeRoute && stops < total) {
    const interMsg = alerts.interchange?.[state.lang] || alerts.interchange?.en || "";
    if (interMsg) {
      $("stopAlertBanner").innerHTML = `🔄 <b>${escapeHtml(interMsg)}</b>`;
      $("stopAlertBanner").style.display = "block";
      speakText(interMsg);
    }
  } else if (stops === total - 1 && total > 1) {
    const destName = stations[destSid].name[state.lang] || stations[destSid].name.en;
    const msg = alerts.next_stop[state.lang].replace("{station}", destName);
    $("stopAlertBanner").innerHTML = `
      <div>🔔 <b>${escapeHtml(msg)}</b>${gateHint ? `<div class="muted" style="margin-top:4px;">Recommended:${escapeHtml(gateHint)}</div>` : ""}</div>
      <div class="row-actions" style="margin-top:8px;">
        <button type="button" class="btn aqua small" id="btnHandoffLastMile">🛺 Exit Feeders &amp; Metro Pool →</button>
      </div>`;
    $("stopAlertBanner").style.display = "block";
    $("btnHandoffLastMile")?.addEventListener("click", () => {
      switchToTab("tab-pool");
      $("btnGetPlan").click();
    });
    speakText(msg);
  } else if (stops >= total) {
    const destName = stations[destSid].name[state.lang] || stations[destSid].name.en;
    const msg = alerts.arrived[state.lang].replace("{station}", destName);
    $("stopAlertBanner").innerHTML = `
      <div>✅ <b>${escapeHtml(msg)}</b>${gateHint ? `<div class="muted" style="margin-top:4px;">Recommended:${escapeHtml(gateHint)}</div>` : ""}</div>
      <div class="row-actions" style="margin-top:8px;">
        <button type="button" class="btn aqua small" id="btnHandoffLastMile">🛺 Exit Feeders &amp; Metro Pool →</button>
      </div>`;
    $("stopAlertBanner").style.display = "block";
    $("btnHandoffLastMile")?.addEventListener("click", () => {
      switchToTab("tab-pool");
      $("btnGetPlan").click();
    });
    $("btnGoVerify").style.display = "inline-flex";
    speakText(msg);
  }
}

$("btnStartRide").addEventListener("click", async () => {
  updateRouteSummary();
  const expected = Math.max(1, state.activeRoute?.stops || 5);
  $("stopProgressFill").style.width = "0%";
  $("stopAlertBanner").style.display = "none";
  $("btnGoVerify").style.display = "none";
  $("motionStatusBanner").style.display = "none";

  state.detectorHandle = await startStopDetector({
    expectedStops: expected,
    onStop: handleStopProgress,
    onSensorSample: (v) => ($("sensorVarText").textContent = `Var: ${v.toFixed(4)}`),
    onStatusChange: showMotionStatus,
  });
  $("btnStartRide").disabled = true;
  $("btnManualStop").disabled = false;
  $("btnStopRide").disabled = false;
});

$("btnManualStop").addEventListener("click", () => {
  state.detectorHandle?.manualNextStop();
});

$("btnReplayTrace").addEventListener("click", async () => {
  updateRouteSummary();
  const expected = Math.max(1, state.activeRoute?.stops || 5);
  const trace = await loadRecordedTrace();
  $("stopProgressFill").style.width = "0%";
  $("stopAlertBanner").style.display = "none";
  $("motionStatusBanner").style.display = "none";
  $("btnGoVerify").style.display = "none";
  $("sensorVarText").textContent = "Replaying train trace...";
  $("btnStartRide").disabled = true;
  $("btnStopRide").disabled = false;

  replayRecordedTrace({
    expectedStops: expected,
    trace,
    onStop: handleStopProgress,
    onComplete: () => {
      $("sensorVarText").textContent = "Replay complete";
      $("btnStartRide").disabled = false;
      $("btnStopRide").disabled = true;
      $("btnGoVerify").style.display = "inline-flex";
    },
  });
});

$("btnStopRide").addEventListener("click", () => {
  stopDetector();
  $("btnStartRide").disabled = false;
  $("btnManualStop").disabled = true;
  $("btnStopRide").disabled = true;
  $("sensorVarText").textContent = "Stopped";
  $("btnGoVerify").style.display = "inline-flex";
});

$("btnGoVerify").addEventListener("click", () => switchToTab("tab-miles"));

function copyTextSafe(text) {
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    return navigator.clipboard.writeText(text).then(() => true).catch(() => fallbackCopy(text));
  }
  return Promise.resolve(fallbackCopy(text));
}

function fallbackCopy(text) {
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

function buildLiveTripShareText() {
  const stations = state.bootstrap.stations.stations;
  const srcId = $("rideSource").value;
  const dstId = $("rideDest").value;
  const srcName = stations[srcId]?.name?.en || srcId;
  const dstName = stations[dstId]?.name?.en || dstId;
  const ids = state.activeRoute?.ids || [];
  const total = state.activeRoute?.stops || 0;
  const idx = Math.max(0, Math.min(state.currentStopIdx || 0, Math.max(0, ids.length - 1)));
  const curName = stations[ids[idx]]?.name?.en || srcName;
  const nxtName = idx + 1 < ids.length ? stations[ids[idx + 1]]?.name?.en : "Destination";
  const remStops = Math.max(0, total - idx);
  const remMin =
    total > 0
      ? Math.max(0, Math.round(((state.activeRoute?.duration_s || 0) * (remStops / total)) / 60))
      : 0;
  const modeLabel =
    state.riderMode === "ladies"
      ? "👩 Ladies Mode (Ladies Coach 1 • Women-Only Pool)"
      : state.riderMode === "student"
      ? "🎒 Student Mode"
      : "🚇 Pune Metro";
  const poolLine = state.lastPoolMatch?.match_id
    ? `\nShared Auto Pool ID: ${state.lastPoolMatch.match_id} (Meet: ${state.lastPoolMatch.meeting_point})`
    : "";
  const timeStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return (
    `Saathi Live Trip Status [${timeStr}]\n` +
    `Mode: ${modeLabel}\n` +
    `Route: ${srcName} → ${dstName}\n` +
    `Current Stop: ${curName} (${idx}/${total}) | Next: ${nxtName}\n` +
    `ETA: ~${remMin} min (${remStops} stops left)${poolLine}\n` +
    `Track via Saathi: ${window.location.origin}`
  );
}

async function shareLiveTripStatus(targetBoxId) {
  if (!state.bootstrap) return;
  const text = buildLiveTripShareText();
  const copied = await copyTextSafe(text);
  const waUrl = `https://wa.me/?text=${encodeURIComponent(text)}`;
  const box = $(targetBoxId);
  const hasNativeShare = typeof navigator.share === "function";

  box.innerHTML = `
    <div class="admin-header-row">
      <strong>📍 Live Trip Status Ready</strong>
      <button type="button" class="btn secondary small" id="${targetBoxId}_close">✕</button>
    </div>
    <p class="muted" style="margin:6px 0;">${copied ? "✅ Copied to clipboard! Share with family or friends:" : "Tap Copy or WhatsApp below to share:"}</p>
    <pre style="white-space:pre-wrap; background:var(--surface-2); padding:10px; border-radius:8px; font-size:0.8rem; margin:6px 0;">${escapeHtml(text)}</pre>
    <div class="row-actions" style="margin-top:8px;">
      <a class="btn green small" href="${waUrl}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;">💬 Share on WhatsApp</a>
      <button type="button" class="btn aqua small" id="${targetBoxId}_copy">📋 Copy Status</button>
      ${hasNativeShare ? `<button type="button" class="btn secondary small" id="${targetBoxId}_native">📤 Device Share</button>` : ""}
    </div>`;
  box.style.display = "block";

  $(`${targetBoxId}_close`)?.addEventListener("click", () => {
    box.style.display = "none";
  });
  $(`${targetBoxId}_copy`)?.addEventListener("click", async () => {
    const ok = await copyTextSafe(text);
    $(`${targetBoxId}_copy`).textContent = ok ? "✅ Copied!" : "Select & Copy above";
  });
  $(`${targetBoxId}_native`)?.addEventListener("click", async () => {
    try {
      await navigator.share({ title: "Saathi Live Trip Status", text });
    } catch {
      // User dismissed native share sheet; inline card remains available
    }
  });
}

$("btnShareTripRide").addEventListener("click", () => shareLiveTripStatus("tripShareBox"));
$("btnShareTripPool").addEventListener("click", () => shareLiveTripStatus("poolShareBox"));

// ---- Tab 3: Last-Mile Planner & Metro Pool (Issues #5, #6, #7, #10, #23) ----
$("planDest").addEventListener("input", () => {
  $("poolDest").value = $("planDest").value;
});
$("poolDest").addEventListener("input", () => {
  $("planDest").value = $("poolDest").value;
});

function renderPlanMetroAndGates(data) {
  const metaBox = $("planMetroMeta");
  const gatesBox = $("planExitGatesList");

  if (data.metro_route) {
    const mr = data.metro_route;
    const stuFare = Math.max(7, Math.round(mr.fare_token_inr * 0.7));
    const mins = Math.max(1, Math.round((mr.expected_duration_s || 0) / 60));
    metaBox.innerHTML = `
      <div><b>🚇 Metro Leg:</b> ${mr.stops} stops • ${mr.distance_km} km • ~${mins} min</div>
      <div><b>🚃 Board Coach:</b> Coach ${mr.recommended_coach || 2}${state.riderMode === "ladies" ? " (Ladies Coach)" : ""}</div>
      <div><b>🎟️ Fares:</b> Token ₹${mr.fare_token_inr} • Smart Card ₹${mr.fare_card_inr} • Student ₹${stuFare}</div>
      ${mr.interchange_at ? `<div><b>🔄 Interchange:</b> ${escapeHtml(mr.interchange_at)} (~3 min walk)</div>` : ""}`;
    metaBox.style.display = "flex";
  } else {
    metaBox.style.display = "none";
  }

  if (Array.isArray(data.exit_gates) && data.exit_gates.length) {
    gatesBox.innerHTML = data.exit_gates
      .map(
        (g) => `
        <div class="gate-card">
          <div><b>Exit ${escapeHtml(g.id)}</b> — ${escapeHtml(g.landmark || "")}</div>
          <div class="gate-badges">
            ${g.lift ? '<span class="gate-badge">♿ Lift</span>' : ""}
            ${g.escalator ? '<span class="gate-badge">🪜 Escalator</span>' : ""}
            ${g.auto_stand ? '<span class="gate-badge">🛺 Auto Stand</span>' : ""}
          </div>
        </div>`
      )
      .join("");
    gatesBox.style.display = "grid";
  } else {
    gatesBox.style.display = "none";
  }
}

$("btnGetPlan").addEventListener("click", async () => {
  const btn = $("btnGetPlan");
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Planning...";

  const payload = {
    source_station: $("rideSource").value,
    exit_station: $("planExitStation").value,
    destination: $("planDest").value || "Tech Park",
    language: state.lang,
    accessibility_priority: $("planAccessCheck").checked,
    rider_mode: state.riderMode,
  };
  try {
    const res = await authFetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    renderPlanMetroAndGates(data);
    $("planSummaryText").textContent = data.recommended_summary;
    const list = $("planOptionsList");
    list.innerHTML = "";
    data.options.forEach((opt) => {
      const div = document.createElement("div");
      div.className = "option-card";
      div.innerHTML = `<div><strong>${escapeHtml(opt.label)}</strong><div class="muted">${escapeHtml(opt.notes)} • Exit ${escapeHtml(opt.exit_id || "A")} • ~${opt.eta_min} min</div></div><div class="price">₹${opt.fare_inr}</div>`;
      list.appendChild(div);
    });
    $("planResultBox").style.display = "block";
  } catch {
    const exitSid = $("planExitStation").value;
    const feeders = state.bootstrap?.feeders?.feeders?.[exitSid] || [];
    const offlineGates = state.bootstrap?.exits?.exits?.[exitSid]?.gates || [];
    renderPlanMetroAndGates({ metro_route: null, exit_gates: offlineGates });
    $("planSummaryText").textContent = "Offline cached feeder options:";
    const list = $("planOptionsList");
    list.innerHTML = feeders
      .map(
        (f) =>
          `<div class="option-card"><div><strong>${escapeHtml(f.operator)} (${escapeHtml(f.route)}) → ${escapeHtml(f.destination_area)}</strong><div class="muted">Exit ${escapeHtml(f.exit_id)} • Every ${f.frequency_min} min</div></div><div class="price">₹${f.fare_inr}</div></div>`
      )
      .join("");
    $("planResultBox").style.display = "block";
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
});

$("btnJoinPool").addEventListener("click", async () => {
  const btn = $("btnJoinPool");
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Matching...";

  const riderName = $("poolRiderName").value.trim() || "Commuter";
  const payload = {
    rider_id: $("verifyRiderId").value || "rider_demo",
    rider_name: riderName,
    station_id: $("planExitStation").value,
    destination: $("poolDest").value,
    women_only: $("poolWomenOnly").checked,
    simulate_demo_match: $("poolSimulate").checked,
  };
  try {
    const res = await authFetch("/api/pool/join", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    state.lastPoolMatch = data.matched ? data : null;
    const box = $("poolMatchBox");
    if (data.matched) {
      const ridersHtml = data.co_riders
        .map(
          (c) =>
            `<li><span><b>${escapeHtml(c.rider_name)}</b>${c.women_only ? " (👩 Women-only)" : ""}</span><span class="muted">→ ${escapeHtml(c.destination)}</span></li>`
        )
        .join("");

      box.innerHTML = `
        <div class="pool-header">
          <strong>🤝 Shared Auto Match Confirmed!</strong>
          <div class="row-actions" style="align-items:center;">
            <span class="pool-id-badge" title="Show this Pool ID to co-riders &amp; auto driver">Pool ID: ${escapeHtml(data.match_id)}</span>
            <button type="button" class="btn secondary small" id="btnCopyPoolId">📋 Copy ID</button>
          </div>
        </div>
        <p class="muted" style="margin:8px 0 0 0;">${escapeHtml(data.pool_id_details)}</p>
        <div class="pool-meta-grid">
          <div class="pool-meta-item"><small>Exit Station &amp; Cluster</small><b>${escapeHtml(data.station_name || data.station_id)}</b> → ${escapeHtml(data.cluster_label)}</div>
          <div class="pool-meta-item"><small>Meeting Point</small><b>${escapeHtml(data.meeting_point)}</b></div>
          <div class="pool-meta-item"><small>Pickup Window &amp; Seats</small><b>${escapeHtml(data.pickup_window)}</b> • ${data.seats_filled}/${data.max_seats} riders</div>
          <div class="pool-meta-item"><small>Split Auto Fare</small><b>₹${data.estimated_pooled_fare_inr} each</b> (vs ₹${data.estimated_solo_fare_inr} solo • Save ₹${data.savings_inr})</div>
        </div>
        <ul class="pool-riders-list">
          <li><span><b>${escapeHtml(riderName)} (You)</b></span><span class="muted">→ ${escapeHtml(payload.destination)}</span></li>
          ${ridersHtml}
        </ul>`;
      box.style.display = "block";
      $("btnCopyPoolId")?.addEventListener("click", () => {
        navigator.clipboard?.writeText(data.match_id).catch(() => {});
        $("btnCopyPoolId").textContent = "✅ Copied";
      });
    } else {
      box.innerHTML = `
        <strong>⏳ Waiting in Metro Pool (${escapeHtml(data.cluster_label)})</strong>
        <p class="muted" style="margin:6px 0 0 0;">${escapeHtml(data.pool_id_details)}</p>
        <p class="muted" style="margin:4px 0 0 0;">Meeting point: <b>${escapeHtml(data.meeting_point)}</b> • ${escapeHtml(data.pickup_window)}</p>`;
      box.style.display = "block";
    }
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
});

// ---- Tab 4: Proof-of-Ride, Camera Scan & Green Miles Rewards (Issues #24 & #25) ----
function stopTicketCamera() {
  if (state.ticketCamStream) {
    state.ticketCamStream.getTracks().forEach((tr) => tr.stop());
    state.ticketCamStream = null;
  }
}

$("btnToggleTicketCam").addEventListener("click", async () => {
  if (state.ticketCamStream) {
    stopTicketCamera();
    $("ticketCamVideo").style.display = "none";
    $("btnSnapTicketCam").style.display = "none";
    if (!state.verifyTicketBlob) $("ticketCamBox").style.display = "none";
    return;
  }
  try {
    state.ticketCamStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment" },
      audio: false,
    });
    $("ticketCamBox").style.display = "flex";
    $("ticketCamVideo").srcObject = state.ticketCamStream;
    $("ticketCamVideo").style.display = "block";
    $("ticketCamPreview").style.display = "none";
    $("btnSnapTicketCam").style.display = "inline-flex";
  } catch (err) {
    $("verifyResultBox").innerHTML = `<div class="answer-box">Camera unavailable: ${escapeHtml(err.message)}. Use file upload above instead.</div>`;
    $("verifyResultBox").style.display = "block";
  }
});

$("btnSnapTicketCam").addEventListener("click", () => {
  const video = $("ticketCamVideo");
  const canvas = $("ticketCamCanvas");
  canvas.width = video.videoWidth || 640;
  canvas.height = video.videoHeight || 480;
  canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
  canvas.toBlob(
    (blob) => {
      if (!blob) return;
      state.verifyTicketBlob = blob;
      $("ticketCamPreview").src = URL.createObjectURL(blob);
      $("ticketCamPreview").style.display = "block";
      $("ticketCamVideo").style.display = "none";
      $("btnSnapTicketCam").style.display = "none";
      $("btnClearTicketCam").style.display = "inline-flex";
      stopTicketCamera();
    },
    "image/jpeg",
    0.85
  );
});

$("btnClearTicketCam").addEventListener("click", () => {
  state.verifyTicketBlob = null;
  $("ticketCamPreview").src = "";
  $("ticketCamPreview").style.display = "none";
  $("btnClearTicketCam").style.display = "none";
  $("ticketCamBox").style.display = "none";
  stopTicketCamera();
});

async function refreshOfflineCount() {
  const pending = await getPendingRides();
  $("offlineQueueCount").textContent = String(pending.length);
}

async function syncOfflineQueue() {
  const pending = await getPendingRides();
  if (!pending.length || !navigator.onLine || !state.authUser) return;
  try {
    const res = await authFetch("/api/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pending),
    });
    if (res.ok) {
      await clearPendingRides();
      await refreshOfflineCount();
      await refreshWallet();
    }
  } catch {
    // Retry next time online
  }
}

$("btnSyncOffline").addEventListener("click", syncOfflineQueue);

$("btnVerifyAndEarn").addEventListener("click", async () => {
  const riderId = $("verifyRiderId").value || "aaji_demo";
  const src = $("rideSource").value;
  const dst = $("rideDest").value;
  const stops = parseInt($("verifyStops").value || "0", 10);
  const dur = parseInt($("verifyDuration").value || "60", 10);
  const baseline = $("verifyBaseline").value;
  const offPeak = $("milesOffPeak").checked;
  const pooled = $("milesPooled").checked;

  if (!navigator.onLine) {
    await queueOfflineRide({
      client_ride_id: `off_${Date.now()}`,
      rider_id: riderId,
      source_station: src,
      destination_station: dst,
      observed_stops: stops,
      observed_duration_s: dur,
      baseline_mode: baseline,
      off_peak: offPeak,
      pooled_last_mile: pooled,
      exit_destination: $("planDest").value || "",
    });
    await refreshOfflineCount();
    $("verifyResultBox").innerHTML = `<div class="answer-box">Offline detected: Ride queued in IndexedDB! It will verify &amp; credit Green Miles automatically when signal returns.</div>`;
    $("verifyResultBox").style.display = "block";
    return;
  }

  const fd = new FormData();
  fd.append("rider_id", riderId);
  fd.append("source_station", src);
  fd.append("destination_station", dst);
  fd.append("exit_destination", $("planDest").value || "");
  fd.append("observed_stops", String(stops));
  fd.append("observed_duration_s", String(dur));
  fd.append("manual_ticket_id", ($("verifyTicketId")?.value || "").trim());
  fd.append("off_peak", String(offPeak));
  fd.append("pooled_last_mile", String(pooled));
  const file = $("verifyTicketFile").files?.[0] || state.verifyTicketBlob;
  if (file) fd.append("ticket_image", file, "ticket.jpg");

  const vRes = await authFetch("/api/verify", { method: "POST", body: fd });
  const vData = await vRes.json();
  if (!vRes.ok) {
    $("verifyResultBox").innerHTML = `<div class="answer-box">${escapeHtml(vData.detail || "Verification failed")}</div>`;
    $("verifyResultBox").style.display = "block";
    return;
  }

  const mRes = await authFetch("/api/miles", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ride_id: vData.ride_id,
      rider_id: riderId,
      baseline_mode: baseline,
      off_peak: offPeak,
      pooled_last_mile: pooled,
      language: state.lang,
    }),
  });
  const mData = await mRes.json();

  const tInfo = vData.ticket || {};
  const ticketMeta = tInfo.is_metro_ticket
    ? `<div class="muted" style="margin-top:6px; font-size:0.8rem;">🎟️ Ticket (${vData.used_gemini ? "Gemini Vision" : "Sensor/Manual"}): <b>${escapeHtml(tInfo.source_station || src)}</b> → <b>${escapeHtml(tInfo.destination_station || dst)}</b> • Confidence ${Math.round((tInfo.confidence || 0) * 100)}%</div>`
    : "";

  $("verifyResultBox").innerHTML = `
    <div class="celebrate">
      <div>Status: <b>${escapeHtml(vData.status.toUpperCase())}</b> — ${escapeHtml(vData.reason)}</div>
      ${ticketMeta}
      <div class="big-num" style="margin:6px 0;">+${mData.miles_earned} Green Miles</div>
      <div><b>${mData.co2_saved_kg} kg CO₂ saved</b> (×${mData.multiplier} multiplier)</div>
      <p style="margin:8px 0 0 0;">${escapeHtml(mData.carbon_story)}</p>
    </div>`;
  $("verifyResultBox").style.display = "block";
  await refreshWallet();
});

async function refreshWallet() {
  const riderId = $("verifyRiderId").value || state.authUser?.rider_id || "aaji_demo";
  try {
    const res = await authFetch(`/api/wallet/${encodeURIComponent(riderId)}`);
    if (!res.ok) return;
    const data = await res.json();
    state.lastWalletData = data;
    const miles = Number(data.wallet.total_miles || 0);
    const co2 = Number(data.wallet.total_co2_kg || 0);
    $("walletMiles").textContent = String(miles);
    $("walletCo2").textContent = `${co2} kg`;
    const petrolL = (co2 / 2.31).toFixed(1);
    const treeDays = Math.max(0, Math.round(co2 / 0.06));
    $("walletCarbonEquiv").textContent = `≈ ${petrolL} L petrol saved • ${treeDays} tree-days absorbed`;
    $("walletHistory").innerHTML =
      data.rides
        .slice(0, 5)
        .map(
          (r) =>
            `<div>• ${escapeHtml(r.source_station)} → ${escapeHtml(r.destination_station)}: <b>+${r.miles_earned} miles</b> (${r.co2_saved_kg} kg CO₂, ${escapeHtml(r.status)})</div>`
        )
        .join("") || "No rides logged yet.";

    const vouchers = data.redemptions || [];
    $("walletRedemptions").innerHTML = vouchers.length
      ? `<div><b>🎟️ My Redeemed Vouchers</b></div>` +
        vouchers
          .slice(0, 5)
          .map(
            (v) =>
              `<div style="margin-top:4px; display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap;"><span>• ${escapeHtml(v.reward_title)} (-${v.miles_cost} mi)</span><span class="voucher-pill">${escapeHtml(v.voucher_code)}</span></div>`
          )
          .join("")
      : "No rewards redeemed yet. Earn 25+ Green Miles to unlock your first voucher!";
    renderRewardsCatalog();
  } catch {
    // Offline
  }
}

async function loadRewardsCatalog() {
  try {
    const res = await authFetch("/api/rewards/catalog");
    if (!res.ok) return;
    state.rewardsCatalog = await res.json();
    renderRewardsCatalog();
  } catch {
    // Offline
  }
}

function renderRewardsCatalog() {
  const container = $("rewardsCatalogList");
  if (!container) return;
  const balance = Number(state.lastWalletData?.wallet?.total_miles || 0);
  if (!state.rewardsCatalog.length) {
    container.innerHTML = `<div class="muted">Rewards catalog available when online.</div>`;
    return;
  }
  container.innerHTML = state.rewardsCatalog
    .map((item) => {
      const canAfford = balance >= item.miles_cost;
      return `
        <div class="reward-card">
          <div>
            <div><strong>${escapeHtml(item.title)}</strong></div>
            <div class="muted" style="font-size:0.78rem; margin-top:3px;">${escapeHtml(item.partner)} • ${escapeHtml(item.description)}</div>
          </div>
          <div class="admin-header-row">
            <span class="line-tag">${item.miles_cost} Miles</span>
            <button type="button" class="btn green small btn-redeem-reward" data-reward-id="${escapeHtml(item.reward_id)}" ${canAfford ? "" : "disabled"}>
              ${canAfford ? "Redeem" : `Need ${item.miles_cost - balance} more`}
            </button>
          </div>
        </div>`;
    })
    .join("");

  container.querySelectorAll(".btn-redeem-reward").forEach((btn) => {
    btn.addEventListener("click", () => redeemRewardItem(btn.dataset.rewardId));
  });
}

async function redeemRewardItem(rewardId) {
  const banner = $("rewardRedeemStatus");
  banner.style.display = "none";
  try {
    const res = await authFetch("/api/rewards/redeem", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reward_id: rewardId,
        rider_id: $("verifyRiderId").value || state.authUser?.rider_id,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      banner.className = "alert-banner alert-error";
      banner.textContent = data.detail || "Could not redeem reward.";
      banner.style.display = "block";
      return;
    }
    banner.className = "alert-banner alert-success";
    banner.innerHTML = `🎉 Redeemed <b>${escapeHtml(data.reward_title)}</b>! Voucher: <span class="voucher-pill">${escapeHtml(data.voucher_code)}</span> (${data.remaining_miles} miles left)`;
    banner.style.display = "block";
    await refreshWallet();
  } catch {
    banner.className = "alert-banner alert-error";
    banner.textContent = "Connect to network to redeem rewards.";
    banner.style.display = "block";
  }
}

$("btnShareCarbonStory").addEventListener("click", async () => {
  const miles = $("walletMiles").textContent || "0";
  const co2 = $("walletCo2").textContent || "0 kg";
  const text = `I've avoided ${co2} of CO₂ and earned ${miles} Green Miles riding Pune Metro with Saathi! 🌱🚇 ${window.location.origin}`;
  await copyTextSafe(text);
  if (navigator.share) {
    try {
      await navigator.share({ title: "My Saathi Carbon Impact", text });
      return;
    } catch {
      // Fallback copied banner
    }
  }
  const banner = $("rewardRedeemStatus");
  banner.className = "alert-banner alert-success";
  banner.textContent = "✅ Carbon Impact summary copied to clipboard!";
  banner.style.display = "block";
});

// ---- Tab 5: Admin-Only Insights + Markdown Rendering (Issues #8 & #9) ----
function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderInlineMarkdown(text) {
  let s = escapeHtml(text);
  s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
  s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  return s;
}

function renderMarkdown(md) {
  const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
  const html = [];
  let i = 0;

  const isTableRow = (line) => /^\s*\|.*\|\s*$/.test(line);
  const isSeparatorRow = (line) => /^\s*\|[\s:\-|]+\|\s*$/.test(line);

  while (i < lines.length) {
    const line = lines[i];

    // GFM Table
    if (isTableRow(line) && i + 1 < lines.length && isSeparatorRow(lines[i + 1])) {
      const headers = line.trim().slice(1, -1).split("|").map((c) => c.trim());
      i += 2;
      const rows = [];
      while (i < lines.length && isTableRow(lines[i])) {
        rows.push(lines[i].trim().slice(1, -1).split("|").map((c) => c.trim()));
        i += 1;
      }
      html.push("<table><thead><tr>");
      headers.forEach((h) => html.push(`<th>${renderInlineMarkdown(h)}</th>`));
      html.push("</tr></thead><tbody>");
      rows.forEach((r) => {
        html.push("<tr>");
        r.forEach((cell) => html.push(`<td>${renderInlineMarkdown(cell)}</td>`));
        html.push("</tr>");
      });
      html.push("</tbody></table>");
      continue;
    }

    // Headings
    const hMatch = line.match(/^(#{1,4})\s+(.*)$/);
    if (hMatch) {
      const level = hMatch[1].length;
      html.push(`<h${level}>${renderInlineMarkdown(hMatch[2])}</h${level}>`);
      i += 1;
      continue;
    }

    // Bullet list
    if (/^\s*[-*]\s+/.test(line)) {
      html.push("<ul>");
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        html.push(`<li>${renderInlineMarkdown(lines[i].replace(/^\s*[-*]\s+/, ""))}</li>`);
        i += 1;
      }
      html.push("</ul>");
      continue;
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      html.push("<ol>");
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        html.push(`<li>${renderInlineMarkdown(lines[i].replace(/^\s*\d+\.\s+/, ""))}</li>`);
        i += 1;
      }
      html.push("</ol>");
      continue;
    }

    if (!line.trim()) {
      i += 1;
      continue;
    }

    html.push(`<p>${renderInlineMarkdown(line)}</p>`);
    i += 1;
  }

  return html.join("");
}

// ---- Authentication & Role-Based Views (Issue #12) ----
function saveAuthStorage(user, token) {
  state.authUser = user;
  if (token) {
    state.authToken = token;
    localStorage.setItem("saathi_auth_token", token);
  }
  localStorage.setItem("saathi_auth_user", JSON.stringify(user));
}

function clearAuthStorage() {
  state.authUser = null;
  state.authToken = null;
  state.otpChallengeId = null;
  state.demoOtp = null;
  localStorage.removeItem("saathi_auth_token");
  localStorage.removeItem("saathi_auth_user");
}

function showAuthMessage(message, kind = "alert-error") {
  const banner = $("authMessageBanner");
  if (!message) {
    banner.style.display = "none";
    banner.textContent = "";
    return;
  }
  banner.textContent = message;
  banner.className = `alert-banner ${kind}`;
  banner.style.display = "block";
}

function maskPhoneDisplay(phone) {
  if (!phone || phone.length <= 6) return phone || "";
  return `${phone.slice(0, 3)}••••${phone.slice(-4)}`;
}

async function authFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.authToken) {
    headers.set("Authorization", `Bearer ${state.authToken}`);
  }
  const res = await fetch(url, {
    ...options,
    headers,
    credentials: "same-origin",
  });
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    clearAuthStorage();
    applyAuthState(null, null);
    showAuthMessage("Session expired. Please sign in again.", "alert-warn");
  }
  return res;
}

function switchAuthRoleTab(role) {
  state.authRoleTab = role;
  $("btnRoleUser").classList.toggle("active", role === "user");
  $("btnRoleAdmin").classList.toggle("active", role === "admin");
  $("userLoginForm").style.display = role === "user" ? "flex" : "none";
  $("adminLoginForm").style.display = role === "admin" ? "flex" : "none";
  showAuthMessage("");
}

document.querySelectorAll("[data-auth-role]").forEach((btn) => {
  btn.addEventListener("click", () => switchAuthRoleTab(btn.dataset.authRole));
});

function applyAuthState(user, token) {
  if (!user) {
    state.authUser = null;
    state.safetySessionId = null;
    state.sosActive = false;
    state.lastWalletData = null;
    state.lastPoolMatch = null;
    ["verifyResultBox", "poolMatchBox", "safetyStatusBox", "tripShareBox", "poolShareBox"].forEach((id) => {
      if ($(id)) $(id).style.display = "none";
    });
    if ($("insMarkdown")) $("insMarkdown").innerHTML = "";
    if ($("pendingRidesList")) $("pendingRidesList").innerHTML = "";
    document.body.classList.remove("authed", "is-admin");
    $("authView").style.display = "block";
    $("appMain").style.display = "none";
    $("modeBar").style.display = "none";
    $("userSessionChip").style.display = "none";
    $("btnLogout").style.display = "none";
    return;
  }

  saveAuthStorage(user, token);
  const isAdmin = user.role === "admin";
  document.body.classList.add("authed");
  document.body.classList.toggle("is-admin", isAdmin);
  $("authView").style.display = "none";
  $("appMain").style.display = "block";
  $("modeBar").style.display = "flex";
  $("btnLogout").style.display = "inline-flex";

  const chip = $("userSessionChip");
  if (isAdmin) {
    chip.textContent = `🛡️ ${user.name}`;
  } else {
    const phonePart = user.phone ? ` (${maskPhoneDisplay(user.phone)})` : "";
    chip.textContent = `👤 ${user.name}${phonePart}`;
  }
  chip.style.display = "inline-flex";

  $("verifyRiderId").value = user.rider_id || "aaji_demo";
  $("verifyRiderId").readOnly = user.role === "user";
  if (!$("poolRiderName").value.trim() && user.name) {
    $("poolRiderName").value = user.name;
  }

  $("tab-insights").style.display = isAdmin ? "" : "none";

  switchToTab(isAdmin ? "tab-insights" : state.riderMode === "tourism" ? "tab-ride" : "tab-live");
}

$("btnRequestOtp").addEventListener("click", async () => {
  const phone = $("loginPhone").value.trim();
  const name = $("loginUserName").value.trim();
  showAuthMessage("");

  const btn = $("btnRequestOtp");
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Sending...";
  try {
    const res = await fetch("/api/auth/otp/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ phone, name }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAuthMessage(data.detail || "Could not send OTP.");
      return;
    }
    state.otpChallengeId = data.challenge_id;
    state.demoOtp = data.demo_otp || null;
    $("otpStepBox").style.display = "flex";
    $("loginOtpInput").value = "";
    if (data.demo_otp) {
      $("demoOtpValue").textContent = data.demo_otp;
      $("demoOtpNotice").style.display = "block";
    } else {
      $("demoOtpNotice").style.display = "none";
    }
    showAuthMessage(data.message, "alert-success");
    $("loginOtpInput").focus();
  } catch {
    showAuthMessage("Network error while sending OTP.");
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
});

$("btnFillDemoOtp").addEventListener("click", () => {
  if (state.demoOtp) {
    $("loginOtpInput").value = state.demoOtp;
    $("loginOtpInput").focus();
  }
});

$("btnResetOtp").addEventListener("click", () => {
  state.otpChallengeId = null;
  state.demoOtp = null;
  $("otpStepBox").style.display = "none";
  $("demoOtpNotice").style.display = "none";
  $("loginOtpInput").value = "";
  showAuthMessage("");
});

$("btnVerifyOtp").addEventListener("click", async () => {
  const phone = $("loginPhone").value.trim();
  const otp = $("loginOtpInput").value.trim();
  const name = $("loginUserName").value.trim();
  showAuthMessage("");

  const btn = $("btnVerifyOtp");
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Verifying...";
  try {
    const res = await fetch("/api/auth/otp/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        phone,
        otp,
        challenge_id: state.otpChallengeId,
        name,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAuthMessage(data.detail || "Invalid OTP.");
      return;
    }
    $("otpStepBox").style.display = "none";
    $("demoOtpNotice").style.display = "none";
    $("loginOtpInput").value = "";
    applyAuthState(data.user, data.access_token);
    await initBootstrap();
  } catch {
    showAuthMessage("Network error while verifying OTP.");
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
});

$("btnAdminLogin").addEventListener("click", async () => {
  const username = $("loginAdminUser").value.trim();
  const password = $("loginAdminPass").value;
  showAuthMessage("");

  const btn = $("btnAdminLogin");
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Signing in...";
  try {
    const res = await fetch("/api/auth/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAuthMessage(data.detail || "Invalid admin credentials.");
      return;
    }
    $("loginAdminPass").value = "";
    applyAuthState(data.user, data.access_token);
    await initBootstrap();
  } catch {
    showAuthMessage("Network error while signing in as admin.");
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
});

$("loginPhone").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("btnRequestOtp").click();
});
$("loginOtpInput").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("btnVerifyOtp").click();
});
$("loginAdminPass").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("btnAdminLogin").click();
});

$("btnLogout").addEventListener("click", async () => {
  try {
    await authFetch("/api/auth/logout", { method: "POST" });
  } catch {
    // Ignore offline errors on logout
  }
  clearAuthStorage();
  applyAuthState(null, null);
  switchAuthRoleTab("user");
});

async function loadInsights(type) {
  if (state.authUser?.role !== "admin") return;
  $("insMarkdown").innerHTML = "<p>Generating insights...</p>";
  try {
    const res = await authFetch(`/api/insights?type=${type}`);
    const data = await res.json();
    if (!res.ok) {
      $("insMarkdown").innerHTML = `<p>${escapeHtml(data.detail || "Admin access required.")}</p>`;
      return;
    }
    $("insTotalRides").textContent = String(data.total_verified_rides);
    $("insTotalCo2").textContent = `${data.total_co2_saved_kg} kg`;
    $("insMarkdown").innerHTML = renderMarkdown(data.markdown_report);

    const maxCount = Math.max(1, ...data.station_stats.map((s) => s.ride_count || 1));
    $("insBars").innerHTML = data.station_stats
      .slice(0, 5)
      .map((s) => {
        const label =
          type === "operator"
            ? `${s.destination_station} → ${s.area} (${s.ride_hour}:00)`
            : `${s.employer_tag} (${s.source_station} → ${s.destination_station})`;
        const pct = Math.round(((s.ride_count || 1) / maxCount) * 100);
        return `<div class="bar-row"><div class="bar-label"><span>${escapeHtml(label)}</span><b>${s.ride_count} rides</b></div><div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div></div>`;
      })
      .join("");
  } catch {
    $("insMarkdown").innerHTML = "<p>Connect to network to refresh aggregated insights.</p>";
  }
}

$("btnInsightsOperator").addEventListener("click", () => loadInsights("operator"));
$("btnInsightsEmployer").addEventListener("click", () => loadInsights("employer"));

async function loadPendingRides() {
  if (state.authUser?.role !== "admin") return;
  const list = $("pendingRidesList");
  const msg = $("pendingModerationMsg");
  if (!list) return;
  list.innerHTML = `<div class="muted">Loading pending queue...</div>`;
  try {
    const res = await authFetch("/api/admin/rides/pending");
    const items = await res.json();
    if (!res.ok) {
      list.innerHTML = `<div class="muted">${escapeHtml(items.detail || "Unable to load pending rides.")}</div>`;
      return;
    }
    if (!items.length) {
      list.innerHTML = `<div class="muted">No rides awaiting moderation right now.</div>`;
      return;
    }
    list.innerHTML = items
      .map(
        (r) => `
        <div class="pending-card">
          <div>
            <div><b>${escapeHtml(r.source_station)} → ${escapeHtml(r.destination_station)}</b> (${r.distance_km} km)</div>
            <div class="muted" style="font-size:0.78rem;">
              Stops: ${r.observed_stops}/${r.expected_stops} • Duration: ${r.observed_duration_s}s/${r.expected_duration_s}s • Confidence: ${Math.round((r.confidence || 0) * 100)}%
            </div>
          </div>
          <div class="row-actions">
            <button type="button" class="btn green small btn-review-ride" data-ride-id="${escapeHtml(r.ride_id)}" data-decision="approve">✅ Approve</button>
            <button type="button" class="btn danger small btn-review-ride" data-ride-id="${escapeHtml(r.ride_id)}" data-decision="reject">❌ Reject</button>
          </div>
        </div>`
      )
      .join("");

    list.querySelectorAll(".btn-review-ride").forEach((btn) => {
      btn.addEventListener("click", () =>
        reviewPendingRide(btn.dataset.rideId, btn.dataset.decision)
      );
    });
  } catch {
    msg.className = "alert-banner alert-error";
    msg.textContent = "Connect to network to load pending moderation queue.";
    msg.style.display = "block";
  }
}

async function reviewPendingRide(rideId, decision) {
  const msg = $("pendingModerationMsg");
  msg.style.display = "none";
  try {
    const res = await authFetch(`/api/admin/rides/${encodeURIComponent(rideId)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
    const data = await res.json();
    if (!res.ok) {
      msg.className = "alert-banner alert-error";
      msg.textContent = data.detail || "Moderation failed.";
      msg.style.display = "block";
      return;
    }
    msg.className = "alert-banner alert-success";
    msg.textContent = data.message;
    msg.style.display = "block";
    await Promise.all([loadPendingRides(), loadInsights("operator")]);
  } catch {
    msg.className = "alert-banner alert-error";
    msg.textContent = "Network error while reviewing ride.";
    msg.style.display = "block";
  }
}

$("btnRefreshPending").addEventListener("click", loadPendingRides);

async function initAuth() {
  if (navigator.onLine) {
    try {
      const res = await authFetch("/api/auth/me");
      if (res.ok) {
        const data = await res.json();
        applyAuthState(data.user, state.authToken);
        await initBootstrap();
        return;
      }
    } catch {
      // Network hiccup: fall back to cached session if available
    }
    clearAuthStorage();
    applyAuthState(null, null);
    return;
  }

  const cachedUserRaw = localStorage.getItem("saathi_auth_user");
  if (cachedUserRaw) {
    try {
      const cachedUser = JSON.parse(cachedUserRaw);
      applyAuthState(cachedUser, state.authToken);
      await initBootstrap();
      return;
    } catch {
      clearAuthStorage();
    }
  }
  applyAuthState(null, null);
}

// ---- Safety & Parent SOS Tracking (Student Mode / Ladies Mode) ----
function loadGuardianPrefs() {
  try {
    const saved = JSON.parse(localStorage.getItem("saathi_guardian") || "{}");
    if (saved.name && $("guardianName")) $("guardianName").value = saved.name;
    if (saved.phone && $("guardianPhone")) $("guardianPhone").value = saved.phone;
  } catch {}
}

function saveGuardianPrefs() {
  try {
    localStorage.setItem(
      "saathi_guardian",
      JSON.stringify({
        name: $("guardianName")?.value.trim() || "",
        phone: $("guardianPhone")?.value.trim() || "",
      })
    );
  } catch {}
}

function getOptionalCoords() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve({});
    navigator.geolocation.getCurrentPosition(
      (pos) => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => resolve({}),
      { timeout: 3000, maximumAge: 15000 }
    );
  });
}

async function syncSafetySession(sosFlag, noteOverride) {
  saveGuardianPrefs();
  const coords = sosFlag ? await getOptionalCoords() : {};
  const stations = state.bootstrap?.stations?.stations || {};
  const srcId = $("rideSource")?.value || "";
  const dstId = $("rideDest")?.value || "";
  const srcName = stations[srcId]?.name?.en || srcId;
  const dstName = stations[dstId]?.name?.en || dstId;
  const mode = state.riderMode === "student" ? "student" : state.riderMode === "ladies" ? "ladies" : "general";
  const riderName = $("poolRiderName")?.value.trim() || (mode === "student" ? "Student Rider" : "Saathi Rider");

  try {
    const res = await authFetch("/api/safety/track", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: state.safetySessionId,
        rider_id: $("verifyRiderId")?.value || "rider_demo",
        rider_name: riderName,
        mode,
        guardian_name: $("guardianName")?.value.trim() || "",
        guardian_phone: $("guardianPhone")?.value.trim() || "",
        source_station: srcName,
        destination_station: dstName,
        current_station: state.currentStationName || srcName,
        stops_completed: state.currentStops || 0,
        total_stops: state.activeRoute?.stops || 0,
        lat: coords.lat ?? null,
        lng: coords.lng ?? null,
        sos_active: Boolean(sosFlag),
        status_note: noteOverride || (sosFlag ? "SOS Alert triggered by rider!" : "Live ride status shared"),
      }),
    });
    if (!res.ok) return;
    const data = await res.json();
    state.safetySessionId = data.session_id;
    state.sosActive = data.sos_active;
    const fullUrl = `${location.origin}${data.share_url}`;

    $("safetyStatusBox").style.display = "block";
    $("safetyTrackLink").href = data.share_url;
    $("btnResolveSos").style.display = data.sos_active ? "inline-flex" : "none";
    if (data.sos_active) {
      $("safetyStatusBox").style.borderLeftColor = "var(--danger, #dc2626)";
      $("safetyStatusTitle").textContent = "🚨 SOS ALERT ACTIVE";
      $("safetyStatusText").textContent =
        `Emergency tracking link ready for ${$("guardianName")?.value.trim() || "Parent/Guardian"}: ${fullUrl} • Pune Metro Helpline: 1800-270-5501 • Police: 112`;
    } else {
      $("safetyStatusBox").style.borderLeftColor = "";
      $("safetyStatusTitle").textContent = "📍 Live Ride Status Active";
      $("safetyStatusText").textContent = `Share this live tracking link with your parent/guardian: ${fullUrl}`;
    }
  } catch {
    $("safetyStatusBox").style.display = "block";
    $("safetyStatusTitle").textContent = "Offline Safety Info";
    $("safetyStatusText").textContent = "Network unavailable. Call Pune Metro Helpline 1800-270-5501 or Emergency 112.";
  }
}

$("btnShareLive")?.addEventListener("click", () => syncSafetySession(false));
$("btnTriggerSos")?.addEventListener("click", () => syncSafetySession(true, "🚨 SOS Alert triggered!"));
$("btnResolveSos")?.addEventListener("click", async () => {
  if (!state.safetySessionId) return;
  try {
    await authFetch(`/api/safety/sos/${state.safetySessionId}/resolve`, { method: "POST" });
    state.sosActive = false;
    await syncSafetySession(false, "Marked safe by rider");
  } catch {}
});
$("btnCopyTrackUrl")?.addEventListener("click", async () => {
  const url = $("safetyTrackLink")?.href;
  if (!url || url === "#") return;
  try {
    await navigator.clipboard.writeText(url);
    $("btnCopyTrackUrl").textContent = "✅ Copied!";
    setTimeout(() => ($("btnCopyTrackUrl").textContent = "📋 Copy Link"), 2000);
  } catch {}
});

// ---- Tourism Mode (Issue #21) ----
function populateTourismDestinations() {
  const destinations = state.bootstrap?.tourism?.destinations || [];
  const sel = $("tourismDest");
  const chips = $("tourismQuickChips");
  if (!sel || !destinations.length) return;
  const prev = sel.value;
  sel.innerHTML = destinations
    .map((d) => `<option value="${escapeHtml(d.id)}">${escapeHtml(d.name)} (${escapeHtml(d.category)})</option>`)
    .join("");
  if (prev) sel.value = prev;

  if (chips) {
    chips.innerHTML = destinations
      .map((d) => `<button type="button" class="chip tourism-chip" data-dest="${escapeHtml(d.id)}">${escapeHtml(d.name)}</button>`)
      .join("");
    chips.querySelectorAll(".tourism-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        sel.value = btn.dataset.dest;
        planTourismTrip();
      });
    });
  }
}

async function planTourismTrip(coords = null) {
  const destId = $("tourismDest")?.value;
  if (!destId) return;
  const srcId = $("tourismSource")?.value || "";
  try {
    const res = await fetch("/api/tourism/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        source_station: coords ? null : srcId,
        destination_id: destId,
        lat: coords?.lat ?? null,
        lng: coords?.lng ?? null,
        language: state.lang,
      }),
    });
    if (!res.ok) return;
    const data = await res.json();
    if (data.source_station_id && $("tourismSource")) {
      $("tourismSource").value = data.source_station_id;
    }

    const d = data.destination;
    const r = data.metro_route;
    const gpsNote = data.nearest_from_gps
      ? `<div><small class="muted">📍 Nearest station to your GPS: <b>${escapeHtml(data.nearest_from_gps.name)}</b> (${data.nearest_from_gps.distance_km} km away)</small></div>`
      : "";
    const routeHtml = r
      ? `<div><b>${escapeHtml(d.name)}</b> • <span class="muted">${escapeHtml(d.category)} (${escapeHtml(d.best_time)})</span></div>
         <p style="margin:6px 0;">${escapeHtml(d.summary)}</p>
         ${gpsNote}
         <div>🚇 <b>Metro Ride:</b> ${escapeHtml(data.source_station_name)} → <b>${escapeHtml(data.exit_station_name)}</b></div>
         <div class="muted" style="margin-top:4px;">${r.stops} stops • ~${Math.round(r.duration_s / 60)} min • Token ₹${r.fare_token_inr} / Card ₹${r.fare_card_inr}${r.interchange_at ? ` • Interchange at ${escapeHtml(r.interchange_at)}` : ""}</div>
         <div style="margin-top:4px;">🚶 <b>Last Mile:</b> ${escapeHtml(d.distance_from_station)}</div>`
      : `<div><b>${escapeHtml(d.name)}</b> — Exit at <b>${escapeHtml(data.exit_station_name)}</b> (${escapeHtml(d.distance_from_station)})</div>`;

    $("tourismRouteBox").innerHTML = routeHtml;
    const typeEmoji = { Cafe: "☕", Restaurant: "🍽️", Sight: "🏛️" };
    $("tourismSpotsList").innerHTML = (data.recommended_spots || [])
      .map(
        (s) => `<div class="option-card">
          <div>
            <strong>${typeEmoji[s.type] || "📍"} ${escapeHtml(s.name)}</strong>
            <div class="muted">${escapeHtml(s.type)} • Near <b>${escapeHtml(s.station_name)}</b> — ${escapeHtml(s.note)}</div>
          </div>
          <span class="line-tag">${s.is_on_route ? "On Route" : "Nearby"}</span>
        </div>`
      )
      .join("") || '<div class="muted">No spots listed for this corridor yet.</div>';

    $("tourismResultBox").style.display = "block";
  } catch {
    $("tourismRouteBox").textContent = "Connect to network to plan sightseeing routes.";
    $("tourismResultBox").style.display = "block";
  }
}

$("btnTourismPlan")?.addEventListener("click", () => planTourismTrip());
$("btnTourismGps")?.addEventListener("click", async () => {
  const coords = await getOptionalCoords();
  if (!coords.lat) {
    $("tourismRouteBox").textContent = "Location permission not available — select your boarding station from the dropdown.";
    $("tourismResultBox").style.display = "block";
    return;
  }
  await planTourismTrip(coords);
});

// ---- Init ----
loadGuardianPrefs();
if ("serviceWorker" in navigator) {
  navigator.serviceWorker
    .register("/sw.js")
    .then((reg) => reg.update().catch(() => {}))
    .catch(() => {});
}
applyLanguage(state.lang);
applyRiderMode(state.riderMode);
initAuth();
