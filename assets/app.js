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
  // Each recognized intent must match. Unrecognized words remain literal filters.
  const normalize = value => value.normalize('NFKC').toLowerCase().trim();
  const intents = [
    ['生日', /(?:记住|记得|提醒)?(?:我的)?生日/, /生日|birthday/],
    ['看视频', /(?:自己|主动|陪我|一起)?(?:刷|看)(?:短)?视频/, /(?:刷|看|观看|浏览|分享).{0,5}视频|视频.{0,4}(?:观看|分享|浏览)/],
    ['主动聊天', /主动(?:来|给我|找我|跟我|和我|联系我|发起)?(?:发消息|发信息|说话|搭话|开口|聊天|对话|私信|找我|联系|打招呼)|主动来找我(?:聊天|说话)?|自己找我(?:聊天|说话)?|主动找我|主动来找我|主动搭讪|主动问候|主动给我发消息/, /主动.{0,8}(?:找你|找主人|找我|分享|聊天|私信|发消息|问候|打招呼|开口|发起对话|联系|说话|搭话|来信|推送|发言|私聊|发信息|交流)|自己.{0,4}(?:开口|找你|来找|搭话)|主动性聊天|主动交互|主动消息|主动对话/],
    ['偏好', /(?:记住|记得|了解|学会|知道)?(?:我|我的|用户的)?(?:喜好|口味|偏好|爱好|喜欢什么|喜欢的东西|兴趣爱好)/, /偏好|喜好|口味|爱好|你喜欢|你爱吃|你讨厌|兴趣标签|用户兴趣|preferences?/],
    ['共同回忆', /(?:记住|记得|回忆)?(?:我们)?(?:的)?(?:共同回忆|共同经历|以前聊过的事|上次聊的事|我说过的话)/, /共同|经历|回忆|旧事|往事|上次|旧对话|你说过|曾经|相处|聊过|过往|约定/],
    ['记忆', /(?:换个?(?:窗口|会话)|下次|跨会话|长期|永久)?(?:还|也)?(?:能)?(?:记得|记住|记忆|想起|回忆)(?:上次聊的事|我说过的话|我|以前的事)?|不忘记我|长期记忆|跨会话|memory/, /记忆|回忆|记得|记住|召回|想起|跨会话|memory/],
    ['日记', /(?:自己|主动|每天)?(?:写|记录|整理)?(?:日记|手帐|手账)|diary/, /日记|手帐|手账|diary/],
    ['B站', /(?:一起|自己|主动|陪我)?(?:看|刷|逛)?(?:b\s*站|哔哩哔哩|bilibili)(?:视频)?/, /b\s*站|哔哩哔哩|bilibili/],
    ['桌宠', /(?:养一只|养个)?(?:桌面(?:宠物|小宠物|伙伴|挂件|精灵)|桌宠|desktop pet)/, /桌宠|桌面.{0,5}(?:宠物|小鱼|陪伴|伙伴|鲸鱼|挂件|精灵|角色)|desktop pet/],
    ['语音', /(?:用)?(?:语音|声音)(?:聊天|交流|对话|通话|互动|说话)?|开口说话|朗读|tts|voice/, /语音|音色|朗读|声线|配音|tts|voice/],
    ['情绪', /情绪(?:变化)?|心情(?:变化)?|情感|emotion/, /心情|情绪|情感|开心|难过|生气|吃醋|emotion/],
    ['关系', /亲密度|好感度?|亲密关系|友好度|关系养成/, /好感|亲密|关系值|羁绊|友好度/],
    ['人设', /(?:自定义|更换|切换|设置|修改)?(?:角色卡|人设卡?|人格|性格|说话风格|说话方式)|persona/, /人格|角色卡|人设|性格|语气|说话风格|persona/],
    ['交朋友', /交(?:新)?朋友|认识朋友|交友|社交/, /交友|朋友|好友|社交|关系网|社群/],
    ['微信', /微信|wechat/, /微信|wechat/],
    ['QQ', /qq(?:聊天)?/, /qq/],
    ['聊天', /(?:陪我|一起|跟我|和我)?聊天/, /聊天|私聊|对话|陪聊|发消息|交流|发言|搭话/],
    ['群聊', /群聊|群里聊天|群消息|(?:^| )群$/, /群聊|群消息|群内|群友|群组|群里|群互动|qq群/],
    ['摸头', /摸摸头|摸头|摸摸|摸鱼头/, /摸头|抚摸|摸摸|摸一摸|摸她|摸它/],
    ['表情', /表情包?|换表情/, /表情|颜文字|贴纸/],
    ['自主', /自主(?:行动|生活)?|自己安排(?:生活|活动|作息)?/, /自主|自己安排|独立生活|作息/],
    ['学习', /学习(?:成长)?|越聊越懂我|从反馈中学习/, /学习|反思|调整偏好|吸取经验|反馈.{0,6}调整/],
  ];
  let order = cards;
  const index = cards.map(el => {
    const d = el.dataset;
    const snippets = [d.scene, el.querySelector('.original').textContent, ...JSON.parse(d.proof), d.search];
    return {el, snippets, text: snippets.map(normalize)};
  });
  function parseSearch(value) {
    const q = normalize(value).replace(/^https?:\/\/github\.com\//,'').replace(/(?:\.git)?\/$|\.git$/,'');
    if (!q) return {q, terms:[]};
    if (cards.some(el => el.dataset.id === q)) return {q, exact:true, terms:[]};
    let remaining = q;
    const terms = [];
    if (!/^[a-z0-9_.-]+(?:\/[a-z0-9_.-]+)?$/.test(q) || /^(?:qq|memory|persona|wechat|emotion|bilibili|diary|voice|tts)$/.test(q)) {
      for (const [label, pattern, match] of intents) {
        if (!pattern.test(remaining)) continue;
        terms.push({label, match});
        remaining = remaining.replace(pattern,' ');
      }
    }
    if (terms.length) remaining = remaining.replace(/有没有办法|有没有|可不可以|能不能|如何|怎么|什么插件|我希望|我想要?|想找|大肥鱼|鲸鱼娘|小鲸鱼|可以|能够|一个|一些|插件|资源|项目|并且|同时|功能|给我|帮我|她|它|让|会|能|还|想|的|我|和|与|跟|也|吗|呢|啊|吧|[，。！？、,!?+]/g,' ');
    for (const word of remaining.split(/\s+/).filter(w => w && !(terms.length && /^(?:在|上|上面|里|里面|通过|每天|用|用来|想要|请问|一下|陪|一起|自己)$/.test(w)))) terms.push({label:word,match:{exec:s=>s.includes(word)?{0:word,index:s.indexOf(word)}:null}});
    return {q,terms};
  }
  function searchResults({q,terms,exact}) {
    const results = new Map();
    if (!q) return results;
    for (const {el,text,snippets} of index) {
      const {id,name} = el.dataset;
      if (exact && id !== q) continue;
      const direct = text.some(s => s.includes(q));
      let score = id === q || normalize(name) === q ? 1000 : id.includes(q) ? 200 : direct ? 100 : 0;
      let found = true, sample = '';
      for (const {match} of terms) {
        const i = text.findIndex(s => match.exec(s));
        if (i < 0) {found=false; break;}
        score += i === 0 ? 15 : i === 1 ? 10 : 5;
        if (!sample && i !== 1 && i !== text.length-1) {
          const pos = match.exec(text[i]).index;
          const start = pos>66 ? pos-22 : 0;
          const raw = snippets[i].trim();
          sample = (start ? '…' : '') + raw.slice(start,start+85) + (raw.length>start+85?'…':'');
        }
      }
      if (direct || exact || found) results.set(el,{score,sample: id.includes(q) ? '' : sample});
    }
    return results;
  }
  function update() {
    const parsed = parseSearch(search.value);
    const query = parsed.q;
    const results = searchResults(parsed);
    const sorted = [...cards];
    if (query && sort.value === 'default') sorted.sort((a,b) => (results.get(b)?.score || 0) - (results.get(a)?.score || 0));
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
    if (sorted.some((el,i) => el !== order[i])) {
      items.replaceChildren(...sorted);
      order = sorted;
    }
    sorted.forEach(el => {
      const d = el.dataset;
      const hide = (saved && !favorites.has(d.id)) ||
        (cat !== 'all' && !d.tags.split(' ').includes(cat)) ||
        (type.value !== 'all' && d.type !== type.value) ||
        (!!query && !results.has(el));
      if (hide !== el.hidden) el.hidden = hide;
      if (!hide) {
        count++;
        const hint = el.querySelector('.match');
        const sample = results.get(el)?.sample || '';
        if (hint.textContent !== sample) hint.textContent = sample;
        hint.hidden = !sample;
      }
      if (!el.hidden && (d.highlight || 'all') !== cat) {
        el.dataset.highlight = cat;
        const group = el.querySelector('.tags');
        const tags = [...group.querySelectorAll('.tag')];
        const ordered = d.tags.split(' ').map(k => tags.find(t => t.classList.contains(k)));
        if (cat !== 'all') ordered.unshift(ordered.splice(d.tags.split(' ').indexOf(cat), 1)[0]);
        group.prepend(...ordered);
        if (ordered.length > 3) group.querySelector('.more').title = ordered.slice(3).map(t => t.textContent).join('、');
      }
    });
    tabs.forEach(t => t.setAttribute('aria-pressed',t.dataset.cat === cat));
    $('.saved').classList.toggle('selected',saved);
    $('#heading').textContent = saved ? '我的收藏' : query && cat === 'all' ? '搜索结果' : tabs.find(t => t.dataset.cat === cat).textContent + '资源';
    const note = $('#match-note');
    note.hidden = !query;
    const summary = parsed.exact ? '精确匹配仓库' : '匹配 ' + parsed.terms.map(t=>t.label).join(' + ');
    note.textContent = summary + ' · ' + (count ? (parsed.exact ? '已定位到原项目' : '已检索仓库信息、使用场景和 README 引文') : '可换个说法，或减少筛选条件');
    $$('.examples button').forEach(btn=>btn.setAttribute('aria-pressed', query===btn.textContent));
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
  $$('.examples button').forEach(btn=>btn.onclick = () => {
    search.value = search.value === btn.textContent ? '' : btn.textContent;
    update();
  });
  search.addEventListener('keydown',e=>{
    if (e.key==='Enter' && !e.isComposing) {
      e.preventDefault();
      search.blur();
      $('#resources').scrollIntoView({block:'start'});
    }
  });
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
