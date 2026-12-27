/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: '#5B3FE0',
          hover: '#4B2FC9',
          light: '#EEECFF',
          sky: '#19E3FF',
        },
        prism: {
          cyan: '#19E3FF',
          indigo: '#7B5CFF',
          magenta: '#FF4FA3',
          amber: '#FFB020',
          'cyan-deep': '#0088B8',
          'indigo-deep': '#5B3FE0',
          'magenta-deep': '#D11A78',
          'amber-deep': '#D97800',
        },
        accent: {
          DEFAULT: '#D97800',
          light: '#FFF3DA',
          daraz: '#D11A78',
        },
        success: {
          DEFAULT: '#1D8256',
          light: '#E4F5EC',
        },
        danger: {
          DEFAULT: '#D92646',
          light: '#FDE8EC',
        },
        navy: '#060818',
        sky: '#19E3FF',
        ink: '#0B1030',
        muted: '#44558A',
        border: '#CFD6F3',
        page: '#EEF1FB',
        surface: {
          DEFAULT: '#FFFFFF',
          raised: '#F7F8FF',
        }
      },
      boxShadow: {
        'soft': '0 8px 24px rgba(6, 8, 24, 0.08)',
        'card': '0 2px 14px rgba(6, 8, 24, 0.06)',
        'elevated': '0 16px 40px rgba(6, 8, 24, 0.16)',
        'neumorph': '6px 6px 14px rgba(11, 16, 48, 0.07), -6px -6px 14px rgba(255, 255, 255, 0.92)',
        'neumorph-sm': '3px 3px 8px rgba(11, 16, 48, 0.05), -3px -3px 8px rgba(255, 255, 255, 0.85)',
        'neumorph-inset': 'inset 2px 2px 6px rgba(11, 16, 48, 0.07), inset -2px -2px 6px rgba(255, 255, 255, 0.72)',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', '"Noto Sans Bengali"', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      }
    },
  },
  plugins: [],
}
