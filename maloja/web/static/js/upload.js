function upload(encodedentity,b64) {
	neo.xhttprequest("/apis/mlj_1/addpicture?" + encodedentity,{"b64":b64},"POST")
	// neopolitan previews the drop as the portrait's background, which the cover (or the title in its place) hides,
	// so put the dropped picture in the cover's place
	for (var portrait of document.querySelectorAll('.changeable-image')) {
		var print = portrait.querySelector('.print');
		if (!print) { continue; }
		var img = document.createElement('img');
		img.src = b64;
		img.alt = '';
		var fresh = document.createElement('span');
		fresh.className = 'print';
		fresh.appendChild(img);
		print.replaceWith(fresh);
	}
}
