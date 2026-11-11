import React, { useEffect, useState, useRef, useCallback } from 'react';
import { 
  Mic, MicOff, Search, X, RotateCcw, Sparkles, AlertCircle, 
  Volume2, Check, Globe
} from 'lucide-react';
import { 
  getSpeechRecognitionConstructor, 
  getSpeechLocale, 
  cleanVoiceQuery, 
  extractSpeechTranscripts, 
  getSpeechErrorMessage,
  BrowserSpeechRecognition
} from '../lib/webSpeech';
import { AppLanguage } from '../types';

interface VoiceSearchModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSearch: (query: string) => void;
  appLanguage: AppLanguage;
  t: (en: string, bn: string) => string;
}

export const VoiceSearchModal: React.FC<VoiceSearchModalProps> = ({
  isOpen,
  onClose,
  onSearch,
  appLanguage,
  t,
}) => {
  const [selectedLanguage, setSelectedLanguage] = useState<'bn' | 'en'>(
    appLanguage === 'bn' ? 'bn' : 'en'
  );
  const [isListening, setIsListening] = useState<boolean>(false);
  const [transcript, setTranscript] = useState<string>('');
  const [interimTranscript, setInterimTranscript] = useState<string>('');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSupported, setIsSupported] = useState<boolean>(true);
  const [isFinalized, setIsFinalized] = useState<boolean>(false);

  const recognitionRef = useRef<BrowserSpeechRecognition | null>(null);
  const autoSearchTimerRef = useRef<NodeJS.Timeout | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);

  // Sync initial language with app language when opened
  useEffect(() => {
    if (isOpen) {
      setSelectedLanguage(appLanguage === 'bn' ? 'bn' : 'en');
      setTranscript('');
      setInterimTranscript('');
      setErrorMessage(null);
      setIsFinalized(false);
    }
  }, [isOpen, appLanguage]);

  // Clean up timers on unmount
  useEffect(() => {
    return () => {
      if (autoSearchTimerRef.current) {
        clearTimeout(autoSearchTimerRef.current);
      }
      recognitionRef.current?.abort();
    };
  }, []);

  // Keyboard accessibility: Escape to close
  useEffect(() => {
    if (!isOpen) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        handleClose();
      } else if (e.key === 'Enter' && transcript.trim()) {
        e.preventDefault();
        handleExecuteSearch();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, transcript]);

  const stopRecognition = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.abort();
      } catch {
        // Safe ignore
      }
      recognitionRef.current = null;
    }
    setIsListening(false);
  }, []);

  const startRecognition = useCallback((langCode: 'bn' | 'en') => {
    stopRecognition();
    if (autoSearchTimerRef.current) {
      clearTimeout(autoSearchTimerRef.current);
      autoSearchTimerRef.current = null;
    }

    const SpeechRecognition = getSpeechRecognitionConstructor();
    if (!SpeechRecognition) {
      setIsSupported(false);
      setErrorMessage(
        langCode === 'bn'
          ? 'এই ব্রাউজারে Web Speech API সমর্থিত নয়। দয়া করে Chrome বা Edge ব্যবহার করুন।'
          : 'Web Speech API is not supported in this browser. Please use Google Chrome or Microsoft Edge.'
      );
      return;
    }

    setIsSupported(true);
    setErrorMessage(null);
    setIsFinalized(false);

    try {
      const recognition = new SpeechRecognition();
      recognition.lang = getSpeechLocale(langCode);
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;

      recognition.onstart = () => {
        setIsListening(true);
        setErrorMessage(null);
      };

      recognition.onresult = (event) => {
        const { interim, final, combined } = extractSpeechTranscripts(event);
        setInterimTranscript(interim);
        if (combined) {
          setTranscript(combined);
        }

        if (final) {
          setIsFinalized(true);
          // Set a 1.2s auto-search countdown after speech finalizes
          if (autoSearchTimerRef.current) clearTimeout(autoSearchTimerRef.current);
          autoSearchTimerRef.current = setTimeout(() => {
            const cleaned = cleanVoiceQuery(combined || final);
            if (cleaned) {
              stopRecognition();
              onSearch(cleaned);
              onClose();
            }
          }, 1200);
        }
      };

      recognition.onerror = (event) => {
        setIsListening(false);
        const errText = getSpeechErrorMessage(event.error, langCode);
        setErrorMessage(errText);
      };

      recognition.onend = () => {
        setIsListening(false);
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err: unknown) {
      setIsListening(false);
      setErrorMessage(
        langCode === 'bn'
          ? 'ভয়েস রিকগনিশন চালু করতে সমস্যা হয়েছে। আবার চেষ্টা করুন।'
          : 'Could not initialize speech recognition. Please try again.'
      );
    }
  }, [stopRecognition, onSearch, onClose]);

  // Start speech recognition automatically when modal opens
  useEffect(() => {
    if (isOpen) {
      startRecognition(selectedLanguage);
    } else {
      stopRecognition();
    }
    return () => stopRecognition();
  }, [isOpen, selectedLanguage, startRecognition, stopRecognition]);

  const handleClose = () => {
    stopRecognition();
    if (autoSearchTimerRef.current) {
      clearTimeout(autoSearchTimerRef.current);
      autoSearchTimerRef.current = null;
    }
    onClose();
  };

  const handleExecuteSearch = (customQuery?: string) => {
    const raw = customQuery || transcript;
    const cleaned = cleanVoiceQuery(raw);
    if (!cleaned) return;
    stopRecognition();
    if (autoSearchTimerRef.current) {
      clearTimeout(autoSearchTimerRef.current);
      autoSearchTimerRef.current = null;
    }
    onSearch(cleaned);
    onClose();
  };

  const handleLanguageToggle = (lang: 'bn' | 'en') => {
    if (selectedLanguage === lang) return;
    setSelectedLanguage(lang);
    setTranscript('');
    setInterimTranscript('');
    startRecognition(lang);
  };

  const sampleSuggestions = selectedLanguage === 'bn'
    ? ['পদ্মা ইলিশ', 'খাঁটি সরিষার তেল', 'চিনিগুঁড়া চাল', 'সুন্দরবনের মধু', 'তাজা শাকসবজি', 'কাতলা মাছ']
    : ['Padma Ilish', 'Mustard Oil', 'Chinigura Rice', 'Sundarbans Honey', 'Fresh Vegetables', 'Hilsha Fish'];

  if (!isOpen) return null;

  return (
    <div 
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/65 backdrop-blur-sm animate-fade-in"
      role="dialog"
      aria-modal="true"
      aria-labelledby="voice-search-modal-title"
      ref={dialogRef}
    >
      <div 
        className="relative w-full max-w-lg bg-white dark:bg-slate-900 rounded-3xl shadow-2xl border border-slate-200/80 dark:border-slate-800 overflow-hidden text-ink dark:text-white transition-all transform animate-scale-up"
      >
        {/* Ambient Top Glow */}
        <div className="absolute top-0 inset-x-0 h-2 bg-gradient-to-r from-primary via-sky-400 to-accent" />

        {/* Close Button */}
        <button
          type="button"
          onClick={handleClose}
          className="absolute top-4 right-4 p-2 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors z-10"
          aria-label={t('Close voice search', 'ভয়েস অনুসন্ধান বন্ধ করুন')}
        >
          <X className="w-5 h-5" />
        </button>

        <div className="p-6 sm:p-8 space-y-6">
          {/* Header & Language Selector */}
          <div className="text-center space-y-2">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-primary/10 dark:bg-primary/20 text-primary dark:text-sky-300 font-bold text-xs">
              <Sparkles className="w-3.5 h-3.5" />
              <span>{t('NexHaat Voice Search', 'নেক্সহাট ভয়েস অনুসন্ধান')}</span>
            </div>

            <h2 id="voice-search-modal-title" className="text-xl sm:text-2xl font-black text-ink dark:text-white">
              {isListening 
                ? t('Listening to you…', 'আপনার কথা শুনছি…') 
                : transcript 
                  ? t('Speech captured', 'শব্দ শনাক্ত হয়েছে') 
                  : t('Ready to listen', 'শুনতে প্রস্তুত')}
            </h2>

            <p className="text-xs text-muted dark:text-slate-400 max-w-xs mx-auto">
              {t(
                'Speak product names, categories, or local brands clearly into your microphone.',
                'আপনার পছন্দের পণ্য, বিভাগ বা ব্র্যান্ডের নাম স্পষ্টভাবে বলুন।'
              )}
            </p>

            {/* Language Selector Pills */}
            <div className="pt-1 flex items-center justify-center gap-1.5">
              <span className="text-[11px] font-semibold text-slate-400 flex items-center gap-1 mr-1">
                <Globe className="w-3 h-3" />
                {t('Language:', 'ভাষা:')}
              </span>
              <button
                type="button"
                onClick={() => handleLanguageToggle('bn')}
                className={`px-3 py-1 rounded-full text-xs font-bold transition-all flex items-center gap-1.5 ${
                  selectedLanguage === 'bn'
                    ? 'bg-primary text-white shadow-sm ring-2 ring-primary/30'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                }`}
              >
                <span>🇧🇩</span>
                <span>বাংলা</span>
              </button>
              <button
                type="button"
                onClick={() => handleLanguageToggle('en')}
                className={`px-3 py-1 rounded-full text-xs font-bold transition-all flex items-center gap-1.5 ${
                  selectedLanguage === 'en'
                    ? 'bg-primary text-white shadow-sm ring-2 ring-primary/30'
                    : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-slate-700'
                }`}
              >
                <span>🇺🇸</span>
                <span>English</span>
              </button>
            </div>
          </div>

          {/* Central Interactive Microphone & Audio Waveform Visualizer */}
          <div className="flex flex-col items-center justify-center py-2 space-y-4">
            <div className="relative flex items-center justify-center">
              {/* Pulsing Ripple Rings */}
              {isListening && (
                <>
                  <div className="absolute w-28 h-28 rounded-full bg-primary/15 animate-ping opacity-75 pointer-events-none" />
                  <div className="absolute w-36 h-36 rounded-full bg-primary/10 animate-pulse pointer-events-none" />
                </>
              )}

              {/* Main Microphone Button */}
              <button
                type="button"
                onClick={() => {
                  if (isListening) {
                    stopRecognition();
                  } else {
                    startRecognition(selectedLanguage);
                  }
                }}
                className={`relative w-20 h-20 rounded-full flex items-center justify-center shadow-lg transition-all transform active:scale-95 ${
                  isListening
                    ? 'bg-gradient-to-tr from-rose-500 to-red-600 text-white ring-4 ring-rose-200 dark:ring-rose-900/50 scale-105'
                    : 'bg-gradient-to-tr from-primary to-primary-hover text-white hover:scale-105 ring-4 ring-primary/20'
                }`}
                aria-label={isListening ? t('Stop listening', 'শোনা বন্ধ করুন') : t('Start listening', 'শোনা শুরু করুন')}
              >
                {isListening ? (
                  <Mic className="w-8 h-8 animate-bounce text-white" />
                ) : (
                  <Mic className="w-8 h-8 text-white" />
                )}
              </button>
            </div>

            {/* Audio Wave Bars when listening */}
            {isListening && (
              <div className="flex items-center justify-center gap-1.5 h-8">
                <span className="w-1.5 bg-primary rounded-full animate-sound-wave-1" />
                <span className="w-1.5 bg-primary-sky rounded-full animate-sound-wave-2" />
                <span className="w-1.5 bg-accent rounded-full animate-sound-wave-3" />
                <span className="w-1.5 bg-primary rounded-full animate-sound-wave-4" />
                <span className="w-1.5 bg-primary-sky rounded-full animate-sound-wave-5" />
              </div>
            )}
          </div>

          {/* Live Transcript Display Box */}
          <div className="bg-slate-50 dark:bg-slate-800/80 rounded-2xl p-4 border border-slate-200/80 dark:border-slate-700/80 min-h-[90px] flex flex-col justify-center text-center space-y-1 relative">
            {transcript ? (
              <div className="space-y-1">
                <p className="text-base sm:text-lg font-bold text-ink dark:text-white break-words">
                  "{cleanVoiceQuery(transcript)}"
                </p>
                {isFinalized && (
                  <div className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-600 dark:text-emerald-400">
                    <Check className="w-3.5 h-3.5" />
                    <span>{t('Searching in a moment…', 'কিছুক্ষণের মধ্যে অনুসন্ধান হবে…')}</span>
                  </div>
                )}
              </div>
            ) : isListening ? (
              <div className="flex items-center justify-center gap-2 text-slate-400 dark:text-slate-500 text-sm italic">
                <Volume2 className="w-4 h-4 animate-pulse text-primary" />
                <span>{t('Speak now, say e.g. "Padma Ilish"…', 'এখন বলুন, যেমন "পদ্মা ইলিশ"…')}</span>
              </div>
            ) : (
              <p className="text-xs text-slate-400 dark:text-slate-500">
                {t('Tap the microphone above to speak', 'কথা বলতে উপরের মাইক্রোফোন বাটনে ট্যাপ করুন')}
              </p>
            )}
          </div>

          {/* Error Message Guide */}
          {errorMessage && (
            <div className="p-3 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800/60 rounded-xl text-xs text-rose-700 dark:text-rose-300 flex items-start gap-2.5">
              <AlertCircle className="w-4 h-4 shrink-0 text-rose-500 mt-0.5" />
              <div className="flex-1 space-y-1">
                <p className="font-semibold">{errorMessage}</p>
                {isSupported && (
                  <button
                    type="button"
                    onClick={() => startRecognition(selectedLanguage)}
                    className="text-xs font-bold text-rose-800 dark:text-rose-200 underline hover:no-underline flex items-center gap-1 mt-1"
                  >
                    <RotateCcw className="w-3 h-3" />
                    <span>{t('Try again', 'আবার চেষ্টা করুন')}</span>
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Action Buttons */}
          <div className="flex items-center justify-between gap-3 pt-1">
            <button
              type="button"
              onClick={handleClose}
              className="px-4 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-bold text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {t('Cancel', 'বাতিল')}
            </button>

            <div className="flex items-center gap-2">
              {transcript && (
                <button
                  type="button"
                  onClick={() => {
                    setTranscript('');
                    setInterimTranscript('');
                    startRecognition(selectedLanguage);
                  }}
                  className="p-2.5 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  title={t('Clear and speak again', 'মুছে আবার বলুন')}
                >
                  <RotateCcw className="w-4 h-4" />
                </button>
              )}

              <button
                type="button"
                onClick={() => handleExecuteSearch()}
                disabled={!transcript.trim()}
                className="px-5 py-2.5 rounded-xl bg-primary text-white text-xs font-bold shadow-sm hover:bg-primary-hover disabled:opacity-40 disabled:pointer-events-none transition-all flex items-center gap-2"
              >
                <Search className="w-3.5 h-3.5" />
                <span>{t('Search Marketplace', 'মার্কেটপ্লেসে খুঁজুন')}</span>
              </button>
            </div>
          </div>

          {/* Popular Voice Search Suggestions Chips */}
          <div className="pt-2 border-t border-slate-100 dark:border-slate-800 space-y-2">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">
              {t('Or try searching for:', 'অথবা বলুন:')}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {sampleSuggestions.map((item, i) => (
                <button
                  key={i}
                  type="button"
                  onClick={() => handleExecuteSearch(item)}
                  className="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 text-xs hover:bg-primary/10 hover:text-primary dark:hover:bg-primary/20 dark:hover:text-sky-300 font-medium transition-colors"
                >
                  {item}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
