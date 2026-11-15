// Horary navigation is intentionally always visible.
// Authentication is enforced server-side by /horary and /api/horary/*.
(() => {
  const link = document.getElementById('nav_horary');
  if (link) link.hidden = false;
})();
