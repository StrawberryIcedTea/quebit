import Link from "next/link";
import { ArrowLeft, ArrowRight, ChevronDown, SquarePen } from "lucide-react";

import { Markdown } from "@/components/docs/markdown";
import { Toc } from "@/components/docs/toc";
import { sectionsOf, sourceUrl, type Doc, type DocSection } from "@/lib/docs";
import { cn } from "@/lib/utils";

function DocList({ sections, current }: { sections: DocSection[]; current: Doc }) {
  return (
    <div className="flex flex-col gap-5 text-sm">
      {sections.map((section) => (
        <div key={section.label}>
          <p className="mb-1.5 px-2 text-xs font-medium tracking-wide text-muted-foreground uppercase">{section.label}</p>
          <ul className="flex flex-col gap-0.5">
            {section.docs.map((doc) => (
              <li key={doc.href}>
                <Link
                  href={doc.href}
                  aria-current={doc.href === current.href ? "page" : undefined}
                  className={cn(
                    "block rounded-md px-2 py-1.5 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                    doc.href === current.href && "bg-muted font-medium text-foreground",
                  )}
                >
                  {doc.title}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function Neighbour({ doc, direction }: { doc: Doc; direction: "previous" | "next" }) {
  const next = direction === "next";
  return (
    <Link
      href={doc.href}
      className={cn(
        "group flex flex-1 flex-col gap-1 rounded-lg border px-4 py-3 transition-colors hover:bg-muted",
        next && "items-end text-right",
      )}
    >
      <span className="flex items-center gap-1 text-xs text-muted-foreground">
        {next ? null : <ArrowLeft className="size-3" aria-hidden="true" />}
        {next ? "Next" : "Previous"}
        {next ? <ArrowRight className="size-3" aria-hidden="true" /> : null}
      </span>
      <span className="text-sm font-medium">{doc.title}</span>
    </Link>
  );
}

/**
 * One documentation page: the list of docs on the left, the article in the
 * middle, the headings of this doc on the right. On narrow screens the two
 * side columns go away; the list of docs folds into a menu above the article.
 */
export function DocView({ doc, docs }: { doc: Doc; docs: Doc[] }) {
  const sections = sectionsOf(docs);
  const index = docs.findIndex((other) => other.href === doc.href);
  const previous = index > 0 ? docs[index - 1] : null;
  const next = index < docs.length - 1 ? docs[index + 1] : null;
  const section = sections.find((s) => s.docs.includes(doc))?.label;

  return (
    <div className="mx-auto flex w-full max-w-[88rem] gap-10 px-4 py-6 lg:px-6 lg:py-8">
      <aside className="sticky top-8 hidden max-h-[calc(100svh-8rem)] w-52 shrink-0 self-start overflow-y-auto lg:block">
        <DocList sections={sections} current={doc} />
      </aside>

      <div className="min-w-0 flex-1">
        <details className="group mb-6 rounded-lg border lg:hidden">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-3 py-2 text-sm font-medium [&::-webkit-details-marker]:hidden">
            <span>
              <span className="text-muted-foreground">Docs · </span>
              {doc.title}
            </span>
            <ChevronDown className="size-4 transition-transform group-open:rotate-180" aria-hidden="true" />
          </summary>
          <div className="border-t p-3">
            <DocList sections={sections} current={doc} />
          </div>
        </details>

        <article className="mx-auto max-w-3xl">
          <header className="mb-8 border-b pb-6">
            {section ? <p className="mb-2 text-sm font-medium text-muted-foreground">{section}</p> : null}
            <h1 className="text-3xl font-semibold tracking-tight text-balance">{doc.title}</h1>
            {doc.summary ? <p className="mt-3 text-lg text-pretty text-muted-foreground">{doc.summary}</p> : null}
          </header>

          <Markdown source={doc.body} file={doc.file} />

          <footer className="mt-12 flex flex-col gap-6 border-t pt-6">
            <a
              href={sourceUrl(doc)}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 self-start text-sm text-muted-foreground transition-colors hover:text-foreground"
            >
              <SquarePen className="size-3.5" aria-hidden="true" />
              docs/{doc.file} on GitHub
            </a>
            <nav aria-label="Previous and next page" className="flex flex-col gap-3 sm:flex-row">
              {previous ? <Neighbour doc={previous} direction="previous" /> : <span className="flex-1" />}
              {next ? <Neighbour doc={next} direction="next" /> : <span className="flex-1" />}
            </nav>
          </footer>
        </article>
      </div>

      <aside className="sticky top-8 hidden max-h-[calc(100svh-8rem)] w-52 shrink-0 self-start overflow-y-auto xl:block">
        <Toc headings={doc.headings} />
      </aside>
    </div>
  );
}
