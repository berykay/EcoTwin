import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useRole, type SessionInfo } from '../app/contexts'
import { FLOOR } from '../config/floor'
import { t } from '../i18n'
import { roomName } from '../lib/rooms'
import { ApiError } from '../lib/api'
import { createSession, isMissingEndpoint } from '../services/dashboardApi'
import type { UserRole } from '../types/domain'

// Sign-in in the look of the prototype: first who you are, then the room and
// the password. The password goes to POST /api/session and is checked there
// (UR-CN-05); the page holds no passwords. Against a backend without that
// endpoint (404/405/501) the chosen role is only a preview and is marked as such.

type Choice = 'operator' | 'office' | 'classroom' | 'viewer'

const OFFICES = FLOOR.rooms.filter((room) => room.kind !== 'classroom')
const CLASSROOMS = FLOOR.rooms.filter((room) => room.kind === 'classroom')

const CHOICES: Array<{ choice: Choice; title: () => string; text: () => string }> = [
  { choice: 'operator', title: () => t('role.operator'), text: () => t('signin.operatorDesc') },
  { choice: 'office', title: () => t('signin.office'), text: () => t('signin.officeDesc') },
  { choice: 'classroom', title: () => t('signin.classroom'), text: () => t('signin.classroomDesc') },
  { choice: 'viewer', title: () => t('role.viewer'), text: () => t('signin.viewerDesc') },
]

export function SignInDialog({ onNotice }: { onNotice: (text: string) => void }) {
  const { setSession, setSignInOpen } = useRole()
  const [choice, setChoice] = useState<Choice | null>(null)
  const [roomId, setRoomId] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    dialogRef.current?.querySelector<HTMLElement>('button, input, select')?.focus()
  }, [choice])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setSignInOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setSignInOpen])

  const finish = (session: SessionInfo, notice: string) => {
    setSession(session)
    setSignInOpen(false)
    onNotice(notice)
  }

  const roleLabel = (role: UserRole, room: string | null) => {
    if (role === 'operator') return t('role.operator')
    if (role === 'viewer') return t('role.viewer')
    const found = FLOOR.rooms.find((item) => item.id === room)
    return t('role.occupant', { room: found ? roomName(found) : room ?? '' })
  }

  const signIn = async (role: UserRole, username: string, room: string | null, secret: string) => {
    setBusy(true)
    setError(null)
    try {
      const answer = await createSession(username, secret)
      finish({ role: answer.role, roomId: answer.room_id, token: answer.token, expiresAt: answer.expires_at },
        t('signin.ok', { role: roleLabel(answer.role, answer.room_id) }))
    } catch (failure) {
      const status = failure instanceof ApiError ? failure.status : null
      if (role === 'viewer') {
        // Viewing needs no password; without a token the viewer simply reads.
        finish({ role, roomId: null, token: null, expiresAt: null }, t('signin.ok', { role: roleLabel(role, null) }))
      } else if (status !== null && isMissingEndpoint(status)) {
        finish({ role, roomId: room, token: null, expiresAt: null }, t('signin.unavailable'))
      } else if (status === 401 || status === 403) {
        setError(t('signin.wrong'))
      } else {
        setError(t('signin.failed'))
      }
    } finally {
      setBusy(false)
    }
  }

  const pick = (next: Choice) => {
    if (next === 'viewer') {
      void signIn('viewer', 'viewer', null, '')
      return
    }
    setChoice(next)
    setRoomId(next === 'office' ? OFFICES[0].id : next === 'classroom' ? CLASSROOMS[0].id : '')
    setPassword('')
    setError(null)
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (choice === 'operator') void signIn('operator', 'operator', null, password)
    else void signIn('occupant', roomId, roomId, password)
  }

  const rooms = choice === 'office' ? OFFICES : CLASSROOMS
  return (
    <div className="si-back" onMouseDown={(event) => { if (event.target === event.currentTarget) setSignInOpen(false) }}>
      <div ref={dialogRef} className="si" role="dialog" aria-modal="true" aria-labelledby="si-title">
        <h2 id="si-title">{t('signin.title')}</h2>
        {choice === null ? (
          <>
            <p className="muted">{t('signin.choose')}</p>
            <p className="si-hint">{t('signin.demo')}</p>
            <div className="si-options">
              {CHOICES.map((item) => (
                <button key={item.choice} type="button" className="si-option" onClick={() => pick(item.choice)} disabled={busy}>
                  <b>{item.title()}</b>
                  <span>{item.text()}</span>
                </button>
              ))}
            </div>
            <div className="si-row">
              <span />
              <button type="button" className="btn" onClick={() => setSignInOpen(false)}>{t('signin.cancel')}</button>
            </div>
          </>
        ) : (
          <form onSubmit={submit}>
            <p className="muted">{CHOICES.find((item) => item.choice === choice)?.title()}</p>
            {choice !== 'operator' && (
              <label className="field">
                <span>{t('signin.room')}</span>
                <select value={roomId} onChange={(event) => setRoomId(event.target.value)}>
                  {rooms.map((room) => <option key={room.id} value={room.id}>{roomName(room)}</option>)}
                </select>
              </label>
            )}
            <label className="field">
              <span>{t('signin.password')}</span>
              <input type="password" autoComplete="current-password" value={password}
                onChange={(event) => setPassword(event.target.value)} required />
            </label>
            <p className="si-hint">{t('signin.note')}</p>
            {error && <p className="form-error" role="alert">{error}</p>}
            <div className="si-row">
              <button type="button" className="btn" onClick={() => setChoice(null)}>{t('signin.back')}</button>
              <button type="submit" className="btn primary" disabled={busy}>{t('signin.submit')}</button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
