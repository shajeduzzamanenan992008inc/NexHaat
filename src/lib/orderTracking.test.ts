import test from 'node:test';
import assert from 'node:assert/strict';
import {
  resolveCurrentTrackingStepId,
  isOrderCancelled,
  calculateTrackingProgress,
  getDeliverySteps,
  getEstimatedDeliveryArrival,
  getLiveStatusHeadline,
  evaluateOrderTracking,
  getNextSimulatedStatus,
  TrackingStepId,
} from './orderTracking.ts';
import type { Order } from '../types/index.ts';

function createMockOrder(overrides: Partial<Order> = {}): Order {
  return {
    id: 'ord-test-01',
    order_number: 'NH-2026-9999',
    created_at: '2026-11-11T10:00:00.000Z',
    customer_name: 'Sadia Rahman',
    customer_phone: '+8801711223344',
    customer_email: 'sadia@example.com',
    delivery_address: {
      division: 'Dhaka',
      district: 'Dhaka',
      thana: 'Dhanmondi',
      street: 'Road 8A, House 24',
    },
    delivery_speed: 'express',
    payment_method: 'bkash',
    payment_status: 'paid',
    status: 'confirmed',
    items: [
      {
        product_id: 1,
        product_name: 'Fresh Himsagar Mango',
        seller_id: 10,
        seller_name: 'Dhaka Fresh',
        image: 'https://example.com/mango.jpg',
        unit_price: 350,
        quantity: 2,
        total_price: 700,
      },
    ],
    subtotal: 700,
    delivery_fee: 60,
    discount_amount: 0,
    total_amount: 760,
    ...overrides,
  };
}

test('resolveCurrentTrackingStepId correctly maps order statuses to the 5 requested steps', () => {
  assert.equal(resolveCurrentTrackingStepId(createMockOrder({ status: 'pending' })), 'ordered');
  assert.equal(resolveCurrentTrackingStepId(createMockOrder({ status: 'confirmed' })), 'ordered');
  assert.equal(resolveCurrentTrackingStepId(createMockOrder({ status: 'processing' })), 'packing');
  assert.equal(resolveCurrentTrackingStepId(createMockOrder({ status: 'shipped' })), 'shipped');
  assert.equal(
    resolveCurrentTrackingStepId(createMockOrder({ status: 'shipped', rider_name: 'Rakib Hassan' })),
    'out_for_delivery'
  );
  assert.equal(
    resolveCurrentTrackingStepId(createMockOrder({ status: 'out_for_delivery' as any })),
    'out_for_delivery'
  );
  assert.equal(
    resolveCurrentTrackingStepId(createMockOrder({ status: 'delivered' })),
    'delivered'
  );
});

test('calculateTrackingProgress returns ascending percentages through all 5 stages', () => {
  const steps: TrackingStepId[] = ['ordered', 'packing', 'shipped', 'out_for_delivery', 'delivered'];
  const percentages = steps.map((s) => calculateTrackingProgress(s));

  assert.equal(percentages[0], 15);
  assert.equal(percentages[1], 38);
  assert.equal(percentages[2], 62);
  assert.equal(percentages[3], 85);
  assert.equal(percentages[4], 100);

  // Check cancelled returns 0
  assert.equal(calculateTrackingProgress('shipped', true), 0);
});

test('getDeliverySteps accurately labels states (completed, current, upcoming) for Packing stage', () => {
  const order = createMockOrder({ status: 'processing' });
  const steps = getDeliverySteps(order);

  assert.equal(steps.length, 5);
  assert.equal(steps[0].id, 'ordered');
  assert.equal(steps[0].state, 'completed');

  assert.equal(steps[1].id, 'packing');
  assert.equal(steps[1].state, 'current');

  assert.equal(steps[2].id, 'shipped');
  assert.equal(steps[2].state, 'upcoming');

  assert.equal(steps[3].id, 'out_for_delivery');
  assert.equal(steps[3].state, 'upcoming');

  assert.equal(steps[4].id, 'delivered');
  assert.equal(steps[4].state, 'upcoming');
});

test('getDeliverySteps marks all 5 steps completed when order is Delivered', () => {
  const order = createMockOrder({ status: 'delivered' });
  const steps = getDeliverySteps(order);

  assert.equal(steps.length, 5);
  for (const step of steps) {
    assert.equal(step.state, 'completed');
  }
});

test('getDeliverySteps handles cancelled orders by keeping all steps upcoming', () => {
  const order = createMockOrder({ status: 'cancelled' });
  assert.equal(isOrderCancelled(order), true);

  const steps = getDeliverySteps(order);
  for (const step of steps) {
    assert.equal(step.state, 'upcoming');
  }
});

test('getEstimatedDeliveryArrival provides bilingual estimates differentiating express and standard', () => {
  const expressOrder = createMockOrder({ delivery_speed: 'express' });
  const expressEta = getEstimatedDeliveryArrival(expressOrder);
  assert.match(expressEta.en, /Express/i);
  assert.match(expressEta.bn, /এক্সপ্রেস/);

  const standardOrder = createMockOrder({ delivery_speed: 'standard' });
  const standardEta = getEstimatedDeliveryArrival(standardOrder);
  assert.ok(standardEta.en.length > 0);
  assert.ok(standardEta.bn.length > 0);

  const deliveredOrder = createMockOrder({ status: 'delivered' });
  const deliveredEta = getEstimatedDeliveryArrival(deliveredOrder);
  assert.match(deliveredEta.en, /Delivered successfully/i);
  assert.match(deliveredEta.bn, /সফলভাবে ডেলিভারি সম্পন্ন/);
});

test('getLiveStatusHeadline returns informative headlines in both languages', () => {
  const outHeadline = getLiveStatusHeadline('out_for_delivery');
  assert.match(outHeadline.en, /Rider is Out for Delivery/i);
  assert.match(outHeadline.bn, /রাইডার ডেলিভারির উদ্দেশ্যে/);

  const cancelledHeadline = getLiveStatusHeadline('ordered', true);
  assert.equal(cancelledHeadline.en, 'Order Cancelled');
  assert.equal(cancelledHeadline.bn, 'অর্ডার বাতিল');
});

test('evaluateOrderTracking aggregates all tracking information cleanly', () => {
  const order = createMockOrder({
    status: 'shipped',
    rider_name: 'Jahidul Islam',
    rider_phone: '+8801911223344',
  });

  const tracking = evaluateOrderTracking(order);
  assert.equal(tracking.currentStepId, 'out_for_delivery');
  assert.equal(tracking.progressPercentage, 85);
  assert.equal(tracking.isDelivered, false);
  assert.equal(tracking.isCancelled, false);
  assert.equal(tracking.assignedRider?.name, 'Jahidul Islam');
  assert.equal(tracking.assignedRider?.phone, '+8801911223344');
  assert.equal(tracking.steps.length, 5);
});

test('getNextSimulatedStatus provides forward progress through stages', () => {
  assert.equal(getNextSimulatedStatus('confirmed'), 'processing');
  assert.equal(getNextSimulatedStatus('processing'), 'shipped');
  assert.equal(getNextSimulatedStatus('shipped'), 'out_for_delivery');
  assert.equal(getNextSimulatedStatus('out_for_delivery' as any), 'delivered');
  assert.equal(getNextSimulatedStatus('delivered'), null);
});
