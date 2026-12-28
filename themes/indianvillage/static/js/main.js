// Native disclosures also work with JavaScript disabled.
(() => {
  const header = document.querySelector('.mast');
  const menu = header.querySelector('.mopen');
  const groups = [...header.querySelectorAll('#primary details')];
  const expanded = () => menu.getAttribute('aria-expanded') === 'true';

  function close() {
    groups.forEach(group => { group.open = false; });
    menu.setAttribute('aria-expanded', 'false');
  }

  menu.addEventListener('click', () => {
    if (expanded()) close();
    else menu.setAttribute('aria-expanded', 'true');
  });
  // Older browsers may not support the exclusive details name attribute.
  for (const group of groups) {
    group.addEventListener('toggle', () => {
      if (group.open) {
        for (const other of groups) if (other !== group) other.open = false;
      }
    });
  }
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    const current = groups.find(group => group.open);
    if (current) {
      current.open = false;
      current.querySelector('summary').focus();
    } else if (expanded()) {
      close();
      menu.focus();
    }
  });
  for (const type of ['focusin', 'click']) {
    document.addEventListener(type, event => {
      if (!header.contains(event.target) || (type === 'click' && event.target.closest('a'))) {
        close();
      } else if (type === 'focusin' && !expanded()) {
        groups.forEach(group => {
          if (!group.contains(event.target)) group.open = false;
        });
      }
    });
  }
  window.addEventListener('pageshow', close);
  header.classList.add('ready');
})();

// A scheduled closure may end between hourly builds or while a page stays open.
document.querySelectorAll('[data-expires]').forEach(banner => {
  const end = Number(banner.dataset.expires) * 1000;
  const update = () => {
    if (Date.now() >= end) banner.hidden = true;
    else window.setTimeout(update, Math.min(end - Date.now(), 86400000));
  };
  update();
});

const copyBoard = document.getElementById('copy-board');
if (copyBoard && navigator.clipboard) {
  copyBoard.hidden = false;
  copyBoard.addEventListener('click', async () => {
    const address = copyBoard.previousElementSibling.getAttribute('href').slice(7);
    const feedback = document.getElementById('board-feedback');
    try {
      await navigator.clipboard.writeText(address);
      feedback.textContent = 'Email address copied.';
    } catch {
      feedback.textContent = 'Select and copy the address below.';
    }
  });
}
