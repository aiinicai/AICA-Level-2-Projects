import { ThemePreference } from '../types/study';

export type ResolvedTheme = 'light' | 'dark';

export const THEME_STORAGE_KEY = 'shorya_theme_preference_v1';

export const LIGHT_PALETTE = {
  background: '#FAF9F6',
  card: '#FFFFFF',
  secondary: '#F3F1EC',
  pastelIndigo: '#E8EDFF',
  skyBlue: '#DCEBFF',
  peach: '#FFE7D9',
  mintGreen: '#DDF4E9',
  softYellow: '#FFF2C9',
  primaryAccent: '#6278D8',
  text: '#343746',
  secondaryText: '#62667A',
  border: '#E4E2DA',
  grid: '#E6E4DC',
} as const;

export const DARK_PALETTE = {
  background: '#202638',
  card: '#29344B',
  secondary: '#303B52',
  primaryAccent: '#9BB2FF',
  secondaryAccent: '#B7C7FF',
  peachHighlight: '#F6B99E',
  success: '#A9E5C8',
  warning: '#F5D58B',
  text: '#F1F3FA',
  secondaryText: '#B7C0D3',
  border: '#3C4966',
  grid: '#3A4763',
} as const;

export function isValidThemePreference(val: unknown): val is ThemePreference {
  return val === 'light' || val === 'dark' || val === 'system';
}

export function getSystemPreferredTheme(): ResolvedTheme {
  if (typeof window === 'undefined' || !window.matchMedia) {
    return 'light';
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function resolveTheme(preference: ThemePreference): ResolvedTheme {
  if (preference === 'dark') return 'dark';
  if (preference === 'light') return 'light';
  return getSystemPreferredTheme();
}

export function getStoredThemePreference(): ThemePreference {
  if (typeof window === 'undefined') return 'light';
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (isValidThemePreference(saved)) return saved;
  } catch {
    // Ignore storage read errors
  }
  return 'light';
}

export function applyThemeToDocument(preference: ThemePreference): ResolvedTheme {
  const resolved = resolveTheme(preference);
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, preference);
    } catch {
      // Ignore storage write errors
    }
  }
  if (typeof document !== 'undefined') {
    const root = document.documentElement;
    root.classList.toggle('dark', resolved === 'dark');
    root.setAttribute('data-theme', resolved);
    root.setAttribute('data-theme-preference', preference);
    root.style.colorScheme = resolved;

    const themeMeta = document.querySelector('meta[name="theme-color"]');
    if (themeMeta) {
      themeMeta.setAttribute(
        'content',
        resolved === 'dark' ? DARK_PALETTE.background : LIGHT_PALETTE.background
      );
    }
  }
  return resolved;
}

export function getThemeChartColors(resolved: ResolvedTheme) {
  if (resolved === 'dark') {
    return {
      grid: DARK_PALETTE.grid,
      axis: DARK_PALETTE.secondaryText,
      tooltipBg: DARK_PALETTE.card,
      tooltipBorder: DARK_PALETTE.border,
      tooltipText: DARK_PALETTE.text,
      primaryBar: DARK_PALETTE.primaryAccent,
      secondaryBar: DARK_PALETTE.secondaryAccent,
      mutedBar: '#4C5B7C',
      hoursBar: DARK_PALETTE.peachHighlight,
      lineSuccess: DARK_PALETTE.success,
      areaStroke: DARK_PALETTE.primaryAccent,
      areaFill: DARK_PALETTE.primaryAccent,
      ringTrack: DARK_PALETTE.secondary,
      ringSuccess: DARK_PALETTE.success,
      ringAccent: DARK_PALETTE.primaryAccent,
      ringWarning: DARK_PALETTE.warning,
    };
  }
  return {
    grid: LIGHT_PALETTE.grid,
    axis: LIGHT_PALETTE.secondaryText,
    tooltipBg: LIGHT_PALETTE.card,
    tooltipBorder: LIGHT_PALETTE.border,
    tooltipText: LIGHT_PALETTE.text,
    primaryBar: LIGHT_PALETTE.primaryAccent,
    secondaryBar: '#8597E6',
    mutedBar: '#CFD6F5',
    hoursBar: '#E89B74',
    lineSuccess: '#2E8B63',
    areaStroke: LIGHT_PALETTE.primaryAccent,
    areaFill: LIGHT_PALETTE.primaryAccent,
    ringTrack: '#EAE8E0',
    ringSuccess: '#2E8B63',
    ringAccent: LIGHT_PALETTE.primaryAccent,
    ringWarning: '#D99B26',
  };
}
