"use client"

import { Globe, Check } from "lucide-react"
import { useState, useEffect } from "react"
import * as Popover from "@radix-ui/react-popover"
import { getCurrentCountry, setCurrentCountry, type CountryOption } from "@/lib/country-config"

interface CountrySelectorProps {
  availableCountries: CountryOption[]
}

export default function CountrySelector({ availableCountries }: CountrySelectorProps) {
  const [currentCountry, setCurrentCountryState] = useState<string>("korea")
  const [open, setOpen] = useState(false)

  useEffect(() => {
    setCurrentCountryState(getCurrentCountry())
  }, [])

  const handleCountrySelect = (code: string) => {
    setCurrentCountry(code)
    setCurrentCountryState(code)
    setOpen(false)
    window.location.reload()
  }

  const currentDisplayName =
    availableCountries.find(c => c.code === currentCountry)?.displayName ??
    (currentCountry.charAt(0).toUpperCase() + currentCountry.slice(1))

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          className="p-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors duration-200 flex items-center gap-2"
          aria-label="Select country"
        >
          <Globe className="w-5 h-5" />
          <span className="hidden sm:inline text-sm font-medium">
            {currentDisplayName}
          </span>
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          className="z-50 w-56 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shadow-lg p-2"
          sideOffset={5}
          align="end"
        >
          <div className="space-y-1">
            <div className="px-3 py-2 text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider">
              Select Dataset
            </div>
            {availableCountries.map(({ code, displayName }) => (
              <button
                key={code}
                onClick={() => handleCountrySelect(code)}
                className={`w-full px-3 py-2 rounded-md text-sm text-left flex items-center justify-between transition-colors duration-200 ${
                  currentCountry === code
                    ? "bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300 font-medium"
                    : "text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                <span>{displayName}</span>
                {currentCountry === code && (
                  <Check className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                )}
              </button>
            ))}
          </div>
          <Popover.Arrow className="fill-white dark:fill-slate-900" />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

