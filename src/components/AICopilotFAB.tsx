import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { Bot, Sparkles } from 'lucide-react';

export const AICopilotFAB: React.FC = () => {
  const { isAIAssistantOpen, setIsAIAssistantOpen, t } = useApp();
  const [isHovered, setIsHovered] = useState(false);

  if (isAIAssistantOpen) return null;

  return (
    <div className="fixed bottom-6 right-6 z-40 flex items-center gap-3">
      <div
        className={`hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-900/95 text-white text-xs font-medium shadow-lg border border-white/10 transition-all duration-200 pointer-events-none ${
          isHovered ? 'opacity-100 translate-x-0' : 'opacity-0 translate-x-2'
        }`}
      >
        <Sparkles className="w-3.5 h-3.5 text-amber-300" aria-hidden="true" />
        <span>{t('Ask NexHaat AI', 'নেক্সহাট এআই-কে জিজ্ঞেস করুন')}</span>
      </div>

      <button
        type="button"
        onClick={() => setIsAIAssistantOpen(true)}
        onMouseEnter={() => setIsHovered(true)}
        onMouseLeave={() => setIsHovered(false)}
        aria-label="Open NexHaat AI Assistant"
        className="group p-3.5 sm:p-4 rounded-2xl bg-gradient-to-tr from-blue-700 via-blue-600 to-indigo-600 text-white shadow-xl hover:shadow-blue-600/30 transition-transform duration-150 hover:scale-105 active:scale-95 flex items-center justify-center focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-blue-500/40"
      >
        <Bot className="w-6 h-6" aria-hidden="true" />
      </button>
    </div>
  );
};

