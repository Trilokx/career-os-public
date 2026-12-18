// Applies the saved theme before the app renders, so a chosen light or dark mode never flashes the other one.
try {
  var t = localStorage.getItem('theme')
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t
} catch (e) { /* storage blocked: follow the system */ }
