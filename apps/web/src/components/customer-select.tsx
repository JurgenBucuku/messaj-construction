import type { CustomerRow } from "@/lib/api";
import { Lookup } from "./ui/lookup";

/** Searchable customer picker: type a name, phone or e-mail and pick from the list. */
export function CustomerSelect({
  customers,
  name = "customer_id",
  required = true,
  defaultValue,
  placeholder,
}: {
  customers: CustomerRow[];
  name?: string;
  required?: boolean;
  defaultValue?: string;
  placeholder: string;
}) {
  return (
    <Lookup
      name={name}
      required={required}
      defaultValue={defaultValue ?? ""}
      placeholder={placeholder}
      emptyOption={required ? undefined : placeholder}
      options={customers.map((c) => ({
        value: c.id,
        label: c.display_name,
        description: c.phone ?? undefined,
        keywords: [c.email ?? ""],
      }))}
    />
  );
}
