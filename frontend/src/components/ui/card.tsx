import * as React from "react"
import { Card as AstryxCard } from "@astryxdesign/core/Card"
import { cn } from "cn"

function Card(props: Omit<React.ComponentProps<"div">, "ref">) {
  return <AstryxCard data-slot="card" {...props} />
}

function CardHeader({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="card-header" className={cn("mb-4 flex flex-wrap items-start gap-x-4 gap-y-1", className)} {...props} />
}

function CardTitle({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="card-title" className={cn("grow font-semibold", className)} {...props} />
}

function CardDescription({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="card-description" className={cn("order-last w-full text-sm text-muted-foreground", className)} {...props} />
}

function CardAction(props: React.ComponentProps<"div">) {
  return <div data-slot="card-action" {...props} />
}

function CardContent(props: React.ComponentProps<"div">) {
  return <div data-slot="card-content" {...props} />
}

function CardFooter({ className, ...props }: React.ComponentProps<"div">) {
  return <div data-slot="card-footer" className={cn("mt-4 flex flex-wrap items-center gap-2", className)} {...props} />
}

export { Card, CardHeader, CardFooter, CardTitle, CardAction, CardDescription, CardContent }
