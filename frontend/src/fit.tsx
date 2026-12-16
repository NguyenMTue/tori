import { useState } from "react";
import type { FormEvent } from "react";
import type { Locale } from "./api";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { NativeSelect, NativeSelectOption } from "./components/ui/native-select";

type SizeRange = { size: string; min_cm: number; max_cm: number };
type Result = {
  chart: { name: string; source_url: string; ranges: SizeRange[] };
  matches: SizeRange[];
  overlap: boolean;
  borderline_sizes: string[];
};

const models = [
  ["road", "Giant Defy Advanced 2 (2026)"], ["city", "Giant Escape Disc 2 (2025)"],
  ["mountain", "Giant Talon 1 (2027)"], ["gravel", "Giant Revolt 2 (2026)"],
];

export function FitFinder({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const [model, setModel] = useState("road");
  const [height, setHeight] = useState("");
  const [result, setResult] = useState<Result>();
  const [status, setStatus] = useState<"idle" | "loading" | "error">("idle");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setStatus("loading");
    setResult(undefined);
    try {
      const query = new URLSearchParams({ model, height_cm: height });
      const response = await fetch(`/api/fit?${query}`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      setResult(await response.json() as Result);
      setStatus("idle");
    } catch {
      setStatus("error");
    }
  }

  return <section className="fit-page">
    <h1>{vi ? "Tìm cỡ xe." : "Find my fit."}</h1>
    <p>{vi ? "Tra cỡ xe theo chiều cao dựa trên bảng công bố của từng mẫu tham khảo." : "Look up sizes by height using the published chart for each reference model."}</p>
    <form className="fit-form" onSubmit={(event) => void submit(event)}>
      <label htmlFor="fit-model">{vi ? "Mẫu tham khảo" : "Reference model"}</label>
      <NativeSelect id="fit-model" value={model} disabled={status === "loading"} onChange={(event) => { setModel(event.target.value); setResult(undefined); }}>
        {models.map(([id, name]) => <NativeSelectOption key={id} value={id}>{name}</NativeSelectOption>)}
      </NativeSelect>
      <label htmlFor="fit-height">{vi ? "Chiều cao (cm)" : "Height (cm)"}</label>
      <Input id="fit-height" type="number" inputMode="decimal" step="any" min=".01" required value={height}
        disabled={status === "loading"} onChange={(event) => { setHeight(event.target.value); setResult(undefined); }} />
      <Button type="submit" disabled={status === "loading"}>{vi ? "Tra cỡ xe" : "Check size"}</Button>
    </form>
    {status === "loading" && <p role="status">{vi ? "Đang tra cỡ xe…" : "Checking size…"}</p>}
    {status === "error" && <p role="status">{vi ? "Chưa tra được cỡ xe. Hãy thử lại." : "Could not check sizes. Try again."}</p>}
    {result && <section className="fit-result" aria-live="polite">
      <h2>{vi ? "Kết quả theo chiều cao" : "Height chart results"}</h2>
      {result.overlap && <p>{vi ? "Nhiều cỡ có khoảng chiều cao trùng nhau. Hãy thử các cỡ phù hợp." : "Published ranges overlap. Try the matching sizes in person."}</p>}
      {!!result.borderline_sizes.length && <p>{vi ? "Chiều cao nằm đúng ranh giới của cỡ" : "Your height is at a published boundary for"} <strong>{result.borderline_sizes.join(", ")}</strong>.</p>}
      {result.matches.length ? <ul>{result.matches.map((row) => <li key={row.size}><strong>{row.size}</strong> <span>{row.min_cm}–{row.max_cm} cm</span></li>)}</ul>
        : <p>{vi ? "Chiều cao nằm ngoài khoảng công bố của mẫu này." : "Your height falls outside the published ranges for this model."}</p>}
      <a href={result.chart.source_url}>{vi ? "Bảng chiều cao của hãng" : "Manufacturer’s height chart"} · {result.chart.name}</a>
    </section>}
  </section>;
}
