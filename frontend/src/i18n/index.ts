import { createContext, useContext } from 'react'
import { readSetting, writeSetting } from '../lib/storage'
import { en } from './en'
import { tr } from './tr'

// Turkish is the default; English is one click away (UR-CN-08). The language
// is module state so helpers outside components (room names, number formats)
// can translate too; LanguageProvider remounts its subtree on a change.

export type Language = 'tr' | 'en'
export type TextKey = keyof typeof tr

const TEXTS: Record<Language, Record<TextKey, string>> = { tr, en }
let current: Language = readSetting('lang') === 'en' ? 'en' : 'tr'

export function language() {
  return current
}

export function storeLanguage(next: Language) {
  current = next
  writeSetting('lang', next)
}

/** The text for key in the current language; {name} placeholders are filled from vars. */
export function t(key: TextKey, vars?: Record<string, string | number>) {
  const text = TEXTS[current][key]
  return vars ? text.replace(/\{(\w+)\}/g, (match, name: string) => (name in vars ? String(vars[name]) : match)) : text
}

export type LanguageState = { lang: Language; setLang: (lang: Language) => void }
export const LanguageContext = createContext<LanguageState | null>(null)

export function useLanguage() {
  const value = useContext(LanguageContext)
  if (!value) throw new Error('useLanguage must be used inside LanguageProvider')
  return value
}
