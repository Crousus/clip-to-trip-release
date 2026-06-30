import type { Recommendation } from "./types"

export function getCategoryColor(category: string): string {
  const colors: Record<string, string> = {
    Cafe: "#f59e0b",
    Nature: "#10b981",
    "Cultural Experience": "#8b5cf6",
    Food: "#ef4444",
    Nightlife: "#6366f1",
    Entertainment: "#ec4899",
    Shopping: "#06b6d4",
  }
  return colors[category] || "#10b981"
}

export function groupRecommendationsByCategory(recommendations: Recommendation[]): Record<string, Recommendation[]> {
  return recommendations.reduce(
    (acc, rec) => {
      if (!acc[rec.category]) {
        acc[rec.category] = []
      }
      acc[rec.category].push(rec)
      return acc
    },
    {} as Record<string, Recommendation[]>,
  )
}

export function calculateMapBounds(recommendations: Recommendation[]): [[number, number], [number, number]] | null {
  const validCoords = recommendations.filter((r) => r.coordinates).map((r) => r.coordinates!)

  if (validCoords.length === 0) return null

  const lats = validCoords.map((c) => c[0])
  const lngs = validCoords.map((c) => c[1])

  return [
    [Math.min(...lats), Math.min(...lngs)],
    [Math.max(...lats), Math.max(...lngs)],
  ]
}
