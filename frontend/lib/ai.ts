import { generateText } from "ai"
import type { Recommendation } from "./types"

export async function generateAIRecommendation(
  userPreference: string,
  recommendations: Recommendation[],
): Promise<string> {
  const recommendationsList = recommendations
    .slice(0, 10)
    .map((r) => `- ${r.main_subject} (${r.category}): ${r.detailed_description.substring(0, 100)}...`)
    .join("\n")

  const { text } = await generateText({
    model: "openai/gpt-4o-mini",
    prompt: `Based on the user's preference: "${userPreference}", suggest the best activities from this list and explain why:

${recommendationsList}

Provide a concise, personalized recommendation (2-3 sentences) that matches their interests.`,
  })

  return text
}

export async function generateSearchSuggestions(query: string): Promise<string[]> {
  const { text } = await generateText({
    model: "openai/gpt-4o-mini",
    prompt: `Generate 5 related search suggestions for someone interested in: "${query}"
    
Return only the suggestions as a comma-separated list, nothing else.`,
  })

  return text.split(",").map((s) => s.trim())
}

export function filterRecommendationsByPreference(
  recommendations: Recommendation[],
  preference: string,
): Recommendation[] {
  const lowerPreference = preference.toLowerCase()

  return recommendations.filter((rec) => {
    const searchableText = [rec.main_subject, rec.category, rec.mood, rec.actions.join(" "), rec.detailed_description]
      .join(" ")
      .toLowerCase()

    return searchableText.includes(lowerPreference)
  })
}
