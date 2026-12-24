import * as React from "react"
import { cn } from "cn"

import { useField, type FieldStates } from "@/components/ui/input"

/** The phone's own list, painted as an Astryx field. */
function NativeSelect({ className, error, disabledReason, ...props }: Omit<React.ComponentProps<"select">, "ref"> & FieldStates) {
  const field = useField({ error, disabledReason, disabled: props.disabled, "aria-describedby": props["aria-describedby"], "aria-invalid": props["aria-invalid"] })
  return (
    <span className={cn("block min-w-0", className)} data-slot="native-select-wrapper">
      <select data-slot="native-select" {...props} {...field.aria} ref={field.ref} className={cn("astryx-selector", field.className, "static inline-block w-full")} />
      {field.after}
    </span>
  )
}

function NativeSelectOption(props: React.ComponentProps<"option">) {
  return <option data-slot="native-select-option" {...props} />
}

export { NativeSelect, NativeSelectOption }
