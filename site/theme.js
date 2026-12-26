const root = document.documentElement, system = matchMedia('(prefers-color-scheme: dark)');
export const dark = () => (root.dataset.theme ?? (system.matches ? 'dark' : 'light')) === 'dark';
const tell = () => dispatchEvent(new Event('theme'));
document.querySelector('#theme').onclick = () => {
  root.dataset.theme = dark() ? 'light' : 'dark';
  try { localStorage.setItem('theme', root.dataset.theme); } catch {}
  tell();
};
system.addEventListener('change', tell);
