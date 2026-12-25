(() => {
  const {site, scope, since, next, total} = document.currentScript.dataset;
  const status = document.getElementById('pv-status');
  const archived = JSON.parse(document.getElementById('pv-archive')?.textContent || '{}');
  const fmt = n => n == null ? '—' : n.toLocaleString('zh-CN');
  const dayMs = 86400000;
  const dateAt = time => new Date(time).toISOString().slice(0,10);
  const view = document.querySelector('footer .pv-link');
  const official = location.origin + location.pathname;
  const excluded = !official.startsWith(site) || window.top !== window.self ||
    navigator.webdriver || navigator.globalPrivacyControl || navigator.doNotTrack === '1' ||
    /bot\b|crawler|spider|headless|preview\b/i.test(navigator.userAgent);

  async function counter(day, increment) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 6500);
    try {
      const operation = increment ? 'hit' : 'get';
      const url = 'https://abacus.jasoncameron.dev/' + operation + '/' + scope + '/pv-' + day;
      const response = await fetch(url, {
        credentials:'omit', referrerPolicy:'no-referrer', cache:'no-store',
        redirect:'error', signal:controller.signal, keepalive:increment
      });
      const data = await response.json();
      if (!increment && response.status === 404 && data.error === 'Key not found') return 0;
      if (response.ok && Number.isSafeInteger(data.value) && data.value >= 0) return data.value;
    } catch {
      // An interrupted write may have succeeded. Never retry a hit.
    } finally { clearTimeout(timer); }
    return null;
  }

  function render(today, counts, cumulative, note) {
    document.querySelectorAll('[data-views]').forEach(el => { el.textContent = fmt(cumulative); });
    if (cumulative == null) view.textContent = '查看浏览统计';
    if (!status) return;
    const day = offset => dateAt(Date.parse(today) + offset * dayMs);
    document.getElementById('pv-today').textContent = fmt(counts[today]);
    document.getElementById('pv-yesterday').textContent = fmt(counts[day(-1)]);
    status.textContent = note;
    const chart = document.getElementById('pv-days');
    const dates = Array.from({length:7},(_,i)=>day(i-6)).filter(d=>d >= since);
    if (dates.length < 2) return;
    const max = Math.max(1,...dates.map(d=>counts[d] ?? 0));
    for (const d of dates) {
      const n = counts[d], row = document.createElement('div');
      const label = document.createElement('span'), bar = document.createElement('i'), number = document.createElement('b');
      label.textContent = d === today ? '今天' : d.slice(5).replace('-', '/');
      bar.style.width = (n ?? 0) * 100 / max + '%';
      number.textContent = fmt(n);
      row.title = d + ' · ' + (n == null ? '暂无数据' : fmt(n) + ' 次');
      row.append(label,bar,number);
      chart.append(row);
    }
    chart.hidden = false;
  }

  let started = false;
  async function start() {
    if (started || document.visibilityState !== 'visible' || document.prerendering) return;
    started = true;
    document.removeEventListener('visibilitychange',start);
    document.removeEventListener('prerenderingchange',start);
    const today = dateAt(Date.now() + 8*3600000);
    const delayed = (Date.parse(today)-Date.parse(next))/dayMs;
    if (excluded || delayed < 0) {
      render(today, archived, null, '本次访问未计数。仅展示已归档的每日数据。');
      return;
    }
    // Read any closed days awaiting the next successful cloud publication.
    const dates = Array.from({length:Math.min(6,delayed)+1},(_,i)=>dateAt(Date.parse(today)-i*dayMs));
    const values = await Promise.all(dates.map((d,i)=>counter(d,i===0)));
    const counts = {...archived};
    dates.forEach((d,i)=>{counts[d]=values[i];});
    const complete = delayed<=6 && values.every(v=>v!=null);
    const sum = complete ? values.reduce((a,b)=>a+b, Number(total)) : null;
    render(today,counts,sum,complete ?
      '自 ' + since + ' 起统计 · 北京时间 · 打开或刷新页面均计入浏览量' :
      '部分计数暂不可用，缺失数据用「—」标记。');
  }
  document.addEventListener('visibilitychange',start);
  document.addEventListener('prerenderingchange',start);
  start();
})();
