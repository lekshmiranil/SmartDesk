import { createContext, useContext } from 'react'
import type { User } from '../types'

// Prototype "auth": the header switcher picks who is acting. The backend records this user as
// the actor on every change (audit log). Real login / RBAC enforcement is a documented next step.
export interface UserCtx {
  user: User
  users: User[]
}

export const UserContext = createContext<UserCtx | null>(null)

export function useCurrentUser(): UserCtx {
  const ctx = useContext(UserContext)
  if (!ctx) throw new Error('UserContext missing')
  return ctx
}
