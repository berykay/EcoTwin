import { findRoom, type FloorRoom } from '../config/floor'
import { t } from '../i18n'

export function roomName(room: FloorRoom, short = false) {
  if (room.kind === 'head') return t(short ? 'room.headShort' : 'room.head')
  const n = room.number ?? ''
  if (room.kind === 'office') return t(short ? 'room.officeShort' : 'room.office', { n })
  return t('room.classroom', { n })
}

/** Name of a room id from the API; unknown ids are shown as they are. */
export function roomNameById(roomId: string | null, short = false) {
  if (roomId === null) return t('alert.floor')
  const room = findRoom(roomId)
  return room ? roomName(room, short) : roomId
}
