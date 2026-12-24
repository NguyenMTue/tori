import * as React from "react"
import { cn } from "cn"

import { BottomSheet, Drawer, inBody, OverlayClose, OverlayDescription, OverlayRoot, OverlayTitle, OverlayTrigger, useMounted, useOverlay, type OverlayProps } from "@/components/ui/overlay"

const Sheet = (props: OverlayProps) => <OverlayRoot {...props} />
const SheetTrigger = OverlayTrigger
const SheetClose = OverlayClose

function SheetContent({ side = "right", className, ...props }: { className?: string; style?: React.CSSProperties; children?: React.ReactNode; side?: "right" | "bottom" | "left" }) {
  const { open, setOpen, name, describedBy } = useOverlay()
  const mounted = useMounted(open)
  const shared = { "data-slot": "sheet-content", isOpen: open, onOpenChange: setOpen, label: name, padding: 0, "aria-describedby": describedBy } as const
  if (!mounted) return null
  const content = <div className={cn("flex min-h-full flex-col gap-4 text-sm", className)} {...props} />
  return inBody(side === "bottom"
    ? <BottomSheet {...shared} height="hug">{content}</BottomSheet>
    : <Drawer {...shared} side={side === "left" ? "start" : "end"} width="min(100%, 26rem)">{content}</Drawer>, open)
}

function SheetHeader({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="sheet-header" className={cn("flex flex-col gap-0.5 p-4", className)} {...props} />
}

function SheetFooter({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="sheet-footer" className={cn("mt-auto flex flex-col gap-2 p-4", className)} {...props} />
}

function SheetTitle(props: React.ComponentProps<"h2">) {
  return <OverlayTitle data-slot="sheet-title" {...props} />
}

function SheetDescription({ className, ...props }: React.ComponentProps<"p">) {
  return <OverlayDescription data-slot="sheet-description" className={cn("text-sm text-muted-foreground", className)} {...props} />
}

export { Sheet, SheetTrigger, SheetClose, SheetContent, SheetHeader, SheetFooter, SheetTitle, SheetDescription }
