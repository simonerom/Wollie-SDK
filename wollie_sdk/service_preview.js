// Host of the offline service preview. No network or provider execution.
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const frame = byId('app');
  const {actions, rows, child, maxRead, maxProposal, reserved} = JSON.parse(byId('setup').textContent);
  const isObject = value => value !== null && typeof value === 'object'
    && Object.getPrototypeOf(value) === Object.prototype;
  const check = value => { if (!value) throw Error('Invalid request'); };

  function normalize(value, depth = 0) {
    check(depth <= 12);
    if (isObject(value)) {
      return Object.fromEntries(Object.keys(value).sort().map(key => {
        check(!reserved.includes(key.toLowerCase()));
        return [key, normalize(value[key], depth + 1)];
      }));
    }
    if (Array.isArray(value)) {
      check(value.length === Object.keys(value).length);
      return value.map(item => normalize(item, depth + 1));
    }
    check(value === null || typeof value === 'string' || typeof value === 'boolean' || Number.isFinite(value));
    return value;
  }

  const canonical = value => JSON.stringify(normalize(value));
  function handle(data) {
    check(isObject(data) && Object.keys(data).sort().join() === 'body,connection,id,kind,operation');
    const {connection, operation, kind, body} = data;
    check(typeof connection === 'string' && Object.hasOwn(actions, connection));
    check(typeof operation === 'string' && isObject(body));
    const key = canonical(body);
    check(new TextEncoder().encode(key).byteLength <= (kind === 'query' ? maxRead : maxProposal));
    if (kind === 'settings') {
      check(key === '{}' && ['credentials','accounts','plans','attachments','recovery'].includes(operation));
      byId('review').hidden = false;
      byId('status').textContent = 'Wollie settings shortcut · ' + operation + ' · Preview only';
      byId('details').textContent = 'Only Wollie can display this form. Never enter a credential in a mini app.';
      return {status: 'shortcut_requested'};
    }
    if (kind === 'query') {
      const row = rows.find(row => row.connection === connection &&
        row.operation === operation && canonical(row.body) === key);
      check(row);
      return row.result;
    }
    check(kind === 'proposal' && actions[connection].includes(operation));
    byId('review').hidden = false;
    byId('status').textContent = 'Latest sample proposal · ' + connection + ' · ' + operation + ' · Not sent';
    byId('details').textContent = JSON.stringify(body, null, 2);
    return {status: 'pending_confirmation', saved: false, operation};
  }

  window.addEventListener('message', event => {
    if (event.source !== frame.contentWindow || !Number.isSafeInteger(event.data?.id)) return;
    const id = event.data.id;
    try {
      const result = handle(event.data);
      frame.contentWindow.postMessage({id, ok: true, result}, '*');
    } catch {
      frame.contentWindow.postMessage({id, ok: false}, '*');
    }
  });
  frame.srcdoc = child;
})();
