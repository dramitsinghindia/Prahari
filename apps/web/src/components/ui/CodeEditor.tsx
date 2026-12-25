'use client';

/**
 * The code editor, served by this console rather than by a public CDN.
 *
 * Import this through `next/dynamic` with `ssr: false`, and never
 * `@monaco-editor/react` directly: its default is to fetch the editor from
 * the internet, which an on-premises network may not allow.
 * `scripts/copy-monaco.mjs` puts the files at the path below.
 */
import Editor, { loader } from '@monaco-editor/react';

/** In the path so the files can be cached for good. Matches package.json. */
export const MONACO_VERSION = '0.58.0';

loader.config({ paths: { vs: `/monaco/${MONACO_VERSION}/vs` } });

export default Editor;
