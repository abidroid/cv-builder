import { cn } from "@/lib/utils"

interface ChoiceProps<T extends string> {
  label: string
  options: Record<T, string>
  value: T
  onChange: (value: T) => void
}

/** A small switch between a few options, all visible at once. */
export function Choice<T extends string>({ label, options, value, onChange }: ChoiceProps<T>) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border p-0.5">
      {(Object.keys(options) as T[]).map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={option === value}
          onClick={() => onChange(option)}
          className={cn(
            "rounded-md px-3 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring",
            option === value ? "bg-muted font-medium" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {options[option]}
        </button>
      ))}
    </div>
  )
}
