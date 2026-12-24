import * as React from "react"
import { Tab, TabList } from "@astryxdesign/core/TabList"

type TabsState = { value: string; choose: (value: string) => void; id: string }
const TabsContext = React.createContext<TabsState | null>(null)

function useTabs() {
  const tabs = React.useContext(TabsContext)
  if (!tabs) throw new Error("Put this inside Tabs")
  return tabs
}

function Tabs({ value, defaultValue = "", onValueChange, ...props }: Omit<React.ComponentProps<"div">, "defaultValue"> & { value?: string; defaultValue?: string; onValueChange?: (value: string) => void }) {
  const [own, setOwn] = React.useState(defaultValue)
  const id = React.useId()
  return (
    <TabsContext value={{ value: value ?? own, choose: (next) => { setOwn(next); onValueChange?.(next) }, id }}>
      <div data-slot="tabs" {...props} />
    </TabsContext>
  )
}

function TabsList({ children, className, "aria-label": name }: { children: React.ReactNode; className?: string; "aria-label"?: string }) {
  const { value, choose } = useTabs()
  return <TabList role="tablist" data-slot="tabs-list" aria-label={name} className={className} value={value} onChange={choose} hasDivider>{children}</TabList>
}

function TabsTrigger({ value, children }: { value: string; children: string }) {
  return <Tab data-slot="tabs-trigger" value={value} label={children} panelId={`${useTabs().id}-${value}`} />
}

function TabsContent({ value, ...props }: React.ComponentProps<"div"> & { value: string }) {
  const tabs = useTabs()
  return <div data-slot="tabs-content" role="tabpanel" id={`${tabs.id}-${value}`} hidden={tabs.value !== value} {...props} />
}

export { Tabs, TabsList, TabsTrigger, TabsContent }
