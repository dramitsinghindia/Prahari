import { render } from '@testing-library/react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { PlaybookStep } from './types';
import { PlaybookFlowCanvas } from './PlaybookFlowCanvas';

const step = (id: string) =>
  ({ id, name: id, type: 'notify', params: {}, on_failure: 'abort', retry_max: 0 }) as unknown as PlaybookStep;

describe('PlaybookFlowCanvas', () => {
  beforeAll(() => {
    vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  });

  it('gives every step a point for a line to arrive at and one to leave from', () => {
    // Without them no line is drawn and none can be dragged: the steps
    // appear as unconnected boxes.
    const { container } = render(
      <PlaybookFlowCanvas steps={[step('one'), step('two')]} selectedId={null} onSelectStep={() => {}} />,
    );
    expect(container.querySelectorAll('.react-flow__node')).toHaveLength(2);
    expect(container.querySelectorAll('.react-flow__handle.target')).toHaveLength(2);
    expect(container.querySelectorAll('.react-flow__handle.source')).toHaveLength(2);
  });
});
