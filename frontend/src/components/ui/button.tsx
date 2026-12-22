import { Button as ButtonPrimitive } from "@base-ui/react/button"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "cn"

const buttonVariants = cva(
  "group/button select-none [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      // tokens.css draws the default button by data-variant; the others share the plain look.
      variant: { default: "", outline: "", secondary: "", ghost: "", link: "" },
      size: {
        default: "",
        xs: "[&_svg:not([class*='size-'])]:size-3",
        sm: "[&_svg:not([class*='size-'])]:size-3.5",
        lg: "",
        icon: "w-8",
        "icon-xs": "w-6 [&_svg:not([class*='size-'])]:size-3",
        "icon-sm": "w-7",
        "icon-lg": "w-9",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive
      data-slot="button"
      data-variant={variant}
      className={cn(props.render && "button", buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
