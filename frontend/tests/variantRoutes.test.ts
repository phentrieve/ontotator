// @vitest-environment node
import { expect, it } from 'vitest';
import { parseRoute, routeHref } from '../src/app/router';

it('roundtrips opaque case and query identities, including explicit empty selections', () => {
  for (const annotations of [undefined, '', '["own","a/text %2F #é"]']) {
    const route = { name: 'projectCase' as const, key: 'p/ %', caseId: 'EN 1/7 #é', variant: 'a/annotation-versions/own/y', ...(annotations === undefined ? {} : { annotations }) };
    expect(parseRoute(routeHref(route))).toEqual(route);
  }
  expect(parseRoute('#/projects/p/cases/%ZZ').name).toBe('notFound');
});

it('roundtrips a filtered Documents return without allowing an unrelated return destination', () => {
  const route = { name: 'projectCase' as const, key: 'p', caseId: 'case', variant: 'old',
    documents: { language: 'de', q: 'GSC +/#', status: 'submitted', origin: 'correction' } };
  expect(parseRoute(routeHref(route))).toEqual(route);
  const parsed = parseRoute('#/projects/p/cases/case?back=https%3A%2F%2Foutside.test');
  expect(parsed).toEqual({ name: 'projectCase', key: 'p', caseId: 'case' });
});

it('roundtrips an originating task ID on projectCase and ignores invalid values', () => {
  const route = { name: 'projectCase' as const, key: 'p', caseId: 'case', variant: 'source', task: 42 };
  expect(routeHref(route)).toBe('#/projects/p/cases/case?variant=source&task=42');
  expect(parseRoute(routeHref(route))).toEqual(route);
  for (const bad of ['0', '-1', '01', 'abc', '1.5', '9007199254740992']) {
    expect(parseRoute(`#/projects/p/cases/case?variant=source&task=${encodeURIComponent(bad)}`))
      .toEqual({ name: 'projectCase', key: 'p', caseId: 'case', variant: 'source' });
  }
});
