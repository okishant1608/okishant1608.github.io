const opener = document.querySelector('.cave-opener');
const rooms = document.getElementById('cave-rooms');
if (opener && rooms) {
  opener.addEventListener('click', () => {
    const opening = rooms.hidden;
    rooms.hidden = !opening;
    opener.setAttribute('aria-expanded', String(opening));
  });
}

if (['#larp', '#projects', '#bookmarks'].includes(location.hash) && opener && rooms) {
  rooms.hidden = false;
  opener.setAttribute('aria-expanded', 'true');
  document.getElementById(location.hash.slice(1)).open = true;
}
