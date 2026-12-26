"use client"

import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import type { ContactInfo } from "@/lib/types"

const FIELDS = [
  { name: "full_name", label: "Full name", autoComplete: "name", type: "text" },
  { name: "email", label: "Email", autoComplete: "email", type: "email" },
  { name: "phone", label: "Phone", autoComplete: "tel", type: "tel" },
  { name: "location", label: "City and country", autoComplete: "off", type: "text" },
] as const

interface ContactFormProps {
  contact: ContactInfo
  onChange: (contact: ContactInfo) => void
}

/** Contact details. They go straight onto the CV; no model that writes or checks sees them. */
export function ContactForm({ contact, onChange }: ContactFormProps) {
  return (
    <section className="space-y-4 rounded-2xl border bg-card p-5">
      <div>
        <h3 className="text-xl">Contact details</h3>
        <p className="text-sm text-muted-foreground">
          Copied onto the CV as you type them. The Writer never sees them.
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {FIELDS.map(({ name, label, autoComplete, type }) => (
          <div key={name} className="space-y-1.5">
            <Label htmlFor={name}>{label}</Label>
            <Input
              id={name}
              type={type}
              autoComplete={autoComplete}
              required={name === "full_name"}
              value={contact[name] ?? ""}
              onChange={(event) => onChange({ ...contact, [name]: event.target.value })}
            />
          </div>
        ))}
        <div className="space-y-1.5 sm:col-span-2">
          <Label htmlFor="links">Links, one per line</Label>
          <Textarea
            id="links"
            rows={2}
            value={contact.links.join("\n")}
            onChange={(event) => onChange({ ...contact, links: event.target.value.split("\n") })}
          />
        </div>
      </div>
    </section>
  )
}
