// Caveats about the result: the industry warning plus the model's own warnings.
export default function Warnings({ industryWarning, warnings }) {
  const all = [industryWarning, ...warnings].filter(Boolean)
  if (all.length === 0) return null

  return (
    <section className="rounded-2xl border border-amber-300/15 bg-amber-300/[0.04] p-5 sm:p-6">
      <h2 className="font-semibold text-amber-200">Read before trusting this number</h2>
      <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-amber-100/80">
        {all.map((warning) => <li key={warning}>{warning}</li>)}
      </ul>
    </section>
  )
}
