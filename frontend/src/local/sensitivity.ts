import { useSyncExternalStore } from 'react'
import type { Mode } from './pairedCore'

export const modes:Mode[]=['balanced','strict','conservative']
export const modeName = {strict:'Aggressive (higher false alerts)',balanced:'Balanced',conservative:'Conservative'}
const key='spyglass.sensitivity.v1'
let current:Mode='balanced'
try{
  const stored=localStorage.getItem(key) as Mode
  if(modes.includes(stored)) current=stored
}catch{/* use session default */}
const listeners = new Set<()=>void>()
const subscribe=(f:()=>void)=>{ listeners.add(f);return ()=>{listeners.delete(f)} }
export const sensitivity=()=>current
export function setSensitivity(value:Mode){
  current=value
  try{localStorage.setItem(key,value)}catch{/* session only */}
  listeners.forEach(f=>f())
}
export const useSensitivity=()=>useSyncExternalStore(subscribe,sensitivity)
