const toast = document.getElementById('toast');
function showToast(message) {
  if (!toast) return;
  toast.textContent = message;
  toast.classList.add('show');
  setTimeout(() => toast.classList.remove('show'), 4500);
}

const enableButton = document.getElementById('enableNotifications');
if (enableButton) {
  enableButton.addEventListener('click', async () => {
    if (!('Notification' in window)) return showToast('This browser does not support desktop notifications.');
    const permission = await Notification.requestPermission();
    if (permission === 'granted') {
      showToast('Deadline alerts are enabled. Keep Schedulify open to receive reminders.');
      new Notification('Schedulify', { body: 'Your student deadline reminders are active.' });
      enableButton.innerHTML = '✓ <span>Alerts enabled</span>';
    } else showToast('Notifications were not enabled. Allow them in your browser settings.');
  });
}

// Poll only the signed-in user's unfinished tasks. Alerts work while this page is open.
const notified = new Set();
async function checkDeadlines() {
  if (!('Notification' in window) || Notification.permission !== 'granted') return;
  try {
    const response = await fetch('/api/tasks');
    if (!response.ok) return;
    const tasks = await response.json();
    const now = Date.now();
    tasks.forEach(task => {
      const deadline = new Date(task.deadline).getTime();
      const reminderAt = deadline - Number(task.reminder_minutes) * 60000;
      const key = `${task.id}-${task.deadline}-${task.reminder_minutes}`;
      if (!Number.isFinite(deadline) || notified.has(key)) return;
      if (now >= deadline) {
        new Notification('Deadline reached!', { body: `${task.title} (${task.subject}) is due now.` });
        notified.add(key);
      } else if (now >= reminderAt) {
        new Notification('Upcoming deadline', { body: `${task.title} (${task.subject}) is due soon.` });
        notified.add(key);
      }
    });
  } catch (error) { console.error('Could not check deadlines:', error); }
}
if (enableButton) { checkDeadlines(); setInterval(checkDeadlines, 30000); }

