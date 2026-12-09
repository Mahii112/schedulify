SCHEDULIFY — SMART ACADEMIC TASK & PROCESS MANAGER
==================================================

FEATURES
--------
1. Account registration and login using nickname, email and password.
2. Personal dashboard with total, active, completed and overdue task counts.
3. My Tasks: add, edit, complete, change status, delete, search and filter tasks.
4. Priority-based Smart Next Step recommendation.
5. Per-task deadline reminders. Browser alerts work while the dashboard is open and permission is enabled.
6. Study Group Chat: create a private group, invite by a 6-character code, maximum 4 students.
7. Saved group messages with automatic chat updates (about every 2 seconds) while the chat page is open.

REQUIREMENTS
------------
Python 3.10 or newer
Flask 3.x

RUN ON WINDOWS
--------------
1. Extract the ZIP file.
2. Open PowerShell inside the "schedulify" folder (the folder containing app.py).
3. Run:
   py -m pip install -r requirements.txt
4. Run:
   py app.py
5. Open this address in your browser:
   http://127.0.0.1:5000

DATABASE
--------
A SQLite database named tasks.db is created automatically in the project folder
when the application starts. Keep this file to preserve accounts, tasks and chats.
Do not delete tasks.db unless you intentionally want to reset the local demo.

STUDY GROUP CHAT
----------------
Create a group from Study Group Chat and share its 6-character invite code.
Other students must create their own account on the same running app and join
using that code. A group can contain up to four accounts, including its creator.
The chat refreshes automatically while members keep the chat page open.

NOTES
-----
This is a local student-project demo. To use it publicly on the internet, configure
a strong secret key, HTTPS, production hosting and additional deployment security.
