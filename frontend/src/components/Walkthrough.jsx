import { DEBT_METHODS, countMillions, fiscalYear, millions, percent, perShare } from '../format'
import { Card, SwipeHint } from './Card'

function Step({ number, title, children }) {
  return (
    <div className="flex gap-4 border-t border-line pt-5">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-line bg-surface-2 text-xs font-semibold text-neutral-300">
        {number}
      </div>
      <div className="min-w-0 flex-1">
        <h3 className="font-semibold">{title}</h3>
        <div className="mt-2 space-y-2.5 text-sm text-neutral-300">{children}</div>
      </div>
    </div>
  )
}

// A formula line in monospace so the numbers line up. Wraps on phones, one line on wider screens.
function Formula({ children }) {
  return (
    <p className="overflow-x-auto rounded-lg border border-line bg-surface-2 px-3 py-2 font-mono text-xs leading-relaxed break-words text-neutral-100 sm:whitespace-nowrap">
      {children}
    </p>
  )
}
export default function Walkthrough({ result }) {
  const { forecast, discount_rate: dr, cost_of_debt: cod, terminal, valuation: v, assumptions } = result
  const rate = assumptions.discount_rate.value
  const growth = assumptions.long_term_growth.value
  const baseRevenue = result.history.at(-1).items.revenue.value
  const year1 = forecast[0]
  const year5 = forecast.at(-1)
  const rateEdited = assumptions.discount_rate.source === 'Your input'

  return (
    <Card className="relative space-y-5 overflow-hidden">
      {/* soft spotlight behind the walkthrough */}
      <div aria-hidden="true" className="glow -top-24 left-1/2 h-48 w-2/3 -translate-x-1/2 bg-blue/20" />
      <div className="relative">
        <h2 className="text-lg font-semibold">How we got this number</h2>
        <p className="text-sm text-muted">
          Five steps, using {result.company.name}'s real numbers. Edit an assumption above and watch each step change.
        </p>
      </div>

      <Step number={1} title="Forecast free cash flow for 5 years">
        <p>
          Start from {fiscalYear(result.base_year)} revenue, grow it each year, and work down to the cash the
          business produces: <strong>operating income × (1 − tax rate) + D&A − capex − increase in working
          capital</strong>.
        </p>
        <Formula>
          Year 1 revenue: {millions(baseRevenue)} × (1 + {percent(year1.growth, 2)}) = {millions(year1.revenue)}
        </Formula>
        <Formula>
          Year 1 FCF: {millions(year1.operating_income)} × (1 − {percent(assumptions.tax_rate.value)}) +{' '}
          {millions(year1.depreciation_amortization)} − {millions(year1.capex)}{' '}
          {/* A negative increase (cash released) reads better as "+ $345M" than "− −$345M". */}
          {year1.change_in_working_capital > 0 ? '−' : '+'} {millions(Math.abs(year1.change_in_working_capital))} ={' '}
          {millions(year1.free_cash_flow)}
        </Formula>
        <p className="text-xs text-muted">
          Working capital is the cash tied up in running the business day to day: what customers owe and stock on
          the shelves, minus what the company owes its suppliers. Here it's{' '}
          {assumptions.working_capital_pct_revenue.value === null
            ? 'not reported, so it is left out'
            : <>{percent(assumptions.working_capital_pct_revenue.value)} of revenue, so it changes by that share of
              each year's revenue increase{assumptions.working_capital_pct_revenue.value < 0 &&
                '. It is negative (suppliers fund the business), so growth frees up cash and the subtraction adds to free cash flow'}</>}.
        </p>
        <div className="overflow-x-auto">
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className="text-muted">
                <th className="py-1 pr-3 text-left font-normal">Year</th>
                {['Growth', 'Revenue', 'Operating income', 'Tax', 'D&A', 'Capex', 'Working capital', 'Free cash flow'].map((h) => (
                  <th key={h} className="px-2 py-1 text-right font-normal whitespace-nowrap">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {forecast.map((row) => (
                <tr key={row.year} className="border-t border-line">
                  <td className="py-1 pr-3">{row.year}</td>
                  <td className="px-2 py-1 text-right">{percent(row.growth, 2)}</td>
                  <td className="px-2 py-1 text-right">{millions(row.revenue)}</td>
                  <td className="px-2 py-1 text-right">{millions(row.operating_income)}</td>
                  <td className="px-2 py-1 text-right">{millions(-row.taxes)}</td>
                  <td className="px-2 py-1 text-right">{millions(row.depreciation_amortization)}</td>
                  <td className="px-2 py-1 text-right">{millions(-row.capex)}</td>
                  <td className="px-2 py-1 text-right">{millions(-row.change_in_working_capital)}</td>
                  <td className="px-2 py-1 text-right font-medium text-neutral-100">{millions(row.free_cash_flow)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <SwipeHint />
      </Step>

      <Step number={2} title="Discount each year back to today">
        <p>
          A dollar in the future is worth less than a dollar today, so each year's cash flow is divided by
          (1 + discount rate) once for every year we wait.
        </p>
        {rateEdited ? (
          <p>You set the discount rate to <strong>{percent(rate, 2)}</strong>
            {dr.wacc !== null && ` (the calculated WACC was ${percent(dr.wacc, 2)})`}.</p>
        ) : dr.wacc === null ? (
          <p>No beta was available, so the discount rate is the {percent(rate, 2)} fallback.</p>
        ) : (
          <>
            <p>The discount rate is the <strong>WACC</strong>, a blend of what shareholders and lenders expect:</p>
            <Formula>
              Cost of equity (CAPM): {percent(dr.risk_free_rate, 2)} + {dr.beta.toFixed(2)} × {percent(dr.equity_risk_premium, 1)} = {percent(dr.cost_of_equity, 2)}
            </Formula>
            <Formula>
              Cost of debt: {percent(dr.risk_free_rate, 2)} + {percent(cod.spread, 2)} spread = {percent(cod.pre_tax_kd, 2)},
              after tax {percent(cod.after_tax_kd, 2)}
            </Formula>
            <p className="text-xs text-muted">
              Spread from {DEBT_METHODS[cod.method_used]}
              {cod.rating && ` (${cod.rating}`}
              {cod.coverage_ratio !== null && `, coverage ${cod.coverage_ratio.toFixed(1)}×`}
              {cod.rating && ')'}.
              {cod.flags.length > 0 && ` Flags: ${cod.flags.join('; ')}.`}
            </p>
            <Formula>
              WACC: {percent(dr.equity_weight)} × {percent(dr.cost_of_equity, 2)} + {percent(dr.debt_weight)} × {percent(dr.after_tax_cost_of_debt, 2)} = {percent(dr.wacc, 2)}
            </Formula>
            <p className="text-xs text-muted">
              Weights: market cap {millions(dr.market_cap)} vs. debt {millions(dr.debt)}.
            </p>
          </>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-xs tabular-nums">
            <thead>
              <tr className="text-muted">
                <th className="py-1 pr-3 text-left font-normal">Year</th>
                <th className="px-2 py-1 text-right font-normal">Free cash flow</th>
                <th className="px-2 py-1 text-right font-normal whitespace-nowrap">÷ (1 + {percent(rate, 2)})^year</th>
                <th className="px-2 py-1 text-right font-normal">Value today</th>
              </tr>
            </thead>
            <tbody>
              {forecast.map((row) => (
                <tr key={row.year} className="border-t border-line">
                  <td className="py-1 pr-3">{row.year}</td>
                  <td className="px-2 py-1 text-right">{millions(row.free_cash_flow)}</td>
                  <td className="px-2 py-1 text-right">× {row.discount_factor.toFixed(4)}</td>
                  <td className="px-2 py-1 text-right">{millions(row.present_value)}</td>
                </tr>
              ))}
              <tr className="border-t border-line font-medium text-neutral-100">
                <td className="py-1 pr-3" colSpan={3}>Total for years 1–5</td>
                <td className="px-2 py-1 text-right">{millions(v.sum_pv_cash_flows)}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <SwipeHint />
      </Step>

      <Step number={3} title="Add the terminal value (all years after year 5)">
        <p>
          The company doesn't stop after year 5. We assume cash flow then grows at {percent(growth, 1)} a year
          forever, and value all of it in one formula: next year's cash flow ÷ (discount rate − growth).
        </p>
        <Formula>
          {millions(year5.free_cash_flow)} × (1 + {percent(growth, 1)}) ÷ ({percent(rate, 2)} − {percent(growth, 1)}) = {millions(terminal.value)}
        </Formula>
        <Formula>
          Value today: {millions(terminal.value)} ÷ (1 + {percent(rate, 2)})^5 = {millions(terminal.present_value)}
        </Formula>
        {v.terminal_share_of_value !== null && v.enterprise_value > 0 && (
          <p>That's <strong>{percent(v.terminal_share_of_value, 0)}</strong> of the total value.</p>
        )}
      </Step>

      <Step number={4} title="Subtract debt, add cash → equity value">
        <p>
          Years 1–5 plus the terminal value is what the whole business is worth (<strong>enterprise value</strong>).
          Lenders get paid first, and cash in the bank belongs to shareholders, so:
        </p>
        <Formula>
          Enterprise value: {millions(v.sum_pv_cash_flows)} + {millions(v.pv_terminal_value)} = {millions(v.enterprise_value)}
        </Formula>
        <Formula>
          Equity value: {millions(v.enterprise_value)} − {millions(v.debt)} debt + {millions(v.cash)} cash = {millions(v.equity_value)}
        </Formula>
      </Step>

      <Step number={5} title="Divide by shares → value per share, compare to price">
        <Formula>
          {millions(v.equity_value)} ÷ {countMillions(v.diluted_shares)} shares = {perShare(v.value_per_share)} per share
        </Formula>
        {v.upside !== null && (
          <p>
            Compared with the price of {perShare(v.price)}, that's{' '}
            <strong className={v.upside >= 0 ? 'text-green-400' : 'text-red-400'}>
              {v.upside >= 0 ? '+' : ''}{percent(v.upside)}
            </strong>
            . {v.upside >= 0
              ? 'The model says the shares are worth more than the price, if the assumptions hold.'
              : 'The model says the shares are worth less than the price. The market may expect more growth or a lower discount rate than these assumptions.'}
          </p>
        )}
      </Step>
    </Card>
  )
}
