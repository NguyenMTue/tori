import * as React from "react"
import { cn } from "cn"

import { AstryxDialog, BottomSheet, inBody, OverlayClose, OverlayDescription, OverlayRoot, OverlayTitle, OverlayTrigger, useMounted, useOverlay, type OverlayProps } from "@/components/ui/overlay"
import { useIsMobile } from "@/hooks/use-mobile"

const Dialog = (props: OverlayProps) => <OverlayRoot {...props} />
const DialogTrigger = OverlayTrigger
const DialogClose = OverlayClose

/** A window in the middle of the screen; on a phone it comes up from the bottom. */
function DialogContent({ className, children }: { className?: string; children?: React.ReactNode }) {
  const { open, setOpen, name, describedBy } = useOverlay()
  const phone = useIsMobile()
  const mounted = useMounted(open)
  const shared = { "data-slot": "dialog-content", className, isOpen: open, onOpenChange: setOpen, padding: 6, "aria-describedby": describedBy } as const
  if (!mounted) return null
  return inBody(phone
    ? <BottomSheet {...shared} label={name} height="hug">{children}</BottomSheet>
    : <AstryxDialog {...shared} aria-label={name} width={480}>{children}</AstryxDialog>, open)
}

function DialogHeader({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="dialog-header" className={cn("mb-4 flex flex-col gap-2", className)} {...props} />
}

function DialogFooter({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="dialog-footer" className={cn("mt-6 flex flex-wrap justify-end gap-2", className)} {...props} />
}

function DialogTitle(props: React.ComponentProps<"h2">) {
  return <OverlayTitle data-slot="dialog-title" {...props} />
}

function DialogDescription({ className, ...props }: React.ComponentProps<"p">) {
  return <OverlayDescription data-slot="dialog-description" className={cn("text-muted-foreground", className)} {...props} />
}

export { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger }
