import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it, vi } from 'vitest';

const config = vi.hoisted(() => vi.fn());
vi.mock('@monaco-editor/react', () => ({ default: () => null, loader: { config } }));

import { MONACO_VERSION } from './CodeEditor';

const WEB = process.cwd();
const sources = (dir: string): string[] =>
  readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    return entry.isDirectory() ? sources(path) : /\.tsx?$/.test(path) && !/\.test\./.test(path) ? [path] : [];
  });

describe('CodeEditor', () => {
  it('is the only place that loads the editor, so none reaches the CDN', () => {
    const importers = sources(join(WEB, 'src')).filter((path) =>
      /(from |import\()['"]@monaco-editor\/react['"]/.test(readFileSync(path, 'utf8')),
    );
    expect(importers.map((path) => path.slice(WEB.length + 1))).toEqual(['src/components/ui/CodeEditor.tsx']);
  });

  it('asks this console for the installed version, and the file is there', () => {
    execFileSync('node', ['scripts/copy-monaco.mjs'], { cwd: WEB });
    const vs = `/monaco/${MONACO_VERSION}/vs`;
    expect(config).toHaveBeenCalledWith({ paths: { vs } });
    // One missing file here and every editor stays on "Loading...".
    const needed = readdirSync(join(WEB, 'node_modules/monaco-editor/min/vs')).filter((f) => !f.startsWith('nls.messages.'));
    expect(needed).toContain('loader.js');
    expect(needed.filter((file) => !existsSync(join(WEB, 'public', vs, file)))).toEqual([]);
  });
});
