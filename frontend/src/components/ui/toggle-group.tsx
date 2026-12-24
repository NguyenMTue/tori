import * as React from "react"
import { useListFocus, useMergedRefs } from "@astryxdesign/core/hooks"

import { Button } from "./button"

type Group = { value: string[]; onValueChange: (value: string[]) => void }
const GroupContext = React.createContext<Group>({ value: [], onValueChange: () => {} })

/** Buttons of which one is pressed; the arrow keys walk them as one tab stop. Pressing that one again asks for an empty choice. */
function ToggleGroup({ value, onValueChange, ref, ...props }: Group & React.ComponentProps<"div">) {
  const { listRef, handleKeyDown, handleFocus } = useListFocus<HTMLDivElement>({ itemSelector: "button", orientation: "horizontal", hasRovingTabIndex: true })
  const refs = useMergedRefs(listRef, ref)
  return (
    <GroupContext value={{ value, onValueChange }}>
      <div ref={refs} role="group" data-slot="toggle-group" className="flex" onKeyDown={handleKeyDown} onFocus={handleFocus} {...props} />
    </GroupContext>
  )
}

function ToggleGroupItem({ value, ...props }: { value: string } & Omit<React.ComponentProps<typeof Button>, "value">) {
  const group = React.use(GroupContext)
  const pressed = group.value.includes(value)
  return <Button data-slot="toggle-group-item" variant="outline" aria-pressed={pressed} onClick={() => group.onValueChange(pressed ? [] : [value])} {...props} />
}

export { ToggleGroup, ToggleGroupItem }
