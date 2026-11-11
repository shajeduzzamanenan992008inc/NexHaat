import React, { useState, useEffect, useRef } from 'react';
import { useApp } from '../context/AppContext';
import { X, ShieldCheck } from 'lucide-react';
import '../styles/otpModal.css';

export interface OTPVerificationModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (code: string) => void;
  onVerify?: (code: string) => Promise<{ success: boolean; error?: string } | boolean>;
  onResend?: () => Promise<void> | void;
  title?: string;
  subtitle?: string;
  codeLength?: number;
  expectedCode?: string; // Optional known code for deterministic verification
  destinationText?: string;
}

export const OTPVerificationModal: React.FC<OTPVerificationModalProps> = ({
  isOpen,
  onClose,
  onSuccess,
  onVerify,
  onResend,
  title,
  subtitle,
  codeLength = 4,
  expectedCode,
  destinationText,
}) => {
  const { t } = useApp();
  const [digits, setDigits] = useState<string[]>(() => Array(codeLength).fill(''));
  const [state, setState] = useState<'idle' | 'orbit' | 'loading' | 'success' | 'error'>('idle');
  const [loadingPercent, setLoadingPercent] = useState<number>(0);
  const [errorMessage, setErrorMessage] = useState<string>('');
  const [resendCooldown, setResendCooldown] = useState<number>(0);
  const [pointerPos, setPointerPos] = useState<{ x: number; y: number; visible: boolean }>({ x: 0, y: 0, visible: false });

  const inputRefs = useRef<(HTMLInputElement | null)[]>([]);
  const cardRef = useRef<HTMLDivElement | null>(null);
  const modalRef = useRef<HTMLDivElement | null>(null);
  const timersRef = useRef<NodeJS.Timeout[]>([]);

  const defaultTitle = title || t('Enter Access Code', 'ভেরিফিকেশন কোড লিখুন');
  const defaultSubtitle = subtitle || (destinationText
    ? t(`A ${codeLength}-digit code has been sent to ${destinationText}.`, `একটি ${codeLength}-সংখ্যার কোড ${destinationText}-এ পাঠানো হয়েছে।`)
    : t(`A ${codeLength}-digit code has been sent to your device.`, `একটি ${codeLength}-সংখ্যার কোড আপনার ডিভাইসে পাঠানো হয়েছে।`));

  const clearAllTimers = () => {
    timersRef.current.forEach((timer) => clearTimeout(timer));
    timersRef.current = [];
  };

  // Reset state when modal opens or closes
  useEffect(() => {
    if (isOpen) {
      setDigits(Array(codeLength).fill(''));
      setState('idle');
      setLoadingPercent(0);
      setErrorMessage('');
      clearAllTimers();
      // Auto-focus first input
      setTimeout(() => {
        inputRefs.current[0]?.focus();
      }, 150);
    } else {
      clearAllTimers();
    }
    return () => clearAllTimers();
  }, [isOpen, codeLength]);

  // Resend cooldown timer countdown
  useEffect(() => {
    if (resendCooldown <= 0) return;
    const interval = setInterval(() => {
      setResendCooldown((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => clearInterval(interval);
  }, [resendCooldown]);

  // Escape key closes modal
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen && state !== 'loading' && state !== 'orbit') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, state, onClose]);

  // Mouse move pointer light
  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.pointerType !== 'mouse') return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    setPointerPos({ x: e.clientX, y: e.clientY, visible: true });
  };

  const handlePointerLeave = () => {
    setPointerPos((prev) => ({ ...prev, visible: false }));
  };

  const vibrate = (pattern: number | number[] = 15) => {
    if (typeof navigator !== 'undefined' && navigator.vibrate) {
      try {
        navigator.vibrate(pattern);
      } catch {
        // Safe fallback
      }
    }
  };

  // Handle digit input
  const handleDigitChange = (index: number, val: string) => {
    if (state === 'loading' || state === 'orbit' || state === 'success') return;
    if (state === 'error') {
      setState('idle');
      setErrorMessage('');
    }

    const clean = val.replace(/[^0-9]/g, '');
    if (!clean) {
      const next = [...digits];
      next[index] = '';
      setDigits(next);
      return;
    }

    // Handle single digit or pasted multi-digit string
    const newDigits = [...digits];
    if (clean.length > 1) {
      for (let i = 0; i < clean.length && index + i < codeLength; i++) {
        newDigits[index + i] = clean[i];
      }
      setDigits(newDigits);
      const nextFocus = Math.min(codeLength - 1, index + clean.length);
      inputRefs.current[nextFocus]?.focus();
    } else {
      newDigits[index] = clean;
      setDigits(newDigits);
      vibrate(15);
      if (index < codeLength - 1) {
        inputRefs.current[index + 1]?.focus();
      }
    }

    // Check if fully entered
    const fullCode = newDigits.join('');
    if (fullCode.length === codeLength && !newDigits.some((d) => !d)) {
      triggerVerificationFlow(fullCode);
    }
  };

  const handleKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace') {
      if (state === 'error') {
        setState('idle');
        setErrorMessage('');
      }
      if (!digits[index] && index > 0) {
        inputRefs.current[index - 1]?.focus();
      }
    } else if (e.key === 'ArrowLeft' && index > 0) {
      inputRefs.current[index - 1]?.focus();
    } else if (e.key === 'ArrowRight' && index < codeLength - 1) {
      inputRefs.current[index + 1]?.focus();
    }
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    e.preventDefault();
    const pasted = e.clipboardData.getData('text/plain').replace(/[^0-9]/g, '');
    if (!pasted) return;

    const newDigits = [...digits];
    for (let i = 0; i < pasted.length && i < codeLength; i++) {
      newDigits[i] = pasted[i];
    }
    setDigits(newDigits);

    const fullCode = newDigits.join('');
    if (fullCode.length === codeLength && !newDigits.some((d) => !d)) {
      triggerVerificationFlow(fullCode);
    } else {
      const nextIdx = Math.min(codeLength - 1, pasted.length);
      inputRefs.current[nextIdx]?.focus();
    }
  };

  // Execution flow: Orbit animation -> Percentage loading (0-100) -> Verification result
  const triggerVerificationFlow = (enteredCode: string) => {
    if (state === 'loading' || state === 'orbit' || state === 'success') return;
    clearAllTimers();
    setState('orbit');

    // 1. Orbit animation runs for ~1600ms
    const orbitTimer = setTimeout(() => {
      setState('loading');
      setLoadingPercent(0);

      const startTime = performance.now();
      const loadingDuration = 1800; // ms

      const step = (now: number) => {
        const progress = Math.min((now - startTime) / loadingDuration, 1);
        const eased = 1 - Math.pow(1 - progress, 2.2);
        setLoadingPercent(Math.round(eased * 100));

        if (progress < 1) {
          requestAnimationFrame(step);
        }
      };
      requestAnimationFrame(step);

      // Perform actual or simulated verification
      const verifyTimer = setTimeout(async () => {
        try {
          let isSuccess = true;
          let customErr = '';

          if (onVerify) {
            const res = await onVerify(enteredCode);
            if (typeof res === 'boolean') {
              isSuccess = res;
            } else if (res && typeof res.success === 'boolean') {
              isSuccess = res.success;
              customErr = res.error || '';
            }
          } else if (expectedCode) {
            isSuccess = enteredCode === expectedCode;
          } else {
            // Default demo verification: accepts any 4-digit code except 0000
            isSuccess = enteredCode !== '0000';
          }

          if (isSuccess) {
            handleSuccess(enteredCode);
          } else {
            handleError(customErr || t('Incorrect code. Please try again.', 'কোডটি সঠিক নয়। অনুগ্রহ করে আবার চেষ্টা করুন।'));
          }
        } catch (err: any) {
          handleError(err?.message || t('Verification failed. Please try again.', 'যাচাইকরণ ব্যর্থ হয়েছে। আবার চেষ্টা করুন।'));
        }
      }, loadingDuration);

      timersRef.current.push(verifyTimer);
    }, 1750);

    timersRef.current.push(orbitTimer);
  };

  const handleSuccess = (fullCode: string) => {
    setState('success');
    vibrate([30, 40, 60]);

    const completeTimer = setTimeout(() => {
      if (onSuccess) {
        onSuccess(fullCode);
      }
      setTimeout(() => {
        onClose();
      }, 1000);
    }, 1800);

    timersRef.current.push(completeTimer);
  };

  const handleError = (msg: string) => {
    setState('error');
    setErrorMessage(msg);
    vibrate([30, 80, 30]);

    const resetTimer = setTimeout(() => {
      setState('idle');
      setDigits(Array(codeLength).fill(''));
      setTimeout(() => {
        inputRefs.current[0]?.focus();
      }, 50);
    }, 2400);

    timersRef.current.push(resetTimer);
  };

  const handleResendClick = async () => {
    if (resendCooldown > 0 || state === 'loading' || state === 'orbit') return;
    setResendCooldown(30);
    setState('idle');
    setDigits(Array(codeLength).fill(''));
    setErrorMessage('');

    if (onResend) {
      try {
        await onResend();
      } catch {
        // Handled
      }
    }
    inputRefs.current[0]?.focus();
  };

  if (!isOpen) return null;

  // Build orbit nodes with exact geometry
  const radius = 72;
  const orbitNodes = digits.map((digit, i) => {
    const angle = (i / codeLength) * Math.PI * 2 - Math.PI / 2;
    const dx = Math.cos(angle) * radius;
    const dy = Math.sin(angle) * radius;
    return {
      digit: digit || '•',
      dx,
      dy,
      delay: i * 60,
    };
  });

  // Confetti particles for success
  const confettiColors = ['#10b981', '#34d399', '#6ee7b7', '#1769ff', '#6366f1', '#a78bfa', '#fbbf24', '#f472b6'];
  const confettiParticles = Array.from({ length: 24 }).map((_, i) => {
    const angle = (i / 24) * Math.PI * 2 + (Math.sin(i * 1.5) * 0.25);
    const dist = 95 + (i % 5) * 16;
    const cx = Math.cos(angle) * dist;
    const cy = Math.sin(angle) * dist;
    return {
      color: confettiColors[i % confettiColors.length],
      cx,
      cy,
      delay: 0.1 + (i % 6) * 0.04,
      size: 7 + (i % 4) * 3,
      isRound: i % 3 === 0,
    };
  });

  return (
    <div
      className="otp-modal-backdrop"
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      role="dialog"
      aria-modal="true"
      aria-labelledby="otp-modal-title"
      ref={modalRef}
    >
      {/* Interactive cursor light */}
      <div
        className="otp-pointer-light"
        style={{
          left: `${pointerPos.x}px`,
          top: `${pointerPos.y}px`,
          opacity: pointerPos.visible ? 1 : 0,
        }}
      />

      <div
        ref={cardRef}
        className={`otp-card ${state === 'error' ? 'shake' : ''} ${state === 'success' ? 'success-tint' : ''}`}
      >
        {/* Close Button */}
        {state !== 'loading' && state !== 'orbit' && (
          <button
            type="button"
            onClick={onClose}
            className="absolute top-4 right-4 p-2 rounded-full text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        )}

        {/* Security badge icon */}
        <div className="w-11 h-11 rounded-2xl bg-blue-50 dark:bg-blue-950/50 flex items-center justify-center text-primary dark:text-blue-400 mb-3 border border-blue-100 dark:border-blue-900/50 shadow-sm">
          <ShieldCheck className="w-6 h-6" />
        </div>

        {/* Heading & Subtitle */}
        <h2 id="otp-modal-title" className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white mb-1.5">
          {state === 'loading'
            ? t('Verifying…', 'যাচাই করা হচ্ছে…')
            : state === 'orbit'
            ? t('Encrypting Code…', 'কোড প্রক্রিয়াধীন…')
            : state === 'success'
            ? t('Access Granted', 'যাচাইকরণ সফল!')
            : state === 'error'
            ? t('Verification Failed', 'যাচাইকরণ ব্যর্থ')
            : defaultTitle}
        </h2>
        <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 max-w-[320px] leading-relaxed mb-4">
          {state === 'loading' || state === 'orbit'
            ? t('Securely checking your credentials…', 'আপনার তথ্য নিরাপদে পরীক্ষা করা হচ্ছে…')
            : state === 'success'
            ? t('Credentials verified. Redirecting to your workspace…', 'তথ্য যাচাই সম্পন্ন। ওয়ার্কস্পেসে রিডাইরেক্ট হচ্ছে…')
            : state === 'error'
            ? errorMessage || t('The code you entered is incorrect.', 'প্রদত্ত কোডটি সঠিক নয়।')
            : defaultSubtitle}
        </p>

        {/* Dynamic Interactive Stage */}
        <div className="otp-stage">
          {/* 1. Input Stage */}
          <div className={`otp-input-stage ${state !== 'idle' && state !== 'error' ? 'hidden' : ''}`}>
            {digits.map((digit, index) => (
              <input
                key={index}
                ref={(el) => (inputRefs.current[index] = el)}
                type="text"
                inputMode="numeric"
                pattern="[0-9]*"
                maxLength={1}
                value={digit}
                autoComplete="one-time-code"
                aria-label={`Digit ${index + 1}`}
                className={`otp-input-pill ${digit ? 'filled' : ''} ${state === 'error' ? 'error' : ''}`}
                onChange={(e) => handleDigitChange(index, e.target.value)}
                onKeyDown={(e) => handleKeyDown(index, e)}
                onPaste={handlePaste}
                onFocus={(e) => {
                  if (state === 'error') {
                    setState('idle');
                    setErrorMessage('');
                  }
                  e.target.select();
                }}
              />
            ))}
          </div>

          {/* 2. Orbit Ring Animation Stage */}
          {state === 'orbit' && (
            <div className="otp-orbit-layer">
              <div className="otp-orbit-ring spin">
                {orbitNodes.map((node, i) => (
                  <div
                    key={i}
                    className="otp-orbit-node"
                    style={
                      {
                        '--dx': `${node.dx}px`,
                        '--dy': `${node.dy}px`,
                        animationDelay: `${node.delay}ms`,
                      } as React.CSSProperties
                    }
                  >
                    {node.digit}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 3. Progress Core Stage (0 - 100%) */}
          {state === 'loading' && (
            <div className="otp-loading-wrap">
              <div className="otp-loading-core">
                <div className="otp-loading-ring" />
                <div className="otp-loading-pulse" />
                <div className="otp-loading-inner">
                  {loadingPercent}
                </div>
              </div>
            </div>
          )}

          {/* 4. Success Vault Animation Stage */}
          {state === 'success' && (
            <div className="otp-success-wrap">
              <div className="otp-success-flash" />
              <div className="otp-bubble" style={{ animationDelay: '0ms' }} />
              <div className="otp-bubble" style={{ animationDelay: '200ms' }} />
              <div className="otp-bubble" style={{ animationDelay: '400ms' }} />

              {/* Confetti particles */}
              {confettiParticles.map((c, idx) => (
                <div
                  key={idx}
                  className="otp-confetti"
                  style={
                    {
                      background: c.color,
                      '--cx': `${c.cx}px`,
                      '--cy': `${c.cy}px`,
                      animationDelay: `${c.delay}s`,
                      boxShadow: `0 0 12px ${c.color}`,
                      width: `${c.size}px`,
                      height: `${c.size}px`,
                      borderRadius: c.isRound ? '50%' : '3px',
                    } as React.CSSProperties
                  }
                />
              ))}

              <div className="otp-success-vault">
                <svg className="otp-checkmark" viewBox="0 0 24 24">
                  <polyline points="20 6 9 17 4 12" />
                </svg>
              </div>
              <div className="otp-success-badge">
                {t('Verified', 'যাচাইকৃত')}
              </div>
            </div>
          )}
        </div>

        {/* Error message slot */}
        <div className={`otp-error-msg ${state === 'error' ? 'show' : ''}`} role="alert">
          {errorMessage || t('Incorrect code. Please try again.', 'কোডটি সঠিক নয়।')}
        </div>

        {/* Resend Action Button */}
        {state !== 'success' && (
          <button
            type="button"
            className="otp-resend-btn"
            onClick={handleResendClick}
            disabled={resendCooldown > 0 || state === 'loading' || state === 'orbit'}
          >
            {t("Didn't receive it?", 'কোড পাননি?')}
            <span>
              {resendCooldown > 0
                ? t(`Resend in ${resendCooldown}s`, `${resendCooldown} সে. পর পুনরায় পাঠান`)
                : t('Resend', 'পুনরায় পাঠান')}
            </span>
          </button>
        )}
      </div>
    </div>
  );
};
