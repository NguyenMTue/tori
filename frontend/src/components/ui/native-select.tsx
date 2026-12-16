import * as React from "react"
import { cn } from "cn"

function NativeSelect({ className, ...props }: React.ComponentProps<"select">) {
  return (
    <span
      className={cn("block min-w-0 has-[select:disabled]:opacity-50", className)}
      data-slot="native-select-wrapper"
    >
      <select data-slot="native-select" className="w-full" {...props} />
    </span>
  )
}

function NativeSelectOption(props: React.ComponentProps<"option">) {
  return <option data-slot="native-select-option" {...props} />
}

export { NativeSelect, NativeSelectOption }
