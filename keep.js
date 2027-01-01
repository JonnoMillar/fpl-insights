(function(){
  // "Keep him": dismiss a suggested sale. The build already planned around
  // each player the plan would sell, so a choice only swaps in the version of
  // the plan, next move and chips that leaves him alone. Choices live in this
  // browser. This runs before the other scripts, so they bind to what it put
  // in place; a click saves and reloads rather than binding everything twice.
  var island = document.getElementById('keep-data');
  if (!island) return;
  var data = JSON.parse(island.textContent), STORE = 'fpl-keep', BACK = 'fpl-keep-back';
  function read(){
    try { return JSON.parse(localStorage.getItem(STORE)) || {}; } catch (err) { return {}; }
  }
  function write(kept){
    try {
      localStorage.setItem(STORE, JSON.stringify(kept));
      sessionStorage.setItem(BACK, '1');
      history.scrollRestoration = 'manual';
    } catch (err) { return; }
    location.reload();
  }
  var saved = read(), kept = {};
  // A player sold since is no longer being kept.
  data.squad.forEach(function(id){ if (saved[id]) kept[id] = saved[id]; });

  var at = [], plan = data.plans[''];
  for (;;) {
    var sale = plan.moves.find(function(m){ return kept[m[0]]; });
    if (!sale) break;
    var wider = at.concat(sale[0]).sort(function(a, b){ return a - b; });
    if (!data.plans[wider.join('-')]) break;
    at = wider;
    plan = data.plans[at.join('-')];
  }

  if (at.length) {
    var images = {};
    document.querySelectorAll('img[src^="data:"]').forEach(function(img){
      var src = img.getAttribute('src');
      images[src.length + '-' + src.slice(-data.tail)] = src;
    });
    Object.keys(plan.parts).forEach(function(part){
      var old = document.querySelector(data.roots[part]);
      if (!old) return;
      var box = document.createElement('template');
      box.innerHTML = data.html[plan.parts[part]].replace(/src="~(k|i)([^"]*)"/g, function(_all, kind, key){
        return 'src="' + (kind === 'k' ? images[key] : data.images[key]) + '"';
      });
      old.replaceWith(box.content);
    });
  }

  // Other options: none that sells a kept player or repeats the plan shown.
  var planned = plan.moves.map(function(m){ return m.join('-'); });
  var signed = plan.moves.map(function(m){ return String(m[1]); });
  document.querySelectorAll('.deck-panel').forEach(function(panel){
    var cards = Array.from(panel.querySelectorAll('.deck-card'));
    var idx = Array.from(panel.querySelectorAll('.deck-idx'));
    cards = cards.filter(function(card, k){
      var moves = card.dataset.moves.split(' ');
      var drop = moves.some(function(m){ return kept[m.split('-')[0]]; }) ||
        moves.every(function(m){ return planned.includes(m); }) ||
        (card.hasAttribute('data-plain-pair') &&
         moves.some(function(m){ return signed.includes(m.split('-')[1]); }));
      if (drop) { card.remove(); idx[k].parentNode.remove(); }
      return !drop;
    });
    if (!cards.length) { panel.remove(); return; }
    panel.querySelector('.deck-n').textContent = cards.length;
    cards.forEach(function(card, k){
      card.setAttribute('aria-label', (k + 1) + ' of ' + cards.length + ': ' + card.dataset.name);
    });
  });

  var bar = document.querySelector('.plan-kept'), names = Object.keys(kept);
  if (bar && names.length) {
    bar.hidden = false;
    names.forEach(function(id){
      var row = document.createElement('span'), b = document.createElement('button');
      row.textContent = 'Keeping ' + kept[id];
      b.type = 'button';
      b.className = 'keep-btn';
      b.dataset.unkeep = id;
      b.textContent = 'Undo';
      b.setAttribute('aria-label', 'Undo keeping ' + kept[id]);
      row.appendChild(b);
      bar.appendChild(row);
    });
  }

  document.addEventListener('click', function(ev){
    var b = ev.target.closest('[data-keep],[data-unkeep]');
    if (!b) return;
    if (b.dataset.keep) kept[b.dataset.keep] = b.dataset.name;
    else delete kept[b.dataset.unkeep];
    write(kept);
  });

  window.addEventListener('load', function(){
    try {
      if (!sessionStorage.getItem(BACK)) return;
      sessionStorage.removeItem(BACK);
    } catch (err) { return; }
    var tab = document.querySelector('.tab[data-panel="p-market"]');
    var card = document.getElementById('transfer-plan');
    if (tab) tab.click();
    if (!card) return;
    // Scroll restoration stays off: the browser would put back the old
    // position, which on the new plan can be past the line saying who is kept.
    var header = document.querySelector('.topbar').getBoundingClientRect().height + 16;
    card.focus({preventScroll: true});
    window.scrollTo(0, card.getBoundingClientRect().top + window.scrollY - header);
  });
})();
