import { useTheme } from '../app/theme'
import { t } from '../i18n'

export function ThemeToggle() {
  const { theme, toggle } = useTheme()
  const dark = theme === 'dark'
  return (
    <button type="button" className="theme-toggle" onClick={toggle} aria-pressed={dark}
      aria-label={t('theme.aria')} title={t(dark ? 'theme.toLight' : 'theme.toDark')}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        {dark ? (
          <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z" />
        ) : (
          <>
            <circle cx="12" cy="12" r="4.2" />
            <path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M5.3 18.7l1.6-1.6M17.1 6.9l1.6-1.6" />
          </>
        )}
      </svg>
      <span className="theme-label">{t(dark ? 'theme.dark' : 'theme.light')}</span>
    </button>
  )
}
