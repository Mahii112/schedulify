from flask import Flask, render_template, request, redirect, url_for, jsonify, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from functools import wraps
import os
import secrets
import string

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / 'tasks.db'
app = Flask(__name__)
app.secret_key = os.environ.get('SCHEDULIFY_SECRET', 'schedulify-local-demo-change-before-deployment')
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def init_db():
    with get_db() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            nickname TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            title TEXT NOT NULL,
            subject TEXT NOT NULL,
            task_type TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'Medium',
            deadline TEXT NOT NULL,
            reminder_minutes INTEGER NOT NULL DEFAULT 60,
            estimated_minutes INTEGER NOT NULL DEFAULT 30,
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )''')
        # Upgrade the original single-user starter database without deleting its tasks.
        columns = {row['name'] for row in db.execute('PRAGMA table_info(tasks)').fetchall()}
        additions = {
            'user_id': 'INTEGER',
            'estimated_minutes': 'INTEGER NOT NULL DEFAULT 30'
        }
        for name, definition in additions.items():
            if name not in columns:
                db.execute(f'ALTER TABLE tasks ADD COLUMN {name} {definition}')
        db.execute('''CREATE TABLE IF NOT EXISTS study_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            invite_code TEXT NOT NULL UNIQUE,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(created_by) REFERENCES users(id) ON DELETE CASCADE
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS group_members (
            group_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            joined_at TEXT NOT NULL,
            PRIMARY KEY(group_id, user_id),
            FOREIGN KEY(group_id) REFERENCES study_groups(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )''')
        db.execute('''CREATE TABLE IF NOT EXISTS group_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(group_id) REFERENCES study_groups(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )''')


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return view(*args, **kwargs)
    return wrapped


def current_user():
    if 'user_id' not in session:
        return None
    with get_db() as db:
        return db.execute('SELECT id, email, nickname FROM users WHERE id = ?', (session['user_id'],)).fetchone()


def task_for_user(db, task_id):
    return db.execute('SELECT * FROM tasks WHERE id = ? AND user_id = ?', (task_id, session['user_id'])).fetchone()


@app.route('/register', methods=['GET', 'POST'])
def register():
    if session.get('user_id'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        nickname = request.form.get('nickname', '').strip()
        password = request.form.get('password', '')
        if not email or '@' not in email or '.' not in email.split('@')[-1]:
            flash('Please enter a valid email address.', 'error')
        elif len(nickname) < 2 or len(nickname) > 24:
            flash('Nickname must be between 2 and 24 characters.', 'error')
        elif len(password) < 8:
            flash('Password must contain at least 8 characters.', 'error')
        else:
            try:
                with get_db() as db:
                    cursor = db.execute('INSERT INTO users (email, nickname, password_hash, created_at) VALUES (?, ?, ?, ?)',
                                        (email, nickname, generate_password_hash(password), datetime.now().isoformat(timespec='seconds')))
                    user_id = cursor.lastrowid
                    # Keep tasks created in the original starter version by assigning them to the first account.
                    db.execute('UPDATE tasks SET user_id = ? WHERE user_id IS NULL', (user_id,))
                session.clear()
                session['user_id'] = user_id
                flash(f'Welcome to Schedulify, {nickname}!', 'success')
                return redirect(url_for('dashboard'))
            except sqlite3.IntegrityError:
                flash('An account with this email already exists. Please log in.', 'error')
    return render_template('auth.html', mode='register')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('user_id'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        nickname = request.form.get('nickname', '').strip()
        password = request.form.get('password', '')
        with get_db() as db:
            user = db.execute('SELECT * FROM users WHERE email = ? AND nickname = ? COLLATE NOCASE', (email, nickname)).fetchone()
        if user and check_password_hash(user['password_hash'], password):
            session.clear()
            session['user_id'] = user['id']
            return redirect(url_for('dashboard'))
        flash('Nickname, email or password is incorrect. Please check all three fields.', 'error')
    return render_template('auth.html', mode='login')


@app.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))



@app.route('/')
@login_required
def dashboard():
    user = current_user()

    if user is None:
        session.clear()
        return redirect(url_for('login'))

    with get_db() as db:
        tasks = db.execute(
            'SELECT * FROM tasks WHERE user_id = ? ORDER BY CASE status WHEN \'Completed\' THEN 2 ELSE 1 END, CASE priority WHEN \'High\' THEN 1 WHEN \'Medium\' THEN 2 ELSE 3 END, deadline ASC',
            (user['id'],)
        ).fetchall()

    now = datetime.now()
    total = len(tasks)
    completed = sum(t['status'] == 'Completed' for t in tasks)
    pending = sum(t['status'] != 'Completed' for t in tasks)

    overdue = sum(
        t['status'] != 'Completed'
        and datetime.fromisoformat(t['deadline']) < now
        for t in tasks
    )

    upcoming = sum(
        t['status'] != 'Completed'
        and now <= datetime.fromisoformat(t['deadline']) <= now + timedelta(days=7)
        for t in tasks
    )

    completion_rate = round((completed / total) * 100) if total else 0

    active_tasks = [t for t in tasks if t['status'] != 'Completed']

    def smart_score(task):

        due = datetime.fromisoformat(task['deadline'])
        hours_left = (due - now).total_seconds() / 3600
        priority_points = {'High': 300, 'Medium': 200, 'Low': 100}.get(task['priority'], 100)
        urgency_points = 500 if hours_left < 0 else max(0, 240 - hours_left)
        return priority_points + urgency_points
    recommended = max(active_tasks, key=smart_score) if active_tasks else None
    search = request.args.get('q', '').strip()
    status_filter = request.args.get('status', 'All')
    visible_tasks = tasks
    if search:
        needle = search.casefold()
        visible_tasks = [t for t in visible_tasks if needle in t['title'].casefold() or needle in t['subject'].casefold()]
    if status_filter in ('Pending', 'In Progress', 'Completed'):
        visible_tasks = [t for t in visible_tasks if t['status'] == status_filter]
    return render_template('index.html', user=user, tasks=visible_tasks, total=total, completed=completed,
                           pending=pending, upcoming=upcoming, overdue=overdue, completion_rate=completion_rate,
                           recommended=recommended, now=now.strftime('%A, %d %B %Y'), search=search,
                           status_filter=status_filter)


@app.route('/add', methods=['POST'])
@login_required
def add_task():
    title = request.form.get('title', '').strip()
    subject = request.form.get('subject', '').strip()
    task_type = request.form.get('task_type', 'Assignment')
    priority = request.form.get('priority', 'Medium')
    deadline = request.form.get('deadline', '')
    reminder = request.form.get('reminder_minutes', '60')
    estimate = request.form.get('estimated_minutes', '30')
    if not title or not subject or not deadline:
        flash('Please complete the task title, subject and deadline.', 'error')
        return redirect(url_for('dashboard'))
    try:
        datetime.fromisoformat(deadline)
        reminder = max(0, min(int(reminder), 10080))
        estimate = max(5, min(int(estimate), 600))
    except (ValueError, TypeError):
        flash('Please enter a valid deadline, reminder and time estimate.', 'error')
        return redirect(url_for('dashboard'))
    if priority not in ('High', 'Medium', 'Low'):
        priority = 'Medium'
    if task_type not in ('Assignment', 'Quiz', 'Project', 'Exam', 'Other'):
        task_type = 'Other'
    with get_db() as db:
        db.execute('''INSERT INTO tasks (user_id, title, subject, task_type, priority, deadline, reminder_minutes, estimated_minutes, status, created_at)
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?)''',
                   (session['user_id'], title, subject, task_type, priority, deadline, reminder, estimate, datetime.now().isoformat(timespec='seconds')))
    flash('Task added to My Tasks.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/status/<int:task_id>', methods=['POST'])
@login_required
def update_status(task_id):
    status = request.form.get('status', 'Pending')
    if status not in ('Pending', 'In Progress', 'Completed'):
        status = 'Pending'
    with get_db() as db:
        if task_for_user(db, task_id):
            db.execute('UPDATE tasks SET status = ? WHERE id = ? AND user_id = ?', (status, task_id, session['user_id']))
    return redirect(request.referrer or url_for('dashboard'))


@app.route('/delete/<int:task_id>', methods=['POST'])
@login_required
def delete_task(task_id):
    with get_db() as db:
        db.execute('DELETE FROM tasks WHERE id = ? AND user_id = ?', (task_id, session['user_id']))
    flash('Task deleted.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/edit/<int:task_id>', methods=['GET', 'POST'])
@login_required
def edit_task(task_id):
    with get_db() as db:
        task = task_for_user(db, task_id)
        if not task:
            flash('Task not found.', 'error')
            return redirect(url_for('dashboard'))
        if request.method == 'POST':
            title = request.form.get('title', '').strip()
            subject = request.form.get('subject', '').strip()
            task_type = request.form.get('task_type', 'Assignment')
            priority = request.form.get('priority', 'Medium')
            deadline = request.form.get('deadline', '')
            try:
                datetime.fromisoformat(deadline)
                estimate = max(5, min(int(request.form.get('estimated_minutes', '30')), 600))
                reminder = max(0, min(int(request.form.get('reminder_minutes', '60')), 10080))
            except (ValueError, TypeError):
                flash('Please enter a valid deadline and time estimate.', 'error')
                return render_template('edit_task.html', user=current_user(), task=task)
            if not title or not subject:
                flash('Task title and subject are required.', 'error')
                return render_template('edit_task.html', user=current_user(), task=task)
            if task_type not in ('Assignment', 'Quiz', 'Project', 'Exam', 'Other'):
                task_type = 'Other'
            if priority not in ('High', 'Medium', 'Low'):
                priority = 'Medium'
            db.execute("UPDATE tasks SET title=?, subject=?, task_type=?, priority=?, deadline=?, estimated_minutes=?, reminder_minutes=? WHERE id=? AND user_id=?",
                       (title, subject, task_type, priority, deadline, estimate, reminder, task_id, session['user_id']))
            flash('Task updated successfully.', 'success')
            return redirect(url_for('dashboard'))
    return render_template('edit_task.html', user=current_user(), task=task)


@app.route('/api/tasks')
@login_required
def api_tasks():
    with get_db() as db:
        rows = db.execute("SELECT id, title, subject, task_type, priority, deadline, reminder_minutes, status FROM tasks WHERE user_id = ? AND status != 'Completed'", (session['user_id'],)).fetchall()
    return jsonify([dict(row) for row in rows])


def user_groups(db, user_id):
    return db.execute("""SELECT g.*, (SELECT COUNT(*) FROM group_members gm WHERE gm.group_id = g.id) AS member_count
                        FROM study_groups g JOIN group_members m ON m.group_id = g.id
                        WHERE m.user_id = ? ORDER BY g.created_at DESC""", (user_id,)).fetchall()


def is_group_member(db, group_id, user_id):
    return db.execute('SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?', (group_id, user_id)).fetchone() is not None


@app.route('/study-groups', methods=['GET', 'POST'])
@login_required
def study_groups():
    if request.method == 'POST':
        action = request.form.get('action')
        with get_db() as db:
            if action == 'create':
                name = request.form.get('name', '').strip()
                if len(name) < 3 or len(name) > 40:
                    flash('Group name must be 3–40 characters.', 'error')
                else:
                    code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
                    cursor = db.execute('INSERT INTO study_groups (name, invite_code, created_by, created_at) VALUES (?, ?, ?, ?)',
                                        (name, code, session['user_id'], datetime.now().isoformat(timespec='seconds')))
                    db.execute('INSERT INTO group_members (group_id, user_id, joined_at) VALUES (?, ?, ?)',
                               (cursor.lastrowid, session['user_id'], datetime.now().isoformat(timespec='seconds')))
                    flash(f'Group created! Share invite code {code} with up to 3 students.', 'success')
            elif action == 'join':
                code = request.form.get('invite_code', '').strip().upper()
                group = db.execute('SELECT * FROM study_groups WHERE invite_code = ?', (code,)).fetchone()
                if not group:
                    flash('That invite code was not found.', 'error')
                elif is_group_member(db, group['id'], session['user_id']):
                    flash('You are already a member of this group.', 'error')
                else:
                    count = db.execute('SELECT COUNT(*) FROM group_members WHERE group_id = ?', (group['id'],)).fetchone()[0]
                    if count >= 4:
                        flash('This study group is full (maximum 4 students).', 'error')
                    else:
                        db.execute('INSERT INTO group_members (group_id, user_id, joined_at) VALUES (?, ?, ?)',
                                   (group['id'], session['user_id'], datetime.now().isoformat(timespec='seconds')))
                        flash(f'You joined {group["name"]}.', 'success')
        return redirect(url_for('study_groups'))
    with get_db() as db:
        groups = user_groups(db, session['user_id'])
        selected_id = request.args.get('group', type=int)
        selected = next((g for g in groups if g['id'] == selected_id), None) if selected_id else (groups[0] if groups else None)
        members, messages = [], []
        if selected:
            members = db.execute('SELECT u.nickname FROM group_members gm JOIN users u ON u.id = gm.user_id WHERE gm.group_id = ? ORDER BY gm.joined_at', (selected['id'],)).fetchall()
            messages = db.execute('SELECT gm.*, u.nickname FROM group_messages gm JOIN users u ON u.id = gm.user_id WHERE gm.group_id = ? ORDER BY gm.id DESC LIMIT 100', (selected['id'],)).fetchall()
            messages = list(reversed(messages))
    return render_template('groups.html', user=current_user(), groups=groups, selected=selected, members=members, messages=messages)


@app.route('/api/study-groups/<int:group_id>/messages')
@login_required
def group_messages_api(group_id):
    after_id = request.args.get('after', 0, type=int)
    with get_db() as db:
        if not is_group_member(db, group_id, session['user_id']):
            return jsonify({'error': 'Not a group member'}), 403
        rows = db.execute("SELECT gm.id, gm.user_id, gm.message, gm.created_at, u.nickname FROM group_messages gm JOIN users u ON u.id=gm.user_id WHERE gm.group_id=? AND gm.id>? ORDER BY gm.id ASC LIMIT 100", (group_id, after_id)).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route('/study-groups/<int:group_id>/message', methods=['POST'])
@login_required
def send_group_message(group_id):
    message = request.form.get('message', '').strip()
    with get_db() as db:
        if not is_group_member(db, group_id, session['user_id']):
            flash('You are not a member of this study group.', 'error')
            return redirect(url_for('study_groups'))
        if message and len(message) <= 1000:
            cursor = db.execute('INSERT INTO group_messages (group_id, user_id, message, created_at) VALUES (?, ?, ?, ?)',
                       (group_id, session['user_id'], message, datetime.now().strftime('%d %b %Y, %I:%M %p')))
            message_id = cursor.lastrowid
        elif len(message) > 1000:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'error': 'Message is too long (maximum 1000 characters).'}), 400
            flash('Message is too long (maximum 1000 characters).', 'error')
            message_id = None
        else:
            message_id = None
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({'ok': True, 'id': message_id})
    return redirect(url_for('study_groups', group=group_id))


if __name__ == '__main__':
    init_db()
    app.run(host='127.0.0.1', port=5000, debug=True)
