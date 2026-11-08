import { ProductVariant } from '../types';

export interface DimensionOption {
  value: string;
  value_bn?: string;
  color_hex?: string;
}

export interface VariantDimension {
  name: string;
  name_bn?: string;
  type: 'color' | 'size' | 'storage' | 'pack_size' | 'option';
  options: DimensionOption[];
}

export const STANDARD_COLOR_MAP: Record<string, string> = {
  black: '#18181b',
  'space black': '#1e293b',
  'matte space black': '#18181b',
  white: '#ffffff',
  'pearl gloss white': '#f8fafc',
  blue: '#2563eb',
  'royal indigo blue': '#1e3a8a',
  navy: '#0f172a',
  red: '#dc2626',
  'festive crimson red': '#b91c1c',
  green: '#16a34a',
  'emerald green': '#047857',
  gold: '#eab308',
  silver: '#94a3b8',
  grey: '#64748b',
  gray: '#64748b',
  yellow: '#facc15',
  orange: '#ea580c',
  purple: '#9333ea',
  pink: '#ec4899',
};

export function detectColorHex(name: string, explicitHex?: string): string {
  if (explicitHex && explicitHex.trim().length > 0) return explicitHex;
  const lower = name.toLowerCase().trim();
  const sortedKeys = Object.keys(STANDARD_COLOR_MAP).sort((a, b) => b.length - a.length);
  for (const key of sortedKeys) {
    if (lower.includes(key)) return STANDARD_COLOR_MAP[key];
  }
  return '#94a3b8'; // neutral fallback
}

export function detectDimensionType(
  dimensionName: string
): 'color' | 'size' | 'storage' | 'pack_size' | 'option' {
  const lower = dimensionName.toLowerCase().trim();
  if (lower.includes('color') || lower.includes('colour') || lower === 'রং') {
    return 'color';
  }
  if (lower.includes('size') || lower === 'সাইজ') {
    return 'size';
  }
  if (
    lower.includes('storage') ||
    lower.includes('capacity') ||
    lower.includes('memory') ||
    lower === 'স্টোরেজ'
  ) {
    return 'storage';
  }
  if (
    lower.includes('pack') ||
    lower.includes('weight') ||
    lower.includes('crate') ||
    lower.includes('cut') ||
    lower.includes('পরিমাণ') ||
    lower.includes('ওজন')
  ) {
    return 'pack_size';
  }
  return 'option';
}

/**
 * Extracts distinct variant dimensions and available options across a product's variants.
 */
export function extractDimensions(variants?: ProductVariant[]): VariantDimension[] {
  if (!variants || variants.length === 0) return [];

  // Check if variants use multi-dimensional attributes map
  const hasAttributes = variants.some((v) => v.attributes && Object.keys(v.attributes).length > 0);

  if (hasAttributes) {
    const dimensionOrder: string[] = [];
    const dimensionOptionsMap = new Map<string, Map<string, DimensionOption>>();

    variants.forEach((v) => {
      if (!v.attributes) return;
      Object.entries(v.attributes).forEach(([dimName, val]) => {
        if (!dimensionOptionsMap.has(dimName)) {
          dimensionOrder.push(dimName);
          dimensionOptionsMap.set(dimName, new Map());
        }
        const optionsMap = dimensionOptionsMap.get(dimName)!;
        if (!optionsMap.has(val)) {
          const type = detectDimensionType(dimName);
          const colorHex = type === 'color' ? detectColorHex(val, v.color_hex) : undefined;
          const valBn = v.attributes_bn?.[dimName] || v.name_bn;
          optionsMap.set(val, {
            value: val,
            value_bn: valBn,
            color_hex: colorHex,
          });
        }
      });
    });

    return dimensionOrder.map((name) => {
      const type = detectDimensionType(name);
      const options = Array.from(dimensionOptionsMap.get(name)!.values());
      return {
        name,
        name_bn: getDimensionNameBn(name),
        type,
        options,
      };
    });
  }

  // Fallback for single-dimension variants (name / name_bn)
  const isColor = variants.some((v) => v.color_hex || detectDimensionType(v.name) === 'color');
  const type: VariantDimension['type'] = isColor ? 'color' : 'option';

  return [
    {
      name: isColor ? 'Color' : 'Option',
      name_bn: isColor ? 'রং' : 'অপশন',
      type,
      options: variants.map((v) => ({
        value: v.name,
        value_bn: v.name_bn || v.name,
        color_hex: v.color_hex || (isColor ? detectColorHex(v.name) : undefined),
      })),
    },
  ];
}

function getDimensionNameBn(name: string): string {
  const lower = name.toLowerCase().trim();
  if (lower.includes('color') || lower.includes('colour')) return 'রং';
  if (lower.includes('size')) return 'সাইজ';
  if (lower.includes('storage') || lower.includes('capacity')) return 'স্টোরেজ / ধারণক্ষমতা';
  if (lower.includes('pack') || lower.includes('weight')) return 'প্যাক বা ওজন';
  if (lower.includes('cut')) return 'কাট প্রকার';
  if (lower.includes('edition') || lower.includes('style')) return 'সংস্করণ / ধরন';
  return name;
}

/**
 * Resolves the exact variant given a set of selected attributes.
 */
export function resolveVariant(
  variants?: ProductVariant[],
  selectedAttributes?: Record<string, string>
): ProductVariant | undefined {
  if (!variants || variants.length === 0) return undefined;
  if (!selectedAttributes || Object.keys(selectedAttributes).length === 0) {
    return variants[0];
  }

  // If variants have multi-dimensional attributes
  const withAttributes = variants.filter((v) => v.attributes && Object.keys(v.attributes).length > 0);
  if (withAttributes.length > 0) {
    return withAttributes.find((v) => {
      const attrs = v.attributes!;
      const selectedKeys = Object.keys(selectedAttributes);
      return selectedKeys.every((key) => attrs[key] === selectedAttributes[key]);
    });
  }

  // Single-dimension fallback
  const firstSelectedValue = Object.values(selectedAttributes)[0];
  return (
    variants.find((v) => v.name === firstSelectedValue || v.name_bn === firstSelectedValue) ||
    variants[0]
  );
}

/**
 * Checks whether selecting an option within a dimension creates a valid, in-stock combination
 * relative to the other currently selected dimensions.
 */
export function evaluateOptionAvailability(
  variants: ProductVariant[],
  currentSelection: Record<string, string>,
  dimensionName: string,
  optionValue: string
): { exists: boolean; inStock: boolean; stock: number; matchedVariant?: ProductVariant } {
  if (!variants || variants.length === 0) {
    return { exists: false, inStock: false, stock: 0 };
  }

  const hypotheticalSelection: Record<string, string> = {
    ...currentSelection,
    [dimensionName]: optionValue,
  };

  const hasMultiDim = variants.some((v) => v.attributes && Object.keys(v.attributes).length > 0);

  if (!hasMultiDim) {
    const single = variants.find(
      (v) => v.name === optionValue || v.name_bn === optionValue
    );
    if (!single) return { exists: false, inStock: false, stock: 0 };
    return {
      exists: true,
      inStock: single.stock > 0,
      stock: single.stock,
      matchedVariant: single,
    };
  }

  // Find variants matching the hypothetical dimension option
  const matchingVariants = variants.filter((v) => {
    if (!v.attributes) return false;
    // Check if it matches this specific option
    if (v.attributes[dimensionName] !== optionValue) return false;

    // Also check compatibility with all other ALREADY selected dimensions
    for (const [key, selectedVal] of Object.entries(hypotheticalSelection)) {
      if (key !== dimensionName && v.attributes[key] && v.attributes[key] !== selectedVal) {
        return false;
      }
    }
    return true;
  });

  if (matchingVariants.length === 0) {
    // Check if the option exists at all in isolation
    const existsAtAll = variants.some(
      (v) => v.attributes && v.attributes[dimensionName] === optionValue
    );
    return { exists: existsAtAll, inStock: false, stock: 0 };
  }

  const exactMatch = matchingVariants.find((v) => {
    const keys = Object.keys(v.attributes || {});
    return keys.every((k) => hypotheticalSelection[k] === v.attributes![k]);
  });

  const targetVariant = exactMatch || matchingVariants[0];
  const maxStock = Math.max(...matchingVariants.map((v) => v.stock));

  return {
    exists: true,
    inStock: maxStock > 0,
    stock: targetVariant.stock,
    matchedVariant: targetVariant,
  };
}

/**
 * Gets the default selected attributes map, picking the first in-stock variant if available.
 */
export function getDefaultVariantSelection(
  variants?: ProductVariant[]
): { selectedVariant?: ProductVariant; selectedAttributes: Record<string, string> } {
  if (!variants || variants.length === 0) {
    return { selectedVariant: undefined, selectedAttributes: {} };
  }

  const inStockVariant = variants.find((v) => v.stock > 0) || variants[0];
  if (inStockVariant.attributes && Object.keys(inStockVariant.attributes).length > 0) {
    return {
      selectedVariant: inStockVariant,
      selectedAttributes: { ...inStockVariant.attributes },
    };
  }

  return {
    selectedVariant: inStockVariant,
    selectedAttributes: { Option: inStockVariant.name },
  };
}

/**
 * Calculates stock status and urgency messaging according to enterprise Amazon/Daraz patterns.
 */
export function getStockStatus(
  variant?: ProductVariant,
  productStock: number = 0
): {
  isOutOfStock: boolean;
  isLowStock: boolean;
  stockCount: number;
  label: string;
  label_bn: string;
} {
  const stockCount = variant !== undefined ? variant.stock : productStock;

  if (stockCount <= 0) {
    return {
      isOutOfStock: true,
      isLowStock: false,
      stockCount: 0,
      label: 'Out of Stock',
      label_bn: 'স্টক শেষ',
    };
  }

function toBengaliDigits(num: number): string {
  const bnDigits = ['০', '১', '২', '৩', '৪', '৫', '৬', '৭', '৮', '৯'];
  return String(num).replace(/[0-9]/g, (d) => bnDigits[Number(d)]);
}

  if (stockCount <= 5) {
    return {
      isOutOfStock: false,
      isLowStock: true,
      stockCount,
      label: `Only ${stockCount} left in stock - order soon!`,
      label_bn: `মাত্র ${toBengaliDigits(stockCount)}টি স্টকে বাকি আছে - দ্রুত অর্ডার করুন!`,
    };
  }

  return {
    isOutOfStock: false,
    isLowStock: false,
    stockCount,
    label: 'In Stock',
    label_bn: 'স্টকে আছে',
  };
}
