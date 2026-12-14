import axios from "axios";
import fireauth from "./fireauth";
import { AUTH_URL, REGISTRATION_STAGE, ACCOUNT_TYPE } from "utils/consts";
import i18n from "./i18n";

const instance = axios.create({
  baseURL: AUTH_URL,
  withCredentials: true,
  timeout: 30000,
});

export const isSafeOAuthNext = (next) =>
  typeof next === "string" && next.startsWith("/oauth/");

export const consumeNextParam = (search = window.location.search) => {
  try {
    const next = new URLSearchParams(search).get("next");
    return isSafeOAuthNext(next) ? next : null;
  } catch (_) {
    return null;
  }
};

// In-memory flag: true while an OAuth redirect is in flight after login.
// Prevents PublicRoute from bouncing the user to private routes during the
// brief window between Firebase sign-in and window.location.href navigation.
// Resets to false on every fresh page load (module re-evaluation).
let _pendingOAuthRedirect = false;
export const setPendingOAuthRedirect = () => {
  _pendingOAuthRedirect = true;
};
export const clearPendingOAuthRedirect = () => {
  _pendingOAuthRedirect = false;
};
export const hasPendingOAuthRedirect = () => _pendingOAuthRedirect;

const post = (url, data, params) =>
  instance
    .post(url, data, params)
    .then((res) => res.data)
    .catch((err) => {
      console.error(err);
      return err?.response;
    });

const getIdTokenResult = async (forceRefresh) =>
  getCurrentUser()?.getIdTokenResult(forceRefresh);

// Role is where you put "admin" or "mentor"- right now we only support mentor
export const register = async (email, password, role) =>
  await post("/register", {
    email: email && email.trim(),
    password: password && password.trim(),
    role,
  }).then(async (data) => {
    if (data && data.success) {
      const result = data.result;
      await fireauth
        .auth()
        .signInWithCustomToken(result.token)
        .then((userCredential) => {})
        .catch((error) => {});
    }

    return data;
  });
export const newRegister = async (data) =>
  await post("/newRegister", data).then(async (data) => {
    if (data && data.success) {
      const result = data.result;
      await fireauth
        .auth()
        .signInWithCustomToken(result.token)
        .then((userCredential) => {})
        .catch((error) => {});
    }

    return data;
  });
export const sendVerificationEmail = (email) => {
  return post("/verifyEmail", {
    email,
    preferred_language: i18n.language,
  });
};

export const sendPasswordResetEmail = (email) => {
  return post("/forgotPassword", { email, preferred_language: i18n.language });
};

export const login = async (email, password, role, path = undefined) => {
  let data;
  try {
    const response = await instance.post("/login", {
      email: email && email.trim().toLowerCase(),
      password: password && password.trim(),
      role: String(role) && String(role).trim(),
      path,
    });
    data = response.data;
  } catch (error) {
    if (error.response?.status < 500) return error.response;
    throw error;
  }

  if (data?.success && data.result?.token) {
    // Firebase auth observers can read the role during sign-in.
    const previousRole = localStorage.getItem("role");
    const previousPath = localStorage.getItem("login_path");
    localStorage.setItem("role", role);
    if (path && role === ACCOUNT_TYPE.HUB) {
      localStorage.setItem("login_path", path);
    }
    try {
      await fireauth.auth().signInWithCustomToken(data.result.token);
    } catch (error) {
      if (previousRole === null) localStorage.removeItem("role");
      else localStorage.setItem("role", previousRole);
      if (previousPath === null) localStorage.removeItem("login_path");
      else localStorage.setItem("login_path", previousPath);
      throw error;
    }
  }
  return data;
};

export const logout = async () => {
  localStorage.removeItem("role");
  localStorage.removeItem("login_path");
  localStorage.removeItem("support_user_id");
  localStorage.removeItem("profileId");
  localStorage.removeItem("direct_path");
  localStorage.removeItem("n50_user");
  clearPendingOAuthRedirect();
  try {
    await instance.post("/logout");
  } catch (err) {
    // best-effort; Firebase signOut is the primary auth state change
  }
  await fireauth
    .auth()
    .signOut()
    .catch((error) => {
      const message = error.message;

      console.error(message);
      return false;
    });
};

export const refreshToken = async () => {
  // need initial token from registration
  const user = getCurrentUser();
  if (user) {
    return await user.getIdToken(true).then(async (idToken) => {
      const token = await post("/refreshToken", {
        token: idToken,
        role: getRole(),
      }).then((data) => data && data.result.token);

      await fireauth.auth().signInWithCustomToken(token);

      return token;
    });
  }
};

export const getCurrentUser = () => {
  return fireauth.auth().currentUser;
};

export const isUserAdmin = async () => {
  if (isLoggedIn()) {
    return await getIdTokenResult().then(
      (idTokenResult) =>
        parseInt(idTokenResult?.claims.role) === ACCOUNT_TYPE.ADMIN
    );
  } else return false;
};

export const isUserMentor = async () => {
  if (isLoggedIn()) {
    return await getIdTokenResult().then(
      (idTokenResult) =>
        parseInt(idTokenResult?.claims.role) === ACCOUNT_TYPE.MENTOR
    );
  } else return false;
};

export const isUserMentee = async () => {
  if (isLoggedIn()) {
    return await getIdTokenResult().then(
      (idTokenResult) =>
        parseInt(idTokenResult?.claims.role) === ACCOUNT_TYPE.MENTEE
    );
  } else return false;
};
export const isUserPartner = async () => {
  if (isLoggedIn()) {
    return await getIdTokenResult().then(
      (idTokenResult) =>
        parseInt(idTokenResult?.claims.role) === ACCOUNT_TYPE.PARTNER
    );
  } else return false;
};

export const getRole = () => {
  const role = localStorage.getItem("role");
  return role == null ? role : Number(role);
};
export const getLoginPath = () => {
  return localStorage.getItem("login_path");
};

export const getProfileId = () => {
  return localStorage.getItem("profileId");
};

export const isLoggedIn = () => {
  return Boolean(getCurrentUser());
};

export const isUserVerified = async () => {
  if (isLoggedIn()) {
    return await getIdTokenResult().then((idTokenResult) => {
      return idTokenResult?.claims.email_verified;
    });
  }
};

export const getUserEmail = () => {
  if (isLoggedIn()) {
    return getIdTokenResult().then((idTokenResult) => {
      return idTokenResult?.claims.email;
    });
  }
};

// Firebase restores a persisted session asynchronously after a hard page load.
// Requests fired before that restore (e.g. a page's mount-time fetch) would
// otherwise go out with no token, making an authenticated caller look
// anonymous to the backend. Wait once for the first auth-state resolution so
// the token is reliably attached when a session actually exists.
let _authReadyPromise = null;
const waitForAuthReady = () =>
  _authReadyPromise ||
  (_authReadyPromise = new Promise((resolve) => {
    const unsubscribe = fireauth.auth().onAuthStateChanged(() => {
      unsubscribe();
      resolve();
    });
  }));

export const getUserIdToken = async () => {
  await waitForAuthReady();
  const user = getCurrentUser();
  return user ? user.getIdToken() : null;
};

export const getRegistrationStage = async () => {
  if (isLoggedIn()) {
    return await getIdTokenResult().then((idTokenResult) => {
      if (!idTokenResult) return REGISTRATION_STAGE.START;
      const claims = idTokenResult.claims;

      if (!claims.email_verified) return REGISTRATION_STAGE.VERIFY_EMAIL;
      return null;
    });
  }

  return REGISTRATION_STAGE.START;
};
