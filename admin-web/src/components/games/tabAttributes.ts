// Naive UI exposes tabProps but does not add keyboard semantics by default.
export const animateGameTabs = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
export function tabAttributes(name: string, active: string) {
  return {
    role: 'tab', 'aria-selected': name === active, tabindex: name === active ? 0 : -1,
    onKeydown(event: KeyboardEvent) {
      const target = event.currentTarget as HTMLElement;
      if (['Enter', ' '].includes(event.key)) { event.preventDefault(); target.click(); }
      else if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
        event.preventDefault();
        const tabs = [...(target.closest('.n-tabs-nav')?.querySelectorAll<HTMLElement>('[role="tab"]') || [])];
        const index = tabs.indexOf(target);
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
        tabs[next]?.click(); tabs[next]?.focus();
      }
    },
  };
}
