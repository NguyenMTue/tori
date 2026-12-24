import * as React from "react"
import { FieldStatus, inputStatusBorderStyles, inputWrapperStyles } from "@astryxdesign/core/Field"
import { useMergedRefs } from "@astryxdesign/core/hooks"
import { useTooltip } from "@astryxdesign/core/Tooltip"
import * as stylex from "@stylexjs/stylex"
import { cn } from "cn"

/** What Astryx adds to a native field: its paint, an error under it and the reason why it is disabled. */
export type FieldStates = {
  error?: string
  disabledReason?: string
}

/**
 * Astryx's own TextInput has to be controlled, brings its own label and has no date, time or number type.
 * The forms here are native (FormData, required, min), so the element stays native and takes Astryx's field styles.
 */
export function useField({ error, disabledReason, disabled, ...aria }: FieldStates & { disabled?: boolean; "aria-describedby"?: string; "aria-invalid"?: React.AriaAttributes["aria-invalid"] }) {
  const id = React.useId()
  const reason = useTooltip({ isEnabled: !!(disabled && disabledReason), focusTrigger: "always" })
  const explained = !!(disabled && disabledReason)
  const invalid = error ? true : aria["aria-invalid"]
  return {
    ref: reason.ref,
    className: stylex.props(
      inputWrapperStyles.base,
      inputWrapperStyles.textField,
      disabled && inputWrapperStyles.disabled,
      invalid && invalid !== "false" && inputStatusBorderStyles.error,
    ).className,
    aria: {
      "aria-invalid": invalid,
      "aria-describedby": cn(aria["aria-describedby"], error && id, explained && reason.describedBy) || undefined,
    },
    after: <>
      {error && <FieldStatus type="error" message={error} id={id} variant="detached" />}
      {explained && reason.renderTooltip(disabledReason)}
    </>,
  }
}

function Input({ className, error, disabledReason, ref, ...props }: React.ComponentProps<"input"> & FieldStates) {
  const field = useField({ error, disabledReason, disabled: props.disabled, "aria-describedby": props["aria-describedby"], "aria-invalid": props["aria-invalid"] })
  return (
    <>
      <input
        data-slot="input"
        {...props}
        {...field.aria}
        ref={useMergedRefs(ref, field.ref)}
        className={cn("astryx-text-input", field.className, "static inline-block w-full", className)}
      />
      {field.after}
    </>
  )
}

export { Input }
