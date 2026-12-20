(() => {
  const key = 'guandan-theme';
  const choices = [
    [
      'light',
      '浅色',
      'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
    ],
    ['dark', '深色', 'M20.5 14A9 9 0 0 1 10 3.5 9 9 0 1 0 20.5 14Z'],
    ['pine', '松绿', 'M12 2 5 12h3L3 19h18l-5-7h3ZM12 19v3'],
  ];
  function apply(theme) {
    if (!choices.some(([id]) => id === theme)) theme = 'light';
    document.documentElement.dataset.theme = theme;
    document.querySelectorAll('[data-choice]').forEach((button) => {
      button.setAttribute('aria-pressed', button.dataset.choice === theme);
    });
  }
  try {
    apply(localStorage.getItem(key));
  } catch {
    apply('light');
  }
  window.addEventListener('storage', (event) => {
    if (event.key === key) apply(event.newValue);
  });
  document.addEventListener('DOMContentLoaded', () => {
    const group = document.querySelector('.themes');
    group.innerHTML = choices
      .map(
        ([id, name, path]) => `
      <button data-choice="${id}" title="${name}主题" aria-label="${name}主题">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>
        <span>${name}</span>
      </button>`,
      )
      .join('');
    apply(document.documentElement.dataset.theme);
    group.addEventListener('click', (event) => {
      const button = event.target.closest('[data-choice]');
      if (!button) return;
      apply(button.dataset.choice);
      try {
        localStorage.setItem(key, button.dataset.choice);
      } catch {
        /* 本页仍可切换主题 */
      }
    });
  });
})();
