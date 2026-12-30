const test = require('node:test');
const assert = require('node:assert/strict');
const { updatePlannedWork } = require('../themes/indianvillage/static/js/crossings.js');

function page(...ends) {
  const work = ends.map(end => ({ dataset: { workEnd: String(end) } }));
  const empty = { hidden: true };
  const root = {
    querySelectorAll: selector => { assert.equal(selector, '[data-work-end]'); return work; },
    getElementById: id => { assert.equal(id, 'rail-no-work'); return empty; }
  };
  return { root, work, empty };
}

test('hide each notice at its end time and show the fallback after the last one', () => {
  const { root, work, empty } = page(100, 125);
  updatePlannedWork(root, 100000);
  assert.deepEqual(work.map(item => item.hidden), [true, false]);
  assert.equal(empty.hidden, true);
  updatePlannedWork(root, 125000);
  assert.deepEqual(work.map(item => item.hidden), [true, true]);
  assert.equal(empty.hidden, false);
});

test('show the empty state with no scheduled work', () => {
  const { root, empty } = page();
  updatePlannedWork(root, Date.now());
  assert.equal(empty.hidden, false);
});
