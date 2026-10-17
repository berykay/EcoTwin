// Per-browser UI preferences only (theme, previewed role). Storage can be
// unavailable (private mode, blocked site data), so every access is guarded.
const PREFIX = 'ecotwin.'

export function readSetting(name: string) {
  try {
    return window.localStorage.getItem(PREFIX + name)
  } catch {
    return null
  }
}

export function writeSetting(name: string, value: string) {
  try {
    window.localStorage.setItem(PREFIX + name, value)
  } catch {
    // The preference simply is not remembered.
  }
}
