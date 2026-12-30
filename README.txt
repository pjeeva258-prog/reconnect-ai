RECONNECT AI - WINDOWS 11 SETUP
================================

WHAT YOU NEED
- Windows 11
- Python 3.10 or newer (Python 3.11 recommended)
- Notepad and Google Chrome
- Internet only for the first package installation

INSTALL PYTHON
1. Download Python from https://www.python.org/downloads/
2. Run the installer. Tick "Add python.exe to PATH".
3. Choose Install Now.
4. Open CMD and run: py --version

SETUP
1. Extract the ReConnect_AI folder to a location such as Desktop.
2. Open the folder.
3. Double-click setup.bat. It creates .venv and installs Flask + scikit-learn.
4. When setup completes, double-click run.bat.
5. Open Chrome at http://127.0.0.1:5000

DEMO ACCOUNTS (created only on the first empty database)
Donor: donor@example.com / DemoPass123!
Receiver: receiver@example.com / DemoPass123!
Change these passwords or delete the demo accounts before public deployment.

CREATE AN ADMIN ACCOUNT
1. Stop the server with Ctrl+C in its CMD window.
2. Open CMD in this folder (File Explorer address bar: type cmd and press Enter).
3. Run: .venv\Scripts\python.exe
4. At the Python >>> prompt, paste these lines one by one:
   import sqlite3
   from werkzeug.security import generate_password_hash
   email = input("Admin email: ").strip().lower()
   name = input("Admin name: ").strip()
   password = input("Admin password (8+ chars): ")
   assert len(password) >= 8
   db = sqlite3.connect("database/reconnect.db")
   db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)", (name,email,generate_password_hash(password),"admin"))
   db.commit()
   db.close()
   exit()
5. Restart with run.bat and log in using your new admin account.
Never share the admin password. Do not register an admin through the public form.

EDIT WITH NOTEPAD
Right-click a file > Open with > Notepad. Save with Ctrl+S.
For a new file: Notepad > File > Save As; set "Save as type" to All files;
type the exact filename (example: app.py), and save in the stated folder.
Avoid accidentally saving app.py.txt.

PROJECT STRUCTURE
ReConnect_AI/
  app.py, database.py, matching.py, requirements.txt
  setup.bat, run.bat, README.txt
  database/                 (SQLite file auto-created here)
  static/css/style.css
  static/js/script.js
  static/uploads/           (uploaded images)
  templates/                (HTML pages)

FEATURE NOTES
- Matching uses scikit-learn TF-IDF and cosine similarity over actual listing text.
- Similarity is a text relevance score, not a probability of a successful donation.
- Category suggestion uses transparent local keyword rules, not a generative AI model.
- Duplicate detection uses the same local TF-IDF similarity and warns before insert.
- Locations should be broad neighbourhood/town names only. Do not enter house numbers,
  street addresses, phone numbers or other private details.
- Uploaded image types are restricted to PNG/JPG/JPEG/WEBP and max 5 MB.
- The app binds to 127.0.0.1 only. It is for local demo, not internet hosting.
- Before real public deployment, add HTTPS, production WSGI hosting, rate limiting,
  moderation workflow, backups, stronger upload scanning, privacy policy and consent.

TROUBLESHOOTING
- 'py' not recognized: reinstall Python and tick Add Python to PATH; reopen CMD.
- 'No module named flask': run setup.bat again.
- Port 5000 in use: close the other local server or change port in app.py.
- Changes not visible: refresh Chrome with Ctrl+F5.
- Database reset: stop app and delete database/reconnect.db (this permanently removes
  accounts, listings and requests); restart to recreate demo data.
- If a file became .txt, rename it and remove the .txt extension.

TEST CHECKLIST
[ ] Register donor and receiver accounts.
[ ] Donor creates a listing and uploads an allowed image.
[ ] Receiver explores, filters and opens listing.
[ ] Receiver sends request and sees it on dashboard.
[ ] Donor approves or rejects; donor can mark approved request completed.
[ ] Receiver checks TF-IDF matches with a meaningful search phrase.
[ ] Duplicate warning appears for a similar listing.
[ ] User reports listing; admin closes report or removes listing.
[ ] Impact counts update after completion.
