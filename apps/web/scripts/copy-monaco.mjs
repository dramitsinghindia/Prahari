#!/usr/bin/env node
/**
 * Put the code editor where the console can serve it itself.
 *
 * `@monaco-editor/react` fetches its editor from a public CDN unless told
 * otherwise, so on a network without internet access every editor stayed on
 * "Loading...". This copies the installed package into `public/`, and
 * `src/components/ui/CodeEditor.tsx` points the loader at it. Runs before
 * `dev` and `build`; the output is not committed.
 *
 * Left out: translations, which load only when a locale is configured, and the
 * TypeScript, CSS and HTML services, for languages no editor here offers.
 */
import { cpSync, existsSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..');
const PACKAGE = join(WEB, 'node_modules/monaco-editor');
const OUT = join(WEB, 'public/monaco');
// The services are under assets/. The small files of the same name beside the
// editor are what start them, and the editor does not load without those.
const SKIP = /^(nls\.messages\.|assets[\\/](ts|css|html)\.worker-)/;
const FROM = join(PACKAGE, 'min/vs');

const { version } = JSON.parse(readFileSync(join(PACKAGE, 'package.json'), 'utf8'));
const target = join(OUT, version);

if (existsSync(join(target, 'LICENSE'))) process.exit(0);
rmSync(OUT, { recursive: true, force: true });
cpSync(FROM, join(target, 'vs'), {
  recursive: true,
  dereference: true,
  filter: (source) => !SKIP.test(relative(FROM, source)),
});
cpSync(join(PACKAGE, 'ThirdPartyNotices.txt'), join(target, 'ThirdPartyNotices.txt'));
// Last, so an interrupted copy is not mistaken for a finished one.
cpSync(join(PACKAGE, 'LICENSE'), join(target, 'LICENSE'));
console.log(`editor ${version} copied to public/monaco`);
