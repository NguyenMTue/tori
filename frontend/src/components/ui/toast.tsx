import * as React from "react"
import { ToastViewport, useToast, type ToastOptions } from "@astryxdesign/core/Toast"

type ToastInput = { title: React.ReactNode; description?: React.ReactNode; type?: "error"; action?: React.ReactNode }

let show: ((options: ToastOptions) => void) | undefined

/** `toast.add({ title })` works anywhere below or beside `<Toaster>`. An error stays until it is closed. */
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

function Toaster({ children }: { children?: React.ReactNode }) {
  return <ToastViewport><Bridge />{children}</ToastViewport>
}

export { Toaster, toast }
