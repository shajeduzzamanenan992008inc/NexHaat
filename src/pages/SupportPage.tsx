import React, { useEffect, useState } from 'react';
import { useApp } from '../context/AppContext';
import {
  fetchSupportTickets,
  submitSupportTicket,
  SupportTicket,
} from '../lib/marketplaceApi';
import {
  Headphones,
  MessageSquare,
  ChevronDown,
  ChevronUp,
  CheckCircle2,
  AlertCircle,
  Ticket,
} from 'lucide-react';

export const SupportPage: React.FC = () => {
  const { t, showToast, flaskUser } = useApp();

  const [expandedFaq, setExpandedFaq] = useState<number | null>(0);
  const [ticketSubject, setTicketSubject] = useState('');
  const [ticketMessage, setTicketMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [lastTicket, setLastTicket] = useState<SupportTicket | null>(null);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);

  useEffect(() => {
    let active = true;
    fetchSupportTickets()
      .then((list) => {
        if (active) setTickets(list);
      })
      .catch(() => {
        // Leave list empty if endpoint is temporarily unavailable
      });
    return () => {
      active = false;
    };
  }, [flaskUser?.id]);

  const faqs = [
    {
      q: 'Which areas in Bangladesh do you deliver to?',
      q_bn: 'বাংলাদেশের কোন কোন এলাকায় আপনারা ডেলিভারি করেন?',
      a: 'Delivery availability and estimated timing depend on the product and address. Review the options shown for your order at checkout.',
      a_bn: 'ডেলিভারির সুযোগ ও সম্ভাব্য সময় পণ্য এবং ঠিকানার ওপর নির্ভর করে। অর্ডারের সময় চেকআউটে দেখানো বিকল্প দেখুন।',
    },
    {
      q: 'How does Cash on Delivery (COD) and bKash payment work?',
      q_bn: 'ক্যাশ অন ডেলিভারি এবং বিকাশ পেমেন্ট কীভাবে কাজ করে?',
      a: 'Use only the payment methods presented by marketplace checkout for your order. The available methods can vary by order and configuration.',
      a_bn: 'আপনার অর্ডারের চেকআউটে দেখানো পেমেন্ট পদ্ধতিই ব্যবহার করুন। অর্ডার ও কনফিগারেশন অনুযায়ী পদ্ধতি ভিন্ন হতে পারে।',
    },
    {
      q: 'How can I ask about a return or refund?',
      q_bn: 'রিটার্ন বা রিফান্ড সম্পর্কে কীভাবে জানব?',
      a: 'Eligibility and next steps depend on the order, item, and current order status. Review the actions available in your order details.',
      a_bn: 'যোগ্যতা ও পরবর্তী পদক্ষেপ অর্ডার, পণ্য ও বর্তমান স্ট্যাটাসের ওপর নির্ভর করে। অর্ডারের বিস্তারিত অংশে থাকা কাজগুলো দেখুন।',
    },
    {
      q: 'How do I register as a seller or express delivery rider?',
      q_bn: 'কীভাবে বিক্রেতা বা ডেলিভারি রাইডার হিসেবে যুক্ত হব?',
      a: 'Create a customer or seller account from the sign-in panel to explore local marketplace flows. The workspace role switch only previews portal layouts.',
      a_bn: 'লোকাল মার্কেটপ্লেস ব্যবহারের জন্য সাইন-ইন প্যানেল থেকে ক্রেতা বা বিক্রেতা অ্যাকাউন্ট তৈরি করুন। ওয়ার্কস্পেস রোল সুইচ শুধু পোর্টাল লেআউট দেখায়।',
    },
  ];

  const handleTicketSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    const subject = ticketSubject.trim();
    const message = ticketMessage.trim();
    if (subject.length < 3 || message.length < 10) {
      setSubmitError(
        t(
          'Please enter a subject (at least 3 characters) and details (at least 10 characters).',
          'কমপক্ষে ৩ অক্ষরের বিষয় এবং ১০ অক্ষরের বিস্তারিত বার্তা লিখুন।',
        ),
      );
      return;
    }

    setIsSubmitting(true);
    try {
      const created = await submitSupportTicket(subject, message);
      setLastTicket(created);
      setTickets((prev) => [created, ...prev]);
      setTicketSubject('');
      setTicketMessage('');
      showToast(
        t(
          `Support ticket ${created.ticket_number} submitted.`,
          `সাপোর্ট টিকিট ${created.ticket_number} জমা হয়েছে।`,
        ),
        'success',
      );
    } catch (error) {
      const errMsg =
        error instanceof Error
          ? error.message
          : t('Could not submit support ticket.', 'সাপোর্ট টিকিট পাঠানো যায়নি।');
      setSubmitError(errMsg);
      showToast(errMsg, 'error');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-8 pb-16">
      {/* Banner */}
      <div className="p-6 sm:p-8 rounded-3xl bg-white border border-border shadow-card flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-blue-50 text-primary font-bold text-xs mb-1.5">
            <Headphones className="w-3.5 h-3.5" />
            <span>{t('HELP & SUPPORT', 'সহায়তা')}</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-ink">
            {t('Help & Customer Support Center', 'সহায়তা ও গ্রাহক সেবা কেন্দ্র')}
          </h1>
          <p className="text-xs sm:text-sm text-muted mt-0.5">
            {t('Find answers about orders, payment options, and account access.', 'অর্ডার, পেমেন্ট ও অ্যাকাউন্ট ব্যবহারের তথ্য দেখুন।')}
          </p>
        </div>

        <div className="max-w-xs rounded-2xl border border-blue-200 bg-blue-50 p-3 text-xs leading-relaxed text-blue-900" role="note">
          {t(
            'Tickets submitted here are stored in the active server session for review.',
            'এখানে জমা দেওয়া টিকিটগুলো বর্তমান সার্ভার সেশনে সংরক্ষিত থাকে।',
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-12 gap-8 items-start">
        {/* FAQs Column */}
        <div className="md:col-span-7 space-y-6">
          <div className="space-y-4">
            <h3 className="font-bold text-base text-ink">
              {t('Frequently Asked Questions', 'সাধারণ জিজ্ঞাসা ও প্রশ্নোত্তর')}
            </h3>

            <div className="space-y-3">
              {faqs.map((faq, idx) => {
                const isExpanded = expandedFaq === idx;
                return (
                  <div
                    key={idx}
                    className="rounded-2xl bg-white border border-border shadow-xs overflow-hidden transition-colors"
                  >
                    <button
                      type="button"
                      onClick={() => setExpandedFaq(isExpanded ? null : idx)}
                      className="w-full p-4 text-left font-bold text-xs sm:text-sm text-ink flex items-center justify-between gap-2 hover:bg-slate-50"
                    >
                      <span>{t(faq.q, faq.q_bn)}</span>
                      {isExpanded ? (
                        <ChevronUp className="w-4 h-4 text-slate-400 shrink-0" />
                      ) : (
                        <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
                      )}
                    </button>

                    {isExpanded && (
                      <div className="px-4 pb-4 text-xs text-slate-600 leading-relaxed border-t border-slate-100 pt-3">
                        {t(faq.a, faq.a_bn)}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {tickets.length > 0 && (
            <div className="space-y-3">
              <h3 className="font-bold text-base text-ink flex items-center gap-2">
                <Ticket className="w-4 h-4 text-primary" />
                <span>{t('Your Recent Tickets', 'আপনার সাম্প্রতিক টিকিটসমূহ')}</span>
              </h3>
              <div className="space-y-2.5">
                {tickets.map((ticket) => (
                  <div
                    key={ticket.id}
                    className="p-4 rounded-2xl bg-white border border-border shadow-xs space-y-1 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold text-primary">{ticket.ticket_number}</span>
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-bold uppercase">
                        {ticket.status}
                      </span>
                    </div>
                    <p className="font-bold text-ink">{ticket.subject}</p>
                    <p className="text-slate-600">{ticket.message}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Contact / Ticket Form Column */}
        <div className="md:col-span-5 space-y-4">
          <div className="p-6 rounded-3xl bg-white border border-border shadow-card space-y-4">
            <h3 className="font-bold text-sm text-ink pb-3 border-b border-slate-100 flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-primary" />
              <span>{t('Submit a Support Ticket', 'সাপোর্ট টিকিট জমা দিন')}</span>
            </h3>

            {lastTicket ? (
              <div className="p-4 bg-emerald-50 rounded-2xl border border-emerald-200 text-center space-y-2">
                <CheckCircle2 className="w-8 h-8 text-emerald-600 mx-auto" />
                <h4 className="font-bold text-xs text-emerald-900">
                  {t('Ticket Created', 'টিকিট তৈরি হয়েছে')}:{' '}
                  <span className="font-mono">{lastTicket.ticket_number}</span>
                </h4>
                <p className="text-[11px] text-emerald-900">
                  {t(
                    'Your request has been logged in this session.',
                    'আপনার অনুরোধটি এই সেশনে সংরক্ষণ করা হয়েছে।',
                  )}
                </p>
                <button
                  type="button"
                  onClick={() => setLastTicket(null)}
                  className="mt-2 text-xs font-bold text-primary hover:underline"
                >
                  {t('Submit another ticket', 'আরেকটি টিকিট পাঠান')}
                </button>
              </div>
            ) : (
              <form onSubmit={handleTicketSubmit} className="space-y-3 text-xs">
                {submitError && (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-2.5 text-red-800"
                  >
                    <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                    <span>{submitError}</span>
                  </div>
                )}

                <div>
                  <label className="block text-slate-600 font-semibold mb-1">
                    {t('Subject / Order Ref', 'বিষয় বা অর্ডার নম্বর')} *
                  </label>
                  <input
                    type="text"
                    required
                    minLength={3}
                    maxLength={160}
                    value={ticketSubject}
                    onChange={(e) => setTicketSubject(e.target.value)}
                    placeholder="e.g. Delivery status question"
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white"
                  />
                </div>

                <div>
                  <label className="block text-slate-600 font-semibold mb-1">
                    {t('Message / Query Details', 'বিস্তারিত বার্তা')} *
                  </label>
                  <textarea
                    required
                    minLength={10}
                    maxLength={2000}
                    rows={4}
                    value={ticketMessage}
                    onChange={(e) => setTicketMessage(e.target.value)}
                    placeholder="Describe your question or order issue..."
                    className="w-full p-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white"
                  />
                </div>

                <button
                  type="submit"
                  disabled={isSubmitting}
                  className="neu-button w-full py-3 rounded-xl bg-primary text-white font-bold text-xs hover:bg-primary-hover shadow-sm disabled:opacity-60"
                >
                  {isSubmitting
                    ? t('Submitting...', 'জমা হচ্ছে...')
                    : t('Submit Support Ticket', 'টিকিট জমা দিন')}
                </button>
              </form>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
