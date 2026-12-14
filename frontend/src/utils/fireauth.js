import firebase from "firebase/app";
import "firebase/auth";

const defaultConfig = {
  apiKey: process.env.REACT_APP_FIREBASE_API_KEY,
  authDomain: "mentee-d0304.firebaseapp.com",
  projectId: "mentee-d0304",
  storageBucket: "mentee-d0304.appspot.com",
  messagingSenderId: "64054250486",
  appId: "1:64054250486:web:5dda0b621ca92dc03ad5d7",
  measurementId: "G-HSJ2934X33",
};

const firebaseConfig = process.env.REACT_APP_FIREBASE_CONFIG
  ? JSON.parse(process.env.REACT_APP_FIREBASE_CONFIG)
  : defaultConfig;

const fireauth = firebase.initializeApp(firebaseConfig);

// Analytics is optional and should never delay Firebase Auth.
const startAnalytics = async () => {
  try {
    if (navigator.onLine !== false) {
      await import("firebase/analytics");
      if (!(await firebase.analytics.isSupported())) return;
      if (navigator.onLine !== false) {
        firebase.analytics();
        return;
      }
    }
    window.addEventListener("online", startAnalytics, { once: true });
  } catch (error) {
    console.warn("Unable to initialize Firebase Analytics", error);
  }
};

void startAnalytics();

export default fireauth;
