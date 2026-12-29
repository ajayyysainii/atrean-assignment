import type { Example } from '../api'

// Display names for the eval categories in backend/evals/questions.yaml, in display order.
const CATEGORIES: Record<string, string> = {
  valuation: 'Valuation',
  return: 'Returns (Modified Dietz)',
  fees: 'Fees',
  realized: 'Realized gains',
  unrealized: 'Unrealized gains',
  allocation: 'Allocation',
  income: 'Dividends and interest',
  ambiguous: 'Ambiguous wording',
  unanswerable: 'Should be refused',
}

type Props = { examples: Example[]; onPick: (question: string) => void; disabled: boolean }

function QuestionButtons({ items, onPick, disabled }: { items: Example[] } & Omit<Props, 'examples'>) {
  return (
    <ul className="examples">
      {items.map((ex) => (
        <li key={ex.id}>
          <button type="button" onClick={() => onPick(ex.question)} disabled={disabled}>{ex.question}</button>
        </li>
      ))}
    </ul>
  )
}

export function Examples({ examples, onPick, disabled }: Props) {
  const brief = examples.filter((ex) => ex.required)
  const more = examples.filter((ex) => !ex.required)
  const groups = Object.keys(CATEGORIES)
    .map((c) => ({ title: CATEGORIES[c], items: more.filter((ex) => ex.category === c) }))
    .filter((g) => g.items.length > 0)

  return (
    <>
      <section aria-labelledby="brief-title">
        <h2 id="brief-title" className="eyebrow">Try a question from the brief</h2>
        <QuestionButtons items={brief} onPick={onPick} disabled={disabled} />
      </section>

      {more.length > 0 && (
        <details className="more">
          <summary>More test questions <span className="badge">{more.length}</span></summary>
          <p className="muted more__note">The rest of the eval set, including edge cases and questions the agent should refuse.</p>
          {groups.map((g) => (
            <section key={g.title} className="more__group">
              <h3 className="eyebrow">{g.title}</h3>
              <QuestionButtons items={g.items} onPick={onPick} disabled={disabled} />
            </section>
          ))}
        </details>
      )}
    </>
  )
}
