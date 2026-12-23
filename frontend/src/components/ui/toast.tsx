import * as React from "react"
import { Toast } from "@astryxdesign/core/Toast"
import { useTranslator } from "@astryxdesign/core/i18n"

type ToastInput = { title: React.ReactNode; description?: React.ReactNode; type?: "error"; action?: React.ReactNode }
type Shown = ToastInput & { id: number }

let show: ((options: ToastInput) => void) | undefined
let next = 0

/** `toast.add({ title })` works anywhere once `<Toaster>` is mounted. An error stays until it is closed. */
const toast = {
  add(options: ToastInput) {
    show?.(options)
  },
}

/**
 * Astryx's ToastViewport copies each toast's text into hidden page-wide live regions and leaves an empty
 * role="alert" behind. This region stays mounted and is itself the polite live region, so a screen reader
 * hears each toast once from the card on screen, and the page has no stray alert.
 * shortcut: no exit animation, F6 jump or rehosting above an open modal; use ToastViewport again if Astryx
 * lets an app own the announcement.
 */
function Toaster() {
  const t = useTranslator()
  const [toasts, setToasts] = React.useState<Shown[]>([])
  React.useEffect(() => {
    show = (options) => setToasts((all) => [...all, { ...options, id: next++ }])
    return () => { show = undefined }
  }, [])
  return (
    <div role="region" aria-label={t("@astryx.toast.viewport")} aria-live="polite"
      className="pointer-events-none fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-sm flex-col gap-2 sm:right-4 sm:left-auto sm:mx-0 sm:w-full">
      {toasts.map(({ id, title, description, type, action }) => (
        <div key={id} className="pointer-events-auto">
          <Toast type={type ?? "info"} body={description ? <><b>{title}</b><br />{description}</> : title} endContent={action}
            isAutoHide={type !== "error"} autoHideDuration={5000}
            onDismiss={() => setToasts((all) => all.filter((shown) => shown.id !== id))} />
        </div>
      ))}
    </div>
  )
}

export { Toaster, toast }
