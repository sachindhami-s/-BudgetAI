/**
 * firebase-auth.js
 * 
 * Phase 14A: Firebase Web Authentication Integration
 * Project: Personal Budget Assistant
 * Project ID: personal-budget-assistant-3ce47
 * Web App: Personal Budget Assistant Web
 * 
 * Handles Firebase App initialization, Authentication state listening,
 * Sign-in, Sign-up, and Sign-out using Firebase Web SDK (v10 modular browser ESM).
 */

import { initializeApp, getApps } from 'https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js';
import {
  getAuth,
  setPersistence,
  browserSessionPersistence,
  onAuthStateChanged,
  signInWithEmailAndPassword,
  createUserWithEmailAndPassword,
  signOut as fbSignOut,
  sendPasswordResetEmail as fbSendPasswordResetEmail,
  updatePassword as fbUpdatePassword,
  EmailAuthProvider,
  reauthenticateWithCredential,
  confirmPasswordReset as fbConfirmPasswordReset,
  verifyPasswordResetCode as fbVerifyPasswordResetCode,
  GoogleAuthProvider,
  signInWithPopup as fbSignInWithPopup
} from 'https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js';

// ---------------------------------------------------------------------------
// 1. Firebase Web Configuration
// ---------------------------------------------------------------------------
// Uses configuration for "Personal Budget Assistant Web" (Project ID: personal-budget-assistant-3ce47).
// Can be customized via window.FIREBASE_CONFIG if provided dynamically.
const DEFAULT_FIREBASE_CONFIG = {
  apiKey: "AIzaSyCo-vMCraCqP9XJX80JpWoHAL61cYSXxho",
  authDomain: "personal-budget-assistan-3ce47.firebaseapp.com",
  projectId: "personal-budget-assistan-3ce47",
  storageBucket: "personal-budget-assistan-3ce47.firebasestorage.app",
  messagingSenderId: "511318432630",
  appId: "1:511318432630:web:f54b68875964765f343857"
};

const firebaseConfig = (typeof window !== 'undefined' && window.FIREBASE_CONFIG) 
  ? Object.assign({}, DEFAULT_FIREBASE_CONFIG, window.FIREBASE_CONFIG)
  : DEFAULT_FIREBASE_CONFIG;

// ---------------------------------------------------------------------------
// 2. Safe Firebase Initialization
// ---------------------------------------------------------------------------
let app = null;
let auth = null;
let googleProvider = null;
let isInitialized = false;
let authInitPromise = null;

async function initializeFirebaseAuth() {
  try {
    const hasValidApiKey = firebaseConfig.apiKey &&
      firebaseConfig.apiKey !== "YOUR_FIREBASE_API_KEY" &&
      firebaseConfig.apiKey.trim().length > 0;

    if (hasValidApiKey) {
      app = getApps().length === 0 ? initializeApp(firebaseConfig) : getApps()[0];
      auth = getAuth(app);
      // Phase 14D & 16C: Enforce Session persistence before registering auth listener
      try {
        await setPersistence(auth, browserSessionPersistence);
      } catch (persistErr) {
        console.warn('[Firebase Auth] Failed to configure browserSessionPersistence:', persistErr);
      }
      if (typeof auth.authStateReady === 'function') {
        try {
          await auth.authStateReady();
        } catch (readyErr) {
          console.warn('[Firebase Auth] authStateReady check warning:', readyErr);
        }
      }
      googleProvider = new GoogleAuthProvider();
      googleProvider.setCustomParameters({ prompt: 'select_account' });
      isInitialized = true;
      console.log('[Firebase Auth] Initialized successfully with browserSessionPersistence for project: personal-budget-assistant-3ce47');
    } else {
      console.info('[Firebase Auth] Firebase config placeholder detected. Set your apiKey in firebase-auth.js or window.FIREBASE_CONFIG.');
    }
  } catch (initError) {
    console.warn('[Firebase Auth] Safe initialization warning:', initError.message);
  }
}

// ---------------------------------------------------------------------------
// 3. User-Friendly Error Code Mapping (Requirement 17)
// ---------------------------------------------------------------------------
export function getFriendlyAuthErrorMessage(error) {
  if (!error) return 'An unknown authentication error occurred.';
  const code = error.code || '';
  switch (code) {
    case 'auth/email-already-in-use':
      return 'This email is already registered. Please sign in instead.';
    case 'auth/invalid-email':
      return 'Please enter a valid email address.';
    case 'auth/weak-password':
      return 'Password is too weak. Please use at least 6 characters.';
    case 'auth/user-not-found':
    case 'auth/wrong-password':
    case 'auth/invalid-credential':
    case 'auth/invalid-login-credentials':
      return 'Invalid email or password. Please check your credentials.';
    case 'auth/network-request-failed':
      return 'Network error. Please check your internet connection.';
    case 'auth/too-many-requests':
      return 'Too many attempts. Access is temporarily paused. Please try again later.';
    case 'auth/requires-recent-login':
      return 'For security reasons, please sign in again before changing your password.';
    case 'auth/expired-action-code':
      return 'This password reset link has expired. Please request a new one.';
    case 'auth/invalid-action-code':
      return 'This password reset link is invalid or has already been used.';
    case 'auth/user-disabled':
      return 'This user account has been disabled. Please contact support.';
    case 'auth/operation-not-allowed':
      return 'Email/Password or Google authentication is not enabled in Firebase Console.';
    case 'auth/popup-closed-by-user':
      return 'Sign in was cancelled (the Google popup was closed).';
    case 'auth/popup-blocked':
      return 'Sign-in popup was blocked by your browser. Please allow popups for localhost.';
    case 'auth/account-exists-with-different-credential':
      return 'An account already exists with this email address using password sign-in. Please sign in with your email and password instead.';
    case 'auth/unauthorized-domain':
      return 'This domain (localhost) is not authorized in Firebase Console. Please add localhost to Authorized Domains in Firebase Auth settings.';
    case 'auth/cancelled-popup-request':
      return 'Only one sign-in popup can be active at a time.';
    default:
      return error.message || 'Authentication error. Please try again.';
  }
}

// ---------------------------------------------------------------------------
// 4. Core Authentication Methods (Requirement 7)
// ---------------------------------------------------------------------------

/**
 * Sign in existing user with email and password
 */
export async function signInUser(email, password) {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  try {
    await setPersistence(auth, browserSessionPersistence);
    const credential = await signInWithEmailAndPassword(auth, email.trim(), password);
    return credential.user;
  } catch (error) {
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Sign in or sign up using Google OAuth popup provider (Phase 14C)
 */
export async function signInWithGoogle() {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  try {
    await setPersistence(auth, browserSessionPersistence);
    if (!googleProvider) {
      googleProvider = new GoogleAuthProvider();
      googleProvider.setCustomParameters({ prompt: 'select_account' });
    }
    const result = await fbSignInWithPopup(auth, googleProvider);
    return result.user;
  } catch (error) {
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Register a new user with email and password (Requirement 7: sign-up)
 */
export async function signUpUser(email, password) {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  try {
    await setPersistence(auth, browserSessionPersistence);
    const credential = await createUserWithEmailAndPassword(auth, email.trim(), password);
    return credential.user;
  } catch (error) {
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Sign out the currently authenticated Firebase user (Requirement 7: sign-out)
 */
export async function signOutCurrentUser() {
  if (!isInitialized || !auth) {
    return;
  }
  try {
    await fbSignOut(auth);
  } catch (error) {
    console.error('[Firebase Auth] Error signing out:', error);
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Send password reset email using Firebase Authentication (Phase 14B)
 */
export async function sendUserPasswordResetEmail(email) {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  if (!email || !email.trim()) {
    throw new Error('Please enter a valid email address.');
  }
  try {
    await fbSendPasswordResetEmail(auth, email.trim());
    return true;
  } catch (error) {
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Change/update password for the currently signed-in user with re-authentication (Phase 14B)
 */
export async function changeUserPassword(currentPassword, newPassword) {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  const user = auth.currentUser;
  if (!user || !user.email) {
    throw new Error('No active user session found. Please sign in again.');
  }
  if (!currentPassword) {
    throw new Error('Please enter your current password.');
  }
  if (!newPassword || newPassword.length < 6) {
    throw new Error('New password must be at least 6 characters.');
  }
  try {
    // 1. Re-authenticate with current credentials
    const credential = EmailAuthProvider.credential(user.email, currentPassword);
    await reauthenticateWithCredential(user, credential);
    // 2. Update password
    await fbUpdatePassword(user, newPassword);
    return true;
  } catch (error) {
    if (error.code === 'auth/wrong-password' || error.code === 'auth/invalid-credential') {
      throw new Error('Current password is incorrect. Please verify your password.');
    }
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Obtain the current Firebase user's ID token (Phase 15C Bridge)
 * Returns ID token string or null if unauthenticated. Never exposes passwords.
 */
export async function getCurrentUserToken(forceRefresh = false, userOverride = undefined) {
  if (!isInitialized || !auth) {
    return null;
  }
  const targetUser = userOverride !== undefined ? userOverride : auth.currentUser;
  if (!targetUser) {
    return null;
  }
  try {
    return await targetUser.getIdToken(forceRefresh);
  } catch (error) {
    console.error('[Firebase Auth] Error getting ID token:', error);
    return null;
  }
}

/**
 * Confirm new password using an oobCode action link from Firebase email (Phase 14B)
 */
export async function confirmPasswordResetCode(oobCode, newPassword) {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  if (!oobCode) {
    throw new Error('Action reset code is missing or invalid.');
  }
  if (!newPassword || newPassword.length < 6) {
    throw new Error('New password must be at least 6 characters.');
  }
  try {
    await fbConfirmPasswordReset(auth, oobCode, newPassword);
    return true;
  } catch (error) {
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Verify an action code from Firebase password reset email (Phase 14B)
 */
export async function verifyUserPasswordResetCode(oobCode) {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  if (!oobCode) {
    throw new Error('Action reset code is missing or invalid.');
  }
  try {
    const email = await fbVerifyPasswordResetCode(auth, oobCode);
    return email;
  } catch (error) {
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

/**
 * Explicit re-authentication helper for currently signed-in user (Phase 14B)
 */
export async function reauthenticateCurrentUser(currentPassword) {
  if (!isInitialized || !auth) {
    throw new Error('Firebase Authentication is not configured with an API key yet.');
  }
  const user = auth.currentUser;
  if (!user || !user.email) {
    throw new Error('No active user session found. Please sign in again.');
  }
  if (!currentPassword) {
    throw new Error('Please enter your current password.');
  }
  try {
    const credential = EmailAuthProvider.credential(user.email, currentPassword);
    await reauthenticateWithCredential(user, credential);
    return true;
  } catch (error) {
    if (error.code === 'auth/wrong-password' || error.code === 'auth/invalid-credential') {
      throw new Error('Current password is incorrect. Please verify your password.');
    }
    throw new Error(getFriendlyAuthErrorMessage(error));
  }
}

// ---------------------------------------------------------------------------
// Named function export aliases matching Phase 14B specifications
// ---------------------------------------------------------------------------
export const sendPasswordResetEmail = sendUserPasswordResetEmail;
export const resetPassword = sendUserPasswordResetEmail;
export const changePassword = changeUserPassword;
export const updatePassword = changeUserPassword;
export const confirmPasswordReset = confirmPasswordResetCode;
export const verifyPasswordReset = verifyUserPasswordResetCode;
export const verifyPasswordResetCode = verifyUserPasswordResetCode;
export const reauthenticateUser = reauthenticateCurrentUser;
export const reauthenticate = reauthenticateCurrentUser;
export const signIn = signInUser;
export const signUp = signUpUser;
export const signOut = signOutCurrentUser;
export const signInGoogle = signInWithGoogle;
export const googleSignIn = signInWithGoogle;
export const getCurrentToken = getCurrentUserToken;
export const getIdToken = getCurrentUserToken;
export const onAuthChange = subscribeToAuthChanges;

/**
 * Subscribe to Firebase Auth State Changes (Requirement 7: auth state listener)
 */
export function subscribeToAuthChanges(callback) {
  if (!isInitialized || !auth) {
    return () => {};
  }
  return onAuthStateChanged(auth, (user) => {
    if (typeof callback === 'function') {
      callback(user);
    }
  });
}

// ---------------------------------------------------------------------------
// 5. Expose Firebase Auth API to Global Scope for index.html
// ---------------------------------------------------------------------------
export function waitForReady() {
  if (!authInitPromise) {
    authInitPromise = initializeFirebaseAuth();
  }
  return authInitPromise;
}

const FirebaseAuthAPI = {
  isInitialized: () => isInitialized,
  waitForReady: waitForReady,
  getAuth: () => auth,
  getCurrentUser: () => (auth ? auth.currentUser : null),
  getCurrentUserToken: getCurrentUserToken,
  getIdToken: getCurrentUserToken,
  signIn: signInUser,
  signInUser: signInUser,
  signUp: signUpUser,
  signUpUser: signUpUser,
  signOut: signOutCurrentUser,
  signOutCurrentUser: signOutCurrentUser,
  signInWithGoogle: signInWithGoogle,
  signInGoogle: signInWithGoogle,
  googleSignIn: signInWithGoogle,
  sendPasswordResetEmail: sendUserPasswordResetEmail,
  sendUserPasswordResetEmail: sendUserPasswordResetEmail,
  resetPassword: sendUserPasswordResetEmail,
  changePassword: changeUserPassword,
  changeUserPassword: changeUserPassword,
  updatePassword: changeUserPassword,
  reauthenticate: reauthenticateCurrentUser,
  reauthenticateUser: reauthenticateCurrentUser,
  reauthenticateCurrentUser: reauthenticateCurrentUser,
  reauthenticateWithCredential: reauthenticateCurrentUser,
  confirmPasswordReset: confirmPasswordResetCode,
  confirmPasswordResetCode: confirmPasswordResetCode,
  verifyPasswordReset: verifyUserPasswordResetCode,
  verifyPasswordResetCode: verifyUserPasswordResetCode,
  onAuthChange: subscribeToAuthChanges,
  subscribeToAuthChanges: subscribeToAuthChanges,
  getFriendlyError: getFriendlyAuthErrorMessage
};

authInitPromise = initializeFirebaseAuth().then(() => {
  if (typeof window !== 'undefined') {
    window.FirebaseAuth = FirebaseAuthAPI;
    window.__firebaseAuthReady = true;

    // Start single auth listener only after session persistence initialization resolves
    if (isInitialized && auth) {
      subscribeToAuthChanges((user) => {
        window.__latestFirebaseUser = user;
        window.__firebaseAuthChecked = true;
        if (typeof window.handleFirebaseUserState === 'function') {
          window.handleFirebaseUserState(user);
        }
      });
    }

    // Dispatch custom ready event
    window.dispatchEvent(new CustomEvent('firebase-auth-ready', { detail: FirebaseAuthAPI }));
  }
  return FirebaseAuthAPI;
});

export default FirebaseAuthAPI;
