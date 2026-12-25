import cytoscape from 'cytoscape';
import { describe, expect, it } from 'vitest';
import { syncElements } from './syncElements';

const node = (id: string, label = id) => ({ data: { id, label } });
const edge = (source: string, target: string) => ({ data: { id: `${source}-${target}`, source, target } });

function drawn() {
  const cy = cytoscape({ headless: true, styleEnabled: true, elements: [node('a'), node('b'), edge('a', 'b')] });
  cy.getElementById('a').position({ x: 10, y: 20 });
  cy.getElementById('b').position({ x: 300, y: 40 });
  return cy;
}

describe('syncElements', () => {
  it('leaves every node where it was when nothing arrived or left', () => {
    const cy = drawn();
    expect(syncElements(cy, [node('a', 'renamed'), node('b'), edge('a', 'b')])).toBe(false);
    expect(cy.getElementById('a').position()).toEqual({ x: 10, y: 20 });
    expect(cy.getElementById('b').position()).toEqual({ x: 300, y: 40 });
    expect(cy.getElementById('a').data('label')).toBe('renamed');
  });

  it('puts arrivals beside what they join, never on top of each other', () => {
    const cy = drawn();
    expect(syncElements(cy, [node('a'), node('b'), node('c'), node('d'), edge('b', 'c'), edge('b', 'd')])).toBe(true);
    const at = (id: string) => cy.getElementById(id).position();
    expect(at('a')).toEqual({ x: 10, y: 20 });
    expect(Math.hypot(at('c').x - 300, at('c').y - 40)).toBeCloseTo(90);
    expect(at('c')).not.toEqual(at('d'));
    expect(cy.edges().map((e) => e.id()).sort()).toEqual(['b-c', 'b-d']);
  });

  it('drops what is gone and keeps the analyst’s focus', () => {
    const cy = drawn();
    cy.getElementById('b').addClass('dimmed');
    expect(syncElements(cy, [{ ...node('b'), classes: 'hot' }])).toBe(true);
    expect(cy.nodes().map((n) => n.id())).toEqual(['b']);
    expect(cy.getElementById('b').hasClass('dimmed')).toBe(true);
    expect(cy.getElementById('b').hasClass('hot')).toBe(true);
  });
});
