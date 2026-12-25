import { Bar, BarChart, CartesianGrid, ReferenceLine, XAxis, YAxis } from "recharts";
import type { Locale } from "./api";
import { ChartContainer, ChartLegend, ChartLegendContent, ChartTooltip, ChartTooltipContent } from "./components/ui/chart";

type Point = { key: string; name: string; captured_sales_minor: number; settled_sale_refunds_minor: number };

/** Money taken above the line, refunds below it. The arrow keys walk through the bars; the table on the page holds the same numbers. */
export function RevenueChart({ locale, currency, money, points }: { locale: Locale; currency: string; money: (minor: number) => string; points: Point[] }) {
  const vi = locale === "vi";
  const config = {
    taken: { label: vi ? "Đã thu" : "Taken", color: "var(--inverse)" },
    refunded: { label: vi ? "Đã hoàn" : "Refunded", color: "var(--destructive)" },
  };
  const short = new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 1 });
  const tick = { fill: "var(--muted)" };
  // A small sum beside a large one still shows. The value passed here is the end of the stack, so the sum itself is looked up.
  const bar = (sum: "captured_sales_minor" | "settled_sale_refunds_minor") => ({ stackId: "money", maxBarSize: 40, isAnimationActive: false, minPointSize: (_: unknown, index: number) => points[index]?.[sum] ? 3 : 0 });
  return <ChartContainer config={config} className="revenue-chart">
    <BarChart data={points.map((point) => ({ name: point.name, taken: point.captured_sales_minor, refunded: -point.settled_sale_refunds_minor }))} stackOffset="sign" margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
      aria-label={vi ? "Biểu đồ tiền đã thu và đã hoàn. Dùng phím mũi tên để xem từng cột; bảng bên dưới có cùng số liệu." : "Chart of money taken and refunded. Use the arrow keys to read each bar; the table below holds the same numbers."}>
      <CartesianGrid vertical={false} />
      <XAxis dataKey="name" tick={tick} tickLine={false} axisLine={false} tickMargin={8} minTickGap={16} tickFormatter={(name: string) => name.split(" – ")[0]} />
      <YAxis width="auto" tick={tick} tickLine={false} axisLine={false} tickFormatter={(minor: number) => short.format(minor / (currency === "VND" ? 1 : 100))} />
      <ReferenceLine y={0} stroke="var(--border)" />
      <ChartTooltip isAnimationActive={false} content={<ChartTooltipContent className="revenue-tip" formatter={(value, name) => <>
        <span className="revenue-dot" style={{ background: `var(--color-${name})` }} />{config[name as keyof typeof config].label}<b>{money(Math.abs(Number(value)))}</b>
      </>} labelFormatter={(_, payload) => payload[0]?.payload.name} />} />
      <ChartLegend verticalAlign="top" itemSorter={null} content={<ChartLegendContent />} />
      <Bar dataKey="taken" fill="var(--color-taken)" {...bar("captured_sales_minor")} />
      <Bar dataKey="refunded" fill="var(--color-refunded)" {...bar("settled_sale_refunds_minor")} />
    </BarChart>
  </ChartContainer>;
}
