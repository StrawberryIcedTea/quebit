import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import ReactMarkdown, { type Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import rehypeSlug from "rehype-slug";
import remarkGfm from "remark-gfm";

import { resolveLink } from "@/lib/docs";

/**
 * Renders one doc's markdown. Typography lives in globals.css under `.doc`;
 * the only elements that need real components are links (rewritten to routes
 * or to GitHub), headings (a link to themselves) and tables (a scroll box so
 * a wide table never pushes the page sideways).
 */
export function Markdown({ source, file }: { source: string; file: string }) {
  const heading = (Tag: "h2" | "h3"): Components["h2"] =>
    function Heading({ id, children }) {
      return (
        <Tag id={id}>
          <a href={`#${id}`} className="doc-anchor">
            {children}
          </a>
        </Tag>
      );
    };

  const components: Components = {
    a({ href = "", children }) {
      const link = resolveLink(file, href);
      if (link.external) {
        return (
          <a href={link.href} target="_blank" rel="noreferrer">
            {children}
            <ArrowUpRight aria-hidden="true" className="doc-external" />
          </a>
        );
      }
      if (link.href.startsWith("#")) return <a href={link.href}>{children}</a>;
      return <Link href={link.href}>{children}</Link>;
    },
    h2: heading("h2"),
    h3: heading("h3"),
    table({ children }) {
      return (
        <div className="doc-table">
          <table>{children}</table>
        </div>
      );
    },
  };

  return (
    <div className="doc">
      <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSlug, rehypeHighlight]} components={components}>
        {source}
      </ReactMarkdown>
    </div>
  );
}
