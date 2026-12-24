/**
 * Pure authentication validation and password strength evaluation logic
 * for NexHaat Sliding Auth UI.
 */

export interface PasswordStrength {
  score: number; // 0 to 4
  label: string;
  labelBn: string;
  color: string;
  widthPercent: number;
}

export const SUPPORTED_SOCIAL_PROVIDERS = ['google', 'facebook'] as const;
export type SupportedSocialProvider = (typeof SUPPORTED_SOCIAL_PROVIDERS)[number];

export interface DemoAccount {
  id: string;
  name: string;
  email: string;
  role: 'customer' | 'seller' | 'admin' | 'rider';
  description: string;
  descriptionBn: string;
}

export const NEXHAAT_DEMO_ACCOUNTS: DemoAccount[] = [
  {
    id: 'demo-enan',
    name: 'Enan (Project Lead)',
    email: 'enan992008microsoft.info@gmail.com',
    role: 'admin',
    description: 'Enan Web administrator account',
    descriptionBn: 'এনান ওয়েব অ্যাডমিনিস্ট্রেটর অ্যাকাউন্ট',
  },
  {
    id: 'demo-customer',
    name: 'Tanvir Rahman',
    email: 'tanvir.rahman@example.com',
    role: 'customer',
    description: 'Regular marketplace verified shopper',
    descriptionBn: 'যাচাইকৃত নিয়মিত ক্রেতা অ্যাকাউন্ট',
  },
  {
    id: 'demo-seller',
    name: 'Dhaka Agro Haat',
    email: 'seller.dhaka@nexhaat.com',
    role: 'seller',
    description: 'Verified organic produce vendor',
    descriptionBn: 'যাচাইকৃত বিক্রেতা অ্যাকাউন্ট',
  },
  {
    id: 'demo-admin',
    name: 'NexHaat Operations',
    email: 'admin@nexhaat.com',
    role: 'admin',
    description: 'Marketplace platform administrator',
    descriptionBn: 'প্ল্যাটফর্ম অ্যাডমিন অ্যাকাউন্ট',
  },
];

/**
 * Validates email format with standard regex
 */
export function validateEmail(email: string): boolean {
  if (!email || typeof email !== 'string') return false;
  const trimmed = email.trim();
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  return emailRegex.test(trimmed);
}

/**
 * Calculates password strength score (0 to 4), percentage, colors, and bilingual labels
 */
export function calculatePasswordStrength(password: string): PasswordStrength {
  if (!password || password.length === 0) {
    return {
      score: 0,
      label: 'Enter password',
      labelBn: 'পাসওয়ার্ড দিন',
      color: '#cbd5e1', // slate-300
      widthPercent: 0,
    };
  }

  let score = 0;
  if (password.length >= 8) score += 1;
  if (password.length >= 10) score += 1;
  if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score += 1;
  if (/[0-9]/.test(password)) score += 1;
  if (/[^A-Za-z0-9]/.test(password)) score += 1;

  // Normalized to max 4
  const normalizedScore = Math.min(4, Math.floor(score * 0.8));

  switch (normalizedScore) {
    case 0:
    case 1:
      return {
        score: 1,
        label: 'Weak',
        labelBn: 'দুর্বল',
        color: '#f43f5e', // rose-500
        widthPercent: 25,
      };
    case 2:
      return {
        score: 2,
        label: 'Medium',
        labelBn: 'মাঝারি',
        color: '#f59e0b', // amber-500
        widthPercent: 55,
      };
    case 3:
      return {
        score: 3,
        label: 'Strong',
        labelBn: 'শক্তিশালী',
        color: '#3b82f6', // blue-500
        widthPercent: 80,
      };
    case 4:
    default:
      return {
        score: 4,
        label: 'Very Strong',
        labelBn: 'খুব শক্তিশালী',
        color: '#10b981', // emerald-500
        widthPercent: 100,
      };
  }
}

/**
 * Validates Login Form input fields
 */
export function validateLoginForm(data: {
  email: string;
  password: string;
}): { valid: boolean; errors: Record<string, string> } {
  const errors: Record<string, string> = {};

  const emailTrimmed = (data.email || '').trim();
  if (!emailTrimmed) {
    errors.email = 'Email address is required.';
  } else if (!validateEmail(emailTrimmed)) {
    errors.email = 'Please enter a valid email address.';
  }

  if (!data.password) {
    errors.password = 'Password is required.';
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
  };
}

/**
 * Validates Sign Up Form input fields
 */
export function validateSignupForm(data: {
  name: string;
  email: string;
  password: string;
  termsAccepted: boolean;
}): { valid: boolean; errors: Record<string, string> } {
  const errors: Record<string, string> = {};

  const nameTrimmed = (data.name || '').trim();
  if (!nameTrimmed) {
    errors.name = 'Full name is required.';
  } else if (nameTrimmed.length < 2) {
    errors.name = 'Name must be at least 2 characters.';
  }

  const emailTrimmed = (data.email || '').trim();
  if (!emailTrimmed) {
    errors.email = 'Email address is required.';
  } else if (!validateEmail(emailTrimmed)) {
    errors.email = 'Please enter a valid email address.';
  }

  if (!data.password) {
    errors.password = 'Password is required.';
  } else if (data.password.length < 8) {
    errors.password = 'Password must be at least 8 characters.';
  }

  if (!data.termsAccepted) {
    errors.terms = 'You must agree to the Terms & Conditions.';
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
  };
}
