'use strict';

const reportLabels = {
  stopped: 'Stopped train reported',
  moving: 'Moving train reported',
  work: 'Road closed for track work',
  reopened: 'Traffic seen moving again'
};
const lifetime = 30 * 60 * 1000;

// Example format: ISO UTC time, DOT number, status. Never display raw text.
function latestObservations(text, now) {
  const observations = new Map();
  for (const line of text.split(/\r?\n/)) {
    const parts = line.trim().match(/^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z)\s+(\d{6}[A-Z])\s+(stopped|moving|work|reopened)$/);
    if (!parts) continue;
    const [, stamp, dot, kind] = parts;
    const time = Date.parse(stamp);
    if (!Number.isFinite(time) || new Date(time).toISOString() !== stamp) continue;
    if (time > now || now - time >= lifetime) continue;
    if (!observations.has(dot) || time >= observations.get(dot).time) {
      observations.set(dot, { time, kind });
    }
  }
  return observations;
}

const localClock = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Indiana/Indianapolis', hour: 'numeric', minute: '2-digit'
});

function showReports(source) {
  const now = Date.now();
  const observations = latestObservations(source || '', now);
  document.querySelectorAll('.rail-status').forEach(el => {
    const record = observations.get(el.dataset.dot);
    const label = record
      ? reportLabels[record.kind] + ' · ' + localClock.format(record.time) + ' ET'
      : 'Status unknown';
    if (el.textContent !== label) el.textContent = label;
    el.dataset.kind = record ? (record.kind === 'reopened' ? 'reopened' : 'blocked') : 'unknown';
  });
  const work = document.querySelectorAll('[data-work-end]');
  work.forEach(item => { item.hidden = Number(item.dataset.workEnd) * 1000 <= now; });
  document.getElementById('rail-no-work').hidden = Array.from(work).some(item => !item.hidden);
}

function watchReports() {
  let source = '';
  let loading = false;
  const freshness = document.getElementById('rail-freshness');
  const help = freshness.textContent;
  async function refresh() {
    showReports(source);
    if (loading || document.hidden) return;
    loading = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    try {
      const minute = Math.floor(Date.now() / 60000);
      const response = await fetch('/crossing-updates.txt?t=' + minute, {
        cache: 'no-store', signal: controller.signal
      });
      if (!response.ok) throw new Error('Unavailable');
      const data = await response.text();
      if (!data.startsWith('# IVCA')) throw new Error('Unexpected response');
      source = data;
      freshness.textContent = help;
    } catch {
      source = '';
      freshness.textContent = 'Could not load crossing reports. Check again shortly.';
    } finally {
      clearTimeout(timer);
      loading = false;
      showReports(source);
    }
  }
  refresh();
  setInterval(refresh, 60000);
  setInterval(() => { if (!document.hidden) showReports(source); }, 10000);
  document.addEventListener('visibilitychange', refresh);
  window.addEventListener('pageshow', event => { if (event.persisted) refresh(); });
}

function enableReports() {
  const form = document.getElementById('rail-form');
  const place = document.getElementById('rail-place');
  const event = document.getElementById('rail-event');
  const age = document.getElementById('rail-age');
  const preview = document.getElementById('rail-preview');
  const message = document.getElementById('rail-message');
  const compose = document.getElementById('rail-compose');
  const feedback = document.getElementById('rail-feedback');
  const fullTime = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Indiana/Indianapolis', dateStyle: 'medium', timeStyle: 'short'
  });
  const reset = () => {
    preview.hidden = true;
    feedback.textContent = '';
    compose.removeAttribute('href');
  };
  form.hidden = false;
  form.addEventListener('change', reset);
  for (const link of document.querySelectorAll('[data-report]')) {
    link.addEventListener('click', () => {
      form.reset();
      reset();
      place.value = link.dataset.report;
      event.focus({ preventScroll: true });
    });
  }
  form.addEventListener('submit', e => {
    e.preventDefault();
    const where = place.selectedOptions[0].text;
    const what = event.selectedOptions[0].text;
    const time = age.value === 'earlier' ? null : new Date(Date.now() - Number(age.value) * 60000);
    const when = time ? 'Observed around ' + fullTime.format(time) + ' ET' : 'Observed [add date and time in Fort Wayne]';
    const subject = 'IVCA crossing report — ' + where + ' — ' + what;
    const lines = [where, what, when];
    if (time && place.value !== 'unsure') {
      lines.push('', 'For IVCA review', [time.toISOString(), place.value, event.value].join(' '));
    }
    message.value = lines.join('\n');
    compose.href = 'mailto:' + form.dataset.email + '?subject=' + encodeURIComponent(subject)
      + '&body=' + encodeURIComponent(lines.join('\r\n'));
    preview.hidden = false;
    feedback.textContent = 'Send the report from your email app. Nothing has been sent yet.';
    compose.focus();
  });
  document.getElementById('rail-copy').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(message.value);
      feedback.textContent = 'Copied. Paste into an email to ' + form.dataset.email + ' and send.';
    } catch {
      message.focus();
      message.select();
      feedback.textContent = 'Copy the selected report and email it to ' + form.dataset.email + '.';
    }
  });
}

if (typeof document !== 'undefined') {
  enableReports();
  watchReports();
}
if (typeof module !== 'undefined') module.exports = { latestObservations };
