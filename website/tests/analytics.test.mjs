import assert from 'node:assert/strict';
import {afterEach, test} from 'node:test';
import {setTimeout as wait} from 'node:timers/promises';
import {onRouteDidUpdate} from '../src/analytics.mjs';

const previousLocation = {pathname: '/circuitgen/blog', search: '', hash: ''};
const location = {pathname: '/circuitgen/blog/tags', search: '?q=python', hash: '#posts'};

afterEach(() => {
  delete globalThis.window;
});

test('navigation tolerates missing and non-callable analytics', async () => {
  for (const gtag of [undefined, null, {}]) {
    globalThis.window = {gtag};
    onRouteDidUpdate({location, previousLocation});
    await wait(0);
  }
});

test('checks availability after the document title update', async () => {
  globalThis.window = {gtag: assert.fail};
  onRouteDidUpdate({location, previousLocation});
  delete window.gtag;
  await wait(0);
});

test('only changed routes send a page view, including query and fragment changes', async () => {
  const calls = [];
  globalThis.window = {gtag: (...args) => calls.push(args)};
  onRouteDidUpdate({location});
  onRouteDidUpdate({location, previousLocation: {...location}});
  await wait(0);
  assert.deepEqual(calls, []);

  for (const previous of [previousLocation, {...location, search: ''}, {...location, hash: ''}]) {
    onRouteDidUpdate({location, previousLocation: previous});
    await wait(0);
    assert.deepEqual(calls.splice(0), [
      ['set', 'page_path', '/circuitgen/blog/tags?q=python#posts'],
      ['event', 'page_view'],
    ]);
  }
});
