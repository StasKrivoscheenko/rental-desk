'use strict';
// Вибір клієнта: список під полями «Клієнт» і «Телефон», підстановка даних із попередніх договорів.
(() => {
  const form = document.querySelector('.rental-form');
  const clients = JSON.parse(document.getElementById('clients').textContent);
  const { customer_name: nameInput, customer_phone: phoneInput } = form.elements;
  const note = form.querySelector('[data-client]');
  const noteText = note.querySelector('span'), noteButton = note.querySelector('button');
  const digits = text => text.replace(/\D/g, '');
  const tone = name => [...name.trim().toLowerCase()].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % 5;
  let list = null, active = -1;

  // Діапазон збігу в тексті; у телефоні порівнюємо лише цифри, тож пробіли й дужки не заважають.
  function findName(text, query) {
    const at = text.toLowerCase().indexOf(query.toLowerCase());
    return query && at >= 0 ? [at, at + query.length] : null;
  }
  function findPhone(text, query) {
    const wanted = digits(query), at = wanted ? digits(text).indexOf(wanted) : -1;
    if (at < 0) return null;
    const places = [...text].flatMap((ch, i) => /\d/.test(ch) ? [i] : []);
    return [places[at], places[at + wanted.length - 1] + 1];
  }
  function highlighted(tag, text, range) {
    const node = document.createElement(tag);
    if (!range) { node.textContent = text; return node; }
    const mark = document.createElement('mark');
    mark.textContent = text.slice(...range);
    node.append(text.slice(0, range[0]), mark, text.slice(range[1]));
    return node;
  }

  function close() {
    list?.remove();
    list = null;
    active = -1;
    for (const input of [nameInput, phoneInput]) {
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
    }
  }
  function setActive(index, input) {
    const options = [...list.children];
    active = (index + options.length) % options.length;
    options.forEach((option, i) => option.setAttribute('aria-selected', String(i === active)));
    options[active].scrollIntoView({ block: 'nearest' });
    input.setAttribute('aria-activedescendant', options[active].id);
  }
  function open(input, query) {
    close();
    const found = clients.map(client => ({
      client,
      name: input === nameInput ? findName(client.name, query) : null,
      phone: input === phoneInput || /^[\d\s()+-]+$/.test(query) ? findPhone(client.phone, query) : null,
    })).filter(match => !query || match.name || match.phone);
    if (!found.length) return;
    list = document.createElement('ul');
    list.className = 'options';
    list.id = 'client-options';
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-label', t('Клієнти'));
    found.forEach(({ client, name, phone }, i) => {
      const option = document.createElement('li');
      option.id = `client-option-${i}`;
      option.setAttribute('role', 'option');
      option.setAttribute('aria-selected', 'false');
      const avatar = document.createElement('span');
      avatar.className = `avatar tone-${tone(client.name)}`;
      avatar.textContent = client.name.replace(/^[«"'\s]+/, '').charAt(0).toUpperCase();
      avatar.setAttribute('aria-hidden', 'true');
      const text = document.createElement('div');
      text.append(highlighted('span', client.name, name), highlighted('small', client.phone || t('без телефону'), client.phone ? phone : null));
      option.append(avatar, text);
      if (client.overdue) {
        const badge = document.createElement('span');
        badge.className = 'badge overdue';
        badge.textContent = t('Є прострочена');
        option.append(badge);
      }
      // mousedown, а не click: інакше поле втратить фокус і список закриється раніше.
      option.addEventListener('mousedown', event => { event.preventDefault(); choose(client); });
      list.append(option);
    });
    input.closest('.combo').append(list);
    input.setAttribute('aria-expanded', 'true');
  }

  function setFields(name, phone, fields) {
    nameInput.value = name;
    phoneInput.value = phone;
    for (const [field, value] of Object.entries(fields)) form.elements[field].value = value;
  }
  function choose(client) {
    setFields(client.name, client.phone, client.fields);
    close();
    noteText.textContent = t('Дані підставлено: {name}, {contracts}.', { name: client.name, contracts: count(client.rentals, 'договір|договори|договорів') })
      + (client.overdue ? ` ${t('Увага: є неповернена вчасно техніка!')}` : '');
    note.classList.toggle('warning', client.overdue > 0);
    noteButton.textContent = t('Очистити');
    noteButton.onclick = () => {
      setFields('', '', Object.fromEntries(Object.keys(client.fields).map(field => [field, ''])));
      note.hidden = true;
      nameInput.focus();
      close();
    };
    note.hidden = false;
  }

  for (const input of [nameInput, phoneInput]) {
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-expanded', 'false');
    input.setAttribute('aria-controls', 'client-options');
    input.addEventListener('blur', close);
    input.addEventListener('input', () => {
      const query = input.value.trim();
      // Повний номер знайомого клієнта: якщо ім’я ще порожнє, підставляємо дані одразу.
      if (input === phoneInput && !nameInput.value.trim() && digits(query).length >= 10) {
        const same = clients.filter(client => digits(client.phone).length >= 9 && digits(client.phone).slice(-9) === digits(query).slice(-9));
        if (same.length === 1) { choose(same[0]); return; }
      }
      if (input === phoneInput && digits(query).length < 2) close();
      else open(input, query);
    });
    input.addEventListener('keydown', event => {
      if (event.key === 'Escape' && list) { event.preventDefault(); close(); }
      else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        if (!list) open(input, input.value.trim());
        if (!list) return;
        event.preventDefault();
        setActive(active < 0 && event.key === 'ArrowUp' ? -1 : active + (event.key === 'ArrowDown' ? 1 : -1), input);
      } else if (event.key === 'Enter' && list && active >= 0) {
        event.preventDefault();
        list.children[active].dispatchEvent(new MouseEvent('mousedown', { cancelable: true }));
      }
    });
  }
  nameInput.addEventListener('click', () => { if (!nameInput.value && !list) open(nameInput, ''); });
  form.querySelector('[data-toggle]')?.addEventListener('mousedown', event => {
    event.preventDefault();
    const wasOpen = Boolean(list);
    nameInput.focus();
    if (wasOpen) close(); else open(nameInput, '');
  });
})();
