import * as React from "react"
import { Switch as AstryxSwitch } from "@astryxdesign/core/Switch"

type SwitchProps = {
  checked: boolean
  onCheckedChange?: (checked: boolean) => void
  /** Without it the label around the switch gives the name. */
  "aria-label"?: string
  "aria-labelledby"?: string
  name?: string
  disabled?: boolean
  disabledReason?: string
  loading?: boolean
  size?: "sm" | "default"
  className?: string
}

function Switch({ checked, onCheckedChange, "aria-label": name, "aria-labelledby": namedBy, name: field, disabled, disabledReason, loading, size, className }: SwitchProps) {
  const id = React.useId()
  return (
    <>
      <AstryxSwitch
        data-slot="switch"
        // Astryx's input is a native checkbox; the attribute repeats its state for code that reads it.
        ref={(input) => input?.setAttribute("aria-checked", String(checked))}
        className={className}
        // For `.hint`: focus sits on the hidden input, so the field around it shows the name.
        data-hint={name}
        label=""
        isLabelHidden
        aria-labelledby={name ? id : namedBy}
        value={checked}
        onChange={onCheckedChange}
        htmlName={field}
        isDisabled={disabled}
        disabledMessage={disabledReason}
        isLoading={loading}
        size={size === "sm" ? "sm" : "md"}
      />
      {name && <span id={id} hidden>{name}</span>}
    </>
  )
}

export { Switch }
