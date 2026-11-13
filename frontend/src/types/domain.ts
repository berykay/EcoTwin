// Product domain types named after the URD glossary (section 1.3.1). The API
// shapes are in floor.ts and dashboard.ts (docs/contracts/dashboard-api.md).

export const USER_ROLES = ['operator', 'occupant', 'viewer'] as const
/** URD 2.4: Operator manages the twin, Occupant uses a room, Viewer only reads. */
export type UserRole = (typeof USER_ROLES)[number]

export type RoomKind = 'head' | 'office' | 'classroom'
export type RoomId = string
