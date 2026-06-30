'use client'

import { useCallback, useEffect, useRef, useState } from "react"
import Player from "next-video/player"
import { Pause, Play, Volume2, VolumeX, Loader2, AlertCircle } from "lucide-react"
import type { Recommendation } from "@/lib/types"

interface InspireVideoEntry {
  videoId: string
  videoUrl: string
  recommendations: Recommendation[]
  posterUrl?: string
}

interface VideoFeedProps {
  videos: InspireVideoEntry[]
  activeIndex: number
  onActiveIndexChange: (index: number) => void
}

export default function VideoFeed({ videos, activeIndex, onActiveIndexChange }: VideoFeedProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const videoRefs = useRef<(HTMLVideoElement | null)[]>([])
  const [muted, setMuted] = useState(true)
  const [playing, setPlaying] = useState<Record<number, boolean>>({})
  const [loading, setLoading] = useState<Record<number, boolean>>({})
  const [errors, setErrors] = useState<Record<number, boolean>>({})
  const playingRef = useRef(playing)
  const [loadedIndices, setLoadedIndices] = useState<Set<number>>(() => {
    // Initially load only first 3 videos
    const initial = new Set<number>()
    for (let i = 0; i < Math.min(videos.length, 3); i++) {
      initial.add(i)
    }
    return initial
  })

  playingRef.current = playing

  // Update which videos should be loaded based on active index
  useEffect(() => {
    setLoadedIndices((prev) => {
      const allowed = new Set(prev)
      // Load current + next 2 videos (and keep previously loaded ones)
      for (let i = activeIndex; i < Math.min(videos.length, activeIndex + 3); i++) {
        allowed.add(i)
      }
      // Also load the previous video if scrolling back
      if (activeIndex > 0) {
        allowed.add(activeIndex - 1)
      }
      return allowed
    })
  }, [activeIndex, videos.length])

  // Sync muted state to all video elements
  useEffect(() => {
    videoRefs.current.forEach((video) => {
      if (video) {
        video.muted = muted
      }
    })
  }, [muted])

  // Stable ref callback to prevent Player remounting
  const setVideoRef = useCallback((index: number) => {
    return (el: HTMLVideoElement | null) => {
      videoRefs.current[index] = el
    }
  }, [])

  // Intersection observer for autoplay on scroll
  useEffect(() => {
    const playWhenReady = async (video: HTMLVideoElement, index: number) => {
      if (video.readyState >= 2) {
        // Video has enough data to play
        try {
          await video.play()
          setPlaying((prev) => ({ ...prev, [index]: true }))
        } catch (error) {
          console.warn(`Video ${index} play failed:`, error)
        }
      } else {
        // Wait for video to have enough data
        const handleCanPlay = () => {
          video.play().catch(() => { })
          setPlaying((prev) => ({ ...prev, [index]: true }))
          video.removeEventListener('canplay', handleCanPlay)
        }
        video.addEventListener('canplay', handleCanPlay, { once: true })
      }
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          const index = Number((entry.target as HTMLElement).dataset.index)
          if (Number.isNaN(index)) return
          const video = videoRefs.current[index]
          if (!video) return

          if (entry.isIntersecting && entry.intersectionRatio >= 0.75) {
            onActiveIndexChange(index)
            // Auto-play unless manually paused
            if (!playingRef.current[index] || playingRef.current[index] === true) {
              playWhenReady(video, index)
            }
          } else {
            video.pause()
          }
        })
      },
      {
        threshold: [0.5, 0.75, 0.9],
      }
    )

    const elements = containerRef.current?.querySelectorAll<HTMLElement>("[data-feed-item]")
    elements?.forEach((el) => observer.observe(el))

    return () => observer.disconnect()
  }, [videos.length, onActiveIndexChange])

  // Handle video events to prevent stuck states
  useEffect(() => {
    const handleVideoEvents = (index: number, video: HTMLVideoElement) => {
      let stalledTimeout: NodeJS.Timeout | null = null
      let waitingTimeout: NodeJS.Timeout | null = null

      const handleWaiting = () => {
        // Video is buffering - show loading indicator
        setLoading((prev) => ({ ...prev, [index]: true }))

        // Clear any existing timeout
        if (waitingTimeout) clearTimeout(waitingTimeout)

        // If this is the active video and it should be playing, try to resume
        if (index === activeIndex && playingRef.current[index] !== false) {
          waitingTimeout = setTimeout(() => {
            if (video && index === activeIndex && video.readyState >= 2) {
              video.play().catch(() => { })
            }
          }, 1000)
        }
      }

      const handleStalled = () => {
        // Video stalled - try to recover
        if (stalledTimeout) clearTimeout(stalledTimeout)

        if (index === activeIndex && playingRef.current[index] !== false) {
          stalledTimeout = setTimeout(() => {
            if (video && index === activeIndex) {
              // Try reloading the video source
              const currentTime = video.currentTime
              video.load()
              video.currentTime = currentTime
              if (playingRef.current[index] !== false) {
                video.play().catch(() => { })
              }
            }
          }, 2000)
        }
      }

      const handleError = () => {
        console.error(`Video ${index} error:`, video.error)
        // Clear loading state
        setLoading((prev) => ({ ...prev, [index]: false }))

        // Only reload the video if it's not a 404 error
        // MEDIA_ERR_SRC_NOT_SUPPORTED (code 4) typically indicates 404 or unsupported format
        // networkState 3 (NETWORK_NO_SOURCE) means no source could be loaded
        if (video.error && index === activeIndex) {
          const is404Error = video.error.code === MediaError.MEDIA_ERR_SRC_NOT_SUPPORTED ||
            video.networkState === HTMLMediaElement.NETWORK_NO_SOURCE

          if (!is404Error) {
            // Retry for recoverable errors (network issues, decoding errors, etc.)
            setTimeout(() => {
              if (video && index === activeIndex) {
                video.load()
                if (playingRef.current[index] !== false) {
                  video.play().catch(() => { })
                }
              }
            }, 1000)
          } else {
            // Show error indicator for 404 or unsupported format
            console.warn(`Video ${index} has a 404 or unsupported source error, not retrying`)
            setErrors((prev) => ({ ...prev, [index]: true }))
          }
        }
      }

      const handlePlay = () => {
        setPlaying((prev) => ({ ...prev, [index]: true }))
        setLoading((prev) => ({ ...prev, [index]: false }))
      }

      const handlePause = () => {
        // Only update state if it's not the active video being paused by intersection observer
        if (index !== activeIndex) {
          setPlaying((prev) => ({ ...prev, [index]: false }))
        }
      }

      const handleCanPlay = () => {
        // Video has enough data to play, clear loading state
        setLoading((prev) => ({ ...prev, [index]: false }))
      }

      const handlePlaying = () => {
        // Video is actually playing, clear loading state
        setLoading((prev) => ({ ...prev, [index]: false }))
      }

      video.addEventListener('waiting', handleWaiting)
      video.addEventListener('stalled', handleStalled)
      video.addEventListener('error', handleError)
      video.addEventListener('play', handlePlay)
      video.addEventListener('pause', handlePause)
      video.addEventListener('canplay', handleCanPlay)
      video.addEventListener('playing', handlePlaying)

      return () => {
        if (stalledTimeout) clearTimeout(stalledTimeout)
        if (waitingTimeout) clearTimeout(waitingTimeout)
        video.removeEventListener('waiting', handleWaiting)
        video.removeEventListener('stalled', handleStalled)
        video.removeEventListener('error', handleError)
        video.removeEventListener('play', handlePlay)
        video.removeEventListener('pause', handlePause)
        video.removeEventListener('canplay', handleCanPlay)
        video.removeEventListener('playing', handlePlaying)
      }
    }

    const cleanupFunctions: (() => void)[] = []

    videoRefs.current.forEach((video, index) => {
      if (video) {
        const cleanup = handleVideoEvents(index, video)
        cleanupFunctions.push(cleanup)
      }
    })

    return () => {
      cleanupFunctions.forEach((cleanup) => cleanup())
    }
  }, [activeIndex, videos.length])

  // Ensure active video is playing (recovery mechanism)
  useEffect(() => {
    const video = videoRefs.current[activeIndex]
    if (!video) return

    // Check if video should be playing but isn't
    const shouldBePlaying = playingRef.current[activeIndex] !== false
    if (shouldBePlaying && video.paused) {
      // Video should be playing but is paused - try to play
      if (video.readyState >= 2) {
        video.play().catch(() => { })
      } else {
        // Wait for video to be ready
        const handleCanPlay = () => {
          video.play().catch(() => { })
          video.removeEventListener('canplay', handleCanPlay)
        }
        video.addEventListener('canplay', handleCanPlay, { once: true })
      }
    }
  }, [activeIndex])

  // Reset scroll on video list change
  useEffect(() => {
    containerRef.current?.scrollTo({ top: 0, behavior: "auto" })
  }, [videos.length])

  const togglePlay = (index: number) => {
    const video = videoRefs.current[index]
    if (!video) return

    if (video.paused) {
      // If video is stuck (has error or very low readyState), reload it
      if (video.error || video.readyState < 2) {
        const currentTime = video.currentTime
        video.load()
        video.currentTime = currentTime
        video.addEventListener('canplay', () => {
          video.play().catch(() => { })
        }, { once: true })
      } else {
        video.play().catch((error) => {
          console.warn(`Video ${index} play failed, reloading:`, error)
          // If play fails, try reloading
          video.load()
          video.addEventListener('canplay', () => {
            video.play().catch(() => { })
          }, { once: true })
        })
      }
      setPlaying((prev) => ({ ...prev, [index]: true }))
    } else {
      video.pause()
      setPlaying((prev) => ({ ...prev, [index]: false }))
    }
  }

  const handleMuteToggle = () => {
    setMuted((prev) => !prev)
  }

  if (!videos.length) {
    return (
      <div className="flex h-[60vh] items-center justify-center rounded-3xl border border-white/10 text-sm text-white/70">
        No videos available.
      </div>
    )
  }

  return (
    <div className="space-y-4 w-full">
      <div className="w-full flex items-center justify-between text-sm text-white/70">
        <span>
          {activeIndex + 1} / {videos.length}
        </span>
        <div className="inline-flex items-center gap-2 rounded-full bg-white/5 px-3 py-1">
          <button
            type="button"
            onClick={handleMuteToggle}
            className="inline-flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-white"
          >
            {muted ? (
              <>
                <VolumeX className="h-4 w-4" />
                Muted
              </>
            ) : (
              <>
                <Volume2 className="h-4 w-4" />
                Sound on
              </>
            )}
          </button>
        </div>
      </div>
      <div
        ref={containerRef}
        className="max-h-[calc(100vh-160px)] space-y-6 overflow-y-auto pt-4 px-2 scroll-pt-6 snap-y snap-mandatory [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {videos.map((video, index) => {
          const isActive = index === activeIndex
          const isPlaying = playing[index]
          const shouldLoad = loadedIndices.has(index)
          const primaryRec = video.recommendations[0]

          return (
            <article
              key={video.videoId}
              data-feed-item
              data-index={index}
              className={`w-full snap-start rounded-[32px] border border-white/10 bg-black shadow-2xl transition ring-offset-4 ring-offset-slate-900 ${isActive ? "ring-2 ring-emerald-400/70" : "ring-0"
                }`}
            >
              <div className="relative h-[75vh] max-h-[720px] overflow-hidden rounded-[32px]">
                {shouldLoad ? (
                  <Player
                    key={`video-${video.videoId}`}
                    ref={setVideoRef(index)}
                    src={video.videoUrl}
                    poster={video.posterUrl}
                    playsInline
                    loop
                    muted={muted}
                    controls={false}
                    style={{
                      width: '100%',
                      height: '100%',
                      objectFit: 'cover',
                    }}
                  />
                ) : (
                  <div
                    className="w-full h-full flex items-center justify-center bg-slate-900"
                    style={{
                      backgroundImage: video.posterUrl ? `url(${video.posterUrl})` : undefined,
                      backgroundSize: 'cover',
                      backgroundPosition: 'center',
                    }}
                  >
                    {!video.posterUrl && (
                      <div className="text-white/50 text-sm">Video {index + 1}</div>
                    )}
                  </div>
                )}

                {/* Loading Indicator */}
                {loading[index] && !errors[index] && (
                  <div className="absolute inset-0 flex items-center justify-center bg-black/30 backdrop-blur-sm">
                    <div className="flex flex-col items-center gap-3">
                      <Loader2 className="h-12 w-12 text-white animate-spin" />
                      <span className="text-white text-sm font-medium">Loading video...</span>
                    </div>
                  </div>
                )}

                {/* Error Indicator */}
                {errors[index] && (
                  <div className="absolute inset-0 flex items-center justify-center bg-black/50 backdrop-blur-sm">
                    <div className="flex flex-col items-center gap-3 text-center px-6">
                      <AlertCircle className="h-16 w-16 text-red-400" />
                      <div>
                        <p className="text-white text-base font-semibold">Video unavailable</p>
                        <p className="text-white/70 text-sm mt-1">This video could not be loaded</p>
                      </div>
                    </div>
                  </div>
                )}

                <div className="absolute right-4 top-4 flex flex-col gap-2">
                  <button
                    type="button"
                    onClick={() => togglePlay(index)}
                    className="rounded-full bg-black/50 p-3 text-white backdrop-blur"
                  >
                    {!isPlaying ? <Play className="h-5 w-5" /> : <Pause className="h-5 w-5" />}
                  </button>
                </div>
              </div>
            </article>
          )
        })}
      </div>
    </div>
  )
}

