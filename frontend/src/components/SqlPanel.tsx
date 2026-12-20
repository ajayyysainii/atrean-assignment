import type { Query } from '../api'
import { RowsTable } from './RowsTable'

// One collapsible block per query the agent ran: the SQL, then the rows it returned (or its error).
export function SqlPanel({ queries }: { queries: Query[] }) {
  if (queries.length === 0) return null
  return (
    <section className="queries">
      <h2>How this was worked out</h2>
      {queries.map((q, i) => (
        <details key={q.id} open={i === queries.length - 1}>
          <summary>
            <span className="step">{q.id}</span>
            Query {q.id}
            {q.error ? <span className="badge badge--error">error</span> : <span className="badge">{q.rows.length} {q.rows.length === 1 ? 'row' : 'rows'}</span>}
          </summary>
          <pre className="sql">{q.sql}</pre>
          {q.error ? <p className="query-error">{q.error}</p> : <RowsTable query={q} />}
        </details>
      ))}
    </section>
  )
}
