// Types mirror backend/app/agent/loop.py (AgentResult). Requests go through the Vite proxy: /api -> :8000.

export type Query = {
  id: number
  sql: string
  columns: string[]
  rows: unknown[][]
  truncated: boolean
  error: string | null
}

export type LabeledValue = { label: string; value: number }

export type AgentResult = {
  question: string
  status: 'answered' | 'cannot_answer' | 'error'
  value: number | null
  values: LabeledValue[] | null
  label: string | null
  unit: string | null
  explanation: string
  queries: Query[]
  model: string
  prompt_version: string
  steps: number
  latency_ms: number
  input_tokens: number
  output_tokens: number
  cost_usd: number
  rate_limit_wait_ms: number
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init)
  if (!res.ok) {
    const body = await res.text()
    throw new Error(`${res.status} ${res.statusText}${body ? `: ${body.slice(0, 200)}` : ''}`)
  }
  return res.json() as Promise<T>
}

export const ask = (question: string) =>
  request<AgentResult>('/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })

// One eval question from backend/evals/questions.yaml.
export type Example = { id: string; question: string; category: string; required: boolean }

export const getExamples = () => request<Example[]>('/examples')

// 1011411.53 + "USD" -> "$1,011,411.53";  1.7629 + "%" -> "1.76%"
export function formatValue(value: number, unit: string | null): string {
  if (unit === '%') return `${value.toLocaleString('en-US', { maximumFractionDigits: 2 })}%`
  if (unit && /^[A-Z]{3}$/.test(unit)) {
    try {
      return value.toLocaleString('en-US', { style: 'currency', currency: unit })
    } catch {
      /* unknown currency code: fall through */
    }
  }
  const text = value.toLocaleString('en-US', { maximumFractionDigits: 4 })
  return unit ? `${text} ${unit}` : text
}
