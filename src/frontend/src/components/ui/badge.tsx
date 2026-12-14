import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { Slot } from "radix-ui"

import { cn } from "@/lib/utils"

/**
 * Badge. Every badge has the same shape: a thin outline in its colour, a
 * faint wash of that colour behind it and a deeper shade of it as text. A
 * variant only picks the colour — brand, grey, or one of the four tones
 * (success, warning, danger, info) — so badges read the same on every page.
 * `category` is for one of several kinds that carry no judgement (a model's
 * categories): pass the kind's colour as `color` and it gets a leading dot. `ghost` and `link`
 * stay textual. Pass `shine` to let a highlight run across the letters every
 * ten seconds, for the one badge on a page that should draw the eye.
 */
const TINTED =
  "border-(--badge-color)/(--badge-edge) bg-(--badge-color)/(--badge-tint) text-(--badge-ink) [a]:hover:bg-(--badge-color)/20"

const badgeVariants = cva(
  "group/badge inline-flex h-5 w-fit shrink-0 items-center justify-center gap-1 overflow-hidden rounded-4xl border border-transparent px-2 py-0.5 text-xs font-semibold whitespace-nowrap transition-all focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 has-data-[icon=inline-end]:pr-1.5 has-data-[icon=inline-start]:pl-1.5 aria-invalid:border-destructive aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 [&>svg]:pointer-events-none [&>svg]:size-3.5!",
  {
    variants: {
      variant: {
        /** Brand: the primary colour. For the chosen, the current, the main one. */
        default: cn("[--badge-color:var(--primary)]", TINTED),
        /** Grey: a fact that carries no judgement (a type, a count, a tag). */
        secondary: cn("[--badge-color:var(--muted-foreground)]", TINTED),
        /** Grey outline, no wash: the quietest badge. */
        outline: "border-border text-foreground [a]:hover:bg-muted [a]:hover:text-muted-foreground",
        success: cn("[--badge-color:var(--success)]", TINTED),
        warning: cn("[--badge-color:var(--warning)]", TINTED),
        danger: cn("[--badge-color:var(--danger)]", TINTED),
        /** Same as `danger`; kept for the shadcn name. */
        destructive: cn("[--badge-color:var(--danger)]", TINTED),
        info: cn("[--badge-color:var(--info)]", TINTED),
        /** One of several kinds; the colour comes from the `color` prop. */
        category: cn(
          TINTED,
          "before:size-1.5 before:shrink-0 before:rounded-full before:bg-(--badge-color) before:content-['']"
        ),
        ghost: "hover:bg-muted hover:text-muted-foreground dark:hover:bg-muted/50",
        link: "text-primary underline-offset-4 hover:underline",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
)

export type BadgeVariant = NonNullable<VariantProps<typeof badgeVariants>["variant"]>

/** Split plain text into one span per letter so each can shine in turn. The
 * letters sit inside one wrapper so the badge's flex gap stays between
 * words and icons, not between letters. */
function letters(children: React.ReactNode): React.ReactNode {
  return React.Children.map(children, (child) => {
    if (typeof child !== "string" && typeof child !== "number") return child
    return (
      <span>
        {Array.from(String(child)).map((ch, i) => (
          <span key={i} data-letter style={{ "--i": i } as React.CSSProperties}>
            {ch === " " ? "\u00a0" : ch}
          </span>
        ))}
      </span>
    )
  })
}

function Badge({
  className,
  variant = "default",
  asChild = false,
  shine = false,
  color,
  style,
  children,
  ...props
}: Omit<React.ComponentProps<"span">, "color"> &
  VariantProps<typeof badgeVariants> & {
    asChild?: boolean
    /** The badge's colour, for `variant="category"` (any CSS colour). */
    color?: string
    /** A highlight runs across the letters every ten seconds. */
    shine?: boolean
  }) {
  const Comp = asChild ? Slot.Root : "span"

  return (
    <Comp
      data-slot="badge"
      data-variant={variant}
      data-shine={shine || undefined}
      className={cn(badgeVariants({ variant }), className)}
      style={color ? ({ "--badge-color": color, ...style } as React.CSSProperties) : style}
      {...props}
    >
      {shine ? letters(children) : children}
    </Comp>
  )
}

export { Badge, badgeVariants }
