// Legacy navigation is button-driven; preserve the old bundle and click its actual menu.
export function openLegacy(view: string) {
  const target = window.open('/legacy/', '_blank');
  if (!target) {
    window.dispatchEvent(new CustomEvent('admin:conflict', { detail: '请允许打开新窗口后重试，或直接访问旧版管理页。' }));
    return;
  }
  target.addEventListener('load', () => {
    try {
      const button = Array.from(target.document.querySelectorAll<HTMLButtonElement>('button[data-view]'))
        .find(item => item.dataset.view === view);
      button?.click();
      target.opener = null;
    } catch { /* The root link remains usable if the legacy origin was redirected. */ }
  }, { once: true });
}
