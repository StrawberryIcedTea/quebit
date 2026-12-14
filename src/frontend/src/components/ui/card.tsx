"use client"

import * as React from "react"
import { Collapsible as CollapsiblePrimitive, Tabs as TabsPrimitive } from "radix-ui"
import { ChevronDown } from "lucide-react"

import { cn } from "@/lib/utils"

/**
 * Card. A titled card has a compact header strip: small bold title on a
 * slightly darker band with a rule beneath it. Pass `collapsible` to make the
 * header a toggle with an arrow at the far right; only cards that benefit
 * from folding away should ask for it.
 */
const CardContext = React.createContext<{ collapsible: boolean }>({ collapsible: false })
const FOLD =
  "overflow-hidden data-[state=closed]:animate-collapsible-up data-[state=open]:animate-collapsible-down"
/** A collapsible card keeps its own gap and bottom padding at zero and lets
 * the folding content carry that spacing, so it shrinks with the animation
 * instead of snapping away the moment the card closes. */
const FOLD_PAD = "py-(--card-spacing)"
/** The folding content loses its bottom padding only when a footer follows it. */
const FOLD_BEFORE_FOOTER = "[&:has(+[data-slot=card-footer-fold])>div]:pb-0"

function Card({
  className,
  size = "default",
  collapsible = false,
  defaultOpen = true,
  open,
  onOpenChange,
  ...props
}: React.ComponentProps<"div"> & {
  size?: "default" | "sm"
  /** Fold the content away behind the header; the header shows an arrow. */
  collapsible?: boolean
  defaultOpen?: boolean
  open?: boolean
  onOpenChange?: (open: boolean) => void
}) {
  const classes = cn(
    // Only the card's own header and footer shape it: a card nested inside
    // (a live block in a document, a tile in a panel) must not leak upward.
    "group/card flex flex-col gap-(--card-spacing) overflow-hidden rounded-xl bg-card py-(--card-spacing) text-sm text-card-foreground ring-1 ring-foreground/10 [--card-spacing:--spacing(4)] has-[>[data-slot=card-footer]]:pb-0 has-[>[data-slot=card-footer-fold]]:pb-0 has-[>img:first-child]:pt-0 data-[size=sm]:[--card-spacing:--spacing(3)] *:[img:first-child]:rounded-t-xl *:[img:last-child]:rounded-b-xl",
    // A strip header sits flush with the top edge; a folded card ends at its header.
    "has-[>[data-slot=card-header][data-variant=strip]]:pt-0",
    // Tabs in the header come wrapped in a `contents` element, so the header
    // is not a direct child; the tab strip still sits flush with the top.
    "has-data-[slot=card-tabs]:pt-0",
    collapsible && "gap-0 pb-0 has-data-[slot=card-footer]:pb-0",
    className
  )
  if (collapsible) {
    return (
      <CardContext.Provider value={{ collapsible: true }}>
        <CollapsiblePrimitive.Root
          data-slot="card"
          data-size={size}
          className={classes}
          defaultOpen={defaultOpen}
          open={open}
          onOpenChange={onOpenChange}
          {...props}
        />
      </CardContext.Provider>
    )
  }
  return <div data-slot="card" data-size={size} className={classes} {...props} />
}

function CardHeader({
  className,
  variant = "strip",
  children,
  ...props
}: React.ComponentProps<"div"> & {
  /** `strip` (default): the compact darker band with a rule. `plain`: the old
   * padded header, for tiles whose header is their whole body (stat cards). */
  variant?: "strip" | "plain"
}) {
  const { collapsible } = React.useContext(CardContext)
  const header = (
    <div
      data-slot="card-header"
      data-variant={variant}
      className={cn(
        "group/card-header @container/card-header grid auto-rows-min items-center gap-0.5 rounded-t-xl px-(--card-spacing) has-data-[slot=card-action]:grid-cols-[1fr_auto] has-data-[slot=card-description]:grid-rows-[auto_auto]",
        variant === "strip" && "border-b bg-muted/50 py-2 group-data-[state=closed]/card:border-b-0",
        variant === "plain" && "items-start gap-1 [.border-b]:pb-(--card-spacing)",
        collapsible && "cursor-pointer select-none grid-cols-[1fr_auto] has-data-[slot=card-action]:grid-cols-[1fr_auto_auto]",
        className
      )}
      {...props}
    >
      {children}
      {collapsible ? (
        <ChevronDown
          aria-hidden
          className="col-start-[-1] row-span-2 row-start-1 size-4 self-center justify-self-end text-muted-foreground transition-transform group-data-[state=closed]/card:-rotate-90"
        />
      ) : null}
    </div>
  )
  if (!collapsible) return header
  return <CollapsiblePrimitive.Trigger asChild>{header}</CollapsiblePrimitive.Trigger>
}

/**
 * Tabs in place of a title. `CardTabs` is a Radix tabs list that sits in the
 * header strip at the standard header height; each `CardTab` is a small bold
 * label with an underline on the header's rule when active. Wrap the card (or
 * its header and content) in `Tabs` from ui/tabs to control the value.
 */
function CardTabs({ className, ...props }: React.ComponentProps<typeof TabsPrimitive.List>) {
  return (
    <TabsPrimitive.List
      data-slot="card-tabs"
      className={cn("col-start-1 row-start-1 -my-2 flex h-auto items-stretch gap-4 self-stretch", className)}
      {...props}
    />
  )
}

function CardTab({ className, ...props }: React.ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      data-slot="card-tab"
      className={cn(
        "relative inline-flex items-center gap-1.5 py-2 font-heading text-xs leading-snug font-semibold whitespace-nowrap text-muted-foreground transition-colors outline-none select-none hover:text-foreground focus-visible:text-foreground data-[state=active]:text-foreground disabled:pointer-events-none disabled:opacity-50",
        // The underline sits on the header's bottom rule.
        "after:absolute after:inset-x-0 after:-bottom-px after:h-0.5 after:rounded-full after:bg-foreground after:opacity-0 after:transition-opacity data-[state=active]:after:opacity-100",
        className
      )}
      {...props}
    />
  )
}

function CardTitle({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-title"
      className={cn(
        "col-start-1 row-start-1 font-heading text-xs leading-snug font-semibold",
        className
      )}
      {...props}
    />
  )
}

function CardDescription({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="card-description"
      className={cn("col-start-1 row-start-2 text-xs text-muted-foreground", className)}
      {...props}
    />
  )
}

function CardAction({ className, onClick, ...props }: React.ComponentProps<"div">) {
  const { collapsible } = React.useContext(CardContext)
  return (
    <div
      data-slot="card-action"
      className={cn(
        "col-start-2 row-span-2 row-start-1 self-center justify-self-end",
        className
      )}
      onClick={(e) => {
        // Buttons in the header act on the card, they don't fold it.
        if (collapsible) e.stopPropagation()
        onClick?.(e)
      }}
      {...props}
    />
  )
}

function CardContent({
  className,
  flush = false,
  ...props
}: React.ComponentProps<"div"> & {
  /** Butt the content against the header rule with no gap above it, for a
   * full-bleed body such as a map or a table. */
  flush?: boolean
}) {
  const { collapsible } = React.useContext(CardContext)
  const content = (
    <div
      data-slot="card-content"
      className={cn("px-(--card-spacing)", flush && "px-0", !collapsible && flush && "-mt-(--card-spacing)", className)}
      {...props}
    />
  )
  if (!collapsible) return content
  return (
    <CollapsiblePrimitive.Content className={cn(FOLD, FOLD_BEFORE_FOOTER)}>
      <div className={cn(FOLD_PAD, flush && "pt-0")}>{content}</div>
    </CollapsiblePrimitive.Content>
  )
}

function CardFooter({ className, ...props }: React.ComponentProps<"div">) {
  const { collapsible } = React.useContext(CardContext)
  const footer = (
    <div
      data-slot="card-footer"
      className={cn(
        "flex items-center rounded-b-xl border-t bg-muted/50 p-(--card-spacing)",
        className
      )}
      {...props}
    />
  )
  if (!collapsible) return footer
  return (
    <CollapsiblePrimitive.Content data-slot="card-footer-fold" className={FOLD}>
      {footer}
    </CollapsiblePrimitive.Content>
  )
}

export {
  Card,
  CardHeader,
  CardTabs,
  CardTab,
  CardFooter,
  CardTitle,
  CardAction,
  CardDescription,
  CardContent,
}
