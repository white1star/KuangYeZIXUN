(function () {
  var ESCAPES = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
  var WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  var QUERY_STOP = [
    '查一下', '查询', '帮我', '找一下', '最近', '近期', '最新', '有哪些', '哪些', '什么',
    '怎么', '如何', '关于', '方面', '政策', '法规', '通知', '公告', '一下'
  ];
  // 搜索词里的矿种口语说法 → 台账矿种标签
  var MINERAL_WORDS = {
    '煤炭': ['煤炭', '煤矿', '煤业', '煤价', '原煤', '焦煤', '动力煤', '无烟煤', '选煤'],
    '铁矿石': ['铁矿石', '铁矿', '铁精粉', '铁精矿'],
    '铜': ['铜矿', '铜价', '铜业', '铜精矿', '电解铜', '精炼铜'],
    '金': ['黄金', '金矿', '金价', '黄金矿'],
    '铝': ['铝土矿', '电解铝', '氧化铝', '铝价', '铝业'],
    '锂': ['锂矿', '碳酸锂', '氢氧化锂', '锂盐', '锂电'],
    '稀土': ['稀土'],
    '萤石': ['萤石', '氟石'],
    '磷矿': ['磷矿', '磷化工', '黄磷'],
    '铅锌': ['铅锌', '锌精矿', '铅精矿', '锌价', '铅价'],
    '钨': ['钨矿', '钨精矿', '钨价'],
    '锡': ['锡矿', '锡价', '锡精矿'],
    '钼': ['钼矿', '钼价', '钼精矿'],
    '锑': ['锑矿', '锑价'],
    '锰': ['锰矿', '锰价'],
    '镍': ['镍矿', '镍价'],
    '钴': ['钴矿', '钴价'],
    '银': ['银矿', '银价', '白银'],
    '钾': ['钾盐', '钾肥'],
    '石墨': ['石墨'],
    '钛': ['钛矿', '钛白粉'],
    '镁': ['镁矿', '镁价'],
    '石英砂': ['石英砂', '石英石'],
    '石灰石': ['石灰石', '石灰岩'],
    '砂石': ['砂石', '机制砂', '建筑石料']
  };

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return ESCAPES[ch];
    });
  }

  function highlight(text, query) {
    var safe = esc(text);
    var tokens = String(query || '').trim().split(/\s+/).filter(Boolean);
    if (!tokens.length) return safe;
    var pattern = tokens.map(function (tok) {
      return esc(tok).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }).join('|');
    try {
      return safe.replace(new RegExp('(' + pattern + ')', 'gi'), '<mark>$1</mark>');
    } catch (e) {
      return safe;
    }
  }

  function pad2(n) { return n < 10 ? '0' + n : String(n); }

  function dateParts(value) {
    var text = String(value || '').slice(0, 10);
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (!m) return {short: text.slice(5) || text, weekday: '', iso: text};
    var d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return {short: m[2] + '-' + m[3], weekday: isNaN(d.getTime()) ? '' : WEEKDAYS[d.getDay()], iso: text};
  }

  function formatNum(value) {
    var n = Number(value);
    if (!isFinite(n)) return String(value == null ? '' : value);
    return String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }

  function agencyOf(item) {
    return String((item && item.source_name) || '').split('·')[0].trim();
  }

  function policyCat(item) {
    var types = (item && item.types) || [];
    if (types.indexOf('新矿') >= 0) return '新矿出让';
    if (types.indexOf('安全') >= 0) return '安全';
    if (types.indexOf('政策') >= 0) return '政策文件';
    for (var i = 0; i < types.length; i++) {
      if (['市场', '企业', '技术', '价格'].indexOf(types[i]) >= 0) return '行业动态';
    }
    return '综合';
  }

  function entryHtml(a, query) {
    var dp = dateParts(a.published_at);
    var html = '<article class="entry">';
    html += '<div class="entry-date"><b>' + esc(dp.short) + '</b><span>' + esc(dp.weekday) + '</span></div>';
    html += '<div class="entry-body">';
    html += '<a class="entry-title" href="' + esc(a.url) + '" target="_blank" rel="noopener">'
      + highlight(a.title, query) + '</a>';
    if (a.summary) html += '<p class="entry-summary">' + highlight(a.summary, query) + '</p>';
    html += '<div class="entry-meta"><span class="entry-source">' + esc(a.source_name) + '</span>';
    if (a.member_count && a.member_count > 1) {
      html += '<span class="repost">另有 ' + (a.member_count - 1) + ' 家转载</span>';
    }
    (a.minerals || []).forEach(function (m) {
      html += '<span class="chip chip-mineral">' + esc(m) + '</span>';
    });
    (a.regions || []).forEach(function (r) {
      html += '<span class="chip chip-region">' + esc(r) + '</span>';
    });
    (a.types || []).forEach(function (t) {
      html += '<span class="chip chip-type-' + esc(t) + '">' + esc(t) + '</span>';
    });
    html += '</div></div></article>';
    return html;
  }

  function Feed(container, chunk) {
    this.container = container;
    this.chunk = chunk || 80;
    this.items = [];
    this.query = '';
    this.shown = 0;
    this.more = document.createElement('button');
    this.more.type = 'button';
    this.more.className = 'btn-primary load-more';
    this.more.textContent = '加载更多';
    this.more.hidden = true;
    container.parentNode.insertBefore(this.more, container.nextSibling);
    var self = this;
    this.more.addEventListener('click', function () { self.append(); });
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        if (entries.some(function (entry) { return entry.isIntersecting; })) self.append();
      }, {rootMargin: '600px'}).observe(this.more);
    }
  }

  Feed.prototype.set = function (items, query) {
    this.items = items || [];
    this.query = query || '';
    this.shown = 0;
    this.container.innerHTML = '';
    this.append();
  };

  Feed.prototype.append = function () {
    if (this.shown >= this.items.length) {
      this.more.hidden = true;
      return;
    }
    var end = Math.min(this.shown + this.chunk, this.items.length);
    var html = '';
    for (var i = this.shown; i < end; i++) html += entryHtml(this.items[i], this.query);
    this.container.insertAdjacentHTML('beforeend', html);
    this.shown = end;
    var remain = this.items.length - this.shown;
    this.more.hidden = remain <= 0;
    if (remain > 0) this.more.textContent = '加载更多（还有 ' + formatNum(remain) + ' 条）';
  };

  function loadJSON(url) {
    return fetch(url, {cache: 'no-cache'}).then(function (resp) {
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      return resp.json();
    });
  }

  function todayIso() {
    var now = new Date();
    return now.getFullYear() + '-' + pad2(now.getMonth() + 1) + '-' + pad2(now.getDate());
  }

  function uniqSorted(counter) {
    return Object.keys(counter).sort(function (a, b) {
      return (counter[b] - counter[a]) || a.localeCompare(b, 'zh');
    });
  }

  function parseQuery(raw, regionNames) {
    var text = String(raw || '').trim().toLowerCase();
    if (!text) return null;
    var conditions = [];
    var work = text;
    var regions = (regionNames || []).slice().sort(function (a, b) { return b.length - a.length; });
    regions.forEach(function (region) {
      var word = String(region || '').toLowerCase();
      if (word && work.indexOf(word) >= 0) {
        conditions.push({kind: 'region', value: region, word: word});
        work = work.split(word).join(' ');
      }
    });
    var mineralSeen = {};
    Object.keys(MINERAL_WORDS).forEach(function (canonical) {
      if (mineralSeen[canonical]) return;
      var words = (MINERAL_WORDS[canonical] || []).slice();
      if (canonical.length >= 2) words.push(canonical);
      words.sort(function (a, b) { return b.length - a.length; });
      for (var i = 0; i < words.length; i++) {
        var word = words[i].toLowerCase();
        if (word.length < 2) continue;
        if (work.indexOf(word) >= 0) {
          conditions.push({kind: 'mineral', value: canonical, word: word});
          work = work.split(word).join(' ');
          mineralSeen[canonical] = true;
          break;
        }
      }
    });
    var stops = QUERY_STOP.slice().sort(function (a, b) { return b.length - a.length; });
    stops.forEach(function (stop) { work = work.split(stop).join(' '); });
    work.split(/[\s,，。；;、/|？?！!]+/).forEach(function (chunk) {
      chunk = chunk.replace(/^[的了和及与在吗呢请]+|[的了和及与在吗呢请]+$/g, '').trim();
      if (chunk) conditions.push({kind: 'text', value: chunk});
    });
    if (!conditions.length) {
      return [{kind: 'text', value: text}];
    }
    return conditions;
  }

  function itemText(item) {
    return [item.title, item.summary, item.source_name,
      (item.minerals || []).join(' '), (item.regions || []).join(' '),
      (item.types || []).join(' ')].join(' ').toLowerCase();
  }

  function matchesConditions(item, conditions) {
    if (!conditions) return true;
    var hay = null;
    for (var i = 0; i < conditions.length; i++) {
      var c = conditions[i];
      if (c.kind === 'region') {
        if ((item.regions || []).indexOf(c.value) >= 0) continue;
        hay = hay || itemText(item);
        if (hay.indexOf(c.word) < 0) return false;
      } else if (c.kind === 'mineral') {
        if ((item.minerals || []).indexOf(c.value) >= 0) continue;
        hay = hay || itemText(item);
        if (hay.indexOf(c.word) < 0 && hay.indexOf(String(c.value).toLowerCase()) < 0) return false;
      } else {
        hay = hay || itemText(item);
        if (hay.indexOf(c.value) < 0) return false;
      }
    }
    return true;
  }

  function Reader(opts) {
    this.opts = opts || {};
    this.items = opts.items || [];
    this.board = opts.board || 'news';
    var defaultTab = opts.defaultTab || '全部';
    this.state = {q: '', tab: defaultTab, time: '', source: '', mineral: '', region: ''};
    this.override = null;
    this.regionNames = [];
    this.feedEl = document.getElementById('feed');
    this.emptyEl = document.getElementById('feed-empty');
    this.countEl = document.getElementById('result-count');
    this.resetEl = document.getElementById('reader-reset');
    this.pillsEl = opts.pillsEl || document.querySelector('.reader-pills');
    this.queryEl = document.getElementById(opts.queryId || (this.board === 'policy' ? 'pq' : 'nq'));
    this.clearEl = document.querySelector('.search-clear');
    this.timeEl = document.getElementById('f-time');
    this.sourceEl = document.getElementById('f-source');
    this.mineralEl = document.getElementById('f-mineral');
    this.regionEl = document.getElementById('f-region');
    this.feed = new Feed(this.feedEl, opts.chunk || 50);
    this.tabMatch = opts.tabMatch || function (item, tab) {
      return tab === '全部' || policyCat(item) === tab;
    };
    this.timer = null;
  }

  Reader.prototype.fillSelect = function (el, counter, allLabel) {
    if (!el) return;
    var first = el.querySelector('option[value=""]');
    var firstText = allLabel || (first ? first.textContent : '全部');
    el.innerHTML = '';
    var opt0 = document.createElement('option');
    opt0.value = '';
    opt0.textContent = firstText;
    el.appendChild(opt0);
    uniqSorted(counter).forEach(function (name) {
      var opt = document.createElement('option');
      opt.value = name;
      opt.textContent = name + '（' + formatNum(counter[name]) + '）';
      el.appendChild(opt);
    });
  };

  Reader.prototype.refreshPillCounts = function () {
    if (!this.pillsEl) return;
    var self = this;
    Array.prototype.forEach.call(this.pillsEl.querySelectorAll('.pill'), function (btn) {
      var tab = btn.getAttribute('data-type');
      var n = self.items.filter(function (item) { return self.tabMatch(item, tab); }).length;
      var count = btn.querySelector('.pill-count');
      if (count) count.textContent = formatNum(n);
    });
  };

  Reader.prototype.readUrl = function () {
    var params;
    try { params = new URLSearchParams(location.search); } catch (e) { return; }
    this.state.q = (params.get('q') || '').trim();
    var cat = params.get('cat') || '';
    if (cat && this.pillsEl && this.pillsEl.querySelector('.pill[data-type="' + cat.replace(/"/g, '') + '"]')) {
      this.state.tab = cat;
    }
    ['time', 'source', 'mineral', 'region'].forEach(function (key) {
      var val = params.get(key) || '';
      var el = this[key + 'El'];
      if (val && el && el.querySelector('option[value="' + String(val).replace(/"/g, '\\"') + '"]')) {
        this.state[key] = val;
      }
    }, this);
  };

  Reader.prototype.syncUrl = function () {
    if (this.opts.syncUrl === false || !window.history || !history.replaceState) return;
    var params = new URLSearchParams();
    if (this.state.q.trim()) params.set('q', this.state.q.trim());
    var defaultTab = this.opts.defaultTab || '全部';
    if (this.state.tab !== defaultTab) params.set('cat', this.state.tab);
    ['time', 'source', 'mineral', 'region'].forEach(function (key) {
      if (this.state[key]) params.set(key, this.state[key]);
    }, this);
    var qs = params.toString();
    try {
      history.replaceState(null, '', location.pathname + (qs ? '?' + qs : '') + location.hash);
    } catch (e) { /* ignore */ }
  };

  Reader.prototype.hasActiveFilters = function () {
    var defaultTab = this.opts.defaultTab || '全部';
    var s = this.state;
    return !!(s.q.trim() || s.tab !== defaultTab || s.time || s.source || s.mineral || s.region || this.override);
  };

  Reader.prototype.syncControls = function () {
    if (this.queryEl && this.queryEl.value !== this.state.q) this.queryEl.value = this.state.q;
    if (this.clearEl) this.clearEl.hidden = !this.state.q;
    [['time', this.timeEl], ['source', this.sourceEl], ['mineral', this.mineralEl],
      ['region', this.regionEl]].forEach(function (pair) {
      if (pair[1]) pair[1].value = this.state[pair[0]] || '';
    }, this);
    if (this.pillsEl) {
      var current = this.state.tab;
      Array.prototype.forEach.call(this.pillsEl.querySelectorAll('.pill'), function (btn) {
        var active = btn.getAttribute('data-type') === current;
        btn.classList.toggle('active', active);
        if (active) btn.setAttribute('aria-pressed', 'true'); else btn.setAttribute('aria-pressed', 'false');
      });
    }
    if (this.resetEl) this.resetEl.hidden = !this.hasActiveFilters();
  };

  Reader.prototype.render = function () {
    var total = this.items.length;
    var list;
    var countText;
    if (this.override) {
      list = this.override.items || [];
      countText = '共 ' + formatNum(this.override.total != null ? this.override.total : list.length) + ' 条（智能查询）';
    } else {
      var st = this.state;
      var q = st.q.trim();
      var conditions = parseQuery(q, this.regionNames);
      var cutoff = '';
      if (st.time) {
        var today = new Date(todayIso());
        var days = Number(st.time);
        if (days > 0) {
          var d = new Date(today.getTime() - (days - 1) * 86400000);
          cutoff = d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
        }
      }
      var self = this;
      list = this.items.filter(function (item) {
        if (!self.tabMatch(item, st.tab)) return false;
        if (st.time === '1') {
          if (String(item.published_at || '').slice(0, 10) !== todayIso()) return false;
        } else if (cutoff && String(item.published_at || '').slice(0, 10) < cutoff) {
          return false;
        }
        if (st.source && agencyOf(item) !== st.source) return false;
        if (st.mineral && (item.minerals || []).indexOf(st.mineral) < 0) return false;
        if (st.region && (item.regions || []).indexOf(st.region) < 0) return false;
        return matchesConditions(item, conditions);
      });
      var active = this.hasActiveFilters();
      countText = active
        ? '筛选结果 ' + formatNum(list.length) + ' / ' + formatNum(total) + ' 条'
        : '共 ' + formatNum(total) + ' 条 · 按发布时间倒序';
    }
    this.feedEl.hidden = list.length === 0;
    this.emptyEl.hidden = list.length > 0;
    this.countEl.textContent = countText;
    var highlightQuery;
    if (this.override || !conditions) {
      highlightQuery = this.state.q.trim();
    } else {
      highlightQuery = conditions.map(function (c) { return c.word || c.value; }).join(' ');
    }
    this.feed.set(list, highlightQuery);
    this.syncControls();
    this.syncUrl();
  };

  Reader.prototype.notifyChange = function () {
    if (this.opts.onChange) this.opts.onChange(this.state, this);
  };

  Reader.prototype.init = function () {
    var self = this;
    var sourceCounts = {}, mineralCounts = {}, regionCounts = {};
    this.items.forEach(function (item) {
      var agency = agencyOf(item);
      if (agency) sourceCounts[agency] = (sourceCounts[agency] || 0) + 1;
      (item.minerals || []).forEach(function (m) { mineralCounts[m] = (mineralCounts[m] || 0) + 1; });
      (item.regions || []).forEach(function (r) { regionCounts[r] = (regionCounts[r] || 0) + 1; });
    });
    this.regionNames = Object.keys(regionCounts);
    this.fillSelect(this.sourceEl, sourceCounts, this.board === 'policy' ? '全部机关' : '全部来源');
    this.fillSelect(this.mineralEl, mineralCounts, '全部矿种');
    this.fillSelect(this.regionEl, regionCounts, '全部地区');
    this.refreshPillCounts();
    this.readUrl();

    if (this.queryEl) {
      this.queryEl.addEventListener('input', function () {
        self.state.q = self.queryEl.value;
        self.override = null;
        if (self.clearEl) self.clearEl.hidden = !self.state.q;
        if (self.opts.onInput) self.opts.onInput(self.state.q, self);
        clearTimeout(self.timer);
        self.timer = setTimeout(function () { self.render(); }, 90);
      });
      this.queryEl.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
          self.queryEl.value = '';
          self.state.q = '';
          self.override = null;
          clearTimeout(self.timer);
          if (self.opts.onInput) self.opts.onInput('', self);
          self.render();
          return;
        }
        if (event.key !== 'Enter') return;
        event.preventDefault();
        clearTimeout(self.timer);
        self.state.q = self.queryEl.value;
        self.override = null;
        self.render();
        if (self.opts.onSubmit) self.opts.onSubmit(self.state.q.trim(), self);
      });
    }
    if (this.clearEl) {
      this.clearEl.addEventListener('click', function () {
        if (!self.queryEl) return;
        self.queryEl.value = '';
        self.state.q = '';
        self.override = null;
        clearTimeout(self.timer);
        if (self.opts.onInput) self.opts.onInput('', self);
        self.notifyChange();
        self.render();
        self.queryEl.focus();
      });
    }
    if (this.pillsEl) {
      this.pillsEl.addEventListener('click', function (event) {
        var btn = event.target.closest ? event.target.closest('.pill') : null;
        if (!btn) return;
        self.state.tab = btn.getAttribute('data-type') || '全部';
        self.override = null;
        self.notifyChange();
        self.render();
      });
    }
    [['time', this.timeEl], ['source', this.sourceEl], ['mineral', this.mineralEl],
      ['region', this.regionEl]].forEach(function (pair) {
      if (!pair[1]) return;
      pair[1].addEventListener('change', function () {
        self.state[pair[0]] = pair[1].value;
        self.override = null;
        self.notifyChange();
        self.render();
      });
    });
    if (this.resetEl) {
      this.resetEl.addEventListener('click', function () {
        self.state = {q: '', tab: self.opts.defaultTab || '全部', time: '', source: '', mineral: '', region: ''};
        self.override = null;
        if (self.queryEl) self.queryEl.value = '';
        clearTimeout(self.timer);
        if (self.opts.onInput) self.opts.onInput('', self);
        self.notifyChange();
        self.render();
      });
    }
    document.addEventListener('keydown', function (event) {
      if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
      var tag = (event.target && event.target.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
      if (!self.queryEl) return;
      event.preventDefault();
      self.queryEl.focus();
    });
    this.render();
    if (this.opts.onReady) this.opts.onReady(this);
  };

  Reader.prototype.setOverride = function (items, total) {
    this.override = {items: items || [], total: total};
    this.render();
  };

  Reader.prototype.clearOverride = function () {
    if (!this.override) return;
    this.override = null;
    this.render();
  };

  window.App = {
    esc: esc,
    highlight: highlight,
    formatNum: formatNum,
    agencyOf: agencyOf,
    policyCat: policyCat,
    entryHtml: entryHtml,
    Feed: Feed,
    Reader: Reader,
    loadJSON: loadJSON
  };
})();
