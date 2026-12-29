// 只负责手机通知，不缓存网页。
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

self.addEventListener('push', e => e.waitUntil((async () => {
  let title = '周深创新高了', body = '点开看最新截图', tag = 'high';
  try {
    const all = await (await fetch('data/shots.json?t=' + Date.now(), { cache: 'no-store' })).json();
    const end = Math.max(...all.map(s => +new Date(s.at)));
    const now = all.filter(s => end - new Date(s.at) < 6e5); // 同一次更新里截的
    const line = s => s.key.startsWith('no1|') ? `《Shen》iTunes 专辑榜 ${s.rank} 个地区第 1` + (s.prev == null ? '' : `（之前最多 ${s.prev} 个）`) :
      s.chart + (s.song ? `《${s.song}》` : '') + `第 ${s.rank}` + (s.prev == null ? '（第一次上榜）' : `（之前最高第 ${s.prev}）`);
    if (now.length) { body = now.map(line).join('\n'); tag = 'high-' + end; }
  } catch (x) { /* 读不到就用上面的通用文字 */ }
  await self.registration.showNotification(title, { body, tag, icon: 'icons/icon-192.png', data: './#highs' });
})()));

self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL(e.notification.data || './#highs', self.registration.scope).href;
  e.waitUntil((async () => {
    const open = (await self.clients.matchAll({ type: 'window', includeUncontrolled: true })).find(c => c.url.startsWith(self.registration.scope));
    if (!open) return self.clients.openWindow(url);
    open.postMessage('highs');
    return open.focus();
  })());
});
