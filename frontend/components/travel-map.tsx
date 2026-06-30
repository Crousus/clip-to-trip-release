"use client"

import { useState, useEffect, useRef, useMemo, useCallback, memo } from "react"
import dynamic from "next/dynamic"
import { Loader2 } from "lucide-react"
import type { Recommendation } from "@/lib/types"
import { loadFullRecommendation } from "@/lib/data"
import MapLegend from "./map-legend"

// Import marker cluster CSS
import "leaflet.markercluster/dist/MarkerCluster.css"
import "leaflet.markercluster/dist/MarkerCluster.Default.css"

// Dynamically import Leaflet components to avoid SSR issues
const MapContainer = dynamic(() => import("react-leaflet").then((mod) => mod.MapContainer), { ssr: false })
const TileLayer = dynamic(() => import("react-leaflet").then((mod) => mod.TileLayer), { ssr: false })
const Marker = dynamic(() => import("react-leaflet").then((mod) => mod.Marker), { ssr: false })
const Popup = dynamic(() => import("react-leaflet").then((mod) => mod.Popup), { ssr: false })
const MapCenterUpdater = dynamic(() => import("./map-center-updater"), { ssr: false })
const MarkerClusterGroup = dynamic(() => import("react-leaflet-markercluster"), { ssr: false })

interface TravelMapProps {
  recommendations: Recommendation[]
  selectedLocation: Recommendation | null
  onSelectLocation: (location: Recommendation) => void
  onViewportChange?: (bounds: { north: number; south: number; east: number; west: number }) => void
  center?: [number, number]
  zoom?: number
  selectedCategories?: Set<string>
  onCategoryToggle?: (category: string) => void
  showSavedOnly?: boolean
  onShowSavedToggle?: () => void
}

const CATEGORY_COLORS: Record<string, string> = {
  Cafe: "#f59e0b",
  Nature: "#10b981",
  "Cultural Experience": "#8b5cf6",
  Food: "#ef4444",
  Nightlife: "#6366f1",
  Entertainment: "#ec4899",
  Shopping: "#06b6d4",
}

// Default center coordinates (Korea)
const DEFAULT_CENTER: [number, number] = [36.0, 128.0]
const DEFAULT_ZOOM = 7


// Create canvas-based icon for better performance
function createCanvasIcon(L: any, categoryColor: string, size: number, isSelected: boolean): any {
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d')
  if (!ctx) return null

  // Increase padding for shadow and outer glow
  const padding = 12
  canvas.width = size + padding * 2
  canvas.height = size + padding * 2

  const centerX = canvas.width / 2
  const centerY = canvas.height / 2
  const radius = size / 2

  // Draw shadow (more visible)
  ctx.beginPath()
  ctx.arc(centerX, centerY + 3, radius + 2, 0, Math.PI * 2)
  ctx.fillStyle = 'rgba(0, 0, 0, 0.35)'
  ctx.fill()

  // Draw outer glow ring for better visibility
  ctx.beginPath()
  ctx.arc(centerX, centerY, radius + 3, 0, Math.PI * 2)
  ctx.fillStyle = 'rgba(255, 255, 255, 0.6)'
  ctx.fill()

  // Draw outer ring for selected state
  if (isSelected) {
    ctx.beginPath()
    ctx.arc(centerX, centerY, radius + 6, 0, Math.PI * 2)
    ctx.fillStyle = `${categoryColor}50`
    ctx.fill()
  }

  // Draw white border for contrast
  ctx.beginPath()
  ctx.arc(centerX, centerY, radius + 1, 0, Math.PI * 2)
  ctx.strokeStyle = '#ffffff'
  ctx.lineWidth = 3
  ctx.stroke()

  // Draw main border
  ctx.beginPath()
  ctx.arc(centerX, centerY, radius, 0, Math.PI * 2)
  ctx.strokeStyle = isSelected ? '#000000' : categoryColor
  ctx.lineWidth = isSelected ? 4 : 3
  ctx.stroke()

  // Draw fill
  ctx.beginPath()
  ctx.arc(centerX, centerY, radius - (isSelected ? 4 : 3), 0, Math.PI * 2)
  ctx.fillStyle = categoryColor
  ctx.fill()

  return L.icon({
    iconUrl: canvas.toDataURL(),
    iconSize: [size + padding * 2, size + padding * 2],
    iconAnchor: [(size + padding * 2) / 2, (size + padding * 2) / 2],
    popupAnchor: [0, -(size + padding * 2) / 2],
  })
}

// Inner component for popup content to handle data fetching
function PopupContent({ rec, categoryColor, onSelect }: { rec: Recommendation; categoryColor: string; onSelect: (rec: Recommendation) => void }) {
  const [data, setData] = useState<Recommendation | null>(rec.main_subject ? rec : null)
  const [loading, setLoading] = useState(!rec.main_subject)

  useEffect(() => {
    // If we already have the title, we assume we have enough info for the popup
    // or if we already fetched it
    if (data) return

    let isMounted = true
    if (rec._id) {
      setLoading(true)
      loadFullRecommendation(rec._id).then(fullData => {
        if (isMounted) {
          if (fullData) setData(fullData)
          setLoading(false)
        }
      }).catch(() => {
        if (isMounted) setLoading(false)
      })
    }
    return () => { isMounted = false }
  }, [rec._id, data])

  if (loading) {
    return (
      <div className="bg-white/95 dark:bg-slate-900/95 backdrop-blur-md rounded-xl shadow-lg border border-white/20 dark:border-white/10 p-4 min-w-[200px] flex flex-col items-center justify-center gap-2">
        <Loader2 className="w-5 h-5 text-emerald-600 animate-spin" />
        <span className="text-xs text-slate-500">Loading details...</span>
      </div>
    )
  }

  const displayRec = data || rec

  return (
    <div className="bg-white/95 dark:bg-slate-900/95 backdrop-blur-md rounded-xl shadow-lg border border-white/20 dark:border-white/10 p-3 min-w-[220px] max-w-[260px]">
      <h3 className="font-semibold text-sm text-slate-900 dark:text-white mb-2 leading-tight pr-4">
        {displayRec.main_subject || "Unknown Location"}
      </h3>
      <div className="flex items-center gap-2 mb-2">
        <div
          className="w-2.5 h-2.5 rounded-full flex-shrink-0"
          style={{ backgroundColor: categoryColor }}
        />
        <p className="text-xs font-medium text-slate-700 dark:text-slate-300">{displayRec.category}</p>
      </div>

      {displayRec.detailed_description && (
        <p className="text-xs text-slate-600 dark:text-slate-400 mb-3 line-clamp-3 leading-relaxed">
          {displayRec.detailed_description}
        </p>
      )}

      <p className="text-xs text-slate-500 dark:text-slate-500 flex items-center gap-1.5 mb-3">
        <span className="text-slate-500 dark:text-slate-500">📍</span>
        <span className="line-clamp-1">{displayRec.location.location}</span>
      </p>
      <button
        onClick={() => onSelect(rec)}
        className="w-full py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium rounded-lg transition-colors shadow-sm"
      >
        More Details
      </button>
    </div>
  )
}

// Custom marker component with canvas-based icons.
// Wrapped in React.memo so a parent re-render doesn't tear down/re-add the
// marker to the Leaflet layer (which is what causes pin flashing on scroll).
// onSelect is passed as a stable reference from TravelMap; the marker calls
// it with its own `rec` so the handler's identity is independent of `rec`.
const CustomMarker = memo(function CustomMarker({ rec, icon, onSelect, L }: { rec: Recommendation; icon: any; onSelect: (rec: Recommendation) => void; L: any }) {
  const categoryColor = CATEGORY_COLORS[rec.category] || "#10b981"

  if (!rec.coordinates ||
    typeof rec.coordinates[0] !== 'number' ||
    typeof rec.coordinates[1] !== 'number' ||
    !icon) return null

  return (
    <Marker
      position={[rec.coordinates[0], rec.coordinates[1]]}
      icon={icon}
      eventHandlers={{
        click: (e) => {
          onSelect(rec)
          // Prevent map click when clicking marker
          if (L) {
            L.DomEvent.stopPropagation(e as any)
          }
        }
      }}
    >
      <Popup className="custom-popup" closeButton={false}>
        <PopupContent rec={rec} categoryColor={categoryColor} onSelect={onSelect} />
      </Popup>
    </Marker>
  )
})


export default function TravelMap({ recommendations, selectedLocation, onSelectLocation, onViewportChange, center = DEFAULT_CENTER, zoom = DEFAULT_ZOOM, selectedCategories, onCategoryToggle, showSavedOnly, onShowSavedToggle }: TravelMapProps) {
  const [isClient, setIsClient] = useState(false)
  const [L, setL] = useState<any>(null)
  const mapRef = useRef<any>(null)
  const clusterIconCache = useRef<Map<number, any>>(new Map())

  // onSelectLocation is recreated on every parent render (inline arrow in
  // page.tsx). Funnel it through a ref so the handler we hand to each marker
  // has a stable identity — keeping CustomMarker's React.memo effective.
  const onSelectLocationRef = useRef(onSelectLocation)
  useEffect(() => { onSelectLocationRef.current = onSelectLocation }, [onSelectLocation])
  const handleMarkerSelect = useCallback((rec: Recommendation) => {
    onSelectLocationRef.current(rec)
  }, [])

  // Get unique categories from recommendations
  const categories = useMemo(() => {
    const uniqueCategories = new Set(recommendations.map(rec => rec.category).filter(Boolean))
    return Array.from(uniqueCategories).sort()
  }, [recommendations])

  useEffect(() => {
    setIsClient(true)
    // Load Leaflet for cluster icon creation
    import('leaflet').then((leaflet) => {
      setL(leaflet.default)

      // Fix for default markers in Next.js
      // @ts-ignore
      delete leaflet.default.Icon.Default.prototype._getIconUrl
      leaflet.default.Icon.Default.mergeOptions({
        iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon-2x.png',
        iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-icon.png',
        shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/images/marker-shadow.png',
      })
    })
  }, [])

  // Memoize icons for all categories
  const icons = useMemo(() => {
    if (!L) return null

    const iconMap: Record<string, { normal: any; selected: any }> = {}

    // Create icons for each category
    Object.entries(CATEGORY_COLORS).forEach(([category, color]) => {
      iconMap[category] = {
        normal: createCanvasIcon(L, color, 18, false),
        selected: createCanvasIcon(L, color, 24, true)
      }
    })

    // Default icon for unknown categories
    const defaultColor = "#10b981"
    iconMap['default'] = {
      normal: createCanvasIcon(L, defaultColor, 18, false),
      selected: createCanvasIcon(L, defaultColor, 24, true)
    }

    return iconMap
  }, [L])

  // Set up map event listeners when map is ready
  useEffect(() => {
    if (isClient && mapRef.current && onViewportChange) {
      const map = mapRef.current

      const handleMoveEnd = () => {
        const bounds = map.getBounds()
        onViewportChange({
          north: bounds.getNorth(),
          south: bounds.getSouth(),
          east: bounds.getEast(),
          west: bounds.getWest(),
        })
      }

      const handleZoomEnd = () => {
        const bounds = map.getBounds()
        onViewportChange({
          north: bounds.getNorth(),
          south: bounds.getSouth(),
          east: bounds.getEast(),
          west: bounds.getWest(),
        })
      }

      map.on('moveend', handleMoveEnd)
      map.on('zoomend', handleZoomEnd)

      return () => {
        map.off('moveend', handleMoveEnd)
        map.off('zoomend', handleZoomEnd)
      }
    }
  }, [isClient, onViewportChange])

  if (!isClient) {
    return (
      <div className="w-full h-full flex items-center justify-center bg-gradient-to-br from-slate-50 to-slate-100 dark:from-slate-900 dark:to-slate-800">
        <div className="text-slate-600 dark:text-slate-400">Loading map...</div>
      </div>
    )
  }

  return (
    <div className="w-full h-full relative bg-gradient-to-br from-slate-50 to-slate-100 dark:from-slate-900 dark:to-slate-800 rounded-lg overflow-hidden">
      {/* Map Container */}
      <div className="w-full h-full">
        <MapContainer
          ref={mapRef}
          center={center}
          zoom={zoom}
          className="w-full h-full"
          style={{ zIndex: 1 }}
        >
          <MapCenterUpdater center={center} zoom={zoom} />
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {/* Marker Cluster Group */}
          {L && icons && (
            <MarkerClusterGroup
              chunkedLoading
              maxClusterRadius={50}
              spiderfyOnMaxZoom={true}
              showCoverageOnHover={false}
              zoomToBoundsOnClick={true}
              iconCreateFunction={(cluster: any) => {
                const count = cluster.getChildCount()

                // Check cache first
                if (clusterIconCache.current.has(count)) {
                  return clusterIconCache.current.get(count)
                }

                const size = count < 10 ? 'small' : count < 100 ? 'medium' : 'large'
                const sizePx = size === 'small' ? 30 : size === 'medium' ? 40 : 50
                const fontSize = size === 'small' ? 12 : size === 'medium' ? 14 : 16

                // Create canvas-based cluster icon for better performance
                const canvas = document.createElement('canvas')
                const ctx = canvas.getContext('2d')
                if (!ctx) {
                  // Fallback to DivIcon if canvas is not available
                  return new L.DivIcon({
                    html: `<div style="
                      background-color: #10b981;
                      color: white;
                      border-radius: 50%;
                      width: ${sizePx}px;
                      height: ${sizePx}px;
                      display: flex;
                      align-items: center;
                      justify-content: center;
                      font-weight: bold;
                      font-size: ${fontSize}px;
                      border: 3px solid white;
                      box-shadow: 0 2px 8px rgba(0,0,0,0.3);
                    ">${count}</div>`,
                    className: 'marker-cluster-custom',
                    iconSize: new L.Point(sizePx, sizePx)
                  })
                }

                canvas.width = sizePx + 8
                canvas.height = sizePx + 8
                const centerX = canvas.width / 2
                const centerY = canvas.height / 2
                const radius = sizePx / 2

                // Draw shadow
                ctx.beginPath()
                ctx.arc(centerX, centerY + 2, radius, 0, Math.PI * 2)
                ctx.fillStyle = 'rgba(0, 0, 0, 0.2)'
                ctx.fill()

                // Draw circle
                ctx.beginPath()
                ctx.arc(centerX, centerY, radius, 0, Math.PI * 2)
                ctx.fillStyle = '#10b981'
                ctx.fill()

                // Draw border
                ctx.beginPath()
                ctx.arc(centerX, centerY, radius, 0, Math.PI * 2)
                ctx.strokeStyle = 'white'
                ctx.lineWidth = 3
                ctx.stroke()

                // Draw text
                ctx.fillStyle = 'white'
                ctx.font = `bold ${fontSize}px Arial`
                ctx.textAlign = 'center'
                ctx.textBaseline = 'middle'
                ctx.fillText(count.toString(), centerX, centerY)

                const icon = L.icon({
                  iconUrl: canvas.toDataURL(),
                  iconSize: [sizePx, sizePx],
                  iconAnchor: [sizePx / 2, sizePx / 2],
                })

                // Cache the icon
                clusterIconCache.current.set(count, icon)

                return icon
              }}
            >
              {recommendations.map((rec) => {
                if (!rec.coordinates || typeof rec.coordinates[0] !== 'number' || typeof rec.coordinates[1] !== 'number') return null

                const isSelected = selectedLocation?._id === rec._id
                const categoryIcons = icons[rec.category] || icons['default']
                const icon = isSelected ? categoryIcons.selected : categoryIcons.normal

                return (
                  <CustomMarker
                    key={rec._id || `${rec.main_subject}-${rec.location.location}-${Math.random()}`}
                    rec={rec}
                    icon={icon}
                    L={L}
                    onSelect={handleMarkerSelect}
                  />
                )
              })}
            </MarkerClusterGroup>
          )}
        </MapContainer>
      </div>

      {/* Floating Legend with Glass Effect */}
      {categories.length > 0 && selectedCategories && onCategoryToggle && (
        <MapLegend
          categories={categories}
          selectedCategories={selectedCategories}
          onCategoryToggle={onCategoryToggle}
          showSavedOnly={showSavedOnly ?? false}
          onShowSavedToggle={onShowSavedToggle ?? (() => { })}
        />
      )}
    </div>
  )
}
