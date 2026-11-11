/**
 * NexHaat Delivery Tracking Core Logic
 * Real-time order progress evaluation and status mapping for the 5 delivery steps:
 * 1. Ordered
 * 2. Packing
 * 3. Shipped
 * 4. Out for Delivery
 * 5. Delivered
 */

import { Order, OrderStatus } from '../types/index.ts';
import type { OrderTimelineEvent } from './marketplaceApi.ts';

export type TrackingStepId = 'ordered' | 'packing' | 'shipped' | 'out_for_delivery' | 'delivered';
export type TrackingStepState = 'completed' | 'current' | 'upcoming';

export interface TrackingStep {
  id: TrackingStepId;
  stepNumber: number;
  label: string;
  labelBn: string;
  description: string;
  descriptionBn: string;
  state: TrackingStepState;
  timestamp?: string;
  estimatedTime?: string;
}

export interface DeliveryTrackingInfo {
  steps: TrackingStep[];
  currentStepId: TrackingStepId;
  progressPercentage: number;
  isDelivered: boolean;
  isCancelled: boolean;
  estimatedArrival: {
    en: string;
    bn: string;
  };
  liveUpdateStatusText: {
    en: string;
    bn: string;
  };
  assignedRider?: {
    name: string;
    phone: string;
    vehicle?: string;
  };
}

/**
 * Maps an order's status and delivery state to the active step ID
 */
export function resolveCurrentTrackingStepId(order: Order): TrackingStepId {
  if (order.status === 'delivered') {
    return 'delivered';
  }

  // Check if explicitly out for delivery via status or delivery_status
  if (
    order.status === 'out_for_delivery' ||
    order.delivery_status === 'out_for_delivery' ||
    (order.status === 'shipped' && order.rider_name && order.delivery_status !== 'picked_up' && order.delivery_status !== 'assigned')
  ) {
    return 'out_for_delivery';
  }

  if (order.status === 'shipped') {
    return 'shipped';
  }

  if (order.status === 'processing') {
    return 'packing';
  }

  // pending, confirmed, or default
  return 'ordered';
}

/**
 * Checks whether an order is cancelled
 */
export function isOrderCancelled(order: Order): boolean {
  return order.status === 'cancelled';
}

/**
 * Calculates delivery progress percentage (0 - 100)
 */
export function calculateTrackingProgress(currentStepId: TrackingStepId, isCancelled = false): number {
  if (isCancelled) return 0;
  switch (currentStepId) {
    case 'ordered':
      return 15;
    case 'packing':
      return 38;
    case 'shipped':
      return 62;
    case 'out_for_delivery':
      return 85;
    case 'delivered':
      return 100;
    default:
      return 0;
  }
}

/**
 * Builds the 5 chronological tracking steps for an order
 */
export function getDeliverySteps(order: Order, timelineEvents?: OrderTimelineEvent[]): TrackingStep[] {
  const currentStepId = resolveCurrentTrackingStepId(order);
  const isCancelled = isOrderCancelled(order);

  const stepOrder: TrackingStepId[] = ['ordered', 'packing', 'shipped', 'out_for_delivery', 'delivered'];
  const currentIndex = stepOrder.indexOf(currentStepId);

  // Derive timestamp from timeline events if available
  const eventTimestamps: Partial<Record<TrackingStepId, string>> = {};
  if (Array.isArray(timelineEvents)) {
    for (const ev of timelineEvents) {
      const type = (ev.event_type || '').toLowerCase();
      const newStatus = (ev.new_status || '').toLowerCase();

      if (type === 'created' || newStatus === 'pending' || newStatus === 'confirmed') {
        eventTimestamps.ordered = eventTimestamps.ordered || ev.created_at;
      } else if (newStatus === 'processing' || newStatus === 'preparing') {
        eventTimestamps.packing = eventTimestamps.packing || ev.created_at;
      } else if (newStatus === 'shipped' || newStatus === 'picked_up') {
        eventTimestamps.shipped = eventTimestamps.shipped || ev.created_at;
      } else if (newStatus === 'out_for_delivery') {
        eventTimestamps.out_for_delivery = eventTimestamps.out_for_delivery || ev.created_at;
      } else if (newStatus === 'delivered') {
        eventTimestamps.delivered = eventTimestamps.delivered || ev.created_at;
      }
    }
  }

  // Base timestamps fallback from order creation
  const orderDate = new Date(order.created_at || Date.now());
  const isExpress = order.delivery_speed === 'express';

  // Compute realistic step times relative to order created_at
  const packingTime = new Date(orderDate.getTime() + (isExpress ? 25 : 60) * 60 * 1000);
  const shippedTime = new Date(orderDate.getTime() + (isExpress ? 50 : 180) * 60 * 1000);
  const outTime = new Date(orderDate.getTime() + (isExpress ? 90 : 360) * 60 * 1000);
  const deliveredTime = new Date(orderDate.getTime() + (isExpress ? 140 : 720) * 60 * 1000);

  const stepDefinitions: Array<{
    id: TrackingStepId;
    stepNumber: number;
    label: string;
    labelBn: string;
    description: string;
    descriptionBn: string;
    fallbackTime: Date;
  }> = [
    {
      id: 'ordered',
      stepNumber: 1,
      label: 'Ordered',
      labelBn: 'অর্ডার নিশ্চিত',
      description: 'Order placed and payment verified by NexHaat',
      descriptionBn: 'অর্ডার গ্রহণ ও পেমেন্ট যাচাই সম্পন্ন হয়েছে',
      fallbackTime: orderDate,
    },
    {
      id: 'packing',
      stepNumber: 2,
      label: 'Packing',
      labelBn: 'প্যাকেজিং হচ্ছে',
      description: 'Seller is carefully preparing and packaging items',
      descriptionBn: 'সেলার পণ্য গুছিয়ে মানসম্মত প্যাকেজিং করছেন',
      fallbackTime: packingTime,
    },
    {
      id: 'shipped',
      stepNumber: 3,
      label: 'Shipped',
      labelBn: 'শিপিং সম্পন্ন',
      description: 'Package has left seller hub for transit',
      descriptionBn: 'পার্সেলটি সেলার হাব থেকে ডেলিভারি সেন্টারে পাঠানো হয়েছে',
      fallbackTime: shippedTime,
    },
    {
      id: 'out_for_delivery',
      stepNumber: 4,
      label: 'Out for Delivery',
      labelBn: 'ডেলিভারিতে রয়েছে',
      description: order.rider_name
        ? `Express rider ${order.rider_name} is on the way`
        : 'Assigned rider is on the way to your address',
      descriptionBn: order.rider_name
        ? `রাইডার ${order.rider_name} আপনার ঠিকানায় আসছেন`
        : 'রাইডার আপনার ডেলিভারি ঠিকানায় রওনা দিয়েছেন',
      fallbackTime: outTime,
    },
    {
      id: 'delivered',
      stepNumber: 5,
      label: 'Delivered',
      labelBn: 'ডেলিভারি সম্পন্ন',
      description: 'Package delivered safely to recipient',
      descriptionBn: 'পণ্যটি সফলভাবে গ্রাহকের কাছে পৌঁছে দেওয়া হয়েছে',
      fallbackTime: deliveredTime,
    },
  ];

  return stepDefinitions.map((step, idx) => {
    let state: TrackingStepState = 'upcoming';

    if (!isCancelled) {
      if (idx < currentIndex) {
        state = 'completed';
      } else if (idx === currentIndex) {
        state = currentStepId === 'delivered' ? 'completed' : 'current';
      }
    }

    const recordedTimestamp = eventTimestamps[step.id];
    const timestampFormatted = recordedTimestamp
      ? formatTimeOrDate(new Date(recordedTimestamp))
      : idx <= currentIndex && !isCancelled
        ? formatTimeOrDate(step.fallbackTime)
        : undefined;

    const estimatedTime = idx > currentIndex && !isCancelled
      ? formatTimeOrDate(step.fallbackTime)
      : undefined;

    return {
      id: step.id,
      stepNumber: step.stepNumber,
      label: step.label,
      labelBn: step.labelBn,
      description: step.description,
      descriptionBn: step.descriptionBn,
      state,
      timestamp: timestampFormatted,
      estimatedTime,
    };
  });
}

function formatTimeOrDate(date: Date): string {
  try {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

/**
 * Calculates estimated arrival display strings based on delivery speed
 */
export function getEstimatedDeliveryArrival(order: Order): { en: string; bn: string } {
  if (order.status === 'delivered') {
    return {
      en: 'Delivered successfully',
      bn: 'সফলভাবে ডেলিভারি সম্পন্ন',
    };
  }

  if (order.status === 'cancelled') {
    return {
      en: 'Order cancelled',
      bn: 'অর্ডার বাতিল করা হয়েছে',
    };
  }

  const isExpress = order.delivery_speed === 'express';
  const orderDate = new Date(order.created_at || Date.now());
  const deliveryDate = new Date(orderDate.getTime() + (isExpress ? 3 : 24) * 60 * 60 * 1000);

  const timeString = deliveryDate.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const isToday = deliveryDate.toDateString() === new Date().toDateString();

  if (isExpress) {
    return {
      en: `Estimated delivery Today by ${timeString} (3-hr Express)`,
      bn: `আজ আনুমানিক ${timeString}-এর মধ্যে ডেলিভারি (৩ ঘণ্টার এক্সপ্রেস)`,
    };
  }

  if (isToday) {
    return {
      en: `Estimated delivery Today by ${timeString}`,
      bn: `আজ আনুমানিক ${timeString}-এর মধ্যে ডেলিভারি`,
    };
  }

  const dateString = deliveryDate.toLocaleDateString([], { month: 'short', day: 'numeric' });
  return {
    en: `Estimated delivery by ${dateString}, ${timeString}`,
    bn: `আনুমানিক ডেলিভারি ${dateString}, ${timeString}`,
  };
}

/**
 * Gets live update badge text based on the active step
 */
export function getLiveStatusHeadline(stepId: TrackingStepId, isCancelled = false): { en: string; bn: string } {
  if (isCancelled) {
    return {
      en: 'Order Cancelled',
      bn: 'অর্ডার বাতিল',
    };
  }

  switch (stepId) {
    case 'ordered':
      return {
        en: 'Order Confirmed & Verified',
        bn: 'অর্ডার গ্রহণ ও যাচাইকৃত',
      };
    case 'packing':
      return {
        en: 'Order is Being Packed by Seller',
        bn: 'সেলার পণ্য প্যাকেজিং করছেন',
      };
    case 'shipped':
      return {
        en: 'Package in Transit to Local Hub',
        bn: 'পণ্য লোকাল হাবে পাঠানো হচ্ছে',
      };
    case 'out_for_delivery':
      return {
        en: 'Rider is Out for Delivery',
        bn: 'রাইডার ডেলিভারির উদ্দেশ্যে বের হয়েছেন',
      };
    case 'delivered':
      return {
        en: 'Order Delivered Successfully',
        bn: 'পণ্য সফলভাবে ডেলিভারি করা হয়েছে',
      };
    default:
      return {
        en: 'Tracking Active',
        bn: 'ট্র্যাকিং চালু রয়েছে',
      };
  }
}

/**
 * Complete tracking evaluation helper for an order
 */
export function evaluateOrderTracking(order: Order, timelineEvents?: OrderTimelineEvent[]): DeliveryTrackingInfo {
  const isCancelled = isOrderCancelled(order);
  const currentStepId = resolveCurrentTrackingStepId(order);
  const steps = getDeliverySteps(order, timelineEvents);
  const progressPercentage = calculateTrackingProgress(currentStepId, isCancelled);
  const estimatedArrival = getEstimatedDeliveryArrival(order);
  const liveUpdateStatusText = getLiveStatusHeadline(currentStepId, isCancelled);

  return {
    steps,
    currentStepId,
    progressPercentage,
    isDelivered: order.status === 'delivered',
    isCancelled,
    estimatedArrival,
    liveUpdateStatusText,
    assignedRider: order.rider_name
      ? {
          name: order.rider_name,
          phone: order.rider_phone || '',
          vehicle: order.delivery_speed === 'express' ? 'Motorbike' : 'Van',
        }
      : undefined,
  };
}

/**
 * Calculates next step for live simulation
 */
export function getNextSimulatedStatus(currentStatus: OrderStatus): OrderStatus | null {
  switch (currentStatus) {
    case 'pending':
    case 'confirmed':
      return 'processing';
    case 'processing':
      return 'shipped';
    case 'shipped':
      return 'out_for_delivery';
    case 'out_for_delivery':
      return 'delivered';
    case 'delivered':
    case 'cancelled':
    default:
      return null;
  }
}
