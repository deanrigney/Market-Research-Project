// Caveats about the result: the industry warning plus the model's own warnings.
export default function Warnings({ industryWarning, warnings }) {
  const all = [industryWarning, ...warnings].filter(Boolean)
  if (all.length === 0) return null

  return (
    <section className="rounded border border-amber-700/60 bg-amber-950/30 p-4">
      <h2 className="font-semibold text-amber-300">Read before trusting this number</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-100">
        {all.map((warning) => <li key={warning}>{warning}</li>)}
      </ul>
    </section>
  )
}
