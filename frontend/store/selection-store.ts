'use client'

import type { Recommendation } from "@/lib/types"

const STORAGE_KEY = "travel_inspire_selection"

export interface InspireSelectionPayload {
  country: string
  recommendations: Recommendation[]
  createdAt: number
}

let cachedSelection: InspireSelectionPayload | null = null

const isBrowser = typeof window !== "undefined"

export function setInspireSelection(payload: InspireSelectionPayload) {
  cachedSelection = payload

  if (isBrowser) {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(payload))
    } catch (error) {
      console.warn("Failed to persist inspire selection", error)
    }
  }
}

export function getInspireSelection(): InspireSelectionPayload | null {
  if (cachedSelection) {
    return cachedSelection
  }

  if (!isBrowser) {
    return null
  }

  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as InspireSelectionPayload
    cachedSelection = parsed
    return parsed
  } catch (error) {
    console.warn("Failed to read inspire selection", error)
    return null
  }
}

export function clearInspireSelection() {
  cachedSelection = null
  if (isBrowser) {
    sessionStorage.removeItem(STORAGE_KEY)
  }
}

