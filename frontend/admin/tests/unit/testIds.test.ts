import {execFileSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {describe, expect, it} from 'vitest';

/**
 * Unit tests are named by their test ID, `it('PLT-006: …')`, so
 * `./verify.sh PLT-006` (`vitest run -t PLT-006`) runs one case.
 *
 * This one runs verify.sh on itself. In that nested run it only passes: the
 * env var keeps it from running verify.sh again, and again. It needs the
 * backend's .venv, which verify.sh would otherwise build first: CI's admin job
 * has none, and skips it.
 */
const NESTED = 'VETTED_NESTED_RUN';
const REPO = fileURLToPath(new URL('../../../../', import.meta.url));

describe('test IDs', () => {
    it.skipIf(!existsSync(`${REPO}.venv/bin/python`))('PLT-006: ./verify.sh with a unit test ID runs only that unit test', () => {
        if (process.env[NESTED]) return;

        const output = execFileSync('./verify.sh', ['PLT-006'], {
            cwd: REPO,
            env: {...process.env, [NESTED]: '1'},
            encoding: 'utf8',
            stdio: ['ignore', 'pipe', 'pipe'],
        });

        expect(output).toContain('syntax ok');
        expect(output).toMatch(/Tests\s+1 passed \| \d+ skipped/);
        // No backend or e2e test carries it, so neither of those suites runs.
        expect(output).not.toContain('test session starts');
        expect(output.toLowerCase()).not.toContain('playwright');
    }, 120_000);
});
