// The resident reviews and sends the request. No form data goes to GitHub Pages.
(() => {
  const form = document.getElementById('registration');
  const review = document.getElementById('reg-review');
  const compose = document.getElementById('reg-compose');
  const copy = document.getElementById('reg-copy');
  const feedback = document.getElementById('reg-feedback');
  document.getElementById('reg-copy-button').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(copy.value);
      feedback.textContent = 'Copied. Paste into an email to ' + form.dataset.board + ' with the subject “' + form.dataset.subject + '”.';
    } catch {
      copy.closest('details').open = true;
      copy.focus();
      copy.select();
      feedback.textContent = 'Copy the selected text and send it using the instructions below.';
    }
  });
  const field = key => document.getElementById('reg-' + key).value.trim();

  form.addEventListener('input', () => {
    review.hidden = true;
    feedback.textContent = '';
    compose.removeAttribute('href');
    copy.value = '';
    document.getElementById('reg-name').setCustomValidity('');
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    if (!field('name')) {
      document.getElementById('reg-name').setCustomValidity('Enter your full name.');
      form.reportValidity();
      return;
    }
    const lines = [
      'IVCA membership request',
      'Name: ' + field('name'),
      'Email: ' + field('email'),
      'Address: ' + field('number') + ' ' + field('street'),
      'Status: ' + (field('role') || 'Not specified'),
      // The contact importer reads the first six lines. Dues stay with the board.
      'End of request',
      '',
      'Requested membership year: ' + field('year')
    ];
    copy.value = lines.join('\n');
    compose.href = 'mailto:' + form.dataset.board +
      '?subject=' + encodeURIComponent(form.dataset.subject) +
      '&body=' + encodeURIComponent(lines.join('\r\n'));
    review.hidden = false;
    const heading = review.querySelector('h2');
    heading.textContent = 'Review and send · ' + field('year');
    heading.focus();
  });
  form.hidden = false;
})();
