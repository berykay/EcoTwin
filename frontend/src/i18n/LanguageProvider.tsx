import { Fragment, useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { language, LanguageContext, storeLanguage, type Language } from '.'

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Language>(language)
  const setLang = useCallback((next: Language) => {
    storeLanguage(next)
    setLangState(next)
  }, [])
  useEffect(() => { document.documentElement.lang = lang }, [lang])
  const value = useMemo(() => ({ lang, setLang }), [lang, setLang])
  return (
    <LanguageContext.Provider value={value}>
      {/* Remount on a change so every t() call renders again. */}
      <Fragment key={lang}>{children}</Fragment>
    </LanguageContext.Provider>
  )
}
