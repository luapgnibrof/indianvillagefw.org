'use strict';

function updatePlannedWork(root, now) {
  const work = root.querySelectorAll('[data-work-end]');
  work.forEach(item => { item.hidden = Number(item.dataset.workEnd) * 1000 <= now; });
  root.getElementById('rail-no-work').hidden = Array.from(work).some(item => !item.hidden);
}

function enableCrossingLinks() {
  const pins = document.querySelectorAll('.rail-pin');
  function syncLinks() {
    const target = document.getElementById(location.hash.slice(1));
    for (const pin of pins) {
      if (pin.hash === location.hash) pin.setAttribute('aria-current', 'location');
      else pin.removeAttribute('aria-current');
    }
    if (target?.matches('details.rail-section')) target.open = true;
  }
  for (const link of document.querySelectorAll('a[href="#alerts"], a[href="#report"]')) {
    link.addEventListener('click', () => {
      document.getElementById(link.hash.slice(1)).open = true;
    });
  }
  window.addEventListener('hashchange', syncLinks);
  syncLinks();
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
  enableCrossingLinks();
  enableReports();
  const refresh = () => updatePlannedWork(document, Date.now());
  refresh();
  setInterval(refresh, 10000);
  document.addEventListener('visibilitychange', refresh);
  window.addEventListener('pageshow', refresh);
}
if (typeof module !== 'undefined') module.exports = { updatePlannedWork };
