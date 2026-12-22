(() => {
  const $ = s => document.querySelector(s);
  const $$ = s => [...document.querySelectorAll(s)];
  let timer;
  function toast(message) {
    const box = $('#toast');
    box.textContent = message;
    box.hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => box.hidden = true, 2300);
  }
  const key = 'fishatlas:favorites';
  const read = () => {
    try { return new Set(JSON.parse(localStorage.getItem(key) || '[]')); }
    catch { return new Set(); }
  };
  let favorites = read();
  const paint = () => $$('[data-save]').forEach(b => {
    const saved = favorites.has(b.dataset.save);
    b.setAttribute('aria-pressed', saved);
    b.title = saved ? '取消收藏' : '收藏资源';
  });
  paint();
  $$('[data-save]').forEach(b => b.onclick = () => {
    const id = b.dataset.save;
    const had = favorites.has(id);
    if (had) favorites.delete(id);
    else favorites.add(id);
    try {
      localStorage.setItem(key, JSON.stringify([...favorites]));
      toast(had ? '已取消收藏' : '已加入我的收藏');
    } catch { toast('浏览器未允许存储，本次收藏仅在当前页有效'); }
    paint();
    if ($('#items')) update();
  });
  window.addEventListener('pageshow', e => {
    if (e.persisted) {
      favorites = read();
      paint();
      if ($('#items')) update();
    }
  });
  if (!$('#items')) return;
  const items = $('#items'), cards = [...items.children], tabs = $$('[data-cat]');
  const search = $('#search'), type = $('#type'), sort = $('#sort');
  const params = new URLSearchParams(location.search);
  let cat = tabs.find(t => t.dataset.cat === params.get('category'))?.dataset.cat || 'all';
  if (params.get('category') === 'growth') cat = 'learning';
  let saved = params.get('saved') === '1';
  let view = params.get('view') === 'list' ? 'list' : 'grid';
  search.value = params.get('q') || '';
  for (const select of [type, sort]) {
    if ([...select.options].some(o => o.value === params.get(select.id))) select.value = params.get(select.id);
  }
  function update() {
    const query = search.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    const exact = query.length === 1 && cards.some(el => el.dataset.id === query[0]);
    const sorted = [...cards];
    if (sort.value === 'name') sorted.sort((a,b) => a.dataset.name.localeCompare(b.dataset.name,'zh-CN'));
    if (sort.value === 'recent') sorted.sort((a,b) => b.dataset.date.localeCompare(a.dataset.date));
    if (sort.value === 'stars') sorted.sort((a,b) => b.dataset.stars - a.dataset.stars);
    const hot = sort.value === 'hot';
    $('#hot-note').hidden = !hot;
    items.classList.toggle('hot', hot);
    if (hot) sorted.sort((a,b) => {
      const delta = el => el.dataset.delta === '' ? -Infinity : Number(el.dataset.delta);
      return delta(b) - delta(a) || b.dataset.stars - a.dataset.stars;
    });
    let count = 0;
    sorted.forEach((el,i) => {
      const d = el.dataset;
      el.hidden = (saved && !favorites.has(d.id)) ||
        (cat !== 'all' && !d.tags.split(' ').includes(cat)) ||
        (type.value !== 'all' && d.type !== type.value) ||
        (exact ? d.id !== query[0] : !query.every(q => d.search.toLowerCase().includes(q)));
      if (!el.hidden) count++;
      if (!el.hidden && (d.highlight || 'all') !== cat) {
        el.dataset.highlight = cat;
        const group = el.querySelector('.tags');
        const tags = [...group.querySelectorAll('.tag')];
        const ordered = d.tags.split(' ').map(k => tags.find(t => t.classList.contains(k)));
        if (cat !== 'all') ordered.unshift(ordered.splice(d.tags.split(' ').indexOf(cat), 1)[0]);
        group.prepend(...ordered);
        if (ordered.length > 3) group.querySelector('.more').title = ordered.slice(3).map(t => t.textContent).join('、');
      }
      if (items.children[i] !== el) items.insertBefore(el,items.children[i]);
    });
    tabs.forEach(t => t.setAttribute('aria-pressed',t.dataset.cat === cat));
    $('.saved').classList.toggle('selected',saved);
    $('#heading').textContent = saved ? '我的收藏' : tabs.find(t => t.dataset.cat === cat).textContent + '资源';
    $('#count').textContent = count;
    $('#empty').hidden = !!count;
    $('#empty h3').textContent = saved && !favorites.size ? '还没有收藏，点击资源卡上的书签即可收藏' : '没有匹配的资源，试试其他关键词';
    items.classList.toggle('rows',view === 'list');
    $$('[data-view]').forEach(b => b.setAttribute('aria-pressed',b.dataset.view === view));
    const p = new URLSearchParams();
    if (cat !== 'all') p.set('category',cat);
    if (query.length) p.set('q',search.value.trim());
    if (sort.value !== 'default') p.set('sort',sort.value);
    if (type.value !== 'all') p.set('type',type.value);
    if (saved) p.set('saved','1');
    $('#reset').hidden = !p.size;
    if (view !== 'grid') p.set('view',view);
    try { history.replaceState(null,'',location.pathname + (p.size ? '?' + p : '')); } catch {}
  }
  function reset() {
    saved = false; cat = 'all'; sort.value = 'default'; type.value = 'all'; search.value = '';
    update();
  }
  $('.saved').onclick = e => {
    if (e.metaKey || e.ctrlKey) return;
    e.preventDefault();
    const next = !saved;
    reset(); saved = next; update();
  };
  $('#clear').onclick = $('#reset').onclick = reset;
  search.oninput = sort.onchange = type.onchange = update;
  tabs.forEach(t => t.onclick = () => { cat = t.dataset.cat; update(); });
  $$('[data-view]').forEach(b => b.onclick = () => { view = b.dataset.view; update(); });
  document.addEventListener('keydown', e => {
    if (e.key === '/' && e.target !== search && !$('dialog').open && !e.metaKey && !e.ctrlKey) {
      e.preventDefault(); search.focus();
    }
  });
  update();

  const chosen = new Set(), dialog = $('dialog');
  function tray() {
    $('.tray').hidden = !chosen.size;
    $('.tray span').textContent = '已选 ' + chosen.size + ' / 4';
    $('#show').disabled = chosen.size < 2;
    $('#show').textContent = chosen.size < 2 ? '再选一项对比' : '七维对比';
    cards.forEach(el => {
      const btn = el.querySelector('.compare');
      btn.setAttribute('aria-pressed',chosen.has(el));
      btn.lastChild.nodeValue = chosen.has(el) ? '已选择' : '对比';
    });
  }
  cards.forEach(el => el.querySelector('.compare').onclick = () => {
    if (chosen.has(el)) chosen.delete(el);
    else if (chosen.size === 4) return toast('最多同时对比 4 个资源');
    else chosen.add(el);
    tray();
  });
  $('#cancel').onclick = () => { chosen.clear(); tray(); };
  $('#show').onclick = () => {
    const row = document.createElement('tr');
    row.innerHTML = '<th>养成维度</th>';
    $('thead').replaceChildren(row);
    for (const el of chosen) {
      const head = document.createElement('th');
      head.append(el.querySelector('h3 a').cloneNode(true));
      row.append(head);
    }
    $$('tbody tr').forEach(tr => {
      tr.replaceChildren(tr.firstElementChild);
      for (const el of chosen) {
        const has = el.dataset.dims.split(' ').includes(tr.dataset.dim);
        const cell = tr.insertCell();
        cell.textContent = has ? '✓' : '—';
        cell.className = has ? 'yes' : '';
        cell.setAttribute('aria-label',has ? '有文档依据' : '未确认');
      }
    });
    dialog.showModal();
  };
  $('.dialoghead button').onclick = () => dialog.close();
  dialog.onclick = e => { if (e.target === dialog && !dialog.matches(':hover')) dialog.close(); };
})();
