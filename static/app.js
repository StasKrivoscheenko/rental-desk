'use strict';
// Переклади: ключ — український текст, як і на сервері.
const messages = JSON.parse(document.getElementById('i18n').textContent);
const language = document.documentElement.lang;
const pluralRules = new Intl.PluralRules(language);
const t = (text, values = {}) => (messages[text] ?? text).replace(/{(\w+)}/g, (_, key) => values[key]);
function count(number, forms) {
  const words = t(forms).split('|');
  return `${number} ${words[{ one: 0, few: 1 }[pluralRules.select(number)] ?? words.length - 1]}`;
}
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

// Сповіщення: успішні зникають самі, помилки лишаються до закриття.
function dismiss(toast) {
  toast.classList.add('leaving');
  setTimeout(() => toast.remove(), calm ? 0 : 250);
}
document.querySelectorAll('.toast').forEach(toast => {
  toast.querySelector('[data-dismiss]').addEventListener('click', () => dismiss(toast));
  if (toast.classList.contains('success')) setTimeout(() => dismiss(toast), 6000);
});

// Підтвердження дій у власному вікні: <form data-confirm="текст">.
const dialog = document.getElementById('confirm');
let pendingForm = null;
document.addEventListener('submit', event => {
  const form = event.target;
  if (!form.dataset.confirm || form === pendingForm) return;
  event.preventDefault();
  pendingForm = form;
  const accept = dialog.querySelector('[data-accept]');
  dialog.querySelector('h2').textContent = form.dataset.confirmTitle;
  dialog.querySelector('p').textContent = form.dataset.confirm;
  accept.textContent = form.dataset.confirmAction;
  accept.classList.toggle('danger', 'danger' in form.dataset);
  dialog.showModal();
});
dialog.querySelector('[data-cancel]').addEventListener('click', () => dialog.close());
dialog.querySelector('[data-accept]').addEventListener('click', () => { dialog.close('accept'); });
dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
dialog.addEventListener('close', () => {
  if (dialog.returnValue === 'accept') pendingForm.requestSubmit();
  dialog.returnValue = '';
  pendingForm = null;
});

// Форма оренди: характеристики з каталогу, сума за прайсом, зайнятість на вибрані дати.
const rentalForm = document.querySelector('.rental-form');
if (rentalForm) {
  const catalogue = JSON.parse(document.getElementById('catalogue').textContent);
  const { equipment_id: picker, equipment: name, start_date: start, due_date: due, price, rent_price: rate, rent_period: period } = rentalForm.elements;
  const summary = rentalForm.querySelector('[data-summary]');
  const applyPrice = rentalForm.querySelector('[data-apply-price]');
  const busyNote = rentalForm.querySelector('[data-busy]');
  const emptyNote = busyNote.innerHTML;
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 2 });
  const money = sum => t('{sum} грн', { sum: number.format(sum) });
  const shortDate = iso => iso.split('-').reverse().join(['en', 'es', 'fr'].includes(language) ? '/' : '.');
  let priceIsManual = price.value !== '';

  const span = () => (new Date(due.value) - new Date(start.value)) / 86400000;
  const listPrice = () => {
    const item = catalogue[picker.value];
    return item && span() >= 0 ? Math.round(item.price * Math.max(1, span()) * 100) / 100 : null;
  };
  // Те саме правило, що й у find_conflict на сервері; остаточно перевіряє сервер.
  const conflict = () => catalogue[picker.value]?.busy.find(rental => String(rental.id) !== rentalForm.dataset.rental
    && (start.value === rental.start_date || (start.value < rental.until && rental.start_date < due.value)));

  function update() {
    due.min = start.value;
    const total = listPrice(), length = span();
    if (total !== null && !priceIsManual) price.value = total;
    applyPrice.hidden = total === null || Number(price.value) === total;
    if (total !== null) applyPrice.textContent = t('За прайсом {sum}', { sum: money(total) });
    if (Number.isNaN(length)) summary.textContent = '';
    else if (length < 0) summary.textContent = t('Дата повернення раніша за дату передачі');
    else {
      const rentalDays = Math.max(1, length);
      summary.textContent = count(rentalDays, 'день|дні|днів')
        + (price.value ? ` · ${t('{sum} за добу', { sum: money(price.value / rentalDays) })}` : '');
    }
    const taken = length >= 0 && conflict();
    busyNote.classList.toggle('warning', Boolean(taken));
    if (taken) busyNote.textContent = t('На ці дати техніка зайнята: договір № {no}, {start} – {end}',
      { no: taken.contract_no, start: shortDate(taken.start_date), end: shortDate(taken.due_date) });
    else busyNote.innerHTML = emptyNote;
  }

  picker.addEventListener('change', () => {
    const item = catalogue[picker.value];
    if (item) {
      name.value = item.name;
      for (const [field, value] of Object.entries(item.fields)) rentalForm.elements[field].value = value;
      rate.value = '';
      period.value = 'добу'; // іде в договір, тож завжди українською
      priceIsManual = false;
    }
    update();
  });
  applyPrice.addEventListener('click', () => { priceIsManual = false; update(); });
  price.addEventListener('input', () => { priceIsManual = price.value !== ''; update(); });
  [start, due].forEach(input => input.addEventListener('input', update));
  update();
}
