"use client"

import { useState } from "react"
import { ChevronDown, Bookmark } from "lucide-react"
import { getCategoryColor } from "@/lib/map-utils"

interface MapLegendProps {
  categories: string[]
  selectedCategories: Set<string>
  onCategoryToggle: (category: string) => void
  showSavedOnly: boolean
  onShowSavedToggle: () => void
}

export default function MapLegend({ categories, selectedCategories, onCategoryToggle, showSavedOnly, onShowSavedToggle }: MapLegendProps) {
  const [isExpanded, setIsExpanded] = useState(false)

  // If no categories are selected, all are visible
  const isAllSelected = selectedCategories.size === 0
  const isCategoryVisible = (category: string) => isAllSelected || selectedCategories.has(category)

  return (
    <div className="absolute bottom-4 left-4 z-40 space-y-2 max-w-[240px]">
      {/* Show Saved Places button - standalone */}
      <label
        className="flex items-center gap-2 cursor-pointer bg-white/80 dark:bg-slate-900/80 backdrop-blur-md rounded-lg shadow-lg border border-white/20 dark:border-white/10 px-3 py-2.5 hover:bg-white/90 dark:hover:bg-slate-900/90 transition-all duration-200"
      >
        <input
          type="checkbox"
          checked={showSavedOnly}
          onChange={onShowSavedToggle}
          className="w-4 h-4 rounded border-slate-300 dark:border-slate-600 text-emerald-600 focus:ring-1 focus:ring-emerald-500 focus:ring-offset-0 cursor-pointer"
        />
        <span className="text-xs text-slate-900 dark:text-slate-100 select-none font-medium">Show Saved Only</span>
      </label>

      {/* Categories box */}
      <div className="bg-white/80 dark:bg-slate-900/80 backdrop-blur-md rounded-lg shadow-lg border border-white/20 dark:border-white/10 overflow-hidden">
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="w-full px-3 py-2 flex items-center justify-between hover:bg-white/90 dark:hover:bg-slate-900/90 transition-all duration-200"
        >
          <h3 className="font-semibold text-xs text-slate-900 dark:text-white">Categories</h3>
          <ChevronDown
            className={`w-3.5 h-3.5 text-slate-600 dark:text-slate-400 transition-transform ${isExpanded ? "rotate-180" : ""
              }`}
          />
        </button>

        {isExpanded && (
          <div className="px-3 py-2 space-y-1 border-t border-white/20 dark:border-white/10">
            {categories.map((category) => (
              <label
                key={category}
                className="flex items-center gap-1.5 cursor-pointer hover:bg-white/50 dark:hover:bg-slate-800/50 px-1 py-0.5 rounded transition-colors"
              >
                <input
                  type="checkbox"
                  checked={isCategoryVisible(category)}
                  onChange={() => onCategoryToggle(category)}
                  className="w-3.5 h-3.5 rounded border-slate-300 dark:border-slate-600 text-emerald-600 focus:ring-1 focus:ring-emerald-500 focus:ring-offset-0 cursor-pointer"
                />
                <div
                  className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                  style={{ backgroundColor: getCategoryColor(category) }}
                />
                <span className="text-[11px] text-slate-700 dark:text-slate-300 select-none leading-tight">{category}</span>
              </label>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
