import { formatValue, type AgentResult } from '../api'

export function AnswerCard({ result }: { result: AgentResult }) {
  if (result.status === 'cannot_answer') {
    return (
      <section className="card card--refused" aria-live="polite">
        <p className="card__kicker">Can't answer from this data</p>
        <p className="card__explanation">{result.explanation}</p>
      </section>
    )
  }
  if (result.status === 'error') {
    return (
      <section className="card card--error" aria-live="polite">
        <p className="card__kicker">Something went wrong</p>
        <p className="card__explanation">{result.explanation}</p>
      </section>
    )
  }

  return (
    <section className="card" aria-live="polite">
      {result.label && <p className="card__label">{result.label}</p>}
      {result.value !== null && <p className="card__value">{formatValue(result.value, result.unit)}</p>}
      {result.values && result.values.length > 0 && (
        <table className="card__table">
          <tbody>
            {result.values.map((v) => (
              <tr key={v.label}>
                <th scope="row">{v.label}</th>
                <td>{formatValue(v.value, result.unit)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="card__explanation">{result.explanation}</p>
    </section>
  )
}
