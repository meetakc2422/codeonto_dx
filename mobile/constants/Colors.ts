import { Platform } from 'react-native';

export const Colors = {
  primary: '#8B5CF6',
  zomato: '#E23744',
  swiggy: '#FC8019',
  success: '#10B981',
  warning: '#F59E0B',
  danger: '#EF4444',
  info: '#3B82F6',

  dark: {
    text: '#FFFFFF',
    textSecondary: '#94A3B8',
    textMuted: '#64748B',
    background: '#0B0F17',
    surface: '#121824',
    card: '#182030',
    cardBorder: 'rgba(255, 255, 255, 0.08)',
    tint: '#A78BFA',
    tabIconDefault: '#64748B',
    tabIconSelected: '#A78BFA',
  },
  light: {
    text: '#0F172A',
    textSecondary: '#475569',
    textMuted: '#94A3B8',
    background: '#F8FAFC',
    surface: '#FFFFFF',
    card: '#FFFFFF',
    cardBorder: '#E2E8F0',
    tint: '#7C3AED',
    tabIconDefault: '#94A3B8',
    tabIconSelected: '#7C3AED',
  },
};

export default Colors;

/** The phone app's look, in the website's colours: navy page, white cards, pastel insight cards, the dashboard blue for whatever is active. */
export const Theme = {
  page: '#0B1229',
  paper: '#FFFFFF',
  ink: '#0B0B0F',
  inkMuted: '#6B7280',
  line: '#E5E7EB',
  white: '#FFFFFF',
  whiteMuted: '#9CA3AF',
  chip: '#1C2438',
  accent: '#D9480F',
  accentSoft: '#FBE3D6',
  mint: '#DDFBE8', mintLine: '#22A55A',
  cream: '#FEF3D3', creamLine: '#F59E0B',
  sky: '#CFE3FF', skyLine: '#3B82F6',
  rose: '#FADADD', roseLine: '#E5484D',
  good: '#16A34A', warn: '#D97706', bad: '#DC2626',
  goodSoft: '#D7F7E3', warnSoft: '#FDEBC8', badSoft: '#F9D4D4',
};

/** The light look used by the rebuilt screens (Insights, Reviews): off-white page, white tiles, the dashboard blue as the one accent. */
export const Light = {
  page: '#F3F5F9', tile: '#FFFFFF', tile2: '#EEF1F6', line: 'rgba(11,18,41,0.08)', track: 'rgba(11,18,41,0.08)',
  ink: '#0B1229', muted: '#6B7280', accent: '#408FCA', good: '#16A34A', warn: '#D97706', bad: '#DC2626',
};

/** Browsers draw a square focus box inside rounded text fields; this switches it off on the web preview (no effect on phones). */
export const noOutline: any = Platform.OS === 'web' ? { outlineStyle: 'none', outlineWidth: 0 } : {};
