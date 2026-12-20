import type { Query } from '../api'

function cell(v: unknown): string {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'number') return v.toLocaleString('en-US', { maximumFractionDigits: 6 })
  return String(v)
}

export function RowsTable({ query }: { query: Query }) {
  if (query.rows.length === 0) return <p className="muted">No rows returned.</p>
  return (
    <div className="rows">
      <table>
        <thead>
          <tr>
            {query.columns.map((c, j) => (
              <th key={c} scope="col" className={typeof query.rows[0][j] === 'number' ? 'num' : undefined}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {query.rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j} className={typeof v === 'number' ? 'num' : undefined}>{cell(v)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {query.truncated && <p className="muted">Showing the first {query.rows.length} rows.</p>}
    </div>
  )
}
