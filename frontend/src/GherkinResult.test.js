import '@testing-library/jest-dom';
import { render } from '@testing-library/react';
import { extractPlainText, format } from './GherkinResult';

const shown = value => render(<div>{format(value)}</div>).container.textContent;

test('an entity type with a count is shown with the number of times', () => {
  expect(shown({ entity: 'IfcFace', count: 1234 })).toBe('IfcFace (1,234 times)');
  expect(shown({ entity: 'IfcFace', count: 1 })).toBe('IfcFace (1 time)');
  expect(extractPlainText({ entity: 'IfcFace', count: 1234 })).toBe('IfcFace (1,234 times)');
  // without a count it stays the plain reference
  expect(shown({ entity: 'IfcBeam(#22)' })).toBe('IfcBeam');
  expect(extractPlainText({ entity: 'IfcBeam(#22)' })).toBe('IfcBeam');
});

test('other lists are shown as before, also when they end with the number left out', () => {
  expect(shown({ value: ['a', 'b', '… and 5 more (full list not stored)'] }))
    .toBe('["a","b","… and 5 more (full list not stored)"]');
  expect(shown({ oneOf: ['IfcWall', '… and 15 more (full list not stored)'] }))
    .toBe('One of:IfcWall… and 15 more (full list not stored)');
  expect(shown({ value: 'IfcWall' })).toBe('IfcWall');
});
