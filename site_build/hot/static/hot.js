(function () {
  var root = document.querySelector('.hot-page');
  if (!root) return;
  var search = root.querySelector('#hot-search');
  var empty = root.querySelector('#empty');
  var rows = Array.prototype.slice.call(root.querySelectorAll('.hot-item'));
  var words = Array.prototype.slice.call(root.querySelectorAll('.topic-word'));
  var chips = Array.prototype.slice.call(root.querySelectorAll('#cat-chips .chip'));
  var cards = Array.prototype.slice.call(root.querySelectorAll('#grid > .card'));
  var activeCat = '全部';

  function matches(el, query) {
    if (activeCat !== '全部' && el.getAttribute('data-category') !== activeCat) return false;
    if (query && el.textContent.toLowerCase().indexOf(query) === -1) return false;
    return true;
  }

  function apply() {
    var query = (search && search.value || '').trim().toLowerCase();
    var filtering = activeCat !== '全部' || !!query;
    var visible = 0;

    rows.forEach(function (el) {
      var show = matches(el, query);
      el.hidden = !show;
      if (show) visible += 1;
    });

    // 筛选时隐藏没有命中条目的卡片；热议话题卡（data-keep）常驻
    cards.forEach(function (card) {
      if (!filtering || card.hasAttribute('data-keep')) {
        card.hidden = false;
        return;
      }
      card.hidden = !card.querySelector('.hot-item:not([hidden])');
    });

    if (empty) empty.hidden = visible > 0;
  }

  chips.forEach(function (chip) {
    chip.addEventListener('click', function () {
      activeCat = chip.getAttribute('data-cat') || '全部';
      chips.forEach(function (c) {
        var on = c === chip;
        c.classList.toggle('is-on', on);
        c.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      apply();
    });
  });

  words.forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (!search) return;
      search.value = btn.getAttribute('data-word') || '';
      apply();
      var board = root.querySelector('#board-top');
      if (board) board.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });

  if (search) {
    var timer = null;
    search.addEventListener('input', function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(apply, 120);
    });
  }

  apply();
})();
