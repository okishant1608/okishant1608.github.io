const opener = document.querySelector('.cave-opener');
const rooms = document.getElementById('cave-rooms');
if (opener && rooms) {
  opener.addEventListener('click', () => {
    const opening = rooms.hidden;
    rooms.hidden = !opening;
    opener.setAttribute('aria-expanded', String(opening));
  });
}

if (location.hash === '#larp' && opener && rooms) {
  rooms.hidden = false;
  opener.setAttribute('aria-expanded', 'true');
  document.getElementById('larp').open = true;
}
