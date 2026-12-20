import { formatValue, type AgentResult } from '../api'

const STATUS = {
  answered: { text: 'Answered', className: 'pill pill--ok' },
  cannot_answer: { text: "Can't answer from this data", className: 'pill pill--warn' },
  error: { text: 'Something went wrong', className: 'pill pill--err' },
}

export function AnswerCard({ result }: { result: AgentResult }) {
  const status = STATUS[result.status]
  const cited = result.queries.filter((q) => !q.error).length

  return (
    <section className={`card card--${result.status}`} aria-live="polite">
      <div className="card__top">
        <span className={status.className}>{status.text}</span>
        {result.status === 'answered' && cited > 0 && (
          <span className="card__check">Numbers checked against {cited === 1 ? 'the query result' : `${cited} query results`}</span>
        )}
      </div>
      <p className="card__question">{result.question}</p>

      {result.status === 'answered' && (
        <>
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
        </>
      )}
      <p className="card__explanation">{result.explanation}</p>
    </section>
  )
}
