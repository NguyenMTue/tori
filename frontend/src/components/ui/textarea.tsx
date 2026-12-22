import * as React from "react"
import { cn } from "cn"

import { useField, type FieldStates } from "@/components/ui/input"

function Textarea({ className, error, disabledReason, ...props }: Omit<React.ComponentProps<"textarea">, "ref"> & FieldStates) {
  const field = useField({ error, disabledReason, disabled: props.disabled, "aria-describedby": props["aria-describedby"], "aria-invalid": props["aria-invalid"] })
  return (
    <>
      <textarea
        data-slot="textarea"
        {...props}
        {...field.aria}
        ref={field.ref}
        className={cn("astryx-text-area", field.className, "static field-sizing-content w-full", className)}
      />
      {field.after}
    </>
  )
}

export { Textarea }
