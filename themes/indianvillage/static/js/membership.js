// The resident reviews and sends the request. No form data goes to GitHub Pages.
(() => {
  const form = document.getElementById('registration');
  const review = document.getElementById('reg-review');
  const compose = document.getElementById('reg-compose');
  const copy = document.getElementById('reg-copy');
  const field = key => document.getElementById('reg-' + key).value.trim();

  form.addEventListener('input', () => {
    review.hidden = true;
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
      'End of request'
    ];
    copy.value = lines.join('\n');
    compose.href = 'mailto:' + form.dataset.board +
      '?subject=' + encodeURIComponent(form.dataset.subject) +
      '&body=' + encodeURIComponent(lines.join('\r\n'));
    review.hidden = false;
    review.querySelector('h2').focus();
  });
  form.hidden = false;
})();
