// the Wrapped page: tints the page with the colour of the year's top cover, and plays the year as a story
// the page itself is complete without this script

(function () {
	const root = document.getElementById('wrapped');
	const W = JSON.parse(document.getElementById('wrapped-data').textContent);
	root.classList.add('has-js');
	document.body.classList.add('js');

	const fmt = n => n.toLocaleString();
	const plays = n => `${fmt(n)} ${n === 1 ? 'play' : 'plays'}`;
	const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
	const art = (url, cls = '') => `<span class="art ${cls}" style="background-image:url('${esc(url)}')" aria-hidden="true"></span>`;
	const store = {
		get: key => { try { return localStorage.getItem(key); } catch (e) { return null; } },
		set: (key, value) => { try { localStorage.setItem(key, value); } catch (e) { /* private mode */ } },
	};

	// colour: only the hue comes from the cover, lightness and chroma stay fixed in the css, so contrast holds

	function oklabHue(pixels) {
		const lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
		let sa = 0, sb = 0, weights = 0, count = 0;
		for (let i = 0; i < pixels.length; i += 4) {
			if (pixels[i + 3] < 128) { continue; }
			const r = lin(pixels[i]), g = lin(pixels[i + 1]), b = lin(pixels[i + 2]);
			const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
			const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
			const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
			const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
			const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
			const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
			count++;
			if (L < 0.15 || L > 0.97) { continue; }
			// colourful pixels count for much more than grey ones
			const weight = A * A + B * B;
			sa += A * weight; sb += B * weight; weights += weight;
		}
		// a black and white cover keeps the default colour, even a faint tint is enough to go on
		if (!count || weights / count < 0.0002) { return null; }
		return Math.round((Math.atan2(sb, sa) * 180 / Math.PI + 360) % 360);
	}

	function hueOf(url) {
		return new Promise(resolve => {
			const img = new Image();
			img.onload = () => {
				try {
					const canvas = document.createElement('canvas');
					canvas.width = canvas.height = 40;
					const ctx = canvas.getContext('2d', { willReadFrequently: true });
					ctx.drawImage(img, 0, 0, 40, 40);
					resolve(oklabHue(ctx.getImageData(0, 0, 40, 40).data));
				} catch (e) {
					resolve(null); // an image from another site can't be read
				}
			};
			img.onerror = () => resolve(null);
			img.src = url;
		});
	}

	const hueKey = `wrapped-hue-${W.year}`;
	// --cover-hue, so a --wrapped-hue set in custom css still wins over the cover
	const setHue = hue => document.body.style.setProperty('--cover-hue', hue);
	if (store.get(hueKey)) { setHue(store.get(hueKey)); }
	const coverUrl = (W.top_albums[0] || W.top_artists[0] || {}).image;
	if (coverUrl) {
		hueOf(coverUrl).then(hue => {
			if (hue === null) { return; }
			setHue(hue);
			store.set(hueKey, hue);
		});
	}

	// the story

	const hourTotals = Array.from({ length: 24 }, (_, h) => W.clock.reduce((sum, row) => sum + row.hours[h], 0));
	const hourMax = Math.max(...hourTotals, 1);
	const top = W.top_artists[0];
	const track = W.top_tracks[0];
	const album = W.top_albums[0];
	const days = W.listening_days;

	const cards = [];
	cards.push({ field: true, label: `${W.year} Wrapped`, html: `
		<p class="huge">${W.year}</p>
		<p class="line">Here's what you played from <strong>${esc(W.words.period)}</strong>.</p>` });

	cards.push({ label: 'How much you played', html: `
		<p class="huge">${fmt(W.totals.scrobbles)}</p>
		<p class="line">plays${W.minutes ? `, about <strong>${fmt(Math.round(W.minutes / 60))} hours</strong> of music` : ''}, on <strong>${fmt(days)} ${days === 1 ? 'day' : 'days'}</strong>.</p>` });

	cards.push({ field: true, label: 'Your top artist', html: `
		<div class="card-split">${art(top.image)}
			<div><p class="big">${esc(top.artist)}</p>
			<p class="line" style="margin-top: var(--space-lg)">was your most played artist, with <strong>${plays(top.scrobbles)}</strong>. That's ${W.top_artist_share}% of everything.</p></div>
		</div>` });

	if (track) {
		cards.push({ label: 'Your top track', html: `
			<div class="card-split">${art(track.image)}
				<div><p class="big">${esc(track.track.title)}</p>
				<p class="line" style="margin-top: var(--space-lg)">by ${esc(track.track.artists.join(', '))}, <strong>${plays(track.scrobbles)}</strong>.${album ? ` Your album was <strong>${esc(album.album.albumtitle)}</strong>.` : ''}</p></div>
			</div>` });
	}

	cards.push({ field: true, label: 'When you listened', html: `
		<p class="big">${esc(W.top_weekday)}s, around ${esc(W.words.top_hour)}</p>
		<div class="glow" aria-hidden="true">${hourTotals.map(v => `<span style="--v: ${(v / hourMax).toFixed(3)}"></span>`).join('')}</div>
		<div class="glow-hours" aria-hidden="true">${[0, 6, 12, 18].map(h => `<span>${esc(W.words.hours[h])}</span>`).join('')}</div>
		<p class="line">is when you played the most.${W.words.busiest_day ? ` Your busiest day was <strong>${esc(W.words.busiest_day)}</strong>.` : ''}</p>` });

	if (W.discoveries.artists) {
		const first = W.discoveries.top_artists[0];
		cards.push({ label: 'New to you', html: `
			<p class="huge">${fmt(W.discoveries.artists)}</p>
			<p class="line">${W.discoveries.artists === 1 ? 'artist' : 'artists'} you'd never played before. <strong>${esc(first.artist)}</strong> was the one you kept going back to.</p>` });
	}

	if (W.previous) {
		const p = W.previous;
		cards.push({ field: true, label: `Against ${p.year}`, html: `
			<p class="huge">${p.change > 0 ? '+' : ''}${p.change}%</p>
			<p class="line">${W.in_progress
				? `${p.change >= 0 ? 'more' : 'less'} than at this point in ${p.year}, when you'd played <strong>${fmt(p.scrobbles)}</strong>.`
				: `${p.change >= 0 ? 'more' : 'less'} than ${p.year}, when you played <strong>${fmt(p.scrobbles)}</strong>.`}</p>` });
	}

	cards.push({ label: 'Your top five', html: `
		<p class="big">Your top five</p>
		<ol class="card-list">${W.top_artists.map(e => `<li><span class="pos">${e.rank}</span>${art(e.image, 'art--round')}<span class="title">${esc(e.artist)}</span></li>`).join('')}</ol>
		<div class="card-actions">
			<button type="button" class="btn btn--primary" data-story-close>See your whole year</button>
			<button type="button" class="btn" data-story-restart>Play again</button>
		</div>` });

	const story = document.createElement('div');
	story.className = 'story';
	story.hidden = true;
	story.setAttribute('role', 'dialog');
	story.setAttribute('aria-modal', 'true');
	story.setAttribute('aria-label', `Your ${W.year} Wrapped`);
	story.innerHTML = `
		<div class="story-top">
			<div class="progress" aria-hidden="true">${cards.map(() => '<span></span>').join('')}</div>
			<div class="story-controls">
				<button type="button" class="btn" data-story-prev>Back</button>
				<button type="button" class="btn" data-story-next>Next</button>
			</div>
			<button type="button" class="btn" data-story-close>Skip to summary</button>
		</div>
		<div class="story-stage">
			${cards.map((c, i) => `<section class="card" aria-roledescription="card" aria-label="${esc(c.label)}, ${i + 1} of ${cards.length}">${c.html}</section>`).join('')}
			<p class="story-hint">Tap, swipe or use the arrow keys</p>
		</div>
		<p class="visually-hidden" aria-live="polite" data-story-status></p>`;
	document.body.append(story);

	const cardEls = [...story.querySelectorAll('.card')];
	const bars = [...story.querySelectorAll('.progress span')];
	const status = story.querySelector('[data-story-status]');
	const hint = story.querySelector('.story-hint');
	const prevButton = story.querySelector('[data-story-prev]');
	const nextButton = story.querySelector('[data-story-next]');
	// everything of the page shell the story covers: the skip link, the masthead, the admin icons and the footer
	const behind = [root, document.querySelector('.skip'), document.querySelector('.mast'), document.getElementById('icon_bar'), document.getElementById('footer')].filter(Boolean);
	let current = 0, opener = null;

	function show(i) {
		current = Math.max(0, Math.min(cards.length - 1, i));
		cardEls.forEach((el, k) => {
			el.classList.toggle('is-current', k === current);
			el.inert = k !== current;
		});
		bars.forEach((bar, k) => bar.classList.toggle('done', k <= current));
		story.classList.toggle('on-field', !!cards[current].field);
		status.textContent = `${cards[current].label}, card ${current + 1} of ${cards.length}`;
		if (current > 0) { hint.hidden = true; }
		prevButton.disabled = current === 0;
		cardEls[current].scrollTop = 0;
	}

	function open(from) {
		opener = from || null;
		story.hidden = false;
		document.body.classList.add('story-open');
		behind.forEach(el => { el.inert = true; });
		show(0);
		nextButton.focus({ preventScroll: true });
		store.set(`wrapped-seen-${W.year}`, '1');
	}

	function close() {
		story.hidden = true;
		document.body.classList.remove('story-open');
		behind.forEach(el => { el.inert = false; });
		(opener || root.querySelector('h1')).focus({ preventScroll: true });
		if (!opener) { window.scrollTo(0, 0); }
	}

	const next = () => { if (current === cards.length - 1) { close(); } else { show(current + 1); } };
	const prev = () => show(current - 1);

	story.addEventListener('click', e => {
		if (e.target.closest('[data-story-close]')) { close(); }
		else if (e.target.closest('[data-story-restart]')) { show(0); nextButton.focus(); }
		else if (e.target.closest('[data-story-next]')) { next(); }
		else if (e.target.closest('[data-story-prev]')) { prev(); }
		else if (e.target.closest('.story-stage') && !e.target.closest('a, button') && !String(getSelection())) {
			// a tap on the card: the left third goes back, the rest forward
			const box = story.getBoundingClientRect();
			if (e.clientX - box.left < box.width / 3) { prev(); } else { next(); }
		}
	});

	document.addEventListener('keydown', e => {
		if (story.hidden) { return; }
		if (e.key === 'Escape') { e.preventDefault(); close(); }
		else if (e.key === 'ArrowRight' || e.key === 'PageDown') { e.preventDefault(); next(); }
		else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); prev(); }
		else if (e.key === 'Tab') {
			// keep focus inside the story
			const focusable = [...story.querySelectorAll('button')].filter(b => !b.closest('[inert]'));
			const first = focusable[0], last = focusable[focusable.length - 1];
			if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
			else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
		}
	});

	// swipe: left for the next card, right for the previous one
	let startX = null, startY = null, swipedAt = -Infinity;
	story.addEventListener('pointerdown', e => { startX = e.clientX; startY = e.clientY; });
	story.addEventListener('pointercancel', () => { startX = null; });
	story.addEventListener('pointerup', e => {
		if (startX === null) { return; }
		const dx = e.clientX - startX, dy = e.clientY - startY;
		startX = null;
		if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) {
			e.preventDefault();
			if (dx < 0) { next(); } else { prev(); }
			swipedAt = e.timeStamp;
		}
	});
	// a mouse swipe ends in a click on the card, which shouldn't move a second time
	// a touch swipe ends without one, so only a click right after the swipe is dropped
	story.addEventListener('click', e => {
		if (e.timeStamp - swipedAt < 300) { swipedAt = -Infinity; e.stopImmediatePropagation(); }
	}, true);

	root.querySelectorAll('[data-story-open]').forEach(b => b.addEventListener('click', () => open(b)));

	// the first visit to a finished year opens with the story, after that it waits for the button
	if (location.hash === '#story' || (!W.in_progress && !store.get(`wrapped-seen-${W.year}`))) {
		open(null);
	}
})();
