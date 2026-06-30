"use client"

import { useState } from "react"
import { Sparkles, Loader2, X } from "lucide-react"
import { generateAIRecommendation } from "@/lib/ai"
import type { Recommendation } from "@/lib/types"

interface AIRecommendationPanelProps {
  recommendations: Recommendation[]
  onClose: () => void
}

export default function AIRecommendationPanel({ recommendations, onClose }: AIRecommendationPanelProps) {
  const [preference, setPreference] = useState("")
  const [recommendation, setRecommendation] = useState("")
  const [loading, setLoading] = useState(false)

  const handleGenerateRecommendation = async () => {
    if (!preference.trim()) return

    setLoading(true)
    try {
      const result = await generateAIRecommendation(preference, recommendations)
      setRecommendation(result)
    } catch (error) {
      console.error("Error generating recommendation:", error)
      setRecommendation("Failed to generate recommendation. Please try again.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="bg-white dark:bg-slate-900 rounded-xl shadow-2xl w-full border border-slate-200 dark:border-slate-800">
        <div className="flex items-center justify-between p-6 border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
            <h2 className="text-lg font-semibold text-slate-900 dark:text-white">AI Recommendation</h2>
          </div>
          <button
            onClick={onClose}
            className="p-1 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors"
          >
            <X className="w-5 h-5 text-slate-600 dark:text-slate-400" />
          </button>
        </div>

        <div className="p-6 space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-900 dark:text-white mb-2">
              What are you interested in?
            </label>
            <input
              type="text"
              placeholder="e.g., romantic sunset, adventure activities, local food..."
              value={preference}
              onChange={(e) => setPreference(e.target.value)}
              onKeyPress={(e) => {
                if (e.key === "Enter") handleGenerateRecommendation()
              }}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder-slate-500 dark:placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
          </div>

          {recommendation && (
            <div className="p-4 bg-emerald-50 dark:bg-emerald-900/20 rounded-lg border border-emerald-200 dark:border-emerald-800">
              <p className="text-sm text-slate-900 dark:text-white">{recommendation}</p>
            </div>
          )}

          <button
            onClick={handleGenerateRecommendation}
            disabled={!preference.trim() || loading}
            className="w-full px-4 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:bg-slate-300 dark:disabled:bg-slate-700 text-white font-medium flex items-center justify-center gap-2 transition-colors"
          >
            {loading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Generating...
              </>
            ) : (
              <>
                <Sparkles className="w-4 h-4" />
                Get Recommendation
              </>
            )}
          </button>
        </div>
    </div>
  )
}
