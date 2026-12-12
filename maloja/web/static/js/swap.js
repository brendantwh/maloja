// chart tabs and period switches are links with the state in the url. Inside a [data-swap] region they fetch
// the page they link to and replace only that region, so the page doesn't reload and the scroll stays put.
// Without javascript, or when anything goes wrong, they are ordinary links.
// Page numbers stay ordinary links: the next page should open at its top, not where the last one was left.

var SWITCHES = '.kinds, .ranges:not(.paginate), .dateline';

// a row of switches is known by its class and label: the period arrows come and go, so rows don't keep their place
function switchRow(box) {
	return box.className + '|' + (box.getAttribute('aria-label') || '');
}

var swapController = null;

function swapRegion(id, url, push, clicked) {
	var region = document.getElementById(id);
	if (!region) { location.assign(url); return; }
	if (swapController) { swapController.abort(); }
	swapController = new AbortController();
	region.setAttribute('aria-busy', 'true');

	fetch(url, {signal: swapController.signal, headers: {'Accept': 'text/html'}})
		.then(function(response) {
			if (!response.ok) { throw new Error(response.status); }
			return response.text();
		})
		.then(function(html) {
			var doc = new DOMParser().parseFromString(html, 'text/html');
			var fresh = doc.getElementById(id);
			if (!fresh || !fresh.hasAttribute('data-swap')) { throw new Error('no region'); }
			region = document.getElementById(id);
			region.replaceWith(fresh);
			document.title = doc.title;
			if (push) { history.pushState({swap: id}, '', url); }
			document.dispatchEvent(new CustomEvent('maloja:swapped', {detail: fresh}));
			// keep keyboard focus on the same switch: the same row of switches, then the same link in it
			// (by url, else by position, as the period arrows change their urls)
			if (clicked) {
				var box = Array.from(fresh.querySelectorAll(SWITCHES)).find(function(b) { return switchRow(b) == clicked.row; });
				if (box) {
					var links = Array.from(box.querySelectorAll('a[href]'));
					var same = links.find(function(l) { return l.getAttribute('href') == clicked.href; }) || links[clicked.index] || links[0];
					if (same) { same.focus({preventScroll: true}); }
				}
			}
		})
		.catch(function(error) {
			if (error.name == 'AbortError') { return; }
			location.assign(url);
		});
}

document.addEventListener('click', function(evt) {
	if (evt.defaultPrevented || evt.button != 0 || evt.metaKey || evt.ctrlKey || evt.shiftKey || evt.altKey) { return; }
	var link = evt.target.closest('[data-swap] :is(' + SWITCHES + ') a[href]');
	if (!link || link.target || link.hasAttribute('download') || link.origin != location.origin) { return; }
	evt.preventDefault();
	if (link.getAttribute('aria-current') == 'page') { return; }
	var region = link.closest('[data-swap]');
	var box = link.closest(SWITCHES);
	var clicked = {
		row: switchRow(box),
		index: Array.from(box.querySelectorAll('a[href]')).indexOf(link),
		href: link.getAttribute('href')
	};
	if (!box.classList.contains('dateline')) {
		for (var other of box.querySelectorAll('a[aria-current]')) { other.removeAttribute('aria-current'); }
		link.setAttribute('aria-current', 'page');
	}
	swapRegion(region.id, link.href, true, clicked);
});

window.addEventListener('popstate', function(evt) {
	if (!evt.state || !evt.state.swap) { return; }
	if (!document.getElementById(evt.state.swap)) { location.reload(); return; }
	swapRegion(evt.state.swap, location.href, false, null);
});

document.addEventListener('DOMContentLoaded', function() {
	var region = document.querySelector('[data-swap][id]');
	if (region && !(history.state && history.state.swap)) {
		history.replaceState(Object.assign({}, history.state, {swap: region.id}), '');
	}
});
