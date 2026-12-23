import * as React from "react"
import { cn } from "cn"

import { Button } from "@/components/ui/button"
import { AstryxDialog, inBody, OverlayClose, OverlayRoot, OverlayTitle, OverlayTrigger, useMounted, useOverlay, type OverlayProps } from "@/components/ui/overlay"

const DescriptionId = React.createContext<string | undefined>(undefined)

const AlertDialog = (props: OverlayProps) => <OverlayRoot {...props} />
const AlertDialogTrigger = OverlayTrigger

/** A question that a press beside it does not answer. */
function AlertDialogContent({ className, children }: { className?: string; children?: React.ReactNode }) {
  const { open, setOpen, name } = useOverlay()
  const mounted = useMounted(open)
  const description = React.useId()
  if (!mounted) return null
  return inBody(
    <AstryxDialog data-slot="alert-dialog-content" role="alertdialog" purpose="form" className={className} isOpen={open} onOpenChange={setOpen}
      aria-label={name} aria-describedby={description} padding={6} width={400}>
      <DescriptionId value={description}>{children}</DescriptionId>
    </AstryxDialog>, open)
}

function AlertDialogHeader({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="alert-dialog-header" className={cn("mb-4 flex flex-col gap-2", className)} {...props} />
}

function AlertDialogFooter({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="alert-dialog-footer" className={cn("mt-6 flex flex-wrap justify-end gap-2", className)} {...props} />
}

function AlertDialogTitle(props: React.ComponentProps<"h2">) {
  return <OverlayTitle data-slot="alert-dialog-title" {...props} />
}

function AlertDialogDescription({ className, ...props }: React.ComponentProps<"p">) {
  return <p data-slot="alert-dialog-description" id={React.use(DescriptionId)} className={cn("text-muted-foreground", className)} {...props} />
}

const AlertDialogAction = (props: React.ComponentProps<typeof Button>) => <Button data-slot="alert-dialog-action" variant="outline" {...props} />

/** The answer that changes nothing; the question opens on it. */
const AlertDialogCancel = (props: React.ComponentProps<typeof OverlayClose>) => <OverlayClose data-slot="alert-dialog-cancel" data-autofocus {...props} />

export {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
}
