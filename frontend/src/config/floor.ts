import type { RoomId, RoomKind } from '../types/domain'

// Assumed layout of the controlled part of the floor (URD 2.6.1 and Figure 1):
// one department head office, six faculty offices and two classrooms along one
// corridor. Sizes are assumptions in metres; change them here when the real
// layout is known. x grows east, y grows south; (0, 0) is the north-west corner.

export type FloorRoom = {
  id: RoomId
  kind: RoomKind
  /** Faculty office or classroom number; unused for the head office. */
  number?: number
  x: number
  y: number
  width: number
  depth: number
  /** Set only for rooms that already receive live data from the demo API. */
  demoRoomId?: 'demo-room'
}

export type FloorArea = { x: number; y: number; width: number; depth: number }

const OFFICE_WIDTH = 4
const NORTH_DEPTH = 5
const CORRIDOR_DEPTH = 2.5
const SOUTH_Y = NORTH_DEPTH + CORRIDOR_DEPTH

const ROOMS: FloorRoom[] = [
  { id: 'head-office', kind: 'head', x: 0, y: 0, width: 6, depth: NORTH_DEPTH },
  ...Array.from({ length: 6 }, (_, index): FloorRoom => ({
    id: `office-${index + 1}`,
    kind: 'office',
    number: index + 1,
    x: 6 + index * OFFICE_WIDTH,
    y: 0,
    width: OFFICE_WIDTH,
    depth: NORTH_DEPTH,
  })),
  // Classroom 1 is the 10 m x 8 m room the demo simulator models.
  { id: 'classroom-1', kind: 'classroom', number: 1, x: 0, y: SOUTH_Y, width: 10, depth: 8, demoRoomId: 'demo-room' },
  { id: 'classroom-2', kind: 'classroom', number: 2, x: 10, y: SOUTH_Y, width: 10, depth: 8 },
]

const CORRIDOR: FloorArea = { x: 0, y: NORTH_DEPTH, width: 30, depth: CORRIDOR_DEPTH }
const OUT_OF_SCOPE: FloorArea[] = [{ x: 20, y: SOUTH_Y, width: 10, depth: 8 }]

export const FLOOR = { width: 30, depth: SOUTH_Y + 8, corridor: CORRIDOR, outOfScope: OUT_OF_SCOPE, rooms: ROOMS }

export function findRoom(id: RoomId) {
  return FLOOR.rooms.find((room) => room.id === id)
}
