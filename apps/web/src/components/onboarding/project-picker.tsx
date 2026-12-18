"use client";
import { Field } from "@/components/ui/form";
import { Lookup, LookupAutoSubmit } from "@/components/ui/lookup";

/**
 * Project selector for the Import Center. Choosing a project opens it at once (no extra
 * button) on its starting page, so the project tabs are never hidden behind a forgotten click.
 */
export function ProjectPicker({
  action,
  label,
  newLabel,
  projects,
  value,
}: {
  action: string;
  label: string;
  newLabel: string;
  projects: { id: string; label: string }[];
  value: string;
}) {
  return (
    <form action={action} className="flex flex-wrap items-end gap-3">
      <LookupAutoSubmit.Provider value>
        <Field label={label} className="min-w-64">
          <Lookup
            name="project"
            defaultValue={value}
            emptyOption={newLabel}
            options={projects.map((p) => ({ value: p.id, label: p.label }))}
          />
        </Field>
      </LookupAutoSubmit.Provider>
      <noscript>
        <button type="submit">OK</button>
      </noscript>
    </form>
  );
}
