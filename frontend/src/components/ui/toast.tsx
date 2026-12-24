import * as React from "react"
import { ToastViewport, useToast, type ToastOptions } from "@astryxdesign/core/Toast"

type ToastInput = { title: React.ReactNode; description?: React.ReactNode; type?: "error"; action?: React.ReactNode }

let show: ((options: ToastOptions) => void) | undefined

/**
 * `toast.add({ title })` works anywhere once `<Toaster>` is mounted. An error stays until it is closed.
 * Astryx's viewport announces each toast through page-wide live regions (the card itself is not live),
 * moves above an open modal, takes F6 and hands focus back when the last toast closes.
 */
const toast = {
  add({ title, description, type = undefined, action }: ToastInput) {
    show?.({ body: description ? <><b>{title}</b><br />{description}</> : title, type: type ?? "info", endContent: action })
  },
}

function Bridge() {
  const open = useToast()
  React.useEffect(() => { show = open; return () => { show = undefined } }, [open])
  return null
}

function Toaster() {
  return <ToastViewport><Bridge /></ToastViewport>
}

export { Toaster, toast }
