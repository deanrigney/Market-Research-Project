import { percent, perShare } from '../format'
import { Card, FadeNumber, SwipeHint } from './Card'

// Value per share at nearby discount rates (rows) and long-term growth rates (columns).
// Green cells are above today's price, red cells below; the outlined cell is the model's own answer.
export default function SensitivityTable({ sensitivity, price }) {
  const { discount_rates: rates, long_term_growths: growths, values } = sensitivity
  const middle = Math.floor(rates.length / 2)

  function cellClass(value, isModel) {
    const outline = isModel ? 'ring-1 ring-inset ring-silver/70 font-semibold text-neutral-100' : ''
    if (value === null || !price) return `${outline} text-neutral-300`
    const color = value >= price ? 'bg-up/10 text-up' : 'bg-down/10 text-down'
    return `${outline} ${color}`
  }

  return (
    <Card>
      <h2 className="text-lg font-semibold">Sensitivity: how much do two assumptions matter?</h2>
      <p className="mt-1 text-sm text-muted">
        Value per share if the discount rate (down the side) or long-term growth (across the top) were a little
        different. Everything else stays as above.
        {price ? <> Green is above today's price of {perShare(price)}, red is below.</> : null}
      </p>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-sm tabular-nums">
          <thead>
            <tr className="text-muted">
              <th className="py-2 pr-3 text-left text-xs font-normal whitespace-nowrap">
                Rate ↓ Growth →
              </th>
              {growths.map((growth, column) => (
                <th key={growth} className={`px-2 py-2 text-right font-normal ${column === middle ? 'text-neutral-100' : ''}`}>
                  {percent(growth, 1)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rates.map((rate, row) => (
              <tr key={rate} className="border-t border-line">
                <th scope="row" className={`py-2 pr-3 text-left font-normal ${row === middle ? 'text-neutral-100' : 'text-muted'}`}>
                  {percent(rate, 2)}
                </th>
                {values[row].map((value, column) => {
                  const isModel = row === middle && column === middle
                  return (
                    <td key={column} className={`rounded px-2 py-2 text-right ${cellClass(value, isModel)}`}>
                      {value === null ? (
                        <span title="The discount rate must be above long-term growth">n/a</span>
                      ) : (
                        <FadeNumber>{perShare(value)}</FadeNumber>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <SwipeHint />

      <p className="mt-3 text-xs text-muted">
        The outlined cell is the model above. Discount rate and long-term growth only change the terminal value and
        how future cash is discounted, which is why small changes move the value so much. "n/a" means the discount
        rate isn't above growth, where the terminal value formula breaks down.
      </p>
    </Card>
  )
}
