import { useEffect, useState, type FormEvent } from 'react'
import { ask, getExamples, type AgentResult } from './api'
import { AnswerCard } from './components/AnswerCard'
import { SqlPanel } from './components/SqlPanel'

export default function App() {
  const [question, setQuestion] = useState('')
  const [examples, setExamples] = useState<string[]>([])
  const [result, setResult] = useState<AgentResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getExamples().then(setExamples).catch(() => setExamples([]))
  }, [])

  async function submit(q: string) {
    const text = q.trim()
    if (!text || loading) return
    setQuestion(text)
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      setResult(await ask(text))
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setLoading(false)
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void submit(question)
  }

  return (
    <main className="page">
      <header className="hero">
        <p className="brand"><span className="brand__mark" aria-hidden="true" />Kestrel</p>
        <h1>Ask my portfolio</h1>
        <p className="muted">
          Plain-English questions about your accounts. Every number comes from a SQL query you can check.
        </p>
      </header>

      <form className="ask" onSubmit={onSubmit}>
        <label htmlFor="question" className="visually-hidden">Question</label>
        <input
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. What was the total market value of all accounts on 2026-09-30?"
          autoComplete="off"
          disabled={loading}
        />
        <button type="submit" disabled={loading || question.trim().length < 3}>
          {loading ? 'Thinking…' : 'Ask'}
        </button>
      </form>

      {examples.length > 0 && (
        <section aria-labelledby="examples-title">
          <h2 id="examples-title" className="eyebrow">Try a question from the brief</h2>
          <ul className="examples">
            {examples.map((ex) => (
              <li key={ex}>
                <button type="button" onClick={() => void submit(ex)} disabled={loading}>{ex}</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {loading && (
        <div className="card card--loading" role="status">
          <span className="visually-hidden">Querying the data…</span>
          <span className="skeleton skeleton--short" />
          <span className="skeleton skeleton--value" />
          <span className="skeleton" />
        </div>
      )}
      {error && <p className="card card--error" role="alert">Request failed: {error}</p>}

      {result && (
        <>
          <AnswerCard result={result} />
          <SqlPanel queries={result.queries} />
          <footer className="meta">
            <span>{result.model} · prompt {result.prompt_version}</span>
            <span>{(result.latency_ms / 1000).toFixed(1)}s</span>
            <span>{(result.input_tokens + result.output_tokens).toLocaleString()} tokens</span>
            <span>${result.cost_usd.toFixed(4)}</span>
            {result.rate_limit_wait_ms > 0 && <span>+{(result.rate_limit_wait_ms / 1000).toFixed(0)}s rate-limit wait</span>}
          </footer>
        </>
      )}
    </main>
  )
}
