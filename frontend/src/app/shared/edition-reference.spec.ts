import { pressingFormat, pressingSizes, pressingSpeeds } from './edition-reference';

it('shows listed vinyl sizes compactly and never invents one', () => {
  expect(pressingFormat([{ name: 'Vinyl', descriptions: ['7"', '45 RPM', 'Single'] }])).toBe('7″');
  expect(pressingFormat([{ name: 'Vinyl', descriptions: ['12 inches', '12″', '7"'] }])).toBe('12″ / 7″');
  expect(pressingFormat([{ name: 'Vinyl', descriptions: ['45 RPM'] }])).toBe('Vinyl');
  expect(pressingFormat([])).toBeUndefined();
});

it('compares explicit speeds and does not substitute a generic format for unknown size', () => {
  const vinyl = [{ name: 'Vinyl', descriptions: ['33 1/3 RPM', '33⅓ rpm', '45 RPM', 'LP'] }];
  expect(pressingSpeeds(vinyl)).toBe('33 ⅓ RPM / 45 RPM');
  expect(pressingSizes(vinyl)).toBeUndefined();
  expect(pressingSpeeds([{ name: 'Vinyl', descriptions: ['7"', 'Single'] }])).toBeUndefined();
});
