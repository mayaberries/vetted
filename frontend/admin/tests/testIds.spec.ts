import { execFileSync } from 'node:child_process';
import { test, expect } from '@playwright/test';

/**
 * End-to-end tests are named by their test ID, `test('PLT-007: …')`, so
 * `./verify.sh PLT-007` (`playwright test --grep PLT-007`) runs one case.
 *
 * This one asks Playwright what that --grep picks. It lists instead of running
 * verify.sh nested: a nested run would start a second web server on this
 * run's port, and --list starts none.
 */
test('PLT-007: --grep with an e2e test ID picks only that test, in every browser', () => {
  const output = execFileSync('npx', ['playwright', 'test', '--list', '--grep', 'PLT-007'], {
    encoding: 'utf8',
  });

  const listed = output.split('\n').filter((line) => line.includes(' › '));
  expect(listed.map((line) => line.match(/^\s*\[(\w+)\]/)?.[1])).toEqual(['chromium', 'firefox', 'webkit']);
  for (const line of listed) expect(line).toContain('› PLT-007: ');
  expect(output).toContain('Total: 3 tests in 1 file');
});
