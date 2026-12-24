export const DOCS_BASE =
  process.env.NEXT_PUBLIC_DOCS_URL ?? "https://dramitsinghindia.github.io/Prahari/docs";

export const docs = (path: string) =>
  `${DOCS_BASE}/${path.replace(/^\//, "")}`;
