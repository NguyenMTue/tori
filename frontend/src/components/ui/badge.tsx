import * as React from "react"
import { Badge as AstryxBadge } from "@astryxdesign/core/Badge"

const variants = { default: "info", secondary: "neutral", outline: "neutral", success: "success", warning: "warning", destructive: "error" } as const

function Badge({ variant = "default", children, className }: { variant?: keyof typeof variants; children: React.ReactNode; className?: string }) {
  return <AstryxBadge data-slot="badge" variant={variants[variant]} label={children} className={className} />
}

export { Badge }
