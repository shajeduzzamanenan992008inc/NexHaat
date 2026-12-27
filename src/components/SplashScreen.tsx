import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowRight } from 'lucide-react';

interface SplashScreenProps {
  onComplete: () => void;
  brandName?: string;
  tagline?: string;
}

export const SplashScreen: React.FC<SplashScreenProps> = ({
  onComplete,
  brandName = 'NexHaat',
  tagline = "Bangladesh's Premier Multi-Vendor Marketplace",
}) => {
  const [isFadingOut, setIsFadingOut] = useState(false);
  const onCompleteRef = useRef(onComplete);
  const autoDismissRef = useRef<number | undefined>(undefined);
  const completionRef = useRef<number | undefined>(undefined);
  const dismissedRef = useRef(false);

  useEffect(() => {
    onCompleteRef.current = onComplete;
  }, [onComplete]);

  const dismiss = useCallback(() => {
    if (dismissedRef.current) return;
    dismissedRef.current = true;
    if (autoDismissRef.current !== undefined) window.clearTimeout(autoDismissRef.current);
    setIsFadingOut(true);

    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    completionRef.current = window.setTimeout(() => onCompleteRef.current(), reducedMotion ? 0 : 150);
  }, []);

  useEffect(() => {
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    if (reducedMotion) {
      dismissedRef.current = true;
      onCompleteRef.current();
      return;
    }

    // Keep the branded entrance brief; page content remains clickable underneath it.
    autoDismissRef.current = window.setTimeout(dismiss, 300);
    return () => {
      if (autoDismissRef.current !== undefined) window.clearTimeout(autoDismissRef.current);
      if (completionRef.current !== undefined) window.clearTimeout(completionRef.current);
    };
  }, [dismiss]);

  return (
    <>
      <span className="sr-only" role="status" aria-live="polite">
        Welcome to {brandName}.
      </span>
      <div
        className={`pointer-events-none fixed inset-0 z-[10000] flex flex-col items-center justify-center overflow-hidden bg-[#060818] text-[#eaf2ff] transition-opacity duration-150 ${
          isFadingOut ? 'opacity-0' : 'opacity-100'
        }`}
      >
        <img
          src="/assets/brand/extras/hex-grid-bg.svg"
          alt=""
          aria-hidden="true"
          className="absolute inset-0 h-full w-full object-cover opacity-35"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(123,92,255,0.22),transparent_62%)]"
        />

        <button
          type="button"
          onClick={dismiss}
          className="pointer-events-auto absolute right-6 top-6 flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 text-xs font-semibold text-[#d6e0f5] backdrop-blur-md transition-colors hover:bg-white/20 hover:text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#19e3ff]"
          aria-label="Skip NexHaat introduction"
        >
          <span>Skip</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </button>

        <div className="relative z-10 flex max-w-sm flex-col items-center space-y-5 px-6 text-center" aria-hidden="true">
          <div className="relative">
            <div className="absolute -inset-6 rounded-full bg-[#7b5cff]/25 blur-2xl" />
            <img
              src="/assets/brand/logo.svg"
              alt=""
              className="relative h-24 w-24 rounded-3xl shadow-2xl ring-1 ring-white/15"
            />
          </div>

          <div className="space-y-2">
            <h1 className="bg-gradient-to-r from-[#19e3ff] via-[#eaf2ff] to-[#ff4fa3] bg-clip-text text-3xl font-extrabold tracking-tight text-transparent">
              {brandName}
            </h1>
            <div className="mx-auto h-0.5 w-24 rounded-full bg-gradient-to-r from-[#19e3ff] via-[#7b5cff] to-[#ffb020]" />
            <p className="text-xs font-medium text-[#9cb0dc]">{tagline}</p>
          </div>
        </div>
      </div>
    </>
  );
};
