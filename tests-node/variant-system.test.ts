import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  extractDimensions,
  resolveVariant,
  evaluateOptionAvailability,
  getDefaultVariantSelection,
  getStockStatus,
  detectColorHex,
} from '../src/lib/variantResolver.ts';
import { ProductVariant } from '../src/types/index.ts';

const SAMPLE_VARIANTS: ProductVariant[] = [
  {
    id: 'v-earbud-black-std',
    name: 'Matte Space Black / 40h Standard',
    name_bn: 'ম্যাট ব্ল্যাক / ৪০ ঘণ্টা স্ট্যান্ডার্ড',
    color_hex: '#18181b',
    attributes: { Color: 'Matte Space Black', Edition: '40h Standard' },
    attributes_bn: { Color: 'ম্যাট ব্ল্যাক', Edition: '৪০ ঘণ্টা স্ট্যান্ডার্ড' },
    priceModifier: 0,
    stock: 18,
    image: 'https://images.example.com/black-std.jpg',
  },
  {
    id: 'v-earbud-black-pro',
    name: 'Matte Space Black / 56h Pro Max Wireless Qi',
    name_bn: 'ম্যাট ব্ল্যাক / ৫৬ ঘণ্টা প্রো ম্যাক্স ওয়্যারলেস কিউআই',
    color_hex: '#18181b',
    attributes: { Color: 'Matte Space Black', Edition: '56h Pro Max Wireless Qi' },
    attributes_bn: { Color: 'ম্যাট ব্ল্যাক', Edition: '৫৬ ঘণ্টা প্রো ম্যাক্স' },
    priceModifier: 400,
    stock: 3, // LOW STOCK
    image: 'https://images.example.com/black-pro.jpg',
  },
  {
    id: 'v-earbud-white-std',
    name: 'Pearl Gloss White / 40h Standard',
    name_bn: 'পার্ল হোয়াইট / ৪০ ঘণ্টা স্ট্যান্ডার্ড',
    color_hex: '#f8fafc',
    attributes: { Color: 'Pearl Gloss White', Edition: '40h Standard' },
    attributes_bn: { Color: 'পার্ল হোয়াইট', Edition: '৪০ ঘণ্টা স্ট্যান্ডার্ড' },
    priceModifier: 0,
    stock: 14,
    image: 'https://images.example.com/white-std.jpg',
  },
  {
    id: 'v-earbud-white-pro',
    name: 'Pearl Gloss White / 56h Pro Max Wireless Qi',
    name_bn: 'পার্ল হোয়াইট / ৫৬ ঘণ্টা প্রো ম্যাক্স ওয়্যারলেস কিউআই',
    color_hex: '#f8fafc',
    attributes: { Color: 'Pearl Gloss White', Edition: '56h Pro Max Wireless Qi' },
    attributes_bn: { Color: 'পার্ল হোয়াইট', Edition: '৫৬ ঘণ্টা প্রো ম্যাক্স' },
    priceModifier: 400,
    stock: 0, // OUT OF STOCK
    image: 'https://images.example.com/white-pro.jpg',
  },
];

test('Variant Dimension Extraction', async (t) => {
  await t.test('extracts multi-dimensional attributes with correct types', () => {
    const dimensions = extractDimensions(SAMPLE_VARIANTS);
    assert.equal(dimensions.length, 2);
    assert.equal(dimensions[0].name, 'Color');
    assert.equal(dimensions[0].type, 'color');
    assert.equal(dimensions[0].options.length, 2);
    assert.equal(dimensions[0].options[0].color_hex, '#18181b');
    assert.equal(dimensions[0].options[1].color_hex, '#f8fafc');

    assert.equal(dimensions[1].name, 'Edition');
    assert.equal(dimensions[1].options.length, 2);
    assert.equal(dimensions[1].options[0].value, '40h Standard');
    assert.equal(dimensions[1].options[1].value, '56h Pro Max Wireless Qi');
  });

  await t.test('detects color hex codes accurately with fallback', () => {
    assert.equal(detectColorHex('Royal Indigo Blue'), '#1e3a8a');
    assert.equal(detectColorHex('Festive Crimson Red'), '#b91c1c');
    assert.equal(detectColorHex('Custom Unknown Hue', '#abcdef'), '#abcdef');
  });
});

test('Valid Variant Selection & Resolution', async (t) => {
  await t.test('resolves full multi-dimensional combination', () => {
    const variant = resolveVariant(SAMPLE_VARIANTS, {
      Color: 'Matte Space Black',
      Edition: '56h Pro Max Wireless Qi',
    });
    assert.ok(variant);
    assert.equal(variant?.id, 'v-earbud-black-pro');
    assert.equal(variant?.stock, 3);
    assert.equal(variant?.priceModifier, 400);
    assert.equal(variant?.image, 'https://images.example.com/black-pro.jpg');
  });

  await t.test('getDefaultVariantSelection picks first in-stock variant', () => {
    const def = getDefaultVariantSelection(SAMPLE_VARIANTS);
    assert.ok(def.selectedVariant);
    assert.equal(def.selectedVariant?.id, 'v-earbud-black-std');
    assert.equal(def.selectedAttributes.Color, 'Matte Space Black');
    assert.equal(def.selectedAttributes.Edition, '40h Standard');
  });
});

test('Invalid & Unavailable Variant Combinations', async (t) => {
  await t.test('returns undefined for non-existent combinations', () => {
    const variant = resolveVariant(SAMPLE_VARIANTS, {
      Color: 'NonExistentColor',
      Edition: '40h Standard',
    });
    assert.equal(variant, undefined);
  });

  await t.test('evaluateOptionAvailability flags unavailable options', () => {
    const status = evaluateOptionAvailability(
      SAMPLE_VARIANTS,
      { Color: 'Matte Space Black' },
      'Edition',
      'Ultra Non-Existent Edition'
    );
    assert.equal(status.exists, false);
    assert.equal(status.inStock, false);
    assert.equal(status.stock, 0);
  });
});

test('Out-of-Stock Combination Detection', async () => {
  const status = evaluateOptionAvailability(
    SAMPLE_VARIANTS,
    { Color: 'Pearl Gloss White' },
    'Edition',
    '56h Pro Max Wireless Qi'
  );
  assert.equal(status.exists, true);
  assert.equal(status.inStock, false);
  assert.equal(status.stock, 0);

  const whitePro = resolveVariant(SAMPLE_VARIANTS, {
    Color: 'Pearl Gloss White',
    Edition: '56h Pro Max Wireless Qi',
  });
  assert.ok(whitePro);
  const stockInfo = getStockStatus(whitePro, 35);
  assert.equal(stockInfo.isOutOfStock, true);
  assert.equal(stockInfo.isLowStock, false);
  assert.equal(stockInfo.stockCount, 0);
  assert.equal(stockInfo.label, 'Out of Stock');
  assert.equal(stockInfo.label_bn, 'স্টক শেষ');
});

test('Accurate Low-Stock Calculation (Supported by actual inventory)', async () => {
  // Stock = 3: Low stock warning must trigger
  const blackPro = resolveVariant(SAMPLE_VARIANTS, {
    Color: 'Matte Space Black',
    Edition: '56h Pro Max Wireless Qi',
  });
  const lowStockInfo = getStockStatus(blackPro, 35);
  assert.equal(lowStockInfo.isLowStock, true);
  assert.equal(lowStockInfo.isOutOfStock, false);
  assert.equal(lowStockInfo.stockCount, 3);
  assert.equal(lowStockInfo.label, 'Only 3 left in stock - order soon!');
  assert.equal(lowStockInfo.label_bn, 'মাত্র ৩টি স্টকে বাকি আছে - দ্রুত অর্ডার করুন!');

  // Stock = 18: Normal In Stock
  const blackStd = resolveVariant(SAMPLE_VARIANTS, {
    Color: 'Matte Space Black',
    Edition: '40h Standard',
  });
  const normalStockInfo = getStockStatus(blackStd, 35);
  assert.equal(normalStockInfo.isLowStock, false);
  assert.equal(normalStockInfo.isOutOfStock, false);
  assert.equal(normalStockInfo.stockCount, 18);
  assert.equal(normalStockInfo.label, 'In Stock');
});

test('Variant-Specific Pricing Calculation', async () => {
  const baseDiscountPrice = 1990;
  const blackPro = resolveVariant(SAMPLE_VARIANTS, {
    Color: 'Matte Space Black',
    Edition: '56h Pro Max Wireless Qi',
  });
  const expectedProPrice = baseDiscountPrice + (blackPro?.priceModifier || 0);
  assert.equal(expectedProPrice, 2390);

  const blackStd = resolveVariant(SAMPLE_VARIANTS, {
    Color: 'Matte Space Black',
    Edition: '40h Standard',
  });
  const expectedStdPrice = baseDiscountPrice + (blackStd?.priceModifier || 0);
  assert.equal(expectedStdPrice, 1990);
});

test('Cart Persistence of Variant Identity', async () => {
  interface MockCartLine {
    key: string;
    productId: number;
    variantId?: string;
    quantity: number;
    price: number;
    image: string;
  }

  const mockCart: MockCartLine[] = [];
  const addCart = (prodId: number, variant: ProductVariant, qty: number) => {
    const key = `${prodId}-${variant.id}`;
    const idx = mockCart.findIndex((i) => i.key === key);
    if (idx > -1) {
      mockCart[idx].quantity += qty;
    } else {
      mockCart.push({
        key,
        productId: prodId,
        variantId: variant.id,
        quantity: qty,
        price: 1990 + variant.priceModifier,
        image: variant.image || '',
      });
    }
  };

  const blackVariant = SAMPLE_VARIANTS[0];
  const whiteVariant = SAMPLE_VARIANTS[2];

  addCart(107, blackVariant, 1);
  addCart(107, whiteVariant, 2);

  assert.equal(mockCart.length, 2);
  assert.equal(mockCart[0].key, '107-v-earbud-black-std');
  assert.equal(mockCart[0].quantity, 1);
  assert.equal(mockCart[0].image, 'https://images.example.com/black-std.jpg');

  assert.equal(mockCart[1].key, '107-v-earbud-white-std');
  assert.equal(mockCart[1].quantity, 2);
  assert.equal(mockCart[1].image, 'https://images.example.com/white-std.jpg');
});
