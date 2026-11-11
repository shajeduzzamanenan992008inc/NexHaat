import React, { useState } from 'react';
import { useApp } from '../context/AppContext';
import { Order, OrderStatus } from '../types/index.ts';
import {
  evaluateOrderTracking,
  getNextSimulatedStatus,
  TrackingStep,
  TrackingStepId,
} from '../lib/orderTracking.ts';
import { OrderTimelineEvent } from '../lib/marketplaceApi.ts';
import {
  ClipboardCheck,
  Package,
  Truck,
  Bike,
  CheckCircle2,
  AlertCircle,
  Clock,
  Phone,
  ShieldCheck,
  ChevronDown,
  ChevronUp,
  Radio,
  Zap,
  Play,
  RotateCcw,
} from 'lucide-react';
import { OTPVerificationModal } from './OTPVerificationModal';

interface OrderTrackingVisualizerProps {
  order: Order;
  timelineEvents?: OrderTimelineEvent[];
  compact?: boolean;
  onStatusChange?: (newStatus: OrderStatus) => void;
}

export const OrderTrackingVisualizer: React.FC<OrderTrackingVisualizerProps> = ({
  order,
  timelineEvents,
  compact = false,
  onStatusChange,
}) => {
  const { t, updateOrderStatus } = useApp();
  const [showTimelineDetails, setShowTimelineDetails] = useState<boolean>(false);
  const [isSimulating, setIsSimulating] = useState<boolean>(false);
  const [showDeliveryOtpModal, setShowDeliveryOtpModal] = useState<boolean>(false);

  const tracking = evaluateOrderTracking(order, timelineEvents);
  const isCancelled = tracking.isCancelled;
  const isDelivered = tracking.isDelivered;

  // Icon selector based on step ID
  const getStepIcon = (stepId: TrackingStepId, className = 'w-4 h-4') => {
    switch (stepId) {
      case 'ordered':
        return <ClipboardCheck className={className} />;
      case 'packing':
        return <Package className={className} />;
      case 'shipped':
        return <Truck className={className} />;
      case 'out_for_delivery':
        return <Bike className={className} />;
      case 'delivered':
        return <CheckCircle2 className={className} />;
      default:
        return <Package className={className} />;
    }
  };

  // Simulate advancing the delivery status in real-time
  const handleSimulateNextStage = () => {
    const currentEffectiveStatus: OrderStatus =
      tracking.currentStepId === 'ordered'
        ? 'confirmed'
        : tracking.currentStepId === 'packing'
          ? 'processing'
          : tracking.currentStepId === 'shipped'
            ? 'shipped'
            : tracking.currentStepId === 'out_for_delivery'
              ? 'out_for_delivery'
              : 'delivered';

    const nextStatus = getNextSimulatedStatus(currentEffectiveStatus);
    if (!nextStatus) return;

    setIsSimulating(true);
    setTimeout(() => {
      const riderInfo =
        nextStatus === 'out_for_delivery' || nextStatus === 'shipped'
          ? { name: order.rider_name || 'Kamal Hossain', phone: order.rider_phone || '+8801819556677' }
          : undefined;

      if (onStatusChange) {
        onStatusChange(nextStatus);
      }
      updateOrderStatus(order.order_number, nextStatus, riderInfo);
      setIsSimulating(false);
    }, 350);
  };

  // Reset demo order back to 'confirmed' for repeated testing
  const handleResetStage = () => {
    setIsSimulating(true);
    setTimeout(() => {
      if (onStatusChange) {
        onStatusChange('confirmed');
      }
      updateOrderStatus(order.order_number, 'confirmed');
      setIsSimulating(false);
    }, 250);
  };

  // -------------------------------------------------------------
  // COMPACT SUMMARY VIEW (Embedded on order card preview)
  // -------------------------------------------------------------
  if (compact) {
    if (isCancelled) {
      return (
        <div className="py-2 px-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center justify-between">
          <span className="flex items-center gap-1.5 font-bold">
            <AlertCircle className="w-4 h-4 text-rose-600" />
            <span>{t('Order Cancelled', 'অর্ডার বাতিল')}</span>
          </span>
          <span className="text-[11px] text-rose-600 font-medium">
            {t('Contact support if you need assistance', 'প্রয়োজনে সাপোর্টে যোগাযোগ করুন')}
          </span>
        </div>
      );
    }

    return (
      <div className="space-y-2 py-1">
        {/* Compact Status Header */}
        <div className="flex items-center justify-between text-xs">
          <div className="flex items-center gap-1.5">
            {!isDelivered && (
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary opacity-75" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-primary" />
              </span>
            )}
            <span className="font-bold text-ink">
              {t(tracking.liveUpdateStatusText.en, tracking.liveUpdateStatusText.bn)}
            </span>
            {order.delivery_speed === 'express' && (
              <span className="inline-flex items-center gap-0.5 px-1.5 py-0.2 rounded text-[10px] font-extrabold bg-amber-100 text-amber-900 border border-amber-200">
                <Zap className="w-2.5 h-2.5 fill-amber-500 text-amber-600" />
                <span>Express</span>
              </span>
            )}
          </div>
          <span className="text-[11px] text-muted font-semibold">
            {t(tracking.estimatedArrival.en, tracking.estimatedArrival.bn)}
          </span>
        </div>

        {/* Compact 5-step progress bar */}
        <div className="relative">
          <div className="h-2 w-full bg-slate-100 rounded-full overflow-hidden">
            <div
              className={`h-full transition-all duration-700 ease-out rounded-full ${
                isDelivered
                  ? 'bg-emerald-500'
                  : 'bg-gradient-to-r from-blue-500 via-primary to-emerald-400'
              }`}
              style={{ width: `${tracking.progressPercentage}%` }}
            />
          </div>

          {/* Stepper nodes preview */}
          <div className="flex justify-between items-center mt-1.5 px-0.5">
            {tracking.steps.map((step) => {
              const isCompleted = step.state === 'completed';
              const isCurrent = step.state === 'current';
              return (
                <div key={step.id} className="flex flex-col items-center">
                  <div
                    className={`w-2.5 h-2.5 rounded-full transition-all ${
                      isCompleted
                        ? 'bg-emerald-500 ring-2 ring-emerald-100'
                        : isCurrent
                          ? 'bg-primary ring-2 ring-primary/30 scale-125'
                          : 'bg-slate-300'
                    }`}
                  />
                  <span
                    className={`text-[10px] mt-1 hidden sm:block ${
                      isCurrent
                        ? 'font-bold text-primary'
                        : isCompleted
                          ? 'font-semibold text-slate-700'
                          : 'text-slate-400'
                    }`}
                  >
                    {t(step.label, step.labelBn)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  // -------------------------------------------------------------
  // FULL EXPANDED ORDER TRACKING VISUALIZATION
  // -------------------------------------------------------------
  return (
    <div
      className="rounded-3xl border border-slate-200/90 bg-white p-5 sm:p-6 shadow-xs space-y-5"
      role="region"
      aria-label={t('Order Delivery Tracking', 'অর্ডার ডেলিভারি ট্র্যাকিং')}
    >
      {/* 1. LIVE TRACKING BANNER & ARRIVAL ESTIMATE */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-100">
        <div>
          <div className="flex items-center gap-2 mb-1 flex-wrap">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-black uppercase tracking-wider ${
                isCancelled
                  ? 'bg-rose-100 text-rose-800'
                  : isDelivered
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-blue-100 text-primary'
              }`}
            >
              {!isCancelled && !isDelivered && (
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary opacity-75" />
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-primary" />
                </span>
              )}
              {isCancelled ? (
                <span>{t('Cancelled', 'বাতিলকৃত')}</span>
              ) : isDelivered ? (
                <span className="flex items-center gap-1">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{t('Delivered', 'ডেলিভারি সম্পন্ন')}</span>
                </span>
              ) : (
                <span className="flex items-center gap-1">
                  <Radio className="w-3.5 h-3.5 animate-pulse" />
                  <span>{t('Live Tracking Active', 'লাইভ ট্র্যাকিং সক্রিয়')}</span>
                </span>
              )}
            </span>

            {order.delivery_speed === 'express' && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-900 border border-amber-200">
                <Zap className="w-3 h-3 fill-amber-500 text-amber-600" />
                <span>{t('3-Hour Express Delivery', '৩ ঘণ্টার এক্সপ্রেস ডেলিভারি')}</span>
              </span>
            )}

            <span className="text-xs text-slate-400 font-mono">
              #{order.order_number}
            </span>
          </div>

          <h3 className="text-base sm:text-lg font-black text-ink">
            {t(tracking.liveUpdateStatusText.en, tracking.liveUpdateStatusText.bn)}
          </h3>
        </div>

        {/* ETA Widget */}
        <div className="flex items-center gap-3 bg-slate-50 border border-slate-200/80 rounded-2xl px-3.5 py-2.5 self-start sm:self-auto">
          <Clock className="w-5 h-5 text-primary shrink-0" />
          <div className="text-left sm:text-right">
            <span className="text-[11px] font-semibold text-muted block uppercase tracking-wider">
              {t('Delivery Schedule', 'ডেলিভারির সময়সূচি')}
            </span>
            <span className="text-xs sm:text-sm font-bold text-ink">
              {t(tracking.estimatedArrival.en, tracking.estimatedArrival.bn)}
            </span>
          </div>
        </div>
      </div>

      {/* 2. CANCELLED STATE NOTICE */}
      {isCancelled ? (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-900 text-xs space-y-1">
          <div className="flex items-center gap-2 font-bold text-sm">
            <AlertCircle className="w-4 h-4 text-danger" />
            <span>{t('This order has been cancelled', 'এই অর্ডারটি বাতিল করা হয়েছে')}</span>
          </div>
          <p className="text-rose-700">
            {t(
              'No further delivery steps will occur. If you already made a payment, your refund will be processed in accordance with marketplace terms.',
              'ডেলিভারির পরবর্তী ধাপগুলো আর কার্যকর হবে না। অনলাইনে পেমেন্ট করে থাকলে নীতিমালা অনুযায়ী রিফান্ড প্রদান করা হবে।'
            )}
          </p>
        </div>
      ) : (
        /* 3. 5-STEP DELIVERY VISUALIZATION */
        <div className="space-y-6 pt-2">
          {/* DESKTOP / TABLET HORIZONTAL STEPPER */}
          <div className="hidden md:block">
            <div className="relative">
              {/* Connected Background Track */}
              <div className="absolute top-6 left-[10%] right-[10%] h-1.5 bg-slate-100 rounded-full -translate-y-1/2 z-0" />

              {/* Connected Active Progress Line */}
              <div
                className="absolute top-6 left-[10%] h-1.5 bg-gradient-to-r from-emerald-500 via-primary to-blue-500 rounded-full -translate-y-1/2 z-0 transition-all duration-700 ease-out"
                style={{
                  width: `${Math.min(
                    80,
                    Math.max(0, ((tracking.progressPercentage - 15) / 85) * 80)
                  )}%`,
                }}
              />

              {/* 5 Distinct Nodes */}
              <div className="relative z-10 grid grid-cols-5 gap-2">
                {tracking.steps.map((step) => {
                  const isCompleted = step.state === 'completed';
                  const isCurrent = step.state === 'current';

                  return (
                    <div
                      key={step.id}
                      className="flex flex-col items-center text-center group"
                    >
                      {/* Node Icon Circle */}
                      <div
                        className={`w-12 h-12 rounded-2xl flex items-center justify-center transition-all duration-300 relative ${
                          isCompleted
                            ? 'bg-emerald-600 text-white shadow-md shadow-emerald-500/20 ring-4 ring-emerald-50'
                            : isCurrent
                              ? 'bg-primary text-white shadow-lg shadow-primary/25 ring-4 ring-primary/20 scale-110'
                              : 'bg-white border-2 border-slate-200 text-slate-400'
                        }`}
                        aria-current={isCurrent ? 'step' : undefined}
                      >
                        {getStepIcon(step.id, 'w-5 h-5')}

                        {/* Live Ping Beacon on Current Stage */}
                        {isCurrent && (
                          <span className="absolute -top-1 -right-1 flex h-3.5 w-3.5">
                            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-primary opacity-75" />
                            <span className="relative inline-flex rounded-full h-3.5 w-3.5 bg-primary border-2 border-white" />
                          </span>
                        )}
                      </div>

                      {/* Step Labels */}
                      <div className="mt-3 space-y-0.5">
                        <span
                          className={`text-xs block ${
                            isCurrent
                              ? 'font-black text-primary'
                              : isCompleted
                                ? 'font-bold text-ink'
                                : 'font-semibold text-slate-400'
                          }`}
                        >
                          {t(step.label, step.labelBn)}
                        </span>

                        {isCurrent && (
                          <span className="inline-block text-[10px] font-extrabold px-1.5 py-0.5 rounded bg-primary/10 text-primary">
                            {t('Active Stage', 'চলমান')}
                          </span>
                        )}

                        <p className="text-[11px] text-muted max-w-[120px] mx-auto leading-tight line-clamp-2">
                          {t(step.description, step.descriptionBn)}
                        </p>

                        {/* Timestamp or Estimated Time */}
                        {step.timestamp && (
                          <span className="text-[10px] text-slate-400 font-mono block mt-1">
                            {step.timestamp}
                          </span>
                        )}
                        {!step.timestamp && step.estimatedTime && (
                          <span className="text-[10px] text-slate-400 italic block mt-1">
                            {t(`Est. ${step.estimatedTime}`, `আনুমানিক ${step.estimatedTime}`)}
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* MOBILE RESPONSIVE VERTICAL STEPPER */}
          <div className="md:hidden space-y-3">
            {tracking.steps.map((step, idx) => {
              const isCompleted = step.state === 'completed';
              const isCurrent = step.state === 'current';
              const isLast = idx === tracking.steps.length - 1;

              return (
                <div key={step.id} className="relative flex items-start gap-3">
                  {/* Vertical Connector Line */}
                  {!isLast && (
                    <div
                      className={`absolute left-5 top-10 bottom-0 w-0.5 -ml-px ${
                        isCompleted ? 'bg-emerald-500' : 'bg-slate-200'
                      }`}
                    />
                  )}

                  {/* Icon Circle */}
                  <div
                    className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 z-10 transition-all ${
                      isCompleted
                        ? 'bg-emerald-600 text-white shadow-xs'
                        : isCurrent
                          ? 'bg-primary text-white shadow-md ring-4 ring-primary/20 scale-105'
                          : 'bg-white border-2 border-slate-200 text-slate-400'
                    }`}
                  >
                    {getStepIcon(step.id, 'w-4 h-4')}
                  </div>

                  {/* Step Details */}
                  <div className="flex-1 pb-4">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`text-xs ${
                            isCurrent
                              ? 'font-black text-primary'
                              : isCompleted
                                ? 'font-bold text-ink'
                                : 'font-semibold text-slate-500'
                          }`}
                        >
                          {step.stepNumber}. {t(step.label, step.labelBn)}
                        </span>
                        {isCurrent && (
                          <span className="text-[10px] font-extrabold px-1.5 py-0.2 rounded bg-primary text-white">
                            {t('Current', 'চলমান')}
                          </span>
                        )}
                      </div>
                      {step.timestamp && (
                        <span className="text-[10px] text-slate-400 font-mono">
                          {step.timestamp}
                        </span>
                      )}
                    </div>

                    <p className="text-[11px] text-muted mt-0.5">
                      {t(step.description, step.descriptionBn)}
                    </p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* 4. RIDER CARD & SAFE DELIVERY OTP (When in transit or out for delivery) */}
      {!isCancelled &&
        (tracking.currentStepId === 'out_for_delivery' ||
          tracking.currentStepId === 'shipped' ||
          order.rider_name) && (
          <div className="rounded-2xl border border-blue-100 bg-gradient-to-r from-blue-50/80 to-slate-50 p-4 space-y-3">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-primary text-white flex items-center justify-center font-bold text-sm shadow-xs">
                  {order.rider_name ? order.rider_name.charAt(0) : 'R'}
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-xs text-ink">
                      {order.rider_name || t('Assigned Express Rider', 'নিযুক্ত এক্সপ্রেস রাইডার')}
                    </span>
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-blue-100 text-blue-800">
                      {t('On Road', 'রাস্তায় রয়েছেন')}
                    </span>
                  </div>
                  <p className="text-[11px] text-muted">
                    {t(
                      'NexHaat Certified Local Delivery Partner',
                      'নেক্সহাট ভেরিফায়েড লোকাল ডেলিভারি পার্টনার'
                    )}
                  </p>
                </div>
              </div>

              {/* Call Rider Button */}
              {order.rider_phone && (
                <a
                  href={`tel:${order.rider_phone}`}
                  className="px-4 py-2 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-hover flex items-center justify-center gap-1.5 shadow-xs transition-colors shrink-0"
                >
                  <Phone className="w-3.5 h-3.5" />
                  <span>{t('Contact Rider', 'রাইডারকে কল করুন')}</span>
                </a>
              )}
            </div>

            {/* Delivery OTP Security Badge */}
            <div className="pt-2 border-t border-blue-100/80 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-1.5 text-slate-700">
                <ShieldCheck className="w-4 h-4 text-emerald-600" />
                <span>
                  {t(
                    'Safe Handover Verification Code:',
                    'নিরাপদ ডেলিভারি ভেরিফিকেশন পিন:'
                  )}
                </span>
                <span className="font-mono font-black text-primary bg-white px-2 py-0.5 rounded border border-blue-200">
                  {order.delivery_otp || order.order_number.slice(-4) || '4829'}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-[11px] text-muted">
                  {t('Share this OTP with rider upon parcel inspection', 'পার্সেল পাওয়ার পর রাইডারকে এই পিন দিন')}
                </span>
                <button
                  type="button"
                  onClick={() => setShowDeliveryOtpModal(true)}
                  className="px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[11px] transition shadow-xs"
                >
                  {t('Verify Handover', 'হ্যান্ডওভার যাচাই')}
                </button>
              </div>
            </div>
          </div>
        )}

      {/* 5. INTERACTIVE LIVE SIMULATION CONTROLS & TIMELINE TOGGLE */}
      <div className="pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-3 text-xs">
        {/* Real-time simulation buttons */}
        <div className="flex items-center gap-2 flex-wrap">
          {!isDelivered && !isCancelled && (
            <button
              type="button"
              onClick={handleSimulateNextStage}
              disabled={isSimulating}
              className="px-3.5 py-1.5 rounded-xl bg-primary/10 text-primary border border-primary/20 hover:bg-primary hover:text-white transition-all font-bold flex items-center gap-1.5 text-xs shadow-2xs disabled:opacity-50"
              title={t('Advance order status to next stage in real-time', 'পরবর্তী ধাপে অগ্রগতির রিয়েল-টাইম সিমুলেশন')}
            >
              <Play className="w-3 h-3 fill-current" />
              <span>
                {isSimulating
                  ? t('Advancing Stage…', 'অগ্রগতি হচ্ছে…')
                  : t('Simulate Next Stage', 'পরবর্তী স্টেজ সিমুলেশন')}
              </span>
            </button>
          )}

          {(isDelivered || order.status !== 'confirmed') && !isCancelled && (
            <button
              type="button"
              onClick={handleResetStage}
              className="px-3 py-1.5 rounded-xl bg-slate-100 text-slate-600 hover:text-ink hover:bg-slate-200 transition-colors font-semibold flex items-center gap-1 text-xs"
            >
              <RotateCcw className="w-3 h-3" />
              <span>{t('Reset Demo Status', 'রিসেট স্ট্যাটাস')}</span>
            </button>
          )}
        </div>

        {/* Detailed Event History Toggle */}
        <button
          type="button"
          onClick={() => setShowTimelineDetails((prev) => !prev)}
          className="text-slate-600 hover:text-ink font-bold flex items-center gap-1 ml-auto"
        >
          <span>
            {showTimelineDetails
              ? t('Hide Event History', 'ইভেন্ট হিস্ট্রি লুকান')
              : t('View Event History', 'ইভেন্ট হিস্ট্রি দেখুন')}
          </span>
          {showTimelineDetails ? (
            <ChevronUp className="w-4 h-4" />
          ) : (
            <ChevronDown className="w-4 h-4" />
          )}
        </button>
      </div>

      {/* 6. EXPANDABLE EVENT HISTORY ACCORDION */}
      {showTimelineDetails && (
        <div className="pt-3 border-t border-slate-100 space-y-2">
          <h4 className="text-xs font-black uppercase text-slate-500 tracking-wider">
            {t('Delivery Checkpoints & Audit Log', 'ডেলিভারি চেকপয়েন্ট ও অডিট লগ')}
          </h4>

          {timelineEvents && timelineEvents.length > 0 ? (
            <ol className="space-y-2.5 text-xs">
              {timelineEvents.map((event) => (
                <li
                  key={event.id}
                  className="p-2.5 rounded-xl bg-slate-50 border border-slate-100 flex items-start justify-between gap-2"
                >
                  <div>
                    <p className="font-bold text-ink">
                      {event.description || (event.new_status || event.event_type).replace(/_/g, ' ')}
                    </p>
                    <p className="text-[11px] text-muted">
                      {event.actor_role ? `By ${event.actor_role} • ` : ''}
                      {new Date(event.created_at).toLocaleString()}
                    </p>
                  </div>
                  {event.tracking_reference && (
                    <span className="font-mono text-[10px] bg-white px-2 py-1 rounded border border-slate-200">
                      {event.tracking_reference}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          ) : (
            <div className="space-y-2 text-xs">
              {tracking.steps
                .filter((s) => s.state === 'completed' || s.state === 'current')
                .map((s) => (
                  <div
                    key={s.id}
                    className="p-2.5 rounded-xl bg-slate-50 border border-slate-100 flex items-center justify-between text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className={`w-2 h-2 rounded-full ${
                          s.state === 'completed' ? 'bg-emerald-500' : 'bg-primary'
                        }`}
                      />
                      <span className="font-bold text-ink">{t(s.label, s.labelBn)}</span>
                      <span className="text-[11px] text-muted">
                        • {t(s.description, s.descriptionBn)}
                      </span>
                    </div>
                    {s.timestamp && (
                      <span className="font-mono text-[10px] text-slate-400">
                        {s.timestamp}
                      </span>
                    )}
                  </div>
                ))}
            </div>
          )}
        </div>
      )}

      {/* Delivery Handover OTP Verification Modal */}
      <OTPVerificationModal
        isOpen={showDeliveryOtpModal}
        onClose={() => setShowDeliveryOtpModal(false)}
        codeLength={4}
        expectedCode={order.delivery_otp || order.order_number.slice(-4) || '4829'}
        destinationText={order.customer_phone || t('customer phone', 'গ্রাহকের ফোন')}
        title={t('Delivery Handover Verification', 'ডেলিভারি হ্যান্ডওভার যাচাইকরণ')}
        subtitle={t('Enter the 4-digit OTP provided by customer upon parcel inspection.', 'পার্সেল হস্তান্তরের সময় গ্রাহকের ৪-সংখ্যার OTP দিন।')}
        onSuccess={() => {
          if (onStatusChange) {
            onStatusChange('delivered');
          } else {
            updateOrderStatus(order.id, 'delivered');
          }
        }}
      />
    </div>
  );
};
