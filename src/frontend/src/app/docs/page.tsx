import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DocView } from "@/components/docs/doc-view";
import { allDocs, findDoc } from "@/lib/docs";

export const metadata: Metadata = { title: "Docs" };

/** /docs shows docs/index.md. */
export default function DocsHome() {
  const docs = allDocs();
  const doc = findDoc(docs, []);
  if (!doc) notFound();
  return <DocView doc={doc} docs={docs} />;
}
