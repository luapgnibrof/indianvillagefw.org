const test = require('node:test');
const assert = require('node:assert/strict');
const { latestObservations } = require('../themes/indianvillage/static/js/crossings.js');
const now = Date.parse('2026-10-15T15:30:00.000Z');

test('new observations replace older reports only on the same tracks', () => {
  const result = latestObservations([
    '# IVCA',
    '2026-10-15T15:26:00.000Z 478238D reopened',
    '2026-10-15T15:07:00.000Z 478238D stopped',
    '2026-10-15T15:16:00.000Z 478058F moving',
    '2026-10-15T15:00:00.001Z 478057Y work'
  ].join('\r\n'), now);
  assert.equal(result.size, 3);
  assert.equal(result.get('478238D').kind, 'reopened');
  assert.equal(result.get('478058F').kind, 'moving');
  assert.equal(result.get('478057Y').kind, 'work');
});

test('expired, future, invalid and unreviewable observations never display', () => {
  for (const line of [
    '2026-10-15T15:00:00.000Z 478057Y stopped',
    '2026-10-15T15:30:00.001Z 478240E moving',
    '2026-10-15T15:15:00.000Z 478238D open',
    '2026-10-15T15:10:00.000Z unsure stopped',
    '2026-10-15T15:10:00.000Z 478238D stopped extra',
    '2026-10-15T15:19:00.000Z 478238D <script>',
    '2026-13-15T15:19:00.000Z 478238D stopped',
    '', 'no data'
  ]) assert.equal(latestObservations(line, now).size, 0);
});
