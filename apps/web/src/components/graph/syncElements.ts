import type { Core, ElementDefinition } from 'cytoscape';

/**
 * Bring a drawn graph up to date without moving what is already there.
 *
 * Replacing every element sent all of them back to the origin, and a layout
 * that starts from one point settles into a diagonal line. Returns whether a
 * node came or went: only then is there anything to lay out again.
 */
export function syncElements(cy: Core, next: ElementDefinition[]): boolean {
  const wanted = new Set(next.map((element) => element.data.id));
  let nodesChanged = false;
  cy.batch(() => {
    cy.elements().forEach((element) => {
      if (wanted.has(element.id())) return;
      nodesChanged ||= element.isNode();
      element.remove();
    });

    const isEdge = (element: ElementDefinition) => element.data.source !== undefined;
    const edges = next.filter(isEdge);
    for (const element of [...next.filter((e) => !isEdge(e)), ...edges]) {
      const drawn = cy.getElementById(element.data.id ?? '');
      if (drawn.nonempty()) {
        drawn.data(element.data);
        // `dimmed` belongs to the analyst's selection, not to the data.
        const dimmed = drawn.hasClass('dimmed');
        drawn.classes(element.classes ?? '');
        drawn.toggleClass('dimmed', dimmed);
      } else if (isEdge(element)) {
        cy.add(element);
      } else {
        nodesChanged = true;
        cy.add({ ...element, position: beside(cy, element, edges) });
      }
    }
  });
  return nodesChanged;
}

/** Near something the new node is joined to, or else near the middle. The
 *  scatter keeps two arrivals from landing on the same spot. */
function beside(cy: Core, node: ElementDefinition, edges: ElementDefinition[]) {
  const id = node.data.id;
  const neighbour = edges
    .filter((edge) => edge.data.source === id || edge.data.target === id)
    .map((edge) => cy.getElementById(edge.data.source === id ? edge.data.target : edge.data.source))
    .find((candidate) => candidate.nonempty());
  const box = cy.nodes().boundingBox();
  const from = neighbour ? neighbour.position() : { x: (box.x1 + box.x2) / 2 || 0, y: (box.y1 + box.y2) / 2 || 0 };
  const angle = cy.nodes().length * 2.4;
  return { x: from.x + 90 * Math.cos(angle), y: from.y + 90 * Math.sin(angle) };
}
