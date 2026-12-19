import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DocView } from "@/components/docs/doc-view";
import { allDocs, findDoc } from "@/lib/docs";

type Props = { params: Promise<{ slug: string[] }> };

// One page per markdown file, built ahead of time. Any other address is a 404.
export const dynamicParams = false;

export function generateStaticParams() {
  return allDocs()
    .filter((doc) => doc.slug.length > 0)
    .map((doc) => ({ slug: doc.slug }));
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  const doc = findDoc(allDocs(), slug);
  return doc ? { title: doc.title, description: doc.summary || undefined } : {};
}

export default async function DocPage({ params }: Props) {
  const { slug } = await params;
  const docs = allDocs();
  const doc = findDoc(docs, slug);
  if (!doc) notFound();
  return <DocView doc={doc} docs={docs} />;
}
