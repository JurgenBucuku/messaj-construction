"use client";

import { Plus, Trash2, Wand2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input, Select } from "@/components/ui/form";
import {
  fromCents,
  generate,
  rowCents,
  summarize,
  toLines,
  toRows,
  type GenMethod,
  type Line,
  type Row,
} from "@/lib/terms";
import { cn, formatEuro } from "@/lib/utils";

const AMOUNTS = [
  { key: "bank", method: "BANK" },
  { key: "cash", method: "CASH" },
  { key: "clearing", method: "CLEARING" },
] as const;

/**
 * Agreed payment schedule editor (FR-015): one row per due date with the amount paid by
 * bank and by cash (and by clearing, when allowed), so each due date shows its own split and
 * the totals below follow every change. Each filled-in amount becomes one installment for the
 * API. Writes three hidden fields for the Server Action: schedule_json, settlement_method
 * (derived) and planned_split_json. The API validates the same rules (sum = agreement total,
 * split matches the lines).
 */
export function ScheduleEditor({
  totalCents,
  firstDue,
  initial,
  allowClearing = true,
  onValidChange,
}: {
  totalCents: number;
  firstDue: string;
  initial?: Line[];
  allowClearing?: boolean;
  onValidChange?: (valid: boolean) => void;
}) {
  const t = useTranslations("terms");
  const tp = useTranslations("payment");
  const locale = useLocale();
  const [rows, setRows] = useState<Row[]>(() => toRows(initial ?? []));
  const [downPct, setDownPct] = useState(30);
  const [n, setN] = useState(6);
  const [every, setEvery] = useState(1);
  const [method, setMethod] = useState<GenMethod>("BANK");
  const [bankPct, setBankPct] = useState(50);
  const lines = toLines(rows);
  const sum = summarize(lines, totalCents);

  useEffect(() => onValidChange?.(sum.valid), [sum.valid, onValidChange]);

  const labels = { down: t("downPayment"), installment: (k: number) => t("installmentN", { n: k }) };
  const update = (i: number, patch: Partial<Row>) =>
    setRows((rs) => rs.map((r, k) => (k === i ? { ...r, ...patch } : r)));
  const amounts = allowClearing ? AMOUNTS : AMOUNTS.filter((a) => a.key !== "clearing");
  const genMethods: GenMethod[] = allowClearing ? ["BANK", "CASH", "MIXED", "CLEARING"] : ["BANK", "CASH", "MIXED"];

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-end gap-2 rounded-md border border-dashed border-border p-3">
        <label className="grid gap-1 text-[11px] font-semibold text-muted-foreground">
          {t("downPct")}
          <Input
            type="number"
            min={0}
            max={100}
            value={downPct}
            onChange={(e) => setDownPct(Number(e.target.value))}
            className="h-8 w-20"
          />
        </label>
        <label className="grid gap-1 text-[11px] font-semibold text-muted-foreground">
          {t("count")}
          <Input
            type="number"
            min={0}
            max={120}
            value={n}
            onChange={(e) => setN(Number(e.target.value))}
            className="h-8 w-20"
          />
        </label>
        <label className="grid gap-1 text-[11px] font-semibold text-muted-foreground">
          {t("everyMonths")}
          <Input
            type="number"
            min={1}
            max={12}
            value={every}
            onChange={(e) => setEvery(Number(e.target.value))}
            className="h-8 w-20"
          />
        </label>
        <label className="grid gap-1 text-[11px] font-semibold text-muted-foreground">
          {t("method")}
          <Select
            value={method}
            onChange={(e) => setMethod(e.target.value as GenMethod)}
            className="h-8 w-40"
          >
            {genMethods.map((m) => (
              <option key={m} value={m}>
                {t(`methods.${m}`)}
              </option>
            ))}
          </Select>
        </label>
        {method === "MIXED" && (
          <label className="grid gap-1 text-[11px] font-semibold text-muted-foreground">
            {t("bankPct")}
            <Input
              type="number"
              min={0}
              max={100}
              value={bankPct}
              onChange={(e) => setBankPct(Number(e.target.value))}
              className="h-8 w-20"
            />
          </label>
        )}
        <Button
          type="button"
          size="sm"
          variant="soft"
          disabled={totalCents <= 0}
          onClick={() =>
            setRows(toRows(generate(totalCents, firstDue, downPct, n, every, method, labels, bankPct)))
          }
        >
          <Wand2 aria-hidden /> {t("generate")}
        </Button>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[11px] text-muted-foreground">
              <th className="pb-1 font-semibold">#</th>
              <th className="pb-1 font-semibold">{tp("dueDate")}</th>
              {amounts.map((a) => (
                <th key={a.key} className="pb-1 font-semibold">
                  {tp(a.method)}
                </th>
              ))}
              <th className="pb-1 text-right font-semibold">{t("rowTotal")}</th>
              <th className="pb-1 pl-2 font-semibold">{t("description")}</th>
              <th className="sr-only">{t("remove")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="align-middle">
                <td className="tabular pr-2 text-[11px] text-muted-foreground">{i + 1}</td>
                <td className="py-1 pr-2">
                  <Input
                    type="date"
                    required
                    value={r.due_date}
                    onChange={(e) => update(i, { due_date: e.target.value })}
                    className="h-8 min-w-36"
                    aria-label={tp("dueDate")}
                  />
                </td>
                {amounts.map((a) => (
                  <td key={a.key} className="py-1 pr-2">
                    <Input
                      type="number"
                      min={0.01}
                      step="0.01"
                      value={r[a.key]}
                      placeholder="0.00"
                      onChange={(e) => update(i, { [a.key]: e.target.value })}
                      className="h-8 min-w-28 text-right"
                      aria-label={`${tp(a.method)} · ${tp("dueDate")} ${i + 1}`}
                    />
                  </td>
                ))}
                <td className="tabular py-1 pr-2 text-right text-xs font-semibold whitespace-nowrap">
                  {formatEuro(rowCents(r) / 100, locale)}
                </td>
                <td className="py-1 pr-2 pl-2">
                  <Input
                    value={r.description}
                    maxLength={200}
                    onChange={(e) => update(i, { description: e.target.value })}
                    className="h-8 min-w-32"
                    aria-label={t("description")}
                  />
                </td>
                <td className="py-1 text-right">
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    aria-label={t("remove")}
                    onClick={() => setRows((rs) => rs.filter((_, k) => k !== i))}
                  >
                    <Trash2 aria-hidden />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t border-border text-xs">
              <td />
              <th scope="row" className="py-2 pr-2 text-left font-bold">
                {t("totals")}
              </th>
              {amounts.map((a) => (
                <td key={a.key} className="tabular py-2 pr-2 text-right font-bold whitespace-nowrap">
                  {formatEuro(sum.by[a.method] / 100, locale)}
                </td>
              ))}
              <td
                className={cn(
                  "tabular py-2 pr-2 text-right font-bold whitespace-nowrap",
                  sum.difference !== 0 && "text-destructive",
                )}
              >
                {formatEuro(sum.sum / 100, locale)}
              </td>
              <td colSpan={2} />
            </tr>
          </tfoot>
        </table>
      </div>
      <Button
        type="button"
        size="sm"
        variant="outline"
        className="justify-self-start"
        onClick={() =>
          setRows((rs) => [
            ...rs,
            {
              due_date: rs.at(-1)?.due_date ?? firstDue,
              bank: sum.difference > 0 ? fromCents(sum.difference) : "",
              cash: "",
              clearing: "",
              description: "",
            },
          ])
        }
      >
        <Plus aria-hidden /> {t("addLine")}
      </Button>

      {rows.length > 0 && sum.difference !== 0 && (
        <p role="alert" className="text-xs font-semibold text-destructive">
          {t("mismatch", { diff: formatEuro(sum.difference / 100, locale) })}
        </p>
      )}

      <input
        type="hidden"
        name="schedule_json"
        value={JSON.stringify(
          lines.map((l) => ({
            due_date: l.due_date,
            amount: l.amount,
            method: l.method,
            description: l.description || null,
          })),
        )}
      />
      <input type="hidden" name="settlement_method" value={sum.settlement ?? ""} />
      <input
        type="hidden"
        name="planned_split_json"
        value={JSON.stringify({
          bank: fromCents(sum.by.BANK),
          cash: fromCents(sum.by.CASH),
          clearing: fromCents(sum.by.CLEARING),
        })}
      />
    </div>
  );
}
