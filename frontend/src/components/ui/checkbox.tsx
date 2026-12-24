import * as React from "react"
import { CheckboxInput } from "@astryxdesign/core/CheckboxInput"

type CheckboxProps = {
  checked?: boolean
  defaultChecked?: boolean
  onCheckedChange?: (checked: boolean) => void
  /** Without it the label around the box gives the name. */
  "aria-label"?: string
  "aria-labelledby"?: string
  name?: string
  value?: string
  disabled?: boolean
  disabledReason?: string
  error?: string
  className?: string
}

function Checkbox({ checked, defaultChecked = false, onCheckedChange, "aria-label": name, "aria-labelledby": namedBy, name: field, value = "on", disabled, disabledReason, error, className }: CheckboxProps) {
  const id = React.useId()
  const [own, setOwn] = React.useState(defaultChecked)
  const on = checked ?? own
  return (
    <>
      <CheckboxInput
        data-slot="checkbox"
        className={className}
        label=""
        isLabelHidden
        aria-labelledby={name ? id : namedBy}
        value={on}
        onChange={(next) => { setOwn(next); onCheckedChange?.(next) }}
        isDisabled={disabled}
        disabledMessage={disabledReason}
        status={error ? { type: "error", message: error } : undefined}
      />
      {name && <span id={id} hidden>{name}</span>}
      {/* Astryx always submits "on"; a group such as the delivery days needs the value of each box. */}
      {field && on && !disabled && <input type="hidden" name={field} value={value} />}
    </>
  )
}

export { Checkbox }
