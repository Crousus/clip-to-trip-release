"use client"

import { Search, Sparkles, X } from "lucide-react"
import { useState } from "react"

interface SearchBarProps {
  value: string
  onChange: (value: string) => void
  onAIClick?: () => void
}

export default function SearchBar({ value, onChange, onAIClick }: SearchBarProps) {
  const [isAI, setIsAI] = useState(false)

  const handleAISearch = async () => {
    setIsAI(true)
    if (onAIClick) {
      onAIClick()
    }
    setTimeout(() => setIsAI(false), 500)
  }

  return (
    <div className="flex gap-2">
      <div className="flex-1 relative">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
        <input
          type="text"
          placeholder="Search destinations, activities, food..."
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className="w-full pl-10 pr-10 py-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white placeholder-slate-500 dark:placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-transparent"
        />
        {value && (
          <button
            onClick={() => onChange("")}
            className="absolute right-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400 hover:text-slate-600 dark:hover:text-slate-300"
          >
            <X className="w-5 h-5" />
          </button>
        )}
      </div>
      <button
        onClick={handleAISearch}
        className="px-4 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-medium flex items-center gap-2 transition-colors"
      >
        <Sparkles className="w-4 h-4" />
        <span className="hidden sm:inline">Search</span>
      </button>
    </div>
  )
}
