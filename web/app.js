/* ===================================================================
   DataVision · 纯 SVG 可视化引擎
   所有图表由原生 SVG + CSS 动画绘制，无任何第三方库 / CDN
   =================================================================== */
(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';
  const $ = (id) => document.getElementById(id);
  const screen = $('screen');

  /* ---------------- 通用工具 ---------------- */
  function E(tag, attrs, text) {
    const e = document.createElementNS(NS, tag);
    if (attrs) for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text !== undefined) {
      if (text && text.nodeType) e.appendChild(text); // 支持子节点（如渐变定义）
      else e.textContent = text;
    }
    return e;
  }
  function mount(id, nodes) { $(id).replaceChildren(...nodes); return $(id); }
  function fmt(v, decimals) {
    decimals = decimals || 0;
    return Number(v).toLocaleString('zh-CN', {
      minimumFractionDigits: decimals, maximumFractionDigits: decimals,
    });
  }
  function linear(id, stops, x1, y1, x2, y2) {
    const g = E('linearGradient', { id, x1: x1 || '0%', y1: y1 || '0%', x2: x2 || '0%', y2: y2 || '100%' });
    stops.forEach((s) => g.appendChild(E('stop', { offset: s[0], 'stop-color': s[1], 'stop-opacity': s[2] === undefined ? 1 : s[2] })));
    return g;
  }
  function css(variable) { return getComputedStyle(screen).getPropertyValue(variable).trim(); }

  const tooltip = $('tooltip');
  function showTip(html, x, y) {
    tooltip.innerHTML = html;
    tooltip.style.left = x + 'px';
    tooltip.style.top = y + 'px';
    tooltip.classList.add('show');
  }
  function hideTip() { tooltip.classList.remove('show'); }

  /* ---------------- 数字滚动 ---------------- */
  function countUp(el, target, decimals) {
    const from = parseFloat(el.dataset.value);
    const start = isNaN(from) ? 0 : from;
    const t0 = performance.now();
    const dur = 720;
    function step(t) {
      const p = Math.min(1, (t - t0) / dur);
      const ease = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(start + (target - start) * ease, decimals);
      if (p < 1) requestAnimationFrame(step);
      else el.dataset.value = String(target);
    }
    requestAnimationFrame(step);
  }

  /* ---------------- 1. KPI 卡片 ---------------- */
  function renderKpis(kpis) {
    const row = $('kpiRow');
    if (!row.children.length) {
      kpis.forEach((k) => {
        const card = document.createElement('div');
        card.className = 'kpi-card';
        card.dataset.kpi = k.key;
        card.innerHTML =
          '<div class="kpi-top"><span class="kpi-label">' + k.label + '</span><span class="kpi-icon">' + k.icon + '</span></div>' +
          '<div class="kpi-value-row"><span class="kpi-value" data-testid="kpi-' + k.key + '">0</span><span class="kpi-unit">' + k.unit + '</span></div>' +
          '<div class="kpi-bottom"><div class="kpi-delta"><span>同比 <b class="kpi-yoy"></b></span><span>环比 <b class="kpi-mom"></b></span></div>' +
          '<svg class="kpi-spark" viewBox="0 0 88 26" preserveAspectRatio="none"></svg></div>';
        row.appendChild(card);
      });
    }
    kpis.forEach((k) => {
      const card = row.querySelector('[data-kpi="' + k.key + '"]');
      const decimals = k.key === 'conversion' || k.key === 'latency' ? 2 : 0;
      countUp(card.querySelector('.kpi-value'), k.value, decimals);
      const yoy = card.querySelector('.kpi-yoy');
      const mom = card.querySelector('.kpi-mom');
      yoy.textContent = (k.yoy >= 0 ? '▲ ' : '▼ ') + Math.abs(k.yoy).toFixed(1) + '%';
      mom.textContent = (k.mom >= 0 ? '▲ ' : '▼ ') + Math.abs(k.mom).toFixed(1) + '%';
      yoy.className = 'kpi-yoy ' + (k.yoy >= 0 ? 'delta-up' : 'delta-down');
      mom.className = 'kpi-mom ' + (k.mom >= 0 ? 'delta-up' : 'delta-down');
      drawSpark(card.querySelector('.kpi-spark'), k.spark);
    });
  }
  function drawSpark(svg, values) {
    const max = Math.max.apply(null, values), min = Math.min.apply(null, values);
    const range = max - min || 1;
    const pts = values.map((v, i) => [i / (values.length - 1) * 88, 24 - (v - min) / range * 20]);
    const d = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
    const id = 'spark-' + Math.random().toString(36).slice(2, 8);
    svg.replaceChildren(
      linear(id, [[0, css('--cyan'), 0.35], [1, css('--cyan'), 0]]),
      E('path', { d: d + ' L88,26 L0,26 Z', fill: 'url(#' + id + ')', stroke: 'none' }),
      E('path', { d: d, fill: 'none', stroke: css('--cyan'), 'stroke-width': 1.6 })
    );
  }

  /* ---------------- 2. 双线趋势图 ---------------- */
  function renderLine(data) {
    data = data.line;
    const W = 620, H = 268, L = 42, R = 14, T = 16, B = 28;
    const pw = W - L - R, ph = H - T - B;
    const n = data.series[0].data.length;
    const x = (i) => L + i / (n - 1) * pw;
    const y = (v) => T + (1 - v / 100) * ph;
    const nodes = [E('defs', {},
      linear('lineArea', [[0, css('--cyan'), 0.34], [1, css('--cyan'), 0]]),
    )];

    // 网格 + Y 轴刻度
    for (let i = 0; i <= 4; i++) {
      const gy = T + i / 4 * ph;
      nodes.push(E('line', { x1: L, y1: gy, x2: W - R, y2: gy, class: 'grid-line' }));
      nodes.push(E('text', { x: L - 8, y: gy + 4, 'text-anchor': 'end', class: 'axis-text' }, String(100 - i * 25)));
    }
    // X 轴标签（隔一个显示）
    data.labels.forEach((lb, i) => {
      if (i % 3 !== 0 && i !== n - 1) return;
      nodes.push(E('text', { x: x(i), y: H - 8, 'text-anchor': 'middle', class: 'axis-text' }, lb));
      nodes.push(E('line', { x1: x(i), y1: T, x2: x(i), y2: T + ph, class: 'grid-line', 'stroke-dasharray': '2 6' }));
    });
    nodes.push(E('line', { x1: L, y1: T + ph, x2: W - R, y2: T + ph, class: 'axis-line' }));

    // 第二条线（昨日）
    const b = data.series[1].data;
    const db = b.map((v, i) => (i ? 'L' : 'M') + x(i).toFixed(1) + ',' + y(v).toFixed(1)).join(' ');
    nodes.push(E('path', { d: db, class: 'line-secondary' }));

    // 第一条线（今日）+ 面积
    const a = data.series[0].data;
    const da = a.map((v, i) => (i ? 'L' : 'M') + x(i).toFixed(1) + ',' + y(v).toFixed(1)).join(' ');
    nodes.push(E('path', { d: da + ' L' + x(n - 1).toFixed(1) + ',' + (T + ph) + ' L' + x(0).toFixed(1) + ',' + (T + ph) + ' Z', fill: 'url(#lineArea)', stroke: 'none' }));
    nodes.push(E('path', { d: da, class: 'line-primary' }));
    a.forEach((v, i) => {
      if (i % 2 === 0 || i === n - 1) nodes.push(E('circle', { cx: x(i), cy: y(v), r: 3, class: 'line-point' }));
    });

    // 图例
    nodes.push(E('text', { x: L + 6, y: T + 12, fill: css('--cyan'), 'font-size': 11 }, '● 今日实时'));
    nodes.push(E('text', { x: L + 92, y: T + 12, fill: css('--purple'), 'font-size': 11 }, '● 昨日同期'));

    // hover 层
    const hover = E('g', { id: 'lineHover', opacity: 0, 'pointer-events': 'none' });
    hover.appendChild(E('line', { id: 'hoverLine', y1: T, y2: T + ph, stroke: css('--cyan'), 'stroke-width': 1, 'stroke-dasharray': '3 3', opacity: 0.8 }));
    hover.appendChild(E('circle', { id: 'hoverDotA', r: 5, fill: css('--bg-2'), stroke: css('--cyan'), 'stroke-width': 2 }));
    hover.appendChild(E('circle', { id: 'hoverDotB', r: 4, fill: css('--bg-2'), stroke: css('--purple'), 'stroke-width': 2 }));
    nodes.push(hover);
    nodes.push(E('rect', { x: L, y: T, width: pw, height: ph, class: 'hover-target', id: 'lineHit' }));

    const svg = mount('lineChart', nodes);
    const hit = $('lineHit'), hg = $('lineHover');
    hit.onmousemove = function (ev) {
      const r = svg.getBoundingClientRect();
      const px = (ev.clientX - r.left) / r.width * W;
      const i = Math.max(0, Math.min(n - 1, Math.round((px - L) / pw * (n - 1))));
      const hx = x(i);
      $('hoverLine').setAttribute('x1', hx); $('hoverLine').setAttribute('x2', hx);
      $('hoverDotA').setAttribute('cx', hx); $('hoverDotA').setAttribute('cy', y(a[i]));
      $('hoverDotB').setAttribute('cx', hx); $('hoverDotB').setAttribute('cy', y(b[i]));
      hg.setAttribute('opacity', 1);
      showTip('<div style="color:var(--text-dim)">' + data.labels[i] + '</div>' +
        '<div style="color:' + css('--cyan') + '">今日实时 <b>' + a[i] + '</b> 万笔</div>' +
        '<div style="color:' + css('--purple') + '">昨日同期 <b>' + b[i] + '</b> 万笔</div>', ev.clientX, ev.clientY);
    };
    hit.onmouseleave = function () { hg.setAttribute('opacity', 0); hideTip(); };
  }

  /* ---------------- 3. 柱状图 ---------------- */
  function renderBars(data) {
    const W = 620, H = 252, L = 40, R = 14, T = 16, B = 30;
    const pw = W - L - R, ph = H - T - B;
    const max = Math.max.apply(null, data.bars.map((d) => d.value)) * 1.15;
    const nodes = [
      E('defs', {},
        linear('barGrad', [[0, css('--cyan'), 0.95], [1, css('--purple'), 0.55]]),
      ),
    ];
    for (let i = 0; i <= 4; i++) {
      const gy = T + i / 4 * ph;
      nodes.push(E('line', { x1: L, y1: gy, x2: W - R, y2: gy, class: 'grid-line' }));
      nodes.push(E('text', { x: L - 6, y: gy + 4, 'text-anchor': 'end', class: 'axis-text' }, String(Math.round(max - i * max / 4))));
    }
    const slot = pw / data.bars.length;
    const bw = Math.min(46, slot * 0.5);
    data.bars.forEach((d, i) => {
      const cx = L + slot * (i + 0.5);
      const bh = d.value / max * ph;
      nodes.push(E('rect', {
        x: cx - bw / 2, y: T + ph - bh, width: bw, height: bh, rx: 2,
        fill: 'url(#barGrad)', class: 'bar-rect', style: 'animation-delay:' + (i * 70) + 'ms',
      }));
      nodes.push(E('rect', { x: cx - bw / 2, y: T + ph - bh, width: bw, height: 3, fill: css('--cyan'), opacity: 0.9 }));
      nodes.push(E('text', { x: cx, y: T + ph - bh - 6, 'text-anchor': 'middle', class: 'axis-text', fill: css('--cyan') }, d.value));
      nodes.push(E('text', { x: cx, y: H - 9, 'text-anchor': 'middle', class: 'axis-text' }, d.label));
    });
    nodes.push(E('line', { x1: L, y1: T + ph, x2: W - R, y2: T + ph, class: 'axis-line' }));
    mount('barChart', nodes);
  }

  /* ---------------- 4. 环形饼图 ---------------- */
  function renderPie(data) {
    const cx = 112, cy = 122, r = 68, sw = 24;
    const C = 2 * Math.PI * r;
    const total = data.pie.reduce((s, d) => s + d.value, 0);
    const nodes = [];
    nodes.push(E('circle', { cx, cy, r, fill: 'none', stroke: css('--grid'), 'stroke-width': sw }));
    let acc = 0;
    data.pie.forEach((d, i) => {
      const len = d.value / total * C;
      const gap = 2.2;
      nodes.push(E('circle', {
        cx, cy, r, fill: 'none', stroke: d.color, 'stroke-width': sw,
        'stroke-dasharray': Math.max(0, len - gap) + ' ' + (C - len + gap),
        'stroke-dashoffset': -acc,
        transform: 'rotate(-90 ' + cx + ' ' + cy + ')',
        style: 'transition:stroke-dasharray .6s ease,stroke-dashoffset .6s ease;filter:drop-shadow(0 0 4px ' + d.color + '88)',
      }));
      acc += len;
    });
    nodes.push(E('text', { x: cx, y: cy - 4, 'text-anchor': 'middle', fill: css('--text'), 'font-size': 25, 'font-family': 'var(--font-num)', 'font-weight': 700 }, data.pie[0].value.toFixed(1) + '%'));
    nodes.push(E('text', { x: cx, y: cy + 16, 'text-anchor': 'middle', fill: css('--text-dim'), 'font-size': 11 }, data.pie[0].label));
    nodes.push(E('text', { x: cx, y: cy + 32, 'text-anchor': 'middle', fill: css('--cyan'), 'font-size': 10 }, '业务占比'));
    // 图例
    data.pie.forEach((d, i) => {
      const ly = 52 + i * 31;
      nodes.push(E('rect', { x: 204, y: ly - 9, width: 9, height: 9, rx: 2, fill: d.color }));
      nodes.push(E('text', { x: 219, y: ly, fill: css('--text-dim'), 'font-size': 11 }, d.label));
      nodes.push(E('text', { x: 219, y: ly + 14, fill: d.color, 'font-size': 12, 'font-family': 'var(--font-num)', 'font-weight': 700 }, d.value.toFixed(1) + '%'));
    });
    mount('pieChart', nodes);
  }

  /* ---------------- 5. 半圆仪表盘 ---------------- */
  function renderGauge(data) {
    const cx = 150, cy = 152, r = 96, sw = 15;
    const pt = (angle, radius) => {
      const rad = angle * Math.PI / 180;
      return [cx + Math.cos(rad) * radius, cy - Math.sin(rad) * radius];
    };
    const arc = (a0, a1, radius) => {
      const s = pt(a0, radius), e = pt(a1, radius);
      const large = a0 - a1 > 180 ? 1 : 0;
      return 'M' + s[0].toFixed(2) + ',' + s[1].toFixed(2) + ' A' + radius + ',' + radius + ' 0 ' + large + ' 1 ' + e[0].toFixed(2) + ',' + e[1].toFixed(2);
    };
    const v = Math.max(0, Math.min(100, data.gauge.value));
    const nodes = [
      E('defs', {}, linear('gaugeGrad', [[0, css('--purple')], [0.5, css('--cyan')], [1, css('--green')]], '0%', '0%', '100%', '0%')),
      E('path', { d: arc(180, 0, r), fill: 'none', stroke: css('--grid'), 'stroke-width': sw, 'stroke-linecap': 'round' }),
      E('path', {
        d: arc(180, 180 - 180 * v / 100, r), fill: 'none', stroke: 'url(#gaugeGrad)',
        'stroke-width': sw, 'stroke-linecap': 'round',
        style: 'transition:all .7s ease;filter:drop-shadow(0 0 6px ' + css('--cyan') + '99)',
      }),
    ];
    // 刻度
    for (let i = 0; i <= 10; i++) {
      const ang = 180 - i * 18;
      const p1 = pt(ang, r - 13), p2 = pt(ang, r - (i % 5 === 0 ? 20 : 17));
      nodes.push(E('line', { x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], stroke: css('--text-dim'), 'stroke-width': i % 5 === 0 ? 1.6 : 1, opacity: 0.7 }));
      if (i % 5 === 0) {
        const p3 = pt(ang, r - 30);
        nodes.push(E('text', { x: p3[0], y: p3[1] + 4, 'text-anchor': 'middle', fill: css('--text-dim'), 'font-size': 10 }, i * 10));
      }
    }
    const np = pt(180 - 180 * v / 100, r - 8);
    nodes.push(E('circle', { cx: np[0], cy: np[1], r: 4, fill: css('--cyan'), style: 'filter:drop-shadow(0 0 6px ' + css('--cyan') + ')' }));
    nodes.push(E('text', { x: cx, y: cy - 12, 'text-anchor': 'middle', fill: css('--text'), 'font-size': 40, 'font-family': 'var(--font-num)', 'font-weight': 700 }, v.toFixed(1)));
    nodes.push(E('text', { x: cx, y: cy + 10, 'text-anchor': 'middle', fill: css('--cyan'), 'font-size': 13 }, '%'));
    nodes.push(E('text', { x: cx, y: cy + 34, 'text-anchor': 'middle', fill: css('--text-dim'), 'font-size': 12 }, data.gauge.label));
    nodes.push(E('text', { x: cx, y: cy + 58, 'text-anchor': 'middle', fill: css('--green'), 'font-size': 11 }, '◆ 状态：超额推进中'));
    mount('gaugeChart', nodes);
  }

  /* ---------------- 6. 雷达图 ---------------- */
  function renderRadar(data) {
    const W = 620, H = 252, cx = 310, cy = 124, r = 96;
    const N = data.radar.labels.length;
    const ang = (i) => -Math.PI / 2 + i / N * Math.PI * 2;
    const point = (i, radius) => [cx + Math.cos(ang(i)) * radius, cy + Math.sin(ang(i)) * radius];
    const poly = (radii) => radii.map((rr, i) => point(i, rr).map((v) => v.toFixed(1)).join(',')).join(' ');
    const nodes = [];
    // 网格层
    for (let layer = 1; layer <= 4; layer++) {
      const rr = r * layer / 4;
      nodes.push(E('polygon', { points: poly(new Array(N).fill(rr)), fill: layer === 4 ? css('--cyan') + '08' : 'none', stroke: css('--grid'), 'stroke-width': 1 }));
    }
    data.radar.labels.forEach((_, i) => {
      const p = point(i, r);
      nodes.push(E('line', { x1: cx, y1: cy, x2: p[0], y2: p[1], stroke: css('--grid'), 'stroke-width': 1 }));
    });
    // 两个数据系列
    data.radar.series.forEach((s, si) => {
      const radii = s.values.map((v) => v / 100 * r);
      nodes.push(E('polygon', {
        points: poly(radii), fill: s.color, 'fill-opacity': si === 0 ? 0.16 : 0.09,
        stroke: s.color, 'stroke-width': 2,
        style: 'filter:drop-shadow(0 0 5px ' + s.color + '77);transition:all .6s ease',
      }));
      radii.forEach((rr, i) => {
        const p = point(i, rr);
        nodes.push(E('circle', { cx: p[0], cy: p[1], r: 3, fill: s.color }));
      });
    });
    // 标签
    data.radar.labels.forEach((lb, i) => {
      const p = point(i, r + 20);
      let anchor = 'middle';
      if (p[0] > cx + 12) anchor = 'start';
      if (p[0] < cx - 12) anchor = 'end';
      nodes.push(E('text', { x: p[0], y: p[1] + 4, 'text-anchor': anchor, fill: css('--text-dim'), 'font-size': 12 }, lb));
    });
    mount('radarChart', nodes);
  }

  /* ---------------- 7. 中国地图 + 城市脉冲 ---------------- */
  function mapXY(lng, lat) {
    return [18 + (lng - 73) / 62 * 584, 18 + (54 - lat) / 36 * 500];
  }
  function ringPath(pts) {
    return pts.map((p, i) => {
      const xy = mapXY(p[0], p[1]);
      return (i ? 'L' : 'M') + xy[0].toFixed(1) + ',' + xy[1].toFixed(1);
    }).join(' ') + ' Z';
  }
  function renderMap(data) {
    const m = data.map;
    const nodes = [
      E('defs', {}, linear('mapFill', [[0, css('--cyan'), 0.20], [1, css('--purple'), 0.07]])),
    ];
    // 经纬网格
    [20, 28, 36, 44, 52].forEach((lat) => {
      const a = mapXY(73, lat), b = mapXY(135, lat);
      nodes.push(E('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], class: 'grid-line', 'stroke-dasharray': '3 7' }));
    });
    [75, 85, 95, 105, 115, 125, 135].forEach((lng) => {
      const a = mapXY(lng, 18), b = mapXY(lng, 54);
      nodes.push(E('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], class: 'grid-line', 'stroke-dasharray': '3 7' }));
    });
    // 主体轮廓
    nodes.push(E('path', { d: ringPath(m.outline), fill: 'url(#mapFill)', stroke: css('--cyan'), 'stroke-width': 1.4, 'stroke-opacity': 0.85, style: 'filter:drop-shadow(0 0 8px ' + css('--cyan') + '55)' }));
    nodes.push(E('path', { d: ringPath(m.hainan), fill: 'url(#mapFill)', stroke: css('--cyan'), 'stroke-width': 1.2, 'stroke-opacity': 0.8 }));
    nodes.push(E('path', { d: ringPath(m.taiwan), fill: 'url(#mapFill)', stroke: css('--cyan'), 'stroke-width': 1.2, 'stroke-opacity': 0.8 }));

    const byName = {};
    m.cities.forEach((c) => { byName[c.name] = c; });

    // 飞线（主要城市 → 北京）
    const beijing = mapXY(116.40, 39.90);
    ['上海', '广州', '成都', '乌鲁木齐', '哈尔滨', '香港'].forEach((name) => {
      const c = byName[name]; if (!c) return;
      const p = mapXY(c.lng, c.lat);
      const mx = (p[0] + beijing[0]) / 2, my = (p[1] + beijing[1]) / 2 - 26;
      nodes.push(E('path', {
        d: 'M' + p[0].toFixed(1) + ',' + p[1].toFixed(1) + ' Q' + mx.toFixed(1) + ',' + my.toFixed(1) + ' ' + beijing[0].toFixed(1) + ',' + beijing[1].toFixed(1),
        fill: 'none', stroke: css('--purple'), 'stroke-width': 1.2, 'stroke-opacity': 0.75, class: 'map-fly',
      }));
    });

    // 城市点
    const labeled = new Set(['北京', '上海', '广州', '深圳', '成都', '武汉', '西安', '杭州', '重庆', '乌鲁木齐']);
    m.cities.forEach((c) => {
      const p = mapXY(c.lng, c.lat);
      const hot = c.value >= 80;
      const color = hot ? css('--cyan') : css('--purple');
      const r = 2.5 + c.value / 100 * 2.2;
      nodes.push(E('circle', { cx: p[0], cy: p[1], r: r + 3, fill: 'none', stroke: color, 'stroke-width': 1.5, class: 'map-point', style: 'animation-delay:' + (Math.random() * 2).toFixed(2) + 's' }));
      nodes.push(E('circle', { cx: p[0], cy: p[1], r: r, fill: color, style: 'filter:drop-shadow(0 0 5px ' + color + ')' }));
      if (labeled.has(c.name)) {
        nodes.push(E('text', { x: p[0] + 7, y: p[1] - 5, class: 'map-city-label', fill: css('--text') }, c.name));
      }
    });
    mount('mapChart', nodes);
    $('mapStat').innerHTML =
      '<div class="map-stat-item"><b>' + m.cities.length + '</b><span>覆盖城市</span></div>' +
      '<div class="map-stat-item"><b>' + Math.round(m.cities.reduce((s, c) => s + c.value, 0) / m.cities.length) + '</b><span>平均活跃度</span></div>' +
      '<div class="map-stat-item"><b>' + m.cities.filter((c) => c.value >= 80).length + '</b><span>高活跃节点</span></div>';
  }

  /* ---------------- 8. 实时滚动流水 ---------------- */
  function renderFeed(data) {
    const list = $('feedList');
    const items = data.feed.slice(0, 7);
    list.replaceChildren(...items.map((f) => {
      const li = document.createElement('li');
      li.className = 'feed-item';
      const levelText = { info: 'INFO', warn: 'WARN', error: 'ERR' }[f.level];
      li.innerHTML = '<span class="feed-time">' + f.time + '</span><span class="feed-level ' + f.level + '">' + levelText + '</span><span class="feed-text">' + f.text + '</span>';
      return li;
    }));
    $('feedCount').textContent = String(data.feed.length);
  }

  /* ---------------- 9. 词云 ---------------- */
  function renderWords(data) {
    const cloud = $('wordCloud');
    const palette = [css('--cyan'), css('--purple'), css('--green'), css('--amber'), css('--cyan')];
    const sorted = data.words.slice().sort((a, b) => b.weight - a.weight);
    cloud.replaceChildren(...sorted.map((w, i) => {
      const span = document.createElement('span');
      span.className = 'word-item';
      span.textContent = w.text;
      const size = 12 + Math.round(w.weight / 100 * 15);
      span.style.fontSize = size + 'px';
      span.style.color = palette[i % palette.length];
      span.style.opacity = (0.55 + w.weight / 100 * 0.45).toFixed(2);
      span.style.animationDelay = (i * 25) + 'ms';
      span.title = w.text + ' · 热度 ' + w.weight;
      return span;
    }));
  }

  /* ---------------- 10. 热力格 ---------------- */
  function renderHeat(data) {
    const grid = $('heatGrid');
    const flat = data.heat.flat();
    const color = (v) => {
      const a = 0.08 + v / 100 * 0.88;
      return v > 80 ? 'rgba(139,92,246,' + a + ')' :
        v > 50 ? 'rgba(0,212,255,' + a + ')' :
          'rgba(16,185,129,' + (a * 0.8) + ')';
    };
    grid.replaceChildren(...flat.map((v) => {
      const cell = document.createElement('div');
      cell.className = 'heat-cell';
      cell.style.background = color(v);
      cell.style.boxShadow = v > 75 ? '0 0 8px ' + color(v) : 'none';
      cell.title = '活跃度 ' + v;
      return cell;
    }));
  }

  /* ---------------- 时钟 / 主题 / 全屏 / 适配 ---------------- */
  function tickClock() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, '0');
    $('clockTime').textContent = p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
    const week = ['日', '一', '二', '三', '四', '五', '六'][d.getDay()];
    $('clockDate').textContent = d.getFullYear() + '年' + p(d.getMonth() + 1) + '月' + p(d.getDate()) + '日 星期' + week;
  }
  function setTheme(theme) {
    screen.dataset.theme = theme;
    document.documentElement.dataset.theme = theme; // 让 body / 背景层也继承主题变量
    $('themeLabel').textContent = theme === 'dark' ? '浅色' : '深色';
    try { localStorage.setItem('dv-theme', theme); } catch (e) { /* 忽略 */ }
    // 主题变更后重绘一次以刷新颜色
    if (lastData) renderAll(lastData, true);
  }
  function fitScreen() {
    const s = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    screen.style.transform = 'scale(' + s + ')';
    screen.style.left = ((window.innerWidth - 1920 * s) / 2) + 'px';
    screen.style.top = ((window.innerHeight - 1080 * s) / 2) + 'px';
  }

  /* ---------------- 数据拉取 ---------------- */
  let lastData = null;
  let refreshCount = 0;
  function renderAll(data, skipKpiAnimation) {
    renderKpis(data.kpis);
    renderLine(data);
    renderBars(data);
    renderPie(data);
    renderGauge(data);
    renderRadar(data);
    renderMap(data);
    renderFeed(data);
    renderWords(data);
    renderHeat(data);
    $('updateInfo').textContent = '数据更新于 ' + data.timestamp;
    $('revisionNo').textContent = String(data.revision);
    lastData = data;
    screen.dataset.ready = '1';
    screen.dataset.revision = String(data.revision);
  }
  async function refresh() {
    try {
      const res = await fetch('/api/snapshot?_=' + Date.now(), { cache: 'no-store' });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      renderAll(data);
      refreshCount++;
      screen.dataset.refreshCount = String(refreshCount);
    } catch (err) {
      console.error('[DataVision] 数据刷新失败:', err);
      screen.dataset.error = String(err.message || err);
    }
  }

  /* ---------------- 初始化 ---------------- */
  function init() {
    try {
      const saved = localStorage.getItem('dv-theme');
      const theme = saved === 'light' || saved === 'dark' ? saved : 'dark';
      screen.dataset.theme = theme;
      document.documentElement.dataset.theme = theme;
    } catch (e) { /* 忽略 */ }
    $('themeLabel').textContent = screen.dataset.theme === 'dark' ? '浅色' : '深色';

    tickClock();
    setInterval(tickClock, 1000);
    fitScreen();
    window.addEventListener('resize', fitScreen);

    $('themeBtn').addEventListener('click', () => {
      setTheme(screen.dataset.theme === 'dark' ? 'light' : 'dark');
    });
    $('fullscreenBtn').addEventListener('click', () => {
      if (!document.fullscreenElement) {
        (document.documentElement.requestFullscreen || function () {}).call(document.documentElement);
      } else {
        document.exitFullscreen();
      }
      setTimeout(fitScreen, 120);
    });
    document.addEventListener('fullscreenchange', fitScreen);

    refresh();
    setInterval(refresh, 2000);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  // 供 e2e 测试读取内部状态
  window.__DV__ = {
    get revision() { return refreshCount; },
    get data() { return lastData; },
    refresh: refresh,
    setTheme: setTheme,
  };
})();
