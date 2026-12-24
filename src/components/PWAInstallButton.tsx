import React, { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { usePWAInstall } from '../lib/usePWAInstall';
import {
  Smartphone, Download, CheckCircle, X, ShieldCheck, Copy, Check,
  Info, Zap, BellRing, PlusSquare, Share, ExternalLink
} from 'lucide-react';
import { DEFAULT_APK_FILENAME, downloadApk, getApkMetadata, ApkMetadata, ApkProgress } from '../services/apkDownloadService';

interface PWAInstallButtonProps {
  variant?: 'compact' | 'full' | 'banner';
}

export const PWAInstallButton: React.FC<PWAInstallButtonProps> = ({ variant = 'compact' }) => {
  const { isInstallable, isInstalled, isIOS, install } = usePWAInstall();
  const [showIOSGuide, setShowIOSGuide] = useState(false);
  const [showAndroidModal, setShowAndroidModal] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [downloadProgress, setDownloadProgress] = useState<ApkProgress | null>(null);
  const [downloadMessage, setDownloadMessage] = useState<string | null>(null);
  const [copiedSha, setCopiedSha] = useState(false);
  const [apkMetadata, setApkMetadata] = useState<ApkMetadata | null>(null);
  const [showManualPwaInfo, setShowManualPwaInfo] = useState(false);

  // A download is only offered when the server reports an existing, verified artifact.
  // A stale metadata file must never make a missing package look installable.
  const apkAvailable = Boolean(apkMetadata?.exists && apkMetadata?.verified);
  const anyModalOpen = showAndroidModal || showIOSGuide;

  // Load latest APK metadata on mount
  useEffect(() => {
    let isMounted = true;
    getApkMetadata().then((data) => {
      if (isMounted) {
        setApkMetadata(data);
      }
    });
    return () => {
      isMounted = false;
    };
  }, []);

  // Close modal on Escape key and lock background scroll while open
  useEffect(() => {
    if (!anyModalOpen) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setShowAndroidModal(false);
        setShowIOSGuide(false);
      }
    };

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', handleKeyDown);

    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [anyModalOpen]);

  // If already running as an installed standalone PWA, hide install buttons
  if (isInstalled) {
    return null;
  }

  const closeAndroidModal = () => {
    setShowAndroidModal(false);
  };

  const closeIOSGuide = () => {
    setShowIOSGuide(false);
  };

  const handleOpenModal = () => {
    if (isIOS) {
      setShowIOSGuide(true);
      return;
    }
    setShowAndroidModal(true);
  };

  const handleDownloadApk = async () => {
    if (isDownloading) return;
    if (!apkAvailable) {
      setDownloadMessage(
        'No verified Android build is available yet. You can still add NexHaat to your home screen as a web app.',
      );
      return;
    }
    setDownloadMessage(null);
    setIsDownloading(true);
    setDownloadProgress(null);

    try {
      const metadata = apkMetadata || (await getApkMetadata());
      const result = await downloadApk(
        (progress) => setDownloadProgress(progress),
        { filename: metadata.displayName || DEFAULT_APK_FILENAME }
      );

      if (!result.success) {
        setDownloadMessage(result.error || 'The Android app download could not be started.');
      } else {
        setDownloadMessage('Download started! Check your browser notifications or Downloads folder.');
      }
    } catch {
      setDownloadMessage('Could not initiate APK download. Please try the direct link below.');
    } finally {
      setIsDownloading(false);
    }
  };

  const handleCopySha256 = () => {
    if (!apkMetadata?.sha256) return;
    navigator.clipboard.writeText(apkMetadata.sha256).then(() => {
      setCopiedSha(true);
      setTimeout(() => setCopiedSha(false), 2000);
    });
  };

  const versionText = apkMetadata?.version ? `v${apkMetadata.version}` : 'v1.0.0';
  const sizeText = apkMetadata?.sizeFormatted && apkMetadata.sizeFormatted !== 'Unavailable'
    ? apkMetadata.sizeFormatted
    : '';

  return (
    <>
      {variant === 'compact' && (
        <button
          type="button"
          onClick={handleOpenModal}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-primary text-white hover:bg-primary-hover shadow-sm transition active:scale-95"
          title="Install NexHaat Android App"
          aria-label="Install NexHaat Android App"
        >
          <Smartphone className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Get App</span>
          <span className="sm:hidden">App</span>
          {sizeText && (
            <span className="hidden md:inline-block text-[10px] bg-white/20 px-1.5 py-0.5 rounded-md font-mono">
              {versionText}
            </span>
          )}
        </button>
      )}

      {variant === 'full' && (
        <button
          type="button"
          onClick={handleOpenModal}
          className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold bg-gradient-to-r from-primary to-blue-600 text-white shadow-md hover:shadow-lg transition active:scale-[0.98]"
        >
          <Download className="w-4 h-4" />
          <span>Install NexHaat on Android {versionText && `(${versionText})`}</span>
        </button>
      )}

      {variant === 'banner' && (
        <div className="flex items-center justify-between gap-3 p-3.5 rounded-2xl bg-primary-light dark:bg-slate-800/80 border border-primary/20 dark:border-slate-700">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-primary/15 text-primary flex items-center justify-center shrink-0">
              <Smartphone className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-bold text-ink dark:text-white truncate">Get the NexHaat Android App</p>
              <p className="text-[11px] text-muted dark:text-slate-400 truncate">Faster shopping, offline browsing & live order tracking.</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleOpenModal}
            className="px-3.5 py-1.5 rounded-xl text-xs font-bold bg-primary text-white hover:bg-primary-hover transition shrink-0 shadow-sm"
          >
            Download {sizeText ? `(${sizeText})` : ''}
          </button>
        </div>
      )}

      {/* Android / APK Release Modal (portaled outside sticky header) */}
      {showAndroidModal && typeof document !== 'undefined' && createPortal(
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/65 backdrop-blur-sm p-4 sm:p-6 motion-fade-in"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeAndroidModal();
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="nexhaat-app-modal-title"
            className="flex flex-col w-full max-w-lg max-h-[88vh] overflow-hidden rounded-3xl bg-white dark:bg-slate-900 shadow-elevated border border-slate-200/80 dark:border-slate-700/80 motion-popover-enter"
          >
            {/* Pinned Brand Header with always-visible Close button */}
            <div className="relative shrink-0 bg-gradient-to-br from-navy via-primary to-primary-sky px-5 py-5 sm:px-6 text-white">
              <button
                type="button"
                onClick={closeAndroidModal}
                aria-label="Close modal"
                title="Close (Esc)"
                className="absolute right-4 top-4 w-9 h-9 rounded-full bg-white/15 hover:bg-white/25 active:scale-95 text-white border border-white/25 flex items-center justify-center transition focus:outline-hidden focus:ring-2 focus:ring-white/60"
              >
                <X className="w-5 h-5" />
              </button>

              <div className="flex items-center gap-3.5 pr-12">
                <div className="w-13 h-13 sm:w-14 sm:h-14 rounded-2xl bg-white dark:bg-white p-2 shadow-lg shrink-0 flex items-center justify-center">
                  <img src="/logo.svg" alt="NexHaat" className="w-full h-full object-contain" />
                </div>
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 id="nexhaat-app-modal-title" className="text-lg sm:text-xl font-extrabold tracking-tight text-white">
                      NexHaat for Android
                    </h3>
                    <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-white/20 text-white border border-white/25 font-mono">
                      {versionText}
                    </span>
                  </div>
                  <div className="mt-1.5 inline-flex items-center gap-1.5 text-xs font-medium text-blue-50">
                    <ShieldCheck className={`w-3.5 h-3.5 shrink-0 ${apkAvailable ? 'text-emerald-300' : 'text-amber-300'}`} />
                    <span>
                      {apkAvailable
                        ? `Verified Release${sizeText ? ` • ${sizeText}` : ''}`
                        : 'APK release not available yet'}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {/* Scrollable Body */}
            <div className="flex-1 overflow-y-auto px-5 py-5 sm:px-6 space-y-5">
              {/* Feature Highlights Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="flex items-start gap-2.5 p-3 rounded-2xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200/70 dark:border-slate-700/70">
                  <div className="w-8 h-8 rounded-xl bg-emerald-100 dark:bg-emerald-950/60 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
                    <Zap className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-ink dark:text-white">Native Performance</p>
                    <p className="text-[11px] leading-snug text-muted dark:text-slate-400 mt-0.5">
                      Kotlin &amp; Compose app with offline catalog caching.
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-2.5 p-3 rounded-2xl bg-slate-50 dark:bg-slate-800/70 border border-slate-200/70 dark:border-slate-700/70">
                  <div className="w-8 h-8 rounded-xl bg-blue-100 dark:bg-blue-950/60 text-primary dark:text-blue-400 flex items-center justify-center shrink-0">
                    <BellRing className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-ink dark:text-white">Live Haat Alerts</p>
                    <p className="text-[11px] leading-snug text-muted dark:text-slate-400 mt-0.5">
                      Real-time rider updates &amp; vendor price broadcasts.
                    </p>
                  </div>
                </div>
              </div>

              {/* Primary Install Actions */}
              <div className="space-y-2.5">
                <button
                  type="button"
                  onClick={async () => {
                    if (isInstallable) {
                      await install();
                      closeAndroidModal();
                    } else {
                      setShowManualPwaInfo((prev) => !prev);
                    }
                  }}
                  className="w-full flex items-center justify-center gap-2 py-3 rounded-xl bg-primary hover:bg-primary-hover text-white font-bold text-sm shadow-sm transition active:scale-[0.99]"
                >
                  <PlusSquare className="w-4 h-4" />
                  <span>Add to Home Screen (Instant Web App)</span>
                </button>

                {showManualPwaInfo && (
                  <div className="p-3 rounded-xl bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-800/60 text-xs text-slate-700 dark:text-blue-100 space-y-1">
                    <p className="font-bold text-ink dark:text-white">Install via your browser:</p>
                    <p>1. Open the browser menu (<strong>⋮</strong>) in the top-right corner.</p>
                    <p>2. Select <strong>Install app</strong> or <strong>Add to Home screen</strong>.</p>
                  </div>
                )}

                <button
                  type="button"
                  disabled={isDownloading || !apkAvailable}
                  onClick={handleDownloadApk}
                  aria-disabled={isDownloading || !apkAvailable}
                  className={`w-full flex items-center justify-center gap-2 py-3 rounded-xl text-sm font-semibold border transition ${
                    apkAvailable
                      ? 'border-primary/30 bg-primary-light dark:bg-slate-800 text-primary dark:text-blue-300 hover:bg-primary/15 active:scale-[0.99]'
                      : 'border-slate-200 dark:border-slate-700 bg-slate-100 dark:bg-slate-800/60 text-slate-400 dark:text-slate-500 cursor-not-allowed'
                  }`}
                >
                  <Download className="w-4 h-4" />
                  <span>
                    {!apkAvailable
                      ? 'Direct APK Download Unavailable'
                      : isDownloading
                        ? downloadProgress
                          ? `Downloading ${downloadProgress.percent}% (${downloadProgress.formattedReceived} / ${downloadProgress.formattedTotal})`
                          : 'Preparing APK Package...'
                        : `Download APK ${sizeText ? `(${sizeText})` : ''}`}
                  </span>
                </button>

                {downloadMessage && (
                  <div role="status" className="rounded-xl bg-blue-50 dark:bg-blue-950/40 border border-blue-200 dark:border-blue-900/50 p-3 text-xs text-blue-900 dark:text-blue-200 flex items-start gap-2">
                    <Info className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />
                    <span>{downloadMessage}</span>
                  </div>
                )}

                {apkAvailable ? (
                  <div className="flex items-center justify-between text-xs text-muted dark:text-slate-400 px-1 pt-0.5">
                    <span>Direct endpoint:</span>
                    <a
                      href="/api/download/apk"
                      download={apkMetadata?.displayName || 'NexHaat-v1.0.0.apk'}
                      className="inline-flex items-center gap-1 text-primary hover:underline font-semibold"
                    >
                      <span>API Download</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  </div>
                ) : (
                  <div className="flex items-start gap-2 rounded-xl bg-amber-50 dark:bg-amber-950/35 border border-amber-200/80 dark:border-amber-800/50 p-3 text-[11px] leading-relaxed text-amber-900 dark:text-amber-200">
                    <Info className="w-3.5 h-3.5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                    <span>
                      {apkMetadata?.unavailableReason ||
                        'The Android APK package is not published yet. Use “Add to Home Screen” above to install NexHaat now.'}
                    </span>
                  </div>
                )}
              </div>

              {/* Checksum Verification Box */}
              {apkMetadata?.sha256 && (
                <div className="p-3.5 rounded-2xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-700 text-xs">
                  <div className="flex items-center justify-between font-semibold text-ink dark:text-slate-200 mb-2">
                    <span className="flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                      Package Integrity (SHA-256)
                    </span>
                    <button
                      type="button"
                      onClick={handleCopySha256}
                      className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-white dark:bg-slate-700 border border-slate-200 dark:border-slate-600 text-[11px] text-primary dark:text-blue-300 hover:bg-primary-light dark:hover:bg-slate-600 font-semibold transition"
                      title="Copy SHA-256"
                    >
                      {copiedSha ? (
                        <>
                          <Check className="w-3 h-3 text-emerald-600 dark:text-emerald-400" />
                          <span className="text-emerald-600 dark:text-emerald-400">Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy className="w-3 h-3" />
                          <span>Copy</span>
                        </>
                      )}
                    </button>
                  </div>
                  <code className="block text-[10px] leading-relaxed text-muted dark:text-slate-300 break-all font-mono select-all bg-white dark:bg-slate-950 p-2 rounded-xl border border-slate-200 dark:border-slate-800">
                    {apkMetadata.sha256}
                  </code>
                </div>
              )}

              {/* Installation Instructions */}
              <div className="pt-1 text-xs">
                <p className="font-bold text-ink dark:text-white mb-2.5 flex items-center gap-1.5">
                  <CheckCircle className="w-3.5 h-3.5 text-primary" />
                  <span>Android APK Installation Steps</span>
                </p>
                <ol className="space-y-2 text-muted dark:text-slate-400">
                  {[
                    <>Tap <strong className="text-ink dark:text-slate-200">Download APK</strong> above to save the verified package.</>,
                    <>Open the notification or your <strong className="text-ink dark:text-slate-200">Downloads</strong> folder when finished.</>,
                    <>If prompted, enable <strong className="text-ink dark:text-slate-200">Allow from this source</strong> for your browser.</>,
                    <>Tap <strong className="text-ink dark:text-slate-200">Install</strong> to finish setup.</>,
                  ].map((step, index) => (
                    <li key={index} className="flex items-start gap-2.5">
                      <span className="w-5 h-5 rounded-full bg-primary/10 text-primary dark:bg-primary/20 dark:text-blue-300 text-[10px] font-bold flex items-center justify-center shrink-0 mt-0.5">
                        {index + 1}
                      </span>
                      <span className="leading-relaxed">{step}</span>
                    </li>
                  ))}
                </ol>
              </div>
            </div>

            {/* Pinned Footer with explicit Close button */}
            <div className="shrink-0 flex items-center justify-between gap-3 px-5 py-3.5 sm:px-6 bg-slate-50 dark:bg-slate-800/80 border-t border-slate-200 dark:border-slate-700">
              <span className="text-[11px] text-muted dark:text-slate-400">
                NexHaat • {versionText}
              </span>
              <button
                type="button"
                onClick={closeAndroidModal}
                className="px-5 py-2 rounded-xl bg-white dark:bg-slate-700 hover:bg-slate-100 dark:hover:bg-slate-600 text-ink dark:text-white border border-slate-300 dark:border-slate-600 text-xs font-bold transition shadow-xs"
              >
                Close
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}

      {/* iOS Safari Guide Modal (portaled outside sticky header) */}
      {showIOSGuide && typeof document !== 'undefined' && createPortal(
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/65 backdrop-blur-sm p-4 motion-fade-in"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) closeIOSGuide();
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="nexhaat-ios-modal-title"
            className="flex flex-col w-full max-w-sm overflow-hidden rounded-3xl bg-white dark:bg-slate-900 shadow-elevated border border-slate-200/80 dark:border-slate-700/80 motion-popover-enter"
          >
            <div className="relative bg-gradient-to-br from-navy via-primary to-primary-sky px-5 py-4 text-white">
              <button
                type="button"
                onClick={closeIOSGuide}
                aria-label="Close modal"
                title="Close (Esc)"
                className="absolute right-3.5 top-3.5 w-8 h-8 rounded-full bg-white/15 hover:bg-white/25 text-white border border-white/25 flex items-center justify-center transition"
              >
                <X className="w-4 h-4" />
              </button>
              <div className="flex items-center gap-3 pr-10">
                <div className="w-10 h-10 rounded-xl bg-white dark:bg-white p-1.5 shadow-md flex items-center justify-center shrink-0">
                  <img src="/logo.svg" alt="NexHaat" className="w-full h-full object-contain" />
                </div>
                <div>
                  <h3 id="nexhaat-ios-modal-title" className="text-base font-extrabold text-white">
                    Install on iPhone / iPad
                  </h3>
                  <p className="text-[11px] text-blue-100">Add NexHaat via Safari</p>
                </div>
              </div>
            </div>

            <div className="p-5 space-y-3 text-xs text-muted dark:text-slate-300">
              <div className="flex items-start gap-3">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary dark:text-blue-300 font-bold flex items-center justify-center shrink-0">1</span>
                <p className="leading-relaxed">
                  Tap the <strong className="text-ink dark:text-white inline-flex items-center gap-1"><Share className="w-3 h-3" /> Share</strong> button in the Safari toolbar.
                </p>
              </div>
              <div className="flex items-start gap-3">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary dark:text-blue-300 font-bold flex items-center justify-center shrink-0">2</span>
                <p className="leading-relaxed">
                  Scroll down and tap <strong className="text-ink dark:text-white">Add to Home Screen</strong>.
                </p>
              </div>
              <div className="flex items-start gap-3">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary dark:text-blue-300 font-bold flex items-center justify-center shrink-0">3</span>
                <p className="leading-relaxed">
                  Tap <strong className="text-ink dark:text-white">Add</strong> in the top-right corner.
                </p>
              </div>
            </div>

            <div className="px-5 py-3.5 bg-slate-50 dark:bg-slate-800/80 border-t border-slate-200 dark:border-slate-700">
              <button
                type="button"
                onClick={closeIOSGuide}
                className="w-full rounded-xl bg-white dark:bg-slate-700 hover:bg-slate-100 dark:hover:bg-slate-600 py-2.5 text-xs font-bold text-ink dark:text-white border border-slate-300 dark:border-slate-600 transition"
              >
                Close
              </button>
            </div>
          </div>
        </div>,
        document.body
      )}
    </>
  );
};
