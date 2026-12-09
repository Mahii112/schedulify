(() => {
  const box = document.getElementById('chatMessages');
  const form = document.getElementById('chatForm');
  if (!box || !form) return;
  const groupId = box.dataset.groupId;
  const userId = Number(box.dataset.userId);
  let lastId = Math.max(0, ...[...box.querySelectorAll('[data-message-id]')].map(el => Number(el.dataset.messageId)));
  let busy = false;
  const scrollBottom = () => { box.scrollTop = box.scrollHeight; };
  const addMessage = (msg) => {
    if (document.querySelector(`[data-message-id="${msg.id}"]`)) return;
    box.querySelectorAll('.empty-state').forEach(el => el.remove());
    const article = document.createElement('div');
    article.className = `chat-message ${Number(msg.user_id) === userId ? 'mine' : ''}`;
    article.dataset.messageId = msg.id;
    const meta = document.createElement('div'); meta.className = 'message-meta';
    const name = document.createElement('strong'); name.textContent = msg.nickname;
    const time = document.createElement('span'); time.textContent = msg.created_at;
    const body = document.createElement('p'); body.textContent = msg.message;
    meta.append(name, time); article.append(meta, body); box.append(article);
    lastId = Math.max(lastId, Number(msg.id)); scrollBottom();
  };
  const poll = async () => {
    if (busy) return;
    try {
      const res = await fetch(`/api/study-groups/${groupId}/messages?after=${lastId}`, {headers:{'X-Requested-With':'XMLHttpRequest'}});
      if (!res.ok) return;
      const messages = await res.json(); messages.forEach(addMessage);
    } catch (_) { /* retry on next interval */ }
  };
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const input = form.querySelector('input[name="message"]');
    const value = input.value.trim();
    if (!value || busy) return;
    busy = true;
    try {
      const data = new FormData(form);
      const res = await fetch(form.action, {method:'POST', body:data, headers:{'X-Requested-With':'XMLHttpRequest'}});
      const result = await res.json();
      if (!res.ok) { document.getElementById('chatStatus').textContent = result.error || 'Could not send message.'; return; }
      input.value = ''; await poll();
    } catch (_) { document.getElementById('chatStatus').textContent = 'Connection issue. Please try again.'; }
    finally { busy = false; input.focus(); }
  });
  scrollBottom(); setInterval(poll, 1800); poll();
})();
