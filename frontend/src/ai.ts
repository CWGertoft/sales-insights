import { ApiError } from './auth.ts'

export type SalesSummary = {
  start_date: string
  end_date: string
  brands: string[]
  revenue_sek: string
  units_sold: number
}

export type QuestionResponse = {
  status: 'answered' | 'empty' | 'unsupported'
  answer: string
  summary: SalesSummary | null
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function parseQuestionResponse(value: unknown): QuestionResponse {
  if (!isRecord(value) ||
      !['answered', 'empty', 'unsupported'].includes(String(value.status)) ||
      typeof value.answer !== 'string') {
    throw new Error('The API returned an unexpected answer.')
  }
  const summary = value.summary
  if (summary !== null && summary !== undefined &&
      (!isRecord(summary) ||
       typeof summary.start_date !== 'string' ||
       typeof summary.end_date !== 'string' ||
       !Array.isArray(summary.brands) ||
       !summary.brands.every((brand) => typeof brand === 'string') ||
       typeof summary.revenue_sek !== 'string' ||
       typeof summary.units_sold !== 'number')) {
    throw new Error('The API returned an unexpected sales summary.')
  }
  return {
    status: value.status as QuestionResponse['status'],
    answer: value.answer,
    summary: summary == null ? null : summary as SalesSummary,
  }
}

export async function askQuestion(question: string, csrfToken: string): Promise<QuestionResponse> {
  const response = await fetch('/api/ai/ask', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
    body: JSON.stringify({ question }),
  })
  if (!response.ok) {
    let detail: unknown
    try {
      const body: unknown = await response.json()
      detail = isRecord(body) ? body.detail : undefined
    } catch {
      // Preserve the HTTP status if the response does not contain JSON.
    }
    throw new ApiError(
      typeof detail === 'string' ? detail : `Question failed (${response.status}).`,
      response.status,
    )
  }
  return parseQuestionResponse(await response.json())
}
