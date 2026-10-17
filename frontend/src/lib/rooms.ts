import type { FloorRoom } from '../config/floor'

export function roomName(room: FloorRoom, short = false) {
  if (room.kind === 'head') return short ? 'Başkan' : 'Bölüm başkanı odası'
  if (room.kind === 'office') return short ? `Ofis ${room.number ?? ''}` : `Öğretim üyesi odası ${room.number ?? ''}`
  return `Derslik ${room.number ?? ''}`
}
