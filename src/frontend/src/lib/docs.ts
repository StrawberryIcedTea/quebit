import "server-only";

import fs from "node:fs";
import path from "node:path";

import GithubSlugger from "github-slugger";

/**
 * The documentation is plain markdown in the repository's `docs/` folder, so
 * it reads the same on GitHub as it does here. This module finds the files,
 * reads the little header at the top of each one, and works out the order.
 *
 *   docs/index.md               -> /docs
 *   docs/concepts.md            -> /docs/concepts
 *   docs/models/naive.md        -> /docs/models/naive
 *
 * A file's title is its first `# heading`. The optional header holds a one
 * line `summary` and an `order` number within its folder.
 */

// The absolute path of the docs folder, worked out once in next.config.ts.
const DOCS_DIR = process.env.QUEBIT_DOCS ?? "";
const REPO_URL = "https://github.com/StrawberryIcedTea/quebit";

/** Folder name -> sidebar heading, in the order the sections appear. */
const SECTIONS: Record<string, string> = {
  "": "Start here",
  models: "Models",
  experiments: "Experiments",
};

export type Heading = { depth: 2 | 3; text: string; id: string };

export type Doc = {
  /** URL segments after /docs. Empty for the overview. */
  slug: string[];
  href: string;
  /** Path of the file inside docs/, with forward slashes. */
  file: string;
  section: string;
  title: string;
  summary: string;
  order: number;
  /** The markdown without the header and without the title line. */
  body: string;
  headings: Heading[];
};

export type DocSection = { label: string; docs: Doc[] };

function markdownFiles(dir: string, prefix = ""): string[] {
  if (!fs.existsSync(/* turbopackIgnore: true */ dir)) return [];
  return fs.readdirSync(/* turbopackIgnore: true */ dir, { withFileTypes: true }).flatMap((entry) => {
    const relative = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (entry.isDirectory()) return markdownFiles(path.join(/* turbopackIgnore: true */ dir, entry.name), relative);
    return entry.name.endsWith(".md") ? [relative] : [];
  });
}

/** Splits `---\nkey: value\n---` off the top of a file. */
function splitHeader(source: string): { fields: Record<string, string>; rest: string } {
  const match = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/.exec(source);
  if (!match) return { fields: {}, rest: source };
  const fields: Record<string, string> = {};
  for (const line of match[1].split(/\r?\n/)) {
    const colon = line.indexOf(":");
    if (colon > 0) fields[line.slice(0, colon).trim()] = line.slice(colon + 1).trim();
  }
  return { fields, rest: source.slice(match[0].length) };
}

/** Heading text as a reader sees it: no backticks, emphasis marks or link targets. */
function plain(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/[`*_]/g, "")
    .trim();
}

function headingsOf(body: string): Heading[] {
  const slugger = new GithubSlugger();
  const headings: Heading[] = [];
  let fenced = false;
  for (const line of body.split(/\r?\n/)) {
    if (/^\s*```/.test(line)) fenced = !fenced;
    if (fenced) continue;
    const match = /^(#{1,6})\s+(.+?)\s*#*$/.exec(line);
    if (!match) continue;
    const text = plain(match[2]);
    // Every heading takes an id, in order, exactly as rehype-slug hands them out.
    const id = slugger.slug(text);
    const depth = match[1].length;
    if (depth === 2 || depth === 3) headings.push({ depth, text, id });
  }
  return headings;
}

function titleCase(name: string): string {
  return name.replace(/[-_]/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

function readDoc(file: string): Doc {
  const { fields, rest } = splitHeader(fs.readFileSync(/* turbopackIgnore: true */ path.join(DOCS_DIR, file), "utf8"));
  const titleLine = /^#\s+(.+?)\s*$/m.exec(rest);
  const body = titleLine ? rest.replace(titleLine[0], "").trimStart() : rest;
  const withoutExtension = file.replace(/\.md$/, "");
  const slug = withoutExtension === "index" ? [] : withoutExtension.split("/");
  return {
    slug,
    href: ["/docs", ...slug].join("/"),
    file,
    section: file.includes("/") ? file.split("/")[0] : "",
    title: titleLine ? plain(titleLine[1]) : titleCase(slug.at(-1) ?? "Overview"),
    summary: fields.summary ?? "",
    order: Number(fields.order ?? 1000),
    body,
    headings: headingsOf(body),
  };
}

/** Every doc, in reading order: by section, then by `order`, then by title. */
export function allDocs(): Doc[] {
  const known = Object.keys(SECTIONS);
  const rank = (section: string) => (known.includes(section) ? known.indexOf(section) : known.length);
  return markdownFiles(DOCS_DIR)
    .map(readDoc)
    .sort(
      (a, b) =>
        rank(a.section) - rank(b.section) ||
        a.section.localeCompare(b.section) ||
        a.order - b.order ||
        a.title.localeCompare(b.title),
    );
}

export function sectionsOf(docs: Doc[]): DocSection[] {
  const sections: DocSection[] = [];
  for (const doc of docs) {
    const label = SECTIONS[doc.section] ?? titleCase(doc.section);
    const last = sections.at(-1);
    if (last?.label === label) last.docs.push(doc);
    else sections.push({ label, docs: [doc] });
  }
  return sections;
}

export function findDoc(docs: Doc[], slug: string[]): Doc | undefined {
  const href = ["/docs", ...slug].join("/");
  return docs.find((doc) => doc.href === href);
}

/**
 * Where a link written inside a doc should go. Links between docs are written
 * as relative paths to the .md file so they work on GitHub; here they become
 * routes. Links to anything else in the repository open that file on GitHub.
 */
export function resolveLink(fromFile: string, href: string): { href: string; external: boolean } {
  if (/^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith("//")) return { href, external: true };
  if (href.startsWith("#") || href.startsWith("/")) return { href, external: false };

  const [target, hash] = href.split("#");
  const anchor = hash ? `#${hash}` : "";
  // Resolve against the folder of the file the link is in, relative to the repository root.
  const fromRoot = path.posix.normalize(path.posix.join("docs", path.posix.dirname(fromFile), target));

  if (fromRoot.startsWith("docs/") && fromRoot.endsWith(".md")) {
    const inside = fromRoot.slice("docs/".length, -".md".length);
    return { href: (inside === "index" ? "/docs" : `/docs/${inside}`) + anchor, external: false };
  }
  const kind = path.posix.extname(fromRoot) ? "blob" : "tree";
  return { href: `${REPO_URL}/${kind}/main/${fromRoot}${anchor}`, external: true };
}

export function sourceUrl(doc: Doc): string {
  return `${REPO_URL}/blob/main/docs/${doc.file}`;
}
