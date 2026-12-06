// ------------------------------------------------------------------
// AttendBox settings
// ------------------------------------------------------------------
// 1. Leave FIREBASE_CONFIG empty  -> DEMO MODE: data is saved only in
//    this browser (good for testing in Google AI Studio preview).
// 2. Paste your Firebase web config -> LIVE MODE: all phones/laptops
//    share one database (needed for real use by staff).
// ------------------------------------------------------------------

export const FIREBASE_CONFIG = {
  apiKey: '',
  authDomain: '',
  projectId: '',
  storageBucket: '',
  messagingSenderId: '',
  appId: '',
};

export const APP_NAME = 'AttendBox';

// Default / minimum GPS geofence allowance (metres) — 2 km.
export const DEFAULT_GPS_RADIUS_M = 2000;

// Reject a GPS punch if the phone's GPS accuracy is worse than this (metres).
export const MAX_GPS_ACCURACY_M = 2000;

// Time allowed between location check and taking the selfie (seconds).
export const VERIFY_VALID_SECONDS = 120;
