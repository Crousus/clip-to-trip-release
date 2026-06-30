"use client"

import { useEffect, useMemo, useRef, useState } from "react"
import { useRouter } from "next/navigation"
import { ArrowLeft, RefreshCcw } from "lucide-react"
import RecommendationCard from "@/components/recommendation-card"
import type { Recommendation } from "@/lib/types"
import { buildVideoApiUrl, getImageGCSKey } from "@/lib/country-config"
import { clearInspireSelection, getInspireSelection } from "@/store/selection-store"
import VideoFeed from "@/components/inspire/video-feed"
import { loadFullRecommendation } from "@/lib/data"

interface InspireVideoGroup {
  videoId: string
  recommendations: Recommendation[]
  videoUrl: string
  posterUrl?: string
}

export default function InspirePage() {
  const router = useRouter()
  // Use lazy initialization to load selection immediately on mount
  const [selection, setSelection] = useState<ReturnType<typeof getInspireSelection>>(() => getInspireSelection())
  const [isLoading, setIsLoading] = useState(true)
  const [activeVideoIndex, setActiveVideoIndex] = useState(0)
  const recommendationListRef = useRef<HTMLDivElement>(null)
  const [fullRecommendations, setFullRecommendations] = useState<Map<string, Recommendation>>(new Map())
  const [loadingIds, setLoadingIds] = useState<Set<string>>(new Set())

  // Mark loading as complete on mount
  useEffect(() => {
    setIsLoading(false)
  }, [])

  // Only redirect if we've finished loading and there's no selection
  useEffect(() => {
    if (!isLoading && !selection) {
      router.replace("/")
    }
  }, [selection, router, isLoading])

  const videoGroups = useMemo<InspireVideoGroup[]>(() => {
    if (!selection) return []
    const grouped = new Map<string, Recommendation[]>()
    selection.recommendations.forEach((rec) => {
      if (!rec.source_video_id) return
      if (!grouped.has(rec.source_video_id)) {
        grouped.set(rec.source_video_id, [])
      }
      grouped.get(rec.source_video_id)?.push(rec)
    })

    const groups = Array.from(grouped.entries()).map(([videoId, recs]) => {
      const primary = recs[0]
      let posterUrl: string | undefined
      if (primary) {
        const imageKey = getImageGCSKey(primary, selection.country)
        if (imageKey) {
          posterUrl = `/api/images/show/${imageKey}/image_1.jpg`
        }
      }

      return {
        videoId,
        recommendations: recs,
        videoUrl: buildVideoApiUrl(videoId, selection.country),
        posterUrl,
      }
    })
    return groups
  }, [selection])

  useEffect(() => {
    if (activeVideoIndex >= videoGroups.length) {
      setActiveVideoIndex(0)
    }
  }, [videoGroups.length, activeVideoIndex])

  useEffect(() => {
    recommendationListRef.current?.scrollTo({ top: 0, behavior: "smooth" })
  }, [activeVideoIndex])

  // Load full data for active video group's recommendations
  useEffect(() => {
    const activeGroup = videoGroups[activeVideoIndex]
    if (!activeGroup) return

    // Load full data for all recommendations in the active group
    activeGroup.recommendations.forEach(async (rec) => {
      // Skip if already loaded or loading
      if (!rec._id || fullRecommendations.has(rec._id) || loadingIds.has(rec._id)) return
      // Skip if already has full data (main_subject is not empty)
      if (rec.main_subject && rec.main_subject !== '') return

      setLoadingIds(prev => new Set(prev).add(rec._id!))

      const fullData = await loadFullRecommendation(rec._id)
      if (fullData) {
        setFullRecommendations(prev => new Map(prev).set(rec._id!, fullData))
      }

      setLoadingIds(prev => {
        const next = new Set(prev)
        next.delete(rec._id!)
        return next
      })
    })
  }, [activeVideoIndex, videoGroups])

  if (!selection) {
    return null
  }

  if (videoGroups.length === 0) {
    return (
      <main className="min-h-screen bg-slate-950 text-white flex flex-col items-center justify-center gap-6">
        <p className="text-lg">No videos are available for the current selection.</p>
        <button
          onClick={() => router.push("/")}
          className="inline-flex items-center gap-2 rounded-full bg-white/10 px-5 py-2 text-sm font-semibold text-white hover:bg-white/20 transition"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to map
        </button>
      </main>
    )
  }

  const activeGroup = videoGroups[activeVideoIndex]

  return (
    <main className="dark min-h-screen bg-gradient-to-b from-slate-900 via-slate-950 to-black text-white">
      <header className="sticky top-0 z-30 border-b border-white/10 bg-slate-950/80 backdrop-blur-lg">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-4">
          <button
            onClick={() => router.push("/")}
            className="inline-flex items-center gap-2 rounded-full bg-white/5 px-4 py-2 text-sm font-semibold text-white hover:bg-white/10 transition"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to map
          </button>
          <div className="text-center">
            <p className="text-xs uppercase tracking-[0.3em] text-emerald-300/80">Inspire Feed</p>
            <h1 className="text-xl font-semibold">Based on {selection.recommendations.length} picks</h1>
          </div>
          <button
            onClick={() => {
              clearInspireSelection()
              router.push("/")
            }}
            className="inline-flex items-center gap-2 rounded-full bg-white/5 px-4 py-2 text-sm font-semibold text-white hover:bg-white/10 transition"
          >
            <RefreshCcw className="h-4 w-4" />
            Reset selection
          </button>
        </div>
      </header>

      <div className="mx-auto flex max-w-[1204px] flex-col gap-4 px-4 py-6 lg:flex-row lg:items-start">
        <section className="w-full lg:max-w-[420px] lg:flex-shrink-0">
          <VideoFeed
            videos={videoGroups}
            activeIndex={activeVideoIndex}
            onActiveIndexChange={setActiveVideoIndex}
          />
        </section>
        <aside className="flex w-full flex-col rounded-3xl bg-gradient-to-br from-slate-950 to-slate-900 p-5 sm:p-6 pb-0 lg:max-w-3xl lg:flex-shrink-0">
          <div className="flex items-center justify-between gap-3 mb-5">
            <div>
              <h2 className="text-lg font-semibold text-white">Recommended for this video</h2>
              {activeGroup && (
                <p className="text-xs uppercase tracking-[0.2em] text-slate-400 mt-1">
                  {activeGroup.recommendations.length} experiences • Video {activeVideoIndex + 1}
                </p>
              )}
            </div>
          </div>
          <div
            ref={recommendationListRef}
            className="space-y-4 overflow-y-auto max-h-[60vh] lg:max-h-[calc(100vh-200px)] [scrollbar-width:thin] [scrollbar-color:rgb(51_65_85)_transparent] [&::-webkit-scrollbar]:w-1.5 [&::-webkit-scrollbar-track]:bg-transparent [&::-webkit-scrollbar-thumb]:bg-slate-600 [&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:border-0"
          >
            {activeGroup && activeGroup.recommendations.length > 0 ? (
              activeGroup.recommendations.map((rec) => {
                // Use full data if available, otherwise use placeholder
                const displayRec = rec._id && fullRecommendations.has(rec._id)
                  ? fullRecommendations.get(rec._id)!
                  : rec

                return (
                  <RecommendationCard
                    key={rec._id || `${rec.source_video_id}-${rec.main_subject}`}
                    item={displayRec}
                  />
                )
              })
            ) : (
              <p className="text-sm text-slate-400">Scroll through the videos to see matching experiences.</p>
            )}
          </div>
        </aside>
      </div>
    </main>
  )
}

