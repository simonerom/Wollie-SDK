// Trusted parent of an offline preview. Only fictional records live in this tab.
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const frame = byId('app'), dialog = byId('review');
  const {records, model, writes, child} = JSON.parse(byId('setup').textContent);
  const store = new Map(records.map(row => [row.id, row]));
  const fields = ['title', 'details', 'due', 'priority', 'state'];
  const fieldLabel = {title:'Title', details:'Details', due:'Due date', priority:'Priority',
    state:'Status', text:'Comment'};
  const actionLabel = {create:'Create record', edit:'Edit record', move:'Change status', comment:'Add comment'};
  const has = (map, key) => typeof key === 'string' && Object.hasOwn(map, key);
  const size = value => new TextEncoder().encode(JSON.stringify(value)).length;
  function check(ok) { if (!ok) throw Error('Invalid request'); }
  function object(value, keys) {
    check(value && Object.getPrototypeOf(value) === Object.prototype);
    check(Object.keys(value).every(key => keys.includes(key)));
  }
  function text(value, limit, required = true) {
    check(typeof value === 'string' && Array.from(value).length <= limit);
    check(!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(value.replaceAll('\n', '')));
    check(!required || value.trim());
    return value.trim();
  }
  function detail(row, offset = 0) {
    check(row);
    return {...row, history: row.history.slice(offset, offset+20),
      next: model.states[row.state].next, more: row.history.length > offset+20};
  }
  function read({route, body}) {
    object(body, route === 'records' ? ['state','query','offset','open_only'] : ['record','offset']);
    const {state = '', query = '', offset = 0, open_only = false} = body;
    check(Number.isSafeInteger(offset) && offset >= 0 && offset <= 1000000);
    if (route === 'detail') return detail(store.get(body.record), offset);
    check(route === 'records' && typeof open_only === 'boolean' && (state === '' || has(model.states, state)));
    const lower = s => s.replace(/[A-Z]/g, c => c.toLowerCase());
    const q = lower(text(query, 100, false));
    const entries = [...store.values()].filter(r =>
      (!state || r.state === state) && (!open_only || !model.states[r.state].closed)
      && lower(r.title+' '+r.details).includes(q));
    const compare = (a,b) => a < b ? -1 : a > b ? 1 : 0;
    entries.sort((a,b) => compare(a.due || '~', b.due || '~') ||
      compare(b.updated, a.updated) || compare(a.id,b.id));
    const items = entries.slice(offset,offset+30).map(({id,title,due,state,priority,revision}) =>
      ({id,title,due,state,priority,revision}));
    return {items, more: entries.length > offset+30, states:model.states, priorities:model.priorities};
  }

  function display(field, value) {
    if (field === 'priority') return model.priorities[value]+' ('+value+')';
    if (field === 'state') return model.states[value].label+' ('+value+')';
    return value || '(empty)';
  }

  function prepare({action, params}) {
    check(writes.includes(action));
    object(params, ['values','record','revision']);
    const {record = null, revision = null, values} = params;
    const creating = action === 'create';
    const old = store.get(record);
    if (creating) check(record === null && revision === null);
    else check(old && old.revision === revision);
    const row = creating ? {state:model.initial, details:'', due:'', revision:0, history:[]} : {...old};
    let body;
    switch (action) {
      case 'create':
      case 'edit':
        object(values, ['title','details','priority','due']);
        Object.assign(row, values);
        row.title = text(row.title,120);
        row.details = text(row.details,400,false);
        row.due = text(row.due,10,false);
        check(has(model.priorities, row.priority));
        if (row.due) {
          check(/^\d{4}-\d\d-\d\d$/.test(row.due) && !row.due.startsWith('0000'));
          check(new Date(row.due).toISOString().slice(0,10) === row.due);
        }
        body = row.title;
        break;
      case 'move':
        object(values, ['state']);
        check(model.states[old.state].next.includes(values.state));
        row.state = values.state;
        body = old.state+' → '+row.state;
        break;
      case 'comment':
        object(values, ['text']);
        body = text(values.text,400);
        break;
      default: throw Error('Invalid action');
    }
    const changes = action === 'comment' ? [{field:'text', before:null, after:body}] : fields
      .filter(field => !old || row[field] !== old[field])
      .map(field => ({field, before:old ? display(field,old[field]) : null, after:display(field,row[field])}));
    check(changes.length);
    return {
      action, title:(old || row).title, changes,
      commit() {
        if (creating) {
          row.id = crypto.randomUUID().replaceAll('-', '');
          check(!store.has(row.id));
        } else check(store.get(record) === old && old.revision === revision);
        row.updated = new Date().toISOString().replace(/\.\d{3}Z$/, '+00:00');
        row.revision++;
        row.history = [{kind:action, body, revision:row.revision, happened:row.updated}, ...row.history];
        const result = {status:'confirmed', record:detail(row)};
        check(size(result) <= 65536);
        store.set(row.id, row);
        return result;
      }
    };
  }

  function review(proposal) {
    check(!dialog.open);
    byId('heading').textContent = actionLabel[proposal.action];
    byId('changes').replaceChildren();
    function show(tag, label) {
      const el = document.createElement(tag);
      el.textContent = label;
      byId('changes').append(el);
    }
    if (proposal.action !== 'create') show('strong',proposal.title);
    for (const {field, before, after} of proposal.changes) {
      show('h3',fieldLabel[field]);
      if (before !== null) show('del',before);
      show('div',after);
    }
    const expires = Date.now()+600000;
    return new Promise((resolve,reject) => {
      const timer = setTimeout(() => finish('expired'), 600000);
      function finish(decision) {
        clearTimeout(timer);
        dialog.oncancel = byId('confirm').onclick = byId('cancel').onclick = null;
        dialog.close();
        if (decision === 'expired' || Date.now() >= expires) return reject(Error('Expired'));
        if (decision === 'cancel') return resolve({status:'cancelled'});
        try { resolve(proposal.commit()); } catch (e) { reject(e); }
      }
      dialog.oncancel = event => {event.preventDefault(); finish('cancel');};
      byId('cancel').onclick = () => finish('cancel');
      byId('confirm').onclick = event => { if (event.isTrusted) finish('confirm'); };
      dialog.showModal();
    });
  }

  window.addEventListener('message', async event => {
    if (event.source !== frame.contentWindow || !Number.isSafeInteger(event.data?.id)) return;
    const {id, kind} = event.data;
    const respond = payload => event.source.postMessage({id, ...payload}, '*');
    try {
      check(size(event.data) <= 4352);
      let result;
      if (kind === 'read') {
        object(event.data, ['kind','id','route','body']);
        check(size(event.data.body) <= 4096);
        result = read(event.data);
      } else {
        check(kind === 'proposal');
        object(event.data, ['kind','id','action','params']);
        check(size({action:event.data.action,...event.data.params}) <= 4096);
        result = await review(prepare(event.data));
      }
      check(size(result) <= 65536);
      respond({ok:true, result});
    } catch { respond({ok:false}); }
  });
  frame.srcdoc = child;
})();
