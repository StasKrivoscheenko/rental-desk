'use strict';
// Після закриття останньої вкладки програми сеанс завершується; поки хоч одна відкрита, він триває.
(() => {
  const { csrf, ping: pingUrl, closing: closingUrl, login, ended: endedText, enter } = document.currentScript.dataset;
  const body = () => new URLSearchParams({ csrf_token: csrf });
  const tabs = 'BroadcastChannel' in window ? new BroadcastChannel('rentaldesk') : null;
  let stayingInApp = false, ended = false;

  async function ping() {
    if (ended) return;
    try {
      const response = await fetch(pingUrl, { method: 'POST', body: body(), credentials: 'same-origin' });
      if (response.status === 401 || response.status === 400) showEnded();
    } catch { /* сервер тимчасово недоступний, спробуємо наступного разу */ }
  }
  function showEnded() {
    ended = true;
    clearInterval(timer);
    const note = document.createElement('div');
    note.className = 'session-ended';
    note.setAttribute('role', 'alert');
    note.append(`${endedText} `);
    const link = document.createElement('a');
    link.href = login;
    link.textContent = enter;
    note.append(link);
    document.body.append(note);
  }

  // Лише справжній перехід у межах програми: без скасованих дій, завантажень і нових вкладок.
  addEventListener('click', event => {
    const link = event.target.closest?.('a[href]');
    if (!link || event.defaultPrevented || event.ctrlKey || event.shiftKey || event.metaKey) return;
    if (link.target !== '_blank' && !('download' in link.dataset)) stayingInApp = link.origin === location.origin;
  });
  addEventListener('submit', event => { if (!event.defaultPrevented) stayingInApp = true; });

  addEventListener('pagehide', () => {
    if (stayingInApp || ended) return;
    navigator.sendBeacon(closingUrl, body());
    tabs?.postMessage('closing');
  });
  // Браузер сповільнює таймери фонових вкладок, тому на закриття сусідньої відповідаємо одразу.
  tabs?.addEventListener('message', async () => { for (let i = 0; i < 3; i++) await ping(); });
  addEventListener('pageshow', event => { stayingInApp = false; if (event.persisted) ping(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) ping(); });
  const timer = setInterval(ping, 4000);
})();
