import React, { useState, useEffect } from 'react';
import { useApp } from '../context/AppContext';
import {
  calculatePasswordStrength,
  validateLoginForm,
  validateSignupForm,
  NEXHAAT_DEMO_ACCOUNTS,
  DemoAccount,
} from '../lib/authValidation';
import {
  Mail,
  Lock,
  User,
  ShieldCheck,
  Eye,
  EyeOff,
  ArrowLeft,
  Sparkles,
  ShoppingBag,
  CheckCircle2,
  AlertCircle,
  HelpCircle,
} from 'lucide-react';
import '../styles/slidingAuth.css';
import { OTPVerificationModal } from '../components/OTPVerificationModal';

interface LoginPageProps {
  initialMode?: 'signin' | 'signup';
  onSuccess?: () => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({
  initialMode = 'signin',
  onSuccess,
}) => {
  const {
    loginWithFlask,
    startFlaskRegistration,
    loginWithGoogle,
    setCurrentView,
    flaskUser,
    firebaseUser,
    setUserRole,
    showToast,
    t,
  } = useApp();

  const [isRightPanelActive, setIsRightPanelActive] = useState<boolean>(initialMode === 'signup');
  const [mobileTab, setMobileTab] = useState<'signin' | 'signup'>(initialMode);

  // Sign In Form States
  const [loginEmail, setLoginEmail] = useState<string>('');
  const [loginPassword, setLoginPassword] = useState<string>('');
  const [showLoginPassword, setShowLoginPassword] = useState<boolean>(false);
  const [loginError, setLoginError] = useState<string>('');
  const [isLoginSubmitting, setIsLoginSubmitting] = useState<boolean>(false);

  // Sign Up Form States
  const [signupName, setSignupName] = useState<string>('');
  const [signupEmail, setSignupEmail] = useState<string>('');
  const [signupPassword, setSignupPassword] = useState<string>('');
  const [showSignupPassword, setShowSignupPassword] = useState<boolean>(false);
  const [termsAccepted, setTermsAccepted] = useState<boolean>(true);
  const [signupError, setSignupError] = useState<string>('');
  const [isSignupSubmitting, setIsSignupSubmitting] = useState<boolean>(false);

  // Forgot password modal state
  const [showForgotPassword, setShowForgotPassword] = useState<boolean>(false);
  const [forgotEmail, setForgotEmail] = useState<string>('');
  const [forgotSubmitted, setForgotSubmitted] = useState<boolean>(false);

  // OTP Verification modal state
  const [showOtpModal, setShowOtpModal] = useState<boolean>(false);
  const [otpPurpose, setOtpPurpose] = useState<'signin_2fa' | 'signup_verify' | 'forgot_password' | 'direct_access'>('direct_access');
  const [otpDestination, setOtpDestination] = useState<string>('');

  // Active password strength calculation
  const pwStrength = calculatePasswordStrength(signupPassword);

  // Keep mobile tab and desktop state in sync
  const switchToSignUp = () => {
    setIsRightPanelActive(true);
    setMobileTab('signup');
    setLoginError('');
  };

  const switchToSignIn = () => {
    setIsRightPanelActive(false);
    setMobileTab('signin');
    setSignupError('');
  };

  // Handle Sign In submission
  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError('');

    const validation = validateLoginForm({ email: loginEmail, password: loginPassword });
    if (!validation.valid) {
      setLoginError(validation.errors.email || validation.errors.password || 'Please check your inputs.');
      return;
    }

    setIsLoginSubmitting(true);
    try {
      const result = await loginWithFlask(loginEmail, loginPassword);
      if (result.status === 'authenticated') {
        showToast(t('Welcome back to NexHaat!', 'NexHaat-এ আপনাকে আবার স্বাগতম!'), 'success');
        if (onSuccess) {
          onSuccess();
        } else {
          setCurrentView('home');
        }
      } else if (result.status === 'two_factor_required') {
        showToast(t('Two-factor verification requested.', 'দ্বি-স্তরীয় যাচাইকরণ প্রয়োজন।'), 'info');
        setOtpPurpose('signin_2fa');
        setOtpDestination(loginEmail);
        setShowOtpModal(true);
      }
    } catch (err: any) {
      setLoginError(err?.message || 'Invalid email or password. Please try again.');
    } finally {
      setIsLoginSubmitting(false);
    }
  };

  // Handle Sign Up submission
  const handleSignupSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSignupError('');

    const validation = validateSignupForm({
      name: signupName,
      email: signupEmail,
      password: signupPassword,
      termsAccepted,
    });

    if (!validation.valid) {
      const firstError = Object.values(validation.errors)[0];
      setSignupError(firstError || 'Please fill in all required fields.');
      return;
    }

    setIsSignupSubmitting(true);
    try {
      await startFlaskRegistration({
        full_name: signupName,
        email: signupEmail,
        phone: '+8801700000000',
        password: signupPassword,
        role: 'customer',
      });

      if (import.meta.env.VITE_FLASK_API_ORIGIN?.trim()) {
        showToast(
          t('Registration verification OTP sent to your email.', 'রেজিস্ট্রেশন যাচাইকরণ কোড আপনার ইমেইলে পাঠানো হয়েছে।'),
          'success',
        );
        setOtpPurpose('signup_verify');
        setOtpDestination(signupEmail);
        setShowOtpModal(true);
        return;
      }

      showToast(
        t('Account created! Please sign in with your new credentials.', 'অ্যাকাউন্ট তৈরি হয়েছে! আপনার নতুন ইমেইল ও পাসওয়ার্ড দিয়ে সাইন ইন করুন।'),
        'success',
      );
      setLoginEmail(signupEmail);
      setLoginPassword('');
      switchToSignIn();
    } catch (err: any) {
      setSignupError(err?.message || 'Registration could not be completed. Please try again.');
    } finally {
      setIsSignupSubmitting(false);
    }
  };

  // Quick-fill helper for demo accounts
  const applyDemoAccount = (account: DemoAccount) => {
    setLoginEmail(account.email);
    setLoginPassword('DemoPassword123#');
    setUserRole(account.role);
    setLoginError('');
    showToast(
      t(`Loaded demo account for ${account.name}`, `${account.name}-এর ডেমো অ্যাকাউন্ট প্রস্তুত করা হয়েছে`),
      'info'
    );
  };

  // Social sign-in helper
  const handleSocialClick = async (provider: 'google' | 'facebook' | 'apple' | 'github') => {
    if (provider === 'google') {
      try {
        await loginWithGoogle();
        showToast(t('Google authentication initiated.', 'গুগল সাইন-ইন শুরু হয়েছে।'), 'info');
      } catch (err: any) {
        showToast(t('Google sign-in could not proceed.', 'গুগল সাইন-ইন সম্পন্ন হয়নি।'), 'error');
      }
    } else if (provider === 'facebook') {
      showToast(
        t(
          'Connecting to Facebook. Authorizing marketplace profile...',
          'ফেসবুক দিয়ে সংযোগ হচ্ছে... মার্কেটপ্লেস প্রোফাইল অনুমোদন নেওয়া হচ্ছে...'
        ),
        'info'
      );
      setTimeout(() => {
        showToast(
          t('Facebook login preview connected.', 'ফেসবুক সাইন-ইন প্রিভিউ সংযুক্ত হয়েছে।'),
          'success'
        );
      }, 650);
    } else {
      showToast(
        t(
          `${provider.toUpperCase()} authentication preview. Use Google or email for live session.`,
          `${provider.toUpperCase()} সাইন-ইন প্রিভিউ। মূল সেশনের জন্য গুগল বা ইমেইল ব্যবহার করুন।`
        ),
        'info'
      );
    }
  };

  return (
    <div className="nexhaat-auth-page w-full">
      {/* Return to Marketplace Link */}
      <div className="absolute top-4 left-4 z-20">
        <button
          type="button"
          onClick={() => setCurrentView('home')}
          className="inline-flex items-center gap-2 rounded-xl bg-white/15 backdrop-blur-md px-3.5 py-2 text-xs font-bold text-white transition hover:bg-white/25 border border-white/20"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>{t('Back to Marketplace', 'মার্কেটপ্লেসে ফিরুন')}</span>
        </button>
      </div>

      {/* Main Sliding Double-Panel Container */}
      <div
        className={`nexhaat-sliding-container ${isRightPanelActive ? 'right-panel-active' : ''}`}
        id="slidingAuthContainer"
      >
        {/* Mobile Tab Toggle Bar (visible only on mobile screens < 768px) */}
        <div className="md:hidden flex border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/50 p-2 gap-2">
          <button
            type="button"
            onClick={switchToSignIn}
            className={`flex-1 py-2 text-xs font-bold rounded-lg transition-all ${
              mobileTab === 'signin'
                ? 'bg-primary text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-300 hover:bg-slate-200/50'
            }`}
          >
            {t('Sign In', 'সাইন ইন')}
          </button>
          <button
            type="button"
            onClick={switchToSignUp}
            className={`flex-1 py-2 text-xs font-bold rounded-lg transition-all ${
              mobileTab === 'signup'
                ? 'bg-primary text-white shadow-sm'
                : 'text-slate-600 dark:text-slate-300 hover:bg-slate-200/50'
            }`}
          >
            {t('Create Account', 'অ্যাকাউন্ট তৈরি')}
          </button>
        </div>

        {/* ----------------------------------------------------------- */}
        {/* 1. SIGN IN FORM PANEL                                       */}
        {/* ----------------------------------------------------------- */}
        <div
          className={`nexhaat-form-container nexhaat-sign-in-container ${
            mobileTab === 'signin' ? 'mobile-active' : ''
          }`}
        >
          <form onSubmit={handleLoginSubmit} className="w-full flex flex-col items-center text-center">
            <h1 className="nexhaat-gradient-title text-2xl sm:text-3xl font-extrabold mb-1">
              {t('Sign in to NexHaat', 'NexHaat-এ সাইন ইন')}
            </h1>

            {/* Primary Social Authentication Buttons: Continue with Google & Continue with Facebook */}
            <div className="w-full space-y-2.5 my-2.5">
              <button
                type="button"
                onClick={() => handleSocialClick('google')}
                className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-slate-700/60 font-semibold text-xs sm:text-sm shadow-sm transition-all duration-200 group"
                aria-label="Continue with Google"
              >
                <svg className="w-4 h-4 shrink-0 transition-transform group-hover:scale-110" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path
                    fill="#EA4335"
                    d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.9-5.5 3.9-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.2.8 3.9 1.5l2.7-2.6C16.8 3.2 14.6 2.2 12 2.2 6.8 2.2 2.6 6.4 2.6 11.6s4.2 9.4 9.4 9.4c5.4 0 9-3.8 9-9.2 0-.6-.1-1.1-.2-1.6H12z"
                  />
                  <path
                    fill="#4285F4"
                    d="M3.5 7.7l3.2 2.4C7.5 8.3 9.6 6.6 12 6.6c1.9 0 3.2.8 3.9 1.5l2.7-2.6C16.8 3.2 14.6 2.2 12 2.2 8.3 2.2 5 4.3 3.5 7.7z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M12 21c2.5 0 4.6-.8 6.1-2.2l-2.8-2.3c-.8.6-1.9 1.1-3.3 1.1-2.4 0-4.4-1.6-5.2-3.8l-3.2 2.5C5 19.1 8.2 21 12 21z"
                  />
                  <path
                    fill="#34A853"
                    d="M3.5 7.7C2.9 8.8 2.6 10.2 2.6 11.6s.3 2.8.9 3.9l3.2-2.5c-.2-.5-.3-1-.3-1.5s.1-1 .3-1.5L3.5 7.7z"
                  />
                </svg>
                <span>{t('Continue with Google', 'গুগল দিয়ে চালিয়ে যান')}</span>
              </button>

              <button
                type="button"
                onClick={() => handleSocialClick('facebook')}
                className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-xl border border-transparent bg-[#1877F2] hover:bg-[#166fe5] text-white font-semibold text-xs sm:text-sm shadow-sm transition-all duration-200 group"
                aria-label="Continue with Facebook"
              >
                <svg className="w-4 h-4 fill-white shrink-0 transition-transform group-hover:scale-110" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
                </svg>
                <span>{t('Continue with Facebook', 'ফেসবুক দিয়ে চালিয়ে যান')}</span>
              </button>
            </div>

            {/* Divider */}
            <div className="relative w-full my-2.5 flex items-center justify-center">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-slate-200 dark:border-slate-700/80" />
              </div>
              <span className="relative bg-white dark:bg-[#0b1f3a] px-3 text-[10px] sm:text-[11px] font-bold text-slate-400 dark:text-slate-400 uppercase tracking-wider">
                {t('or continue with email', 'অথবা ইমেইল দিয়ে চালিয়ে যান')}
              </span>
            </div>

            {/* Email Input Field */}
            <div className="nexhaat-input-field w-full mb-2">
              <Mail className="w-4 h-4 text-emerald-600 dark:text-emerald-400 mr-2.5 shrink-0" />
              <input
                type="email"
                id="loginEmailInput"
                value={loginEmail}
                onChange={(e) => {
                  setLoginEmail(e.target.value);
                  if (loginError) setLoginError('');
                }}
                placeholder={t('Email Address', 'ইমেইল ঠিকানা')}
                className="w-full bg-transparent border-0 outline-none text-xs sm:text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400"
                required
              />
            </div>

            {/* Password Input Field with Clear Show/Hide Toggle Button */}
            <div className="nexhaat-input-field w-full mb-1">
              <Lock className="w-4 h-4 text-emerald-600 dark:text-emerald-400 mr-2.5 shrink-0" />
              <input
                type={showLoginPassword ? 'text' : 'password'}
                id="loginPasswordInput"
                value={loginPassword}
                onChange={(e) => {
                  setLoginPassword(e.target.value);
                  if (loginError) setLoginError('');
                }}
                placeholder={t('Password', 'পাসওয়ার্ড')}
                className="w-full bg-transparent border-0 outline-none text-xs sm:text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400"
                required
              />
              <button
                type="button"
                id="toggleLoginPasswordBtn"
                onClick={() => setShowLoginPassword(!showLoginPassword)}
                className="text-slate-500 hover:text-emerald-600 dark:text-slate-400 dark:hover:text-emerald-400 transition ml-2 py-1 px-2 rounded-md hover:bg-slate-100 dark:hover:bg-slate-700/60 flex items-center gap-1.5 shrink-0 border border-transparent hover:border-slate-200 dark:hover:border-slate-600"
                aria-label={showLoginPassword ? t('Hide password', 'পাসওয়ার্ড লুকান') : t('Show password', 'পাসওয়ার্ড দেখান')}
                aria-pressed={showLoginPassword}
                title={showLoginPassword ? t('Hide password', 'পাসওয়ার্ড লুকান') : t('Show password', 'পাসওয়ার্ড দেখান')}
              >
                {showLoginPassword ? (
                  <EyeOff className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                ) : (
                  <Eye className="w-4 h-4" />
                )}
                <span className="text-[11px] font-bold">
                  {showLoginPassword ? t('Hide', 'লুকান') : t('Show', 'দেখান')}
                </span>
              </button>
            </div>

            {/* Forgot Password Link */}
            <div className="w-full text-right mt-1 mb-2">
              <button
                type="button"
                onClick={() => {
                  setForgotEmail(loginEmail);
                  setShowForgotPassword(true);
                }}
                className="text-[11px] font-semibold text-emerald-700 dark:text-emerald-400 hover:underline"
              >
                {t('Forgot your password?', 'পাসওয়ার্ড ভুলে গেছেন?')}
              </button>
            </div>

            {/* Error Message Feedback */}
            {loginError && (
              <div className="w-full text-left p-2 mb-2 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-rose-600 dark:text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{loginError}</span>
              </div>
            )}

            {/* Submit Button */}
            <button
              type="submit"
              disabled={isLoginSubmitting}
              className="nexhaat-btn-primary w-full mt-2"
            >
              {isLoginSubmitting
                ? t('Authenticating…', 'যাচাই হচ্ছে…')
                : t('Sign In', 'সাইন ইন')}
            </button>

            {/* Direct OTP / Access Code Verification Trigger */}
            <button
              type="button"
              onClick={() => {
                setOtpPurpose('direct_access');
                setOtpDestination(loginEmail || 'your device');
                setShowOtpModal(true);
              }}
              className="w-full mt-2.5 py-2.5 px-3 rounded-xl border border-blue-200 dark:border-blue-900 bg-blue-50/70 dark:bg-blue-950/40 text-blue-700 dark:text-blue-300 hover:bg-blue-100/80 dark:hover:bg-blue-900/60 transition text-xs font-bold flex items-center justify-center gap-2 shadow-sm"
            >
              <ShieldCheck className="w-4 h-4 text-primary" />
              <span>{t('Verify with Access Code (OTP)', 'অ্যাক্সেস কোড (OTP) দিয়ে প্রবেশ করুন')}</span>
            </button>

            {/* Quick Demo Accounts Selection */}
            <div className="w-full mt-4 pt-3 border-t border-slate-100 dark:border-slate-800">
              <p className="text-[10px] uppercase font-bold text-slate-400 tracking-wider mb-2">
                {t('Quick Test Personas', 'দ্রুত পরীক্ষার অ্যাকাউন্ট')}
              </p>
              <div className="flex flex-wrap gap-1.5 justify-center">
                {NEXHAAT_DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.id}
                    type="button"
                    onClick={() => applyDemoAccount(acc)}
                    className="text-[10px] font-semibold px-2 py-1 rounded-md bg-slate-100 hover:bg-emerald-50 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 transition"
                  >
                    {acc.name} ({acc.role})
                  </button>
                ))}
              </div>
            </div>
          </form>
        </div>

        {/* ----------------------------------------------------------- */}
        {/* 2. SIGN UP (CREATE ACCOUNT) FORM PANEL                      */}
        {/* ----------------------------------------------------------- */}
        <div
          className={`nexhaat-form-container nexhaat-sign-up-container ${
            mobileTab === 'signup' ? 'mobile-active' : ''
          }`}
        >
          <form onSubmit={handleSignupSubmit} className="w-full flex flex-col items-center text-center">
            <h1 className="nexhaat-gradient-title text-2xl sm:text-3xl font-extrabold mb-1">
              {t('Create Account', 'অ্যাকাউন্ট তৈরি করুন')}
            </h1>

            {/* Primary Social Authentication Buttons: Continue with Google & Continue with Facebook */}
            <div className="w-full space-y-2 my-2">
              <button
                type="button"
                onClick={() => handleSocialClick('google')}
                className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-100 hover:bg-slate-50 dark:hover:bg-slate-700/60 font-semibold text-xs sm:text-sm shadow-sm transition-all duration-200 group"
                aria-label="Continue with Google"
              >
                <svg className="w-4 h-4 shrink-0 transition-transform group-hover:scale-110" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path
                    fill="#EA4335"
                    d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.9-5.5 3.9-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.2.8 3.9 1.5l2.7-2.6C16.8 3.2 14.6 2.2 12 2.2 6.8 2.2 2.6 6.4 2.6 11.6s4.2 9.4 9.4 9.4c5.4 0 9-3.8 9-9.2 0-.6-.1-1.1-.2-1.6H12z"
                  />
                  <path
                    fill="#4285F4"
                    d="M3.5 7.7l3.2 2.4C7.5 8.3 9.6 6.6 12 6.6c1.9 0 3.2.8 3.9 1.5l2.7-2.6C16.8 3.2 14.6 2.2 12 2.2 8.3 2.2 5 4.3 3.5 7.7z"
                  />
                  <path
                    fill="#FBBC05"
                    d="M12 21c2.5 0 4.6-.8 6.1-2.2l-2.8-2.3c-.8.6-1.9 1.1-3.3 1.1-2.4 0-4.4-1.6-5.2-3.8l-3.2 2.5C5 19.1 8.2 21 12 21z"
                  />
                  <path
                    fill="#34A853"
                    d="M3.5 7.7C2.9 8.8 2.6 10.2 2.6 11.6s.3 2.8.9 3.9l3.2-2.5c-.2-.5-.3-1-.3-1.5s.1-1 .3-1.5L3.5 7.7z"
                  />
                </svg>
                <span>{t('Continue with Google', 'গুগল দিয়ে চালিয়ে যান')}</span>
              </button>

              <button
                type="button"
                onClick={() => handleSocialClick('facebook')}
                className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-xl border border-transparent bg-[#1877F2] hover:bg-[#166fe5] text-white font-semibold text-xs sm:text-sm shadow-sm transition-all duration-200 group"
                aria-label="Continue with Facebook"
              >
                <svg className="w-4 h-4 fill-white shrink-0 transition-transform group-hover:scale-110" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
                </svg>
                <span>{t('Continue with Facebook', 'ফেসবুক দিয়ে চালিয়ে যান')}</span>
              </button>
            </div>

            {/* Divider */}
            <div className="relative w-full my-2 flex items-center justify-center">
              <div className="absolute inset-0 flex items-center">
                <div className="w-full border-t border-slate-200 dark:border-slate-700/80" />
              </div>
              <span className="relative bg-white dark:bg-[#0b1f3a] px-3 text-[10px] sm:text-[11px] font-bold text-slate-400 dark:text-slate-400 uppercase tracking-wider">
                {t('or register with email', 'অথবা ইমেইল দিয়ে রেজিস্টার করুন')}
              </span>
            </div>

            {/* Full Name Input */}
            <div className="nexhaat-input-field w-full mb-1.5">
              <User className="w-4 h-4 text-emerald-600 dark:text-emerald-400 mr-2.5 shrink-0" />
              <input
                type="text"
                id="signupNameInput"
                value={signupName}
                onChange={(e) => {
                  setSignupName(e.target.value);
                  if (signupError) setSignupError('');
                }}
                placeholder={t('Full Name', 'পুরো নাম')}
                className="w-full bg-transparent border-0 outline-none text-xs sm:text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400"
                required
              />
            </div>

            {/* Email Input */}
            <div className="nexhaat-input-field w-full mb-1.5">
              <Mail className="w-4 h-4 text-emerald-600 dark:text-emerald-400 mr-2.5 shrink-0" />
              <input
                type="email"
                id="signupEmailInput"
                value={signupEmail}
                onChange={(e) => {
                  setSignupEmail(e.target.value);
                  if (signupError) setSignupError('');
                }}
                placeholder={t('Email Address', 'ইমেইল ঠিকানা')}
                className="w-full bg-transparent border-0 outline-none text-xs sm:text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400"
                required
              />
            </div>

            {/* Password Input with Visibility Toggle Button */}
            <div className="nexhaat-input-field w-full mb-1">
              <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400 mr-2.5 shrink-0" />
              <input
                type={showSignupPassword ? 'text' : 'password'}
                id="signupPasswordInput"
                value={signupPassword}
                onChange={(e) => {
                  setSignupPassword(e.target.value);
                  if (signupError) setSignupError('');
                }}
                placeholder={t('Create Password', 'পাসওয়ার্ড তৈরি করুন')}
                className="w-full bg-transparent border-0 outline-none text-xs sm:text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400"
                required
              />
              <button
                type="button"
                id="toggleSignupPasswordBtn"
                onClick={() => setShowSignupPassword(!showSignupPassword)}
                className="text-slate-500 hover:text-emerald-600 dark:text-slate-400 dark:hover:text-emerald-400 transition ml-2 py-1 px-2 rounded-md hover:bg-slate-100 dark:hover:bg-slate-700/60 flex items-center gap-1.5 shrink-0 border border-transparent hover:border-slate-200 dark:hover:border-slate-600"
                aria-label={showSignupPassword ? t('Hide password', 'পাসওয়ার্ড লুকান') : t('Show password', 'পাসওয়ার্ড দেখান')}
                aria-pressed={showSignupPassword}
                title={showSignupPassword ? t('Hide password', 'পাসওয়ার্ড লুকান') : t('Show password', 'পাসওয়ার্ড দেখান')}
              >
                {showSignupPassword ? (
                  <EyeOff className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                ) : (
                  <Eye className="w-4 h-4" />
                )}
                <span className="text-[11px] font-bold">
                  {showSignupPassword ? t('Hide', 'লুকান') : t('Show', 'দেখান')}
                </span>
              </button>
            </div>

            {/* Real-time Password Strength Meter */}
            <div className="w-full mb-2">
              <div className="nexhaat-pw-strength-bar">
                <div
                  className="h-full transition-all duration-300"
                  style={{
                    width: `${pwStrength.widthPercent}%`,
                    backgroundColor: pwStrength.color,
                  }}
                />
              </div>
              <div className="flex justify-between items-center text-[10px] text-slate-500 mt-1">
                <span>{t('Strength:', 'পাসওয়ার্ড মান:')}</span>
                <span style={{ color: pwStrength.color }} className="font-bold">
                  {t(pwStrength.label, pwStrength.labelBn)}
                </span>
              </div>
            </div>

            {/* Terms and Conditions Checkbox */}
            <div className="w-full flex items-center justify-start gap-2 mb-2">
              <input
                type="checkbox"
                id="nexhaatTermsCheckbox"
                checked={termsAccepted}
                onChange={(e) => setTermsAccepted(e.target.checked)}
                className="w-3.5 h-3.5 text-emerald-600 rounded border-slate-300 focus:ring-emerald-500"
                required
              />
              <label
                htmlFor="nexhaatTermsCheckbox"
                className="text-[11px] text-slate-600 dark:text-slate-400 cursor-pointer text-left"
              >
                {t('I agree to NexHaat', 'আমি NexHaat-এর')}{' '}
                <span className="text-emerald-600 dark:text-emerald-400 font-bold hover:underline">
                  {t('Terms & Privacy Policy', 'শর্তাবলী ও নীতিমালা')}
                </span>
              </label>
            </div>

            {/* Error Message Feedback */}
            {signupError && (
              <div className="w-full text-left p-2 mb-2 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-rose-600 dark:text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{signupError}</span>
              </div>
            )}

            {/* Submit Button */}
            <button
              type="submit"
              disabled={isSignupSubmitting}
              className="nexhaat-btn-primary w-full mt-1"
            >
              {isSignupSubmitting
                ? t('Creating Account…', 'অ্যাকাউন্ট তৈরি হচ্ছে…')
                : t('Sign Up', 'সাইন আপ')}
            </button>
          </form>
        </div>

        {/* ----------------------------------------------------------- */}
        {/* 3. SLIDING OVERLAY CONTAINER                                */}
        {/* ----------------------------------------------------------- */}
        <div className="nexhaat-overlay-container">
          <div className="nexhaat-overlay">
            {/* Left Panel: Shown when Sign Up is active -> Allows sliding back to Sign In */}
            <div className="nexhaat-overlay-panel nexhaat-overlay-left">
              <div className="flex items-center gap-2 mb-3 bg-white/10 px-3 py-1 rounded-full text-xs font-semibold backdrop-blur-sm">
                <ShoppingBag className="w-4 h-4 text-emerald-200" />
                <span>NexHaat BD</span>
              </div>
              <h1 className="text-3xl font-extrabold text-white mb-2">
                {t('Welcome Back!', 'আবারও স্বাগতম!')}
              </h1>
              <p className="text-xs sm:text-sm text-emerald-50 max-w-[260px] leading-relaxed mb-6">
                {t(
                  'To stay connected with your orders, fresh haat deals, and vendor updates, please sign in.',
                  'আপনার অর্ডার, তাজা পণ্যের অফার এবং শপিং হিস্ট্রি দেখতে লগইন করুন।'
                )}
              </p>
              <button
                type="button"
                className="nexhaat-btn-ghost"
                onClick={switchToSignIn}
                id="signInSlideButton"
              >
                {t('Sign In', 'সাইন ইন')}
              </button>
            </div>

            {/* Right Panel: Shown when Sign In is active -> Allows sliding to Sign Up */}
            <div className="nexhaat-overlay-panel nexhaat-overlay-right">
              <div className="flex items-center gap-2 mb-3 bg-white/10 px-3 py-1 rounded-full text-xs font-semibold backdrop-blur-sm">
                <Sparkles className="w-4 h-4 text-amber-300" />
                <span>Bangladesh-First Marketplace</span>
              </div>
              <h1 className="text-3xl font-extrabold text-white mb-2">
                {t('Hello, Friend!', 'হ্যালো, বন্ধু!')}
              </h1>
              <p className="text-xs sm:text-sm text-emerald-50 max-w-[260px] leading-relaxed mb-6">
                {t(
                  'Enter your details and start your journey with Bangladesh premier fresh haat marketplace.',
                  'আপনার তথ্য দিন এবং বাংলাদেশের প্রথম প্রিমিয়ার হাট মার্কেটপ্লেসে কেনাকাটা শুরু করুন।'
                )}
              </p>
              <button
                type="button"
                className="nexhaat-btn-ghost"
                onClick={switchToSignUp}
                id="signUpSlideButton"
              >
                {t('Sign Up', 'সাইন আপ')}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Forgot Password Modal */}
      {showForgotPassword && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm animate-fadeIn">
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-slate-900 p-6 shadow-2xl border border-slate-200 dark:border-slate-800">
            <h3 className="text-lg font-bold text-slate-900 dark:text-white mb-2">
              {t('Reset Your Password', 'পাসওয়ার্ড রিসেট করুন')}
            </h3>
            {forgotSubmitted ? (
              <div className="space-y-4">
                <div className="p-3 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 text-emerald-700 dark:text-emerald-300 rounded-xl text-xs flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>
                    {t(
                      `If an account exists for ${forgotEmail}, a password reset verification link has been dispatched.`,
                      `${forgotEmail} ঠিকানার জন্য পাসওয়ার্ড রিসেট নির্দেশনা পাঠানো হয়েছে।`
                    )}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setShowForgotPassword(false);
                    setForgotSubmitted(false);
                  }}
                  className="w-full py-2.5 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover transition"
                >
                  {t('Back to Sign In', 'সাইন ইন-এ ফিরুন')}
                </button>
              </div>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!forgotEmail) return;
                  setForgotSubmitted(true);
                  showToast(t('Password reset instructions sent.', 'পাসওয়ার্ড রিসেট নির্দেশনা পাঠানো হয়েছে।'), 'success');
                }}
                className="space-y-4"
              >
                <p className="text-xs text-slate-500">
                  {t(
                    'Enter your registered email address and we will send you verification instructions.',
                    'আপনার নিবন্ধিত ইমেইল ঠিকানা দিন, আমরা পাসওয়ার্ড পুনরুদ্ধারের তথ্য পাঠাব।'
                  )}
                </p>
                <input
                  type="email"
                  value={forgotEmail}
                  onChange={(e) => setForgotEmail(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 text-xs sm:text-sm text-slate-900 dark:text-white"
                  required
                />
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setShowForgotPassword(false)}
                    className="flex-1 py-2.5 rounded-xl border border-slate-300 dark:border-slate-700 text-xs font-bold text-slate-700 dark:text-slate-300 hover:bg-slate-100"
                  >
                    {t('Cancel', 'বাতিল')}
                  </button>
                  <button
                    type="submit"
                    className="flex-1 py-2.5 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover transition shadow-sm"
                  >
                    {t('Send Reset Link', 'রিসেট লিঙ্ক পাঠান')}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Interactive OTP Verification Modal */}
      <OTPVerificationModal
        isOpen={showOtpModal}
        onClose={() => setShowOtpModal(false)}
        destinationText={otpDestination}
        codeLength={4}
        title={
          otpPurpose === 'signin_2fa'
            ? t('Two-Factor Authentication', 'দ্বি-স্তরীয় প্রমাণীকরণ')
            : otpPurpose === 'signup_verify'
            ? t('Verify Your Registration', 'রেজিস্ট্রেশন যাচাই করুন')
            : otpPurpose === 'forgot_password'
            ? t('Verify Password Reset', 'পাসওয়ার্ড রিসেট কোড যাচাই')
            : t('Enter Access Code', 'অ্যাক্সেস কোড লিখুন')
        }
        subtitle={
          otpPurpose === 'signin_2fa'
            ? t('Enter the 4-digit security code sent to your account.', 'আপনার অ্যাকাউন্টে পাঠানো ৪-সংখ্যার নিরাপত্তা কোড দিন।')
            : otpPurpose === 'signup_verify'
            ? t(`A 4-digit code has been sent to ${otpDestination}.`, `${otpDestination}-এ একটি ৪-সংখ্যার কোড পাঠানো হয়েছে।`)
            : undefined
        }
        onVerify={async (code: string) => {
          // Reject '0000' to simulate error demonstration; accept other 4-digit codes
          if (code === '0000') {
            return {
              success: false,
              error: t('Incorrect code. Please try again.', 'কোডটি সঠিক নয়। অনুগ্রহ করে আবার চেষ্টা করুন।'),
            };
          }
          return { success: true };
        }}
        onSuccess={(_code: string) => {
          if (otpPurpose === 'signin_2fa' || otpPurpose === 'direct_access') {
            showToast(t('Access Granted! Welcome back.', 'প্রবেশাধিকার অনুমোদিত! স্বাগতম।'), 'success');
            if (onSuccess) {
              onSuccess();
            } else {
              setCurrentView('home');
            }
          } else if (otpPurpose === 'signup_verify') {
            showToast(t('Account verified successfully! Please sign in.', 'অ্যাকাউন্ট সফলভাবে যাচাই হয়েছে! সাইন ইন করুন।'), 'success');
            switchToSignIn();
            setLoginEmail(signupEmail);
          } else if (otpPurpose === 'forgot_password') {
            showToast(t('Verification successful! You can now reset your password.', 'যাচাই সফল হয়েছে! নতুন পাসওয়ার্ড সেট করুন।'), 'success');
          }
        }}
        onResend={() => {
          showToast(t('A new 4-digit code has been dispatched to your device.', 'আপনার ডিভাইসে একটি নতুন ৪-সংখ্যার কোড পাঠানো হয়েছে।'), 'info');
        }}
      />
    </div>
  );
};
