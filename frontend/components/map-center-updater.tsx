"use client"

import { useEffect } from "react"
import { useMap } from "react-leaflet"

interface MapCenterUpdaterProps {
  center: [number, number]
  zoom: number
}

export default function MapCenterUpdater({ center, zoom }: MapCenterUpdaterProps) {
  const map = useMap()
  
  useEffect(() => {
    map.setView(center, zoom, { animate: true })
  }, [map, center, zoom])
  
  return null
}


