(() => {
  const get = id => document.getElementById(id);
  const {days, labels} = JSON.parse(get('observations').textContent);
  const byDay = new Map(days.map((d, i) => [d.day, i]));
  const picker = get('stat-day'), metric = get('metric');
  const fmt = n => n == null ? '—' : n.toLocaleString('zh-CN');
  const signed = n => (n > 0 ? '+' : '') + fmt(n);
  const node = (tag, text = '', cls = '') => {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  };
  const diff = (d, prev, key) => prev && prev.categories[key] != null ?
    signed(d.categories[key] - prev.categories[key]) : '—';

  function trend(i) {
    const plot = get('plot'), key = metric.value;
    const last = Date.parse(days[i].day), step = 86400000;
    const first = Math.max(last - 29 * step, Date.parse(days[0].day));
    const values = [];
    for (let t = first; t <= last; t += step) {
      const day = new Date(t).toISOString().slice(0, 10), row = days[byDay.get(day)];
      values.push({day, n: row?.categories[key] ?? row?.[key], observed: !!row});
    }
    const max = Math.max(1, ...values.map(x => x.n ?? 0));
    plot.replaceChildren();
    const label = metric.selectedOptions[0].textContent;
    plot.setAttribute('aria-label', label + '，按日期排列');
    for (const {day,n,observed} of values) {
      const col = node(observed ? 'button' : 'span', '', 'column');
      const count = !observed ? '缺测' : n == null ? '基线' : fmt(n);
      col.title = day + ' ' + label + ' ' + count;
      col.setAttribute('aria-label', col.title);
      const bar = node('i');
      bar.style.height = n ? (n / max * 72) + '%' : '2px';
      col.append(node('b',count),bar,node('small',day.slice(5).replace('-', '/')));
      if (observed) col.onclick = () => select(day);
      if (day === days[i].day) col.setAttribute('aria-current','date');
      plot.append(col);
    }
    plot.scrollLeft = plot.scrollWidth;
    get('plot-note').textContent = '截至所选日期，最多显示 30 天。点击柱形查看当日记录。';
  }

  function select(day) {
    const i = byDay.get(day), d = days[i], prev = days[i - 1];
    picker.value = day;
    const interval = prev ? '与 ' + prev.day + ' 的快照相比' : '首次观测，作为后续对比的基线';
    get('interval').textContent = interval + ' · 北京时间' + (d.partial ? ' · 本次审核中断，仅同步仓库信息' : '');
    get('totals').replaceChildren(...[
      ['在册项目',fmt(d.total)], ['新增项目',fmt(d.added)],
      ['停止展示',fmt(d.removed)], ['净变化',prev ? signed(d.total-prev.total) : '—']
    ].map(([name,count]) => {
      const item = node('div',name);
      item.append(node('strong',count));
      return item;
    }));
    trend(i);
    get('breakdown').replaceChildren(...Object.entries(labels).map(([k,name]) => {
      const row = node('button');
      row.title = '查看' + name + '项目趋势';
      row.setAttribute('aria-pressed',String(metric.value === k));
      const icon = node('img');
      icon.src = '../assets/' + k + '.svg';
      icon.alt = '';
      const track = node('span'), bar=node('i');
      bar.style.width = 100 * d.categories[k] / d.total + '%';
      track.append(bar);
      row.append(icon,node('b',name),track,node('strong',fmt(d.categories[k])),node('small',diff(d,prev,k)));
      row.onclick = () => {
        metric.value = k;
        select(day);
        metric.focus({preventScroll:true});
        get('plot').scrollIntoView({block:'center'});
      };
      return row;
    }));
    get('ranking-note').textContent = prev ?
      prev.day + ' 至 ' + day + '，共 ' + fmt(d.comparable) + ' 个项目两次均同步成功，按星标净增量取前五。' :
      '从第二次观测开始比较星标变化。';
    get('ranking').replaceChildren(...d.hot.map((p,j) => {
      const row=node('li'),link=node('a',p.repo);
      link.href = 'https://github.com/' + p.repo;
      row.append(node('b',String(j+1)),link,node('span','★ ' + fmt(p.stars)),node('strong',signed(p.delta)));
      return row;
    }));
    if (prev && !d.hot.length) get('ranking-note').textContent += '没有可展示的增长记录。';
  }
  picker.onchange = metric.onchange = () => select(picker.value);
  for (const button of document.querySelectorAll('[data-day]')) {
    button.onclick = () => { select(button.dataset.day); picker.focus(); picker.scrollIntoView({block:'center'}); };
  }
  select(days[days.length - 1].day);
})();
