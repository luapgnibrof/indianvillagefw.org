// Public house numbers and street names only. No request is made on search.
(() => {
  const form = document.getElementById('section-lookup');
  if (!form) return;

  // Open the archive for old direct links to individual maps and records.
  const archive = form.closest('details');
  function revealRecord() {
    const target = document.getElementById(location.hash.slice(1));
    if (target && archive?.contains(target) && !archive.open) {
      archive.open = true;
      target.scrollIntoView();
    }
  }
  window.addEventListener('hashchange', revealRecord);
  const input = form.querySelector('input');
  const suggestions = form.querySelector('datalist');
  const result = document.getElementById('section-result');
  const plan = document.querySelector('.village-plan');
  const streets = JSON.parse(form.dataset.streets);
  const addresses = new Map();
  const suffixes = {
    boulevard: 'blvd', court: 'ct', drive: 'dr', lane: 'ln', la: 'ln',
    road: 'rd', trail: 'trl', tr: 'trl', wy: 'way'
  };

  function normalize(value) {
    return value.toLowerCase().replace(/[.,]/g, ' ').trim().replace(/\s+/g, ' ')
      .replace(/ (?:fort|ft) wayne(?: (?:in|indiana))?(?: 468\d{2}(?:-\d{4})?)?$/, '')
      .replace(/ (?:in |indiana )?468\d{2}(?:-\d{4})?$/, '')
      .replace(/ (?:apt |unit |suite |ste |# ?)[a-z0-9-]+$/, '')
      .replace(/\b(boulevard|court|drive|lane|la|road|trail|tr|wy)$/, word => suffixes[word]);
  }

  // A street may span several sections. Only accept exact listed numbers.
  for (const [street, sections] of Object.entries(streets)) {
    for (const [section, numbers] of Object.entries(sections)) {
      for (const number of numbers) {
        const address = number + ' ' + street;
        const entry = { address, section };
        const full = normalize(address);
        for (const key of [full, full.slice(0, full.lastIndexOf(' '))]) {
          addresses.set(key, addresses.has(key) ? null : entry);
        }
      }
    }
  }

  function resetResult() {
    result.replaceChildren();
    input.removeAttribute('aria-invalid');
    plan.querySelector('.is-match')?.classList.remove('is-match');
    plan.classList.remove('has-match');
  }

  input.addEventListener('input', () => {
    resetResult();
    suggestions.replaceChildren();
    const query = normalize(input.value);
    if (!/^\d{2}/.test(query)) return;
    const shown = new Set();
    for (const [key, entry] of addresses) {
      if (!entry || !key.startsWith(query) || shown.has(entry.address)) continue;
      shown.add(entry.address);
      suggestions.append(new Option(entry.address, entry.address));
      if (shown.size === 8) break;
    }
  });

  form.addEventListener('submit', event => {
    event.preventDefault();
    resetResult();
    const entry = addresses.get(normalize(input.value));
    if (!entry) {
      input.setAttribute('aria-invalid', 'true');
      result.textContent = 'No exact match. Check the house number and street, or use the map below. Some parcels have no recorded section.';
      return;
    }

    const area = document.getElementById('map-' + entry.section);
    const row = document.getElementById('records-' + entry.section);
    if (!area || !row) {
      result.textContent = 'Section records are unavailable. Please use the map below.';
      return;
    }

    // Reuse the same links as the map key, including amendments and extensions.
    const title = row.querySelector('.map-key-name').cloneNode(true);
    const links = row.querySelector('.map-records').cloneNode(true);
    const address = document.createElement('div');
    address.textContent = 'Historical reference only · ' + entry.address + ' · ' + row.dataset.color;
    const clear = document.createElement('button');
    clear.type = 'button';
    clear.textContent = 'Clear';
    clear.addEventListener('click', () => {
      input.value = '';
      suggestions.replaceChildren();
      resetResult();
      input.focus();
    });
    result.append(title, clear, address, links);
    document.getElementById('enlarge-sections').checked = false;
    area.classList.add('is-match');
    plan.classList.add('has-match');
  });

  form.hidden = false;
  revealRecord();
})();
