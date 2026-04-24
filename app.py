from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import sqlite3, os, hashlib, json, calendar as cal, secrets
from datetime import datetime, date, timedelta
from functools import wraps

# Load .env file if present
try:
    with open(os.path.join(os.path.dirname(__file__), '.env')) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith('#') and '=' in _line:
                _k, _v = _line.split('=', 1)
                os.environ.setdefault(_k.strip(), _v.strip())
except FileNotFoundError:
    pass

app = Flask(__name__)
app.secret_key = 'school-secret-2026'
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['AVATAR_FOLDER'] = os.path.join('static', 'uploads', 'avatars')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['AVATAR_FOLDER'], exist_ok=True)

RU_MONTHS = {1:'января',2:'февраля',3:'марта',4:'апреля',5:'мая',6:'июня',
             7:'июля',8:'августа',9:'сентября',10:'октября',11:'ноября',12:'декабря'}
RU_MONTHS_NOM = {1:'Январь',2:'Февраль',3:'Март',4:'Апрель',5:'Май',6:'Июнь',
                 7:'Июль',8:'Август',9:'Сентябрь',10:'Октябрь',11:'Ноябрь',12:'Декабрь'}
RU_DAYS = ['Пн','Вт','Ср','Чт','Пт','Сб','Вс']

AVATAR_COLORS = {
    'av1': '#5BC8E8', 'av2': '#A78BFA', 'av3': '#34C759',
    'av4': '#FF9F0A', 'av5': '#FF375F', 'av6': '#0A84FF',
    'av7': '#FFD60A', 'av8': '#FF6B35',
}

def get_db():
    db = sqlite3.connect('school.db')
    db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    db.executescript('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            password TEXT
        )              
        CREATE TABLE IF NOT EXISTS schools (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            organization TEXT DEFAULT '',
            director_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student',
            class_name TEXT DEFAULT '',
            class_id INTEGER DEFAULT NULL,
            school_id INTEGER DEFAULT NULL,
            organization TEXT DEFAULT '',
            subject TEXT DEFAULT '',
            avatar TEXT DEFAULT 'av1',
            photo_path TEXT DEFAULT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS classes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            school_id INTEGER NOT NULL,
            teacher_id INTEGER NOT NULL,
            invite_token TEXT UNIQUE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS invites (
            token TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            school_id INTEGER,
            class_id INTEGER,
            student_id INTEGER,
            created_by INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS parent_students (
            parent_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            PRIMARY KEY (parent_id, student_id)
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            teacher_id INTEGER NOT NULL,
            class_name TEXT NOT NULL DEFAULT '',
            due_date TEXT,
            due_time TEXT,
            task_type TEXT DEFAULT 'Домашнее задание',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (teacher_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS task_classes (
            task_id INTEGER NOT NULL,
            class_id INTEGER NOT NULL,
            PRIMARY KEY (task_id, class_id)
        );
        CREATE TABLE IF NOT EXISTS task_submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            image_path TEXT,
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(task_id, student_id),
            FOREIGN KEY (task_id) REFERENCES tasks(id),
            FOREIGN KEY (student_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS submission_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            submission_id INTEGER NOT NULL UNIQUE,
            teacher_id INTEGER NOT NULL,
            comment TEXT NOT NULL,
            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (submission_id) REFERENCES task_submissions(id),
            FOREIGN KEY (teacher_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS personal_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            task_date TEXT,
            task_time TEXT,
            reminder_type TEXT DEFAULT 'none',
            is_completed INTEGER DEFAULT 0,
            completed_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS ai_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            task_title TEXT NOT NULL,
            plan_content TEXT NOT NULL,
            related_task_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    ''')
    # Safe migrations
    migrations = [
        ('users', 'subject', 'TEXT DEFAULT ""'),
        ('users', 'avatar', 'TEXT DEFAULT "av1"'),
        ('users', 'class_id', 'INTEGER DEFAULT NULL'),
        ('users', 'school_id', 'INTEGER DEFAULT NULL'),
        ('users', 'photo_path', 'TEXT DEFAULT NULL'),
        ('tasks', 'class_name', 'TEXT NOT NULL DEFAULT ""'),
        ('tasks', 'image_path', 'TEXT DEFAULT NULL'),
    ]
    for table, col, typ in migrations:
        try: db.execute(f'ALTER TABLE {table} ADD COLUMN {col} {typ}')
        except: pass
    db.commit()
    db.close()

def hash_pw(pw): return hashlib.sha256(pw.encode()).hexdigest()

def login_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if 'user_id' not in session: return redirect(url_for('login'))
        return f(*a, **kw)
    return dec

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def dec(*a, **kw):
            if 'user_id' not in session: return redirect(url_for('login'))
            if session.get('user_role') not in roles:
                return redirect(url_for('index'))
            return f(*a, **kw)
        return dec
    return decorator

# keep old decorator for compatibility
def teacher_only(f):
    @wraps(f)
    def dec(*a, **kw):
        if session.get('user_role') not in ('teacher', 'director'): return redirect(url_for('home'))
        return f(*a, **kw)
    return dec

def _save_photo(file_field, user_id):
    """Save uploaded photo, return relative path or None."""
    if file_field not in request.files: return None
    f = request.files[file_field]
    if not f or not f.filename: return None
    ext = f.filename.rsplit('.', 1)[-1].lower()
    if ext not in {'jpg', 'jpeg', 'png', 'gif', 'webp'}: return None
    fname = f"avatar_{user_id}.{ext}"
    f.save(os.path.join(app.config['AVATAR_FOLDER'], fname))
    return f"uploads/avatars/{fname}"

# ─── ROUTING ─────────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    role = session.get('user_role', 'student')
    if role == 'teacher': return redirect(url_for('teacher_home'))
    if role == 'director': return redirect(url_for('director_dashboard'))
    if role == 'parent': return redirect(url_for('parent_dashboard'))
    return redirect(url_for('home'))

# ─── AUTH ─────────────────────────────────────────────────────────────────────

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        email = request.form['email'].strip()
        pw = hash_pw(request.form['password'])
        db = get_db()
        u = db.execute('SELECT * FROM users WHERE email=? AND password=?', (email, pw)).fetchone()
        db.close()
        if u:
            _set_session(u)
            return redirect(url_for('index'))
        error = 'Неверный email или пароль'
    return render_template('login.html', error=error)

def _set_session(u):
    session.update({
        'user_id': u['id'],
        'user_name': u['name'],
        'user_role': u['role'],
        'user_class': u['class_name'] or '',
        'user_class_id': u['class_id'],
        'user_school_id': u['school_id'],
        'user_photo': u['photo_path'],
        'user_avatar': u['avatar'] or 'av1',
    })

@app.route('/register', methods=['GET', 'POST'])
def register():
    """Director-only registration: creates a school account."""
    error = None
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip()
        pw = hash_pw(request.form['password'])
        org = request.form.get('organization', '').strip()
        school_name = request.form.get('school_name', '').strip()
        if not name or not email or not request.form['password']:
            error = 'Заполните все обязательные поля'
        elif not school_name:
            error = 'Введите название школы'
        else:
            db = get_db()
            try:
                db.execute(
                    'INSERT INTO users (name,email,password,role,organization) VALUES (?,?,?,?,?)',
                    (name, email, pw, 'director', org))
                db.commit()
                u = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
                db.execute('INSERT INTO schools (name,organization,director_id) VALUES (?,?,?)',
                           (school_name, org, u['id']))
                db.commit()
                school = db.execute('SELECT id FROM schools WHERE director_id=?', (u['id'],)).fetchone()
                db.execute('UPDATE users SET school_id=? WHERE id=?', (school['id'], u['id']))
                db.commit()
                u = db.execute('SELECT * FROM users WHERE id=?', (u['id'],)).fetchone()
                _set_session(u)
                db.close()
                return redirect(url_for('index'))
            except sqlite3.IntegrityError:
                db.close()
                error = 'Этот email уже зарегистрирован'
    return render_template('register.html', error=error)

@app.route('/join/<token>')
def join(token):
    db = get_db()
    inv = db.execute('SELECT * FROM invites WHERE token=?', (token,)).fetchone()
    if not inv:
        cls = db.execute('SELECT id FROM classes WHERE invite_token=?', (token,)).fetchone()
        if not cls:
            db.close()
            return render_template('join_invalid.html')
    db.close()
    return redirect(url_for('register_via', token=token))

@app.route('/register/via/<token>', methods=['GET', 'POST'])
def register_via(token):
    db = get_db()
    inv = db.execute('SELECT * FROM invites WHERE token=?', (token,)).fetchone()
    if not inv:
        # Check if it's a class invite token
        cls_row = db.execute('SELECT * FROM classes WHERE invite_token=?', (token,)).fetchone()
        if not cls_row:
            db.close()
            return render_template('join_invalid.html')
        inv = {'type': 'student', 'school_id': cls_row['school_id'],
               'class_id': cls_row['id'], 'student_id': None}

    inv_type = inv['type']  # 'teacher', 'student', 'parent'
    context = {}
    if inv_type == 'teacher' and inv['school_id']:
        school = db.execute('SELECT * FROM schools WHERE id=?', (inv['school_id'],)).fetchone()
        context['school_name'] = school['name'] if school else ''
        context['school_id'] = inv['school_id']
    elif inv_type == 'student' and inv['class_id']:
        cls = db.execute('SELECT c.*,s.name school_name FROM classes c JOIN schools s ON c.school_id=s.id WHERE c.id=?', (inv['class_id'],)).fetchone()
        context['class_name'] = cls['name'] if cls else ''
        context['class_id'] = inv['class_id']
        context['school_id'] = cls['school_id'] if cls else None
        context['school_name'] = cls['school_name'] if cls else ''
    elif inv_type == 'parent' and inv['student_id']:
        student = db.execute('SELECT * FROM users WHERE id=?', (inv['student_id'],)).fetchone()
        context['student_name'] = student['name'] if student else ''
        context['student_id'] = inv['student_id']

    error = None
    if request.method == 'POST':
        name = request.form['name'].strip()
        email = request.form['email'].strip()
        pw = hash_pw(request.form['password'])
        if not name or not email or not request.form['password']:
            error = 'Заполните все обязательные поля'
        else:
            try:
                if inv_type == 'teacher':
                    subj = request.form.get('subject', '').strip()
                    db.execute(
                        'INSERT INTO users (name,email,password,role,school_id,subject) VALUES (?,?,?,?,?,?)',
                        (name, email, pw, 'teacher', inv['school_id'], subj))
                elif inv_type == 'student':
                    cls_row = db.execute('SELECT * FROM classes WHERE id=?', (inv['class_id'],)).fetchone()
                    class_nm = cls_row['name'] if cls_row else ''
                    db.execute(
                        'INSERT INTO users (name,email,password,role,class_id,class_name,school_id) VALUES (?,?,?,?,?,?,?)',
                        (name, email, pw, 'student', inv['class_id'], class_nm, inv['school_id'] or (cls_row['school_id'] if cls_row else None)))
                elif inv_type == 'parent':
                    db.execute(
                        'INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)',
                        (name, email, pw, 'parent'))
                    db.commit()
                    u = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
                    if inv['student_id']:
                        db.execute('INSERT OR IGNORE INTO parent_students (parent_id,student_id) VALUES (?,?)',
                                   (u['id'], inv['student_id']))
                    db.commit()
                    _set_session(u)
                    db.close()
                    return redirect(url_for('parent_dashboard'))
                db.commit()
                u = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
                _set_session(u)
                db.close()
                return redirect(url_for('index'))
            except sqlite3.IntegrityError:
                error = 'Этот email уже зарегистрирован'

    db.close()
    return render_template('register_via.html',
        token=token, inv_type=inv_type, context=context, error=error)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─── DIRECTOR ────────────────────────────────────────────────────────────────

@app.route('/director')
@role_required('director')
def director_dashboard():
    uid = session['user_id']
    school_id = session.get('user_school_id')
    db = get_db()
    if not school_id:
        s = db.execute('SELECT id FROM schools WHERE director_id=?', (uid,)).fetchone()
        school_id = s['id'] if s else None
        session['user_school_id'] = school_id
    school = db.execute('SELECT * FROM schools WHERE id=?', (school_id,)).fetchone()
    teachers = list(db.execute(
        "SELECT * FROM users WHERE school_id=? AND role='teacher' ORDER BY name", (school_id,)))
    classes = list(db.execute(
        'SELECT c.*,u.name teacher_name FROM classes c LEFT JOIN users u ON c.teacher_id=u.id WHERE c.school_id=? ORDER BY c.name',
        (school_id,)))
    teacher_invite = db.execute(
        "SELECT token FROM invites WHERE school_id=? AND type='teacher' ORDER BY created_at DESC LIMIT 1",
        (school_id,)).fetchone()
    if not teacher_invite:
        teacher_invite = db.execute(
            "SELECT token FROM invites WHERE created_by=? AND type='teacher' ORDER BY created_at DESC LIMIT 1",
            (uid,)).fetchone()
    db.close()
    base_url = request.host_url.rstrip('/')
    teacher_link = f"{base_url}/join/{teacher_invite['token']}" if teacher_invite else None
    return render_template('director/dashboard.html',
        school=school, teachers=teachers, classes=classes, teacher_link=teacher_link)

@app.route('/director/profile', methods=['GET', 'POST'])
@role_required('director')
def director_profile():
    db = get_db()
    if request.method == 'POST':
        av = request.form.get('avatar', 'av1')
        db.execute('UPDATE users SET avatar=? WHERE id=?', (av, session['user_id']))
        photo = _save_photo('photo', session['user_id'])
        if photo:
            db.execute('UPDATE users SET photo_path=? WHERE id=?', (photo, session['user_id']))
            session['user_photo'] = photo
        db.commit()
    u = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    school = db.execute('SELECT * FROM schools WHERE director_id=?', (session['user_id'],)).fetchone()
    db.close()
    return render_template('director/profile.html', user=u, school=school, avatars=AVATAR_COLORS)

@app.route('/director/invite/teacher', methods=['POST'])
@role_required('director')
def director_gen_teacher_invite():
    db = get_db()
    school_id = session.get('user_school_id')
    if not school_id:
        s = db.execute('SELECT id FROM schools WHERE director_id=?', (session['user_id'],)).fetchone()
        school_id = s['id'] if s else None
        if school_id:
            session['user_school_id'] = school_id
    token = secrets.token_urlsafe(8)
    db.execute('INSERT INTO invites (token,type,school_id,created_by) VALUES (?,?,?,?)',
               (token, 'teacher', school_id, session['user_id']))
    db.commit()
    db.close()
    return redirect(url_for('director_dashboard'))

# ─── TEACHER ─────────────────────────────────────────────────────────────────

@app.route('/teacher')
@app.route('/teacher/home')
@login_required
@teacher_only
def teacher_home():
    today = date.today(); ts = today.strftime('%Y-%m-%d'); uid = session['user_id']
    db = get_db()
    personal_today = list(db.execute(
        'SELECT * FROM personal_tasks WHERE user_id=? AND task_date=? AND is_completed=0', (uid, ts)))
    recent_subs = list(db.execute(
        '''SELECT ts.id sub_id, ts.image_path, ts.submitted_at,
                  u.name student_name, u.class_name, u.avatar, u.photo_path,
                  t.title task_title, t.due_date, t.task_type
           FROM task_submissions ts
           JOIN users u ON ts.student_id=u.id
           JOIN tasks t ON ts.task_id=t.id
           LEFT JOIN submission_feedback sf ON sf.submission_id=ts.id
           WHERE t.teacher_id=? AND sf.id IS NULL
           ORDER BY ts.submitted_at DESC LIMIT 20''', (uid,)))
    db.close()
    return render_template('teacher/home.html',
        today_display=f"{today.day} {RU_MONTHS[today.month]}",
        personal_today=personal_today, recent_subs=recent_subs,
        avatar_colors=AVATAR_COLORS)

@app.route('/teacher/tasks')
@login_required
@teacher_only
def teacher_tasks():
    uid = session['user_id']
    db = get_db()
    # Show tasks assigned by this teacher with submission counts
    tasks = list(db.execute(
        '''SELECT t.*, COUNT(ts.id) sub_count
           FROM tasks t
           LEFT JOIN task_submissions ts ON ts.task_id=t.id
           WHERE t.teacher_id=?
           GROUP BY t.id
           ORDER BY t.created_at DESC''', (uid,)))
    # Attach class names from task_classes
    for t in tasks:
        cnames = [r['name'] for r in db.execute(
            'SELECT c.name FROM task_classes tc JOIN classes c ON c.id=tc.class_id WHERE tc.task_id=?',
            (t['id'],))]
        t = dict(t)
    db.close()
    return render_template('teacher/tasks_list.html', tasks=tasks, avatar_colors=AVATAR_COLORS)

@app.route('/teacher/task-detail/<int:tid>')
@login_required
@teacher_only
def teacher_task_detail(tid):
    uid = session['user_id']
    db = get_db()
    task = db.execute('SELECT * FROM tasks WHERE id=? AND teacher_id=?', (tid, uid)).fetchone()
    if not task: db.close(); return redirect(url_for('teacher_tasks'))
    subs = list(db.execute(
        '''SELECT ts.*, u.name student_name, u.class_name, u.avatar, u.photo_path
           FROM task_submissions ts JOIN users u ON ts.student_id=u.id
           WHERE ts.task_id=? ORDER BY ts.submitted_at DESC''', (tid,)))
    class_names = [r['name'] for r in db.execute(
        'SELECT c.name FROM task_classes tc JOIN classes c ON c.id=tc.class_id WHERE tc.task_id=?', (tid,))]
    if not class_names and task['class_name']:
        class_names = [task['class_name']]
    db.close()
    return render_template('teacher/task_detail.html', task=task, subs=subs,
                           class_names=class_names, avatar_colors=AVATAR_COLORS)

@app.route('/teacher/review/<int:sub_id>', methods=['GET'])
@login_required
@teacher_only
def teacher_review(sub_id):
    db = get_db()
    sub = db.execute(
        '''SELECT ts.id sub_id, ts.image_path, ts.submitted_at,
                  u.name student_name, u.class_name, u.avatar, u.photo_path,
                  t.title task_title, t.due_date, t.task_type, t.description task_desc
           FROM task_submissions ts
           JOIN users u ON ts.student_id=u.id
           JOIN tasks t ON ts.task_id=t.id
           WHERE ts.id=? AND t.teacher_id=?''', (sub_id, session['user_id'])).fetchone()
    if not sub: db.close(); return redirect(url_for('teacher_tasks'))
    feedback = db.execute('SELECT * FROM submission_feedback WHERE submission_id=?', (sub_id,)).fetchone()
    db.close()
    return render_template('teacher/review.html', sub=sub, feedback=feedback, avatar_colors=AVATAR_COLORS)

@app.route('/teacher/review/<int:sub_id>/send', methods=['POST'])
@login_required
@teacher_only
def teacher_send_feedback(sub_id):
    comment = request.form.get('comment', '').strip()
    if comment:
        db = get_db()
        db.execute('INSERT OR REPLACE INTO submission_feedback (submission_id,teacher_id,comment) VALUES (?,?,?)',
                   (sub_id, session['user_id'], comment))
        db.commit(); db.close()
    return redirect(url_for('teacher_review', sub_id=sub_id))

@app.route('/teacher/calendar')
@login_required
@teacher_only
def teacher_calendar():
    today = date.today()
    d = _cal_data(session['user_id'], None,
                  request.args.get('year', today.year, type=int),
                  request.args.get('month', today.month, type=int),
                  request.args.get('date', today.strftime('%Y-%m-%d')),
                  is_teacher=True)
    return render_template('teacher/calendar.html', **d)

@app.route('/teacher/classes')
@login_required
@teacher_only
def teacher_classes():
    uid = session['user_id']
    school_id = session.get('user_school_id')
    db = get_db()

    # Show ALL classes in the school so teacher can assign tasks to any class
    if school_id:
        all_classes = list(db.execute(
            'SELECT c.*,u.name teacher_name FROM classes c LEFT JOIN users u ON c.teacher_id=u.id WHERE c.school_id=? ORDER BY c.name',
            (school_id,)))
    else:
        all_classes = list(db.execute(
            'SELECT c.*,u.name teacher_name FROM classes c LEFT JOIN users u ON c.teacher_id=u.id WHERE c.teacher_id=? ORDER BY c.name',
            (uid,)))

    old_classes = [r['class_name'] for r in db.execute(
        "SELECT DISTINCT class_name FROM tasks WHERE teacher_id=? AND class_name!='' ORDER BY class_name", (uid,))]

    sel_id = request.args.get('class_id', type=int)
    sel_name = request.args.get('class', '')
    students = []
    sel_class = None
    invite_link = None

    if sel_id:
        sel_class = next((c for c in all_classes if c['id'] == sel_id), None)
        if sel_class:
            students = list(db.execute(
                'SELECT * FROM users WHERE class_id=? ORDER BY name', (sel_id,)))
            if sel_class['invite_token']:
                invite_link = f"{request.host_url.rstrip('/')}/join/{sel_class['invite_token']}"
    elif sel_name:
        students = list(db.execute(
            "SELECT * FROM users WHERE role='student' AND class_name=? ORDER BY name", (sel_name,)))
    elif not sel_id and all_classes:
        # auto-select first class
        sel_id = all_classes[0]['id']
        sel_class = all_classes[0]
        students = list(db.execute('SELECT * FROM users WHERE class_id=? ORDER BY name', (sel_id,)))
        if sel_class['invite_token']:
            invite_link = f"{request.host_url.rstrip('/')}/join/{sel_class['invite_token']}"

    db.close()
    return render_template('teacher/classes.html',
        my_classes=all_classes, old_classes=old_classes,
        sel_id=sel_id, sel_name=sel_name, sel_class=sel_class,
        students=students, avatar_colors=AVATAR_COLORS, invite_link=invite_link)

@app.route('/teacher/classes/create', methods=['GET', 'POST'])
@login_required
@teacher_only
def teacher_create_class():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        school_id = session.get('user_school_id')
        if not school_id:
            # Try to find school from teacher's data
            db = get_db()
            u = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
            school_id = u['school_id']
            db.close()
        if name and school_id:
            token = secrets.token_urlsafe(8)
            db = get_db()
            db.execute('INSERT INTO classes (name,school_id,teacher_id,invite_token) VALUES (?,?,?,?)',
                       (name, school_id, session['user_id'], token))
            db.commit()
            db.close()
            return redirect(url_for('teacher_classes'))
        elif name:
            # No school yet — create with placeholder school_id=0
            token = secrets.token_urlsafe(8)
            db = get_db()
            db.execute('INSERT INTO classes (name,school_id,teacher_id,invite_token) VALUES (?,?,?,?)',
                       (name, 0, session['user_id'], token))
            db.commit()
            db.close()
            return redirect(url_for('teacher_classes'))
    return render_template('teacher/create_class.html')

@app.route('/teacher/classes/<int:class_id>/gen-invite', methods=['POST'])
@login_required
@teacher_only
def teacher_gen_class_invite(class_id):
    token = secrets.token_urlsafe(8)
    db = get_db()
    db.execute('UPDATE classes SET invite_token=? WHERE id=? AND teacher_id=?',
               (token, class_id, session['user_id']))
    db.commit(); db.close()
    return redirect(url_for('teacher_classes', class_id=class_id))

@app.route('/teacher/assign', methods=['GET', 'POST'])
@login_required
@teacher_only
def assign_task():
    db = get_db()
    uid = session['user_id']
    my_classes = list(db.execute('SELECT * FROM classes WHERE teacher_id=? ORDER BY name', (uid,)))
    if request.method == 'POST':
        title = request.form['title'].strip()
        class_ids = request.form.getlist('class_ids')
        class_name_legacy = request.form.get('class_name_manual', '').strip()
        error = None
        if not title:
            error = 'Введите название задания'
        elif my_classes and not class_ids:
            error = 'Выберите хотя бы один класс'
        if not error:
            first_class_name = ''
            if class_ids:
                first = db.execute('SELECT name FROM classes WHERE id=?', (class_ids[0],)).fetchone()
                first_class_name = first['name'] if first else ''
            else:
                first_class_name = class_name_legacy
            img = None
            if 'image' in request.files:
                f = request.files['image']
                if f and f.filename:
                    ext = f.filename.rsplit('.', 1)[-1].lower()
                    if ext in {'jpg', 'jpeg', 'png', 'gif', 'webp'}:
                        fname = f"task_{uid}_{int(datetime.now().timestamp())}.{ext}"
                        f.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
                        img = fname
            db.execute(
                'INSERT INTO tasks (title,description,teacher_id,class_name,due_date,due_time,task_type,image_path) VALUES (?,?,?,?,?,?,?,?)',
                (title, request.form.get('description', '').strip(), uid,
                 first_class_name,
                 request.form.get('due_date', '') or None,
                 request.form.get('due_time', '') or None,
                 request.form.get('task_type', 'Домашнее задание'), img))
            db.commit()
            task_id = db.execute('SELECT last_insert_rowid() id').fetchone()['id']
            for cid in class_ids:
                db.execute('INSERT OR IGNORE INTO task_classes (task_id,class_id) VALUES (?,?)',
                           (task_id, int(cid)))
            db.commit()
            db.close()
            return redirect(url_for('teacher_tasks'))
        db.close()
        return render_template('teacher/assign_task.html', my_classes=my_classes, error=error,
                               form=request.form, sel_class_ids=[int(x) for x in class_ids])
    db.close()
    return render_template('teacher/assign_task.html', my_classes=my_classes)

@app.route('/teacher/task/<int:tid>/delete', methods=['POST'])
@login_required
@teacher_only
def delete_task(tid):
    db = get_db()
    sids = [r['id'] for r in db.execute('SELECT id FROM task_submissions WHERE task_id=?', (tid,))]
    for sid in sids: db.execute('DELETE FROM submission_feedback WHERE submission_id=?', (sid,))
    db.execute('DELETE FROM task_submissions WHERE task_id=?', (tid,))
    db.execute('DELETE FROM task_classes WHERE task_id=?', (tid,))
    db.execute('DELETE FROM tasks WHERE id=? AND teacher_id=?', (tid, session['user_id']))
    db.commit(); db.close()
    return redirect(url_for('teacher_home'))

@app.route('/teacher/profile', methods=['GET', 'POST'])
@login_required
@teacher_only
def teacher_profile():
    db = get_db()
    if request.method == 'POST':
        av = request.form.get('avatar', 'av1')
        db.execute('UPDATE users SET avatar=? WHERE id=?', (av, session['user_id']))
        photo = _save_photo('photo', session['user_id'])
        if photo:
            db.execute('UPDATE users SET photo_path=? WHERE id=?', (photo, session['user_id']))
            session['user_photo'] = photo
        db.commit()
    u = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    db.close()
    return render_template('teacher/profile.html', user=u, avatars=AVATAR_COLORS)

# backward compat
@app.route('/teacher/dashboard')
@login_required
@teacher_only
def teacher_dashboard():
    return redirect(url_for('teacher_home'))

# ─── STUDENT ─────────────────────────────────────────────────────────────────

def _student_school_tasks(db, uid, cls_name, cls_id, date_filter=None, sel_date=None):
    """Get school tasks for student — checks both task_classes (new) and class_name (legacy)."""
    params_tc = [uid] if False else []  # placeholder
    if cls_id:
        if date_filter == 'date' and sel_date:
            rows = list(db.execute(
                '''SELECT t.*,u.name teacher_name FROM tasks t
                   JOIN users u ON t.teacher_id=u.id
                   JOIN task_classes tc ON tc.task_id=t.id
                   WHERE tc.class_id=? AND t.due_date=?''', (cls_id, sel_date)))
            if cls_name:
                rows += list(db.execute(
                    'SELECT t.*,u.name teacher_name FROM tasks t JOIN users u ON t.teacher_id=u.id WHERE t.class_name=? AND t.due_date=?',
                    (cls_name, sel_date)))
        else:
            rows = list(db.execute(
                '''SELECT t.*,u.name teacher_name FROM tasks t
                   JOIN users u ON t.teacher_id=u.id
                   JOIN task_classes tc ON tc.task_id=t.id
                   WHERE tc.class_id=?''', (cls_id,)))
            if cls_name:
                rows += list(db.execute(
                    'SELECT t.*,u.name teacher_name FROM tasks t JOIN users u ON t.teacher_id=u.id WHERE t.class_name=?',
                    (cls_name,)))
        # deduplicate
        seen = set(); result = []
        for r in rows:
            if r['id'] not in seen:
                seen.add(r['id']); result.append(r)
        return result
    elif cls_name:
        if date_filter == 'date' and sel_date:
            return list(db.execute(
                'SELECT t.*,u.name teacher_name FROM tasks t JOIN users u ON t.teacher_id=u.id WHERE t.class_name=? AND t.due_date=?',
                (cls_name, sel_date)))
        return list(db.execute(
            'SELECT t.*,u.name teacher_name FROM tasks t JOIN users u ON t.teacher_id=u.id WHERE t.class_name=?',
            (cls_name,)))
    return []

@app.route('/home')
@login_required
def home():
    today = date.today(); ts = today.strftime('%Y-%m-%d')
    uid = session['user_id']
    cls = session.get('user_class', '')
    cls_id = session.get('user_class_id')
    db = get_db()
    personal_today = list(db.execute(
        'SELECT * FROM personal_tasks WHERE user_id=? AND task_date=? AND is_completed=0', (uid, ts)))
    school_today = _student_school_tasks(db, uid, cls, cls_id, 'date', ts)
    sub_ids = {r['task_id'] for r in db.execute('SELECT task_id FROM task_submissions WHERE student_id=?', (uid,))}
    school_today = [{**dict(r), 'submitted': r['id'] in sub_ids} for r in school_today]
    completed = list(db.execute(
        '''SELECT title FROM personal_tasks WHERE user_id=? AND is_completed=1 AND DATE(completed_at)=?
           UNION
           SELECT t.title FROM task_submissions ts JOIN tasks t ON ts.task_id=t.id
           WHERE ts.student_id=? AND DATE(ts.submitted_at)=?''',
        (uid, ts, uid, ts)))
    workload = []
    for i in range(4, -1, -1):
        d = today - timedelta(days=i); ds = d.strftime('%Y-%m-%d')
        pc = db.execute('SELECT COUNT(*) c FROM personal_tasks WHERE user_id=? AND task_date=?', (uid, ds)).fetchone()['c']
        sc = len(_student_school_tasks(db, uid, cls, cls_id, 'date', ds))
        workload.append({'date': f"{d.day:02d}.{d.month:02d}", 'day': RU_DAYS[d.weekday()], 'value': pc + sc})
    db.close()
    return render_template('home.html',
        today_display=f"{today.day} {RU_MONTHS[today.month]}",
        personal_today=personal_today, school_today=school_today,
        completed=completed, workload=json.dumps(workload))

@app.route('/tasks')
@login_required
def tasks():
    uid = session['user_id']
    cls = session.get('user_class', '')
    cls_id = session.get('user_class_id')
    db = get_db()
    personal = list(db.execute(
        'SELECT * FROM personal_tasks WHERE user_id=? ORDER BY is_completed,task_date,task_time', (uid,)))
    school = _student_school_tasks(db, uid, cls, cls_id)
    school.sort(key=lambda r: r['due_date'] or '')
    sub_ids = {r['task_id'] for r in db.execute('SELECT task_id FROM task_submissions WHERE student_id=?', (uid,))}
    school = [{**dict(r), 'submitted': r['id'] in sub_ids} for r in school]
    ai_plans = list(db.execute(
        'SELECT * FROM ai_plans WHERE user_id=? ORDER BY created_at DESC LIMIT 10', (uid,)))
    db.close()
    return render_template('tasks.html', personal=personal, school=school, ai_plans=ai_plans)

@app.route('/task/<int:tid>')
@login_required
def task_detail(tid):
    db = get_db()
    task = db.execute(
        'SELECT t.*,u.name teacher_name FROM tasks t JOIN users u ON t.teacher_id=u.id WHERE t.id=?', (tid,)).fetchone()
    if not task: db.close(); return redirect(url_for('tasks'))
    subs = list(db.execute(
        'SELECT ts.*,u.name student_name,u.class_name,u.avatar,u.photo_path FROM task_submissions ts JOIN users u ON ts.student_id=u.id WHERE ts.task_id=?',
        (tid,)))
    my_sub = db.execute(
        'SELECT * FROM task_submissions WHERE task_id=? AND student_id=?', (tid, session['user_id'])).fetchone()
    feedback = None
    if my_sub:
        feedback = db.execute('SELECT * FROM submission_feedback WHERE submission_id=?', (my_sub['id'],)).fetchone()
    db.close()
    return render_template('task_detail.html', task=task, subs=subs, my_sub=my_sub, feedback=feedback)

@app.route('/task/<int:tid>/submit', methods=['POST'])
@login_required
def submit_task(tid):
    img = None
    if 'image' in request.files:
        f = request.files['image']
        if f and f.filename:
            ext = f.filename.rsplit('.', 1)[-1].lower()
            if ext in {'jpg', 'jpeg', 'png', 'gif', 'webp'}:
                fname = f"{session['user_id']}_{tid}_{int(datetime.now().timestamp())}.{ext}"
                f.save(os.path.join(app.config['UPLOAD_FOLDER'], fname)); img = fname
    db = get_db()
    db.execute('INSERT OR REPLACE INTO task_submissions (task_id,student_id,image_path) VALUES (?,?,?)',
               (tid, session['user_id'], img))
    db.commit(); db.close()
    return redirect(url_for('task_detail', tid=tid))

@app.route('/personal/<int:tid>/toggle', methods=['POST'])
@login_required
def toggle_personal(tid):
    db = get_db()
    t = db.execute('SELECT * FROM personal_tasks WHERE id=? AND user_id=?', (tid, session['user_id'])).fetchone()
    if t:
        nv = 1 - t['is_completed']; ca = datetime.now().isoformat() if nv == 1 else None
        db.execute('UPDATE personal_tasks SET is_completed=?,completed_at=? WHERE id=?', (nv, ca, tid))
        db.commit()
    db.close()
    return redirect(request.referrer or url_for('tasks'))

def _cal_data(uid, cls_or_none, year, month, sel, is_teacher=False, cls_id=None):
    today = date.today()
    if month < 1: month = 12; year -= 1
    if month > 12: month = 1; year += 1
    sel = sel or today.strftime('%Y-%m-%d')
    pY, pM = (year - 1, 12) if month == 1 else (year, month - 1)
    nY, nM = (year + 1, 1) if month == 12 else (year, month + 1)
    db = get_db()
    tasks_sel = list(db.execute('SELECT * FROM personal_tasks WHERE user_id=? AND task_date=?', (uid, sel)))
    school_sel = []
    if not is_teacher:
        school_sel = _student_school_tasks(db, uid, cls_or_none, cls_id, 'date', sel)
        if school_sel:
            sub_ids = {r['task_id'] for r in db.execute('SELECT task_id FROM task_submissions WHERE student_id=?', (uid,))}
            school_sel = [{**dict(r), 'submitted': r['id'] in sub_ids} for r in school_sel]
    ms = f'{year}-{month:02d}'; has = set()
    for r in db.execute('SELECT task_date FROM personal_tasks WHERE user_id=? AND task_date LIKE ?', (uid, f'{ms}-%')):
        has.add(r['task_date'])
    if not is_teacher:
        all_school = _student_school_tasks(db, uid, cls_or_none, cls_id)
        for r in all_school:
            if r['due_date'] and r['due_date'].startswith(ms):
                has.add(r['due_date'])
    db.close()
    cal.setfirstweekday(0)
    return dict(year=year, month=month, month_name=f'{RU_MONTHS_NOM[month]} {year} г.',
                pY=pY, pM=pM, nY=nY, nM=nM, grid=cal.monthcalendar(year, month),
                sel=sel, today=today.strftime('%Y-%m-%d'),
                tasks_sel=tasks_sel, school_sel=school_sel,
                has_tasks=list(has), day_headers=RU_DAYS)

@app.route('/calendar')
@login_required
def calendar_view():
    today = date.today()
    cls_id = session.get('user_class_id')
    d = _cal_data(session['user_id'], session.get('user_class', ''),
                  request.args.get('year', today.year, type=int),
                  request.args.get('month', today.month, type=int),
                  request.args.get('date', today.strftime('%Y-%m-%d')),
                  cls_id=cls_id)
    return render_template('calendar_view.html', **d)

@app.route('/progress')
@login_required
def progress():
    today = date.today(); ts = today.strftime('%Y-%m-%d'); uid = session['user_id']
    db = get_db()
    done_p = list(db.execute('SELECT title FROM personal_tasks WHERE user_id=? AND is_completed=1 AND DATE(completed_at)=?', (uid, ts)))
    done_s = list(db.execute(
        'SELECT t.title FROM task_submissions ts JOIN tasks t ON ts.task_id=t.id WHERE ts.student_id=? AND DATE(ts.submitted_at)=?', (uid, ts)))
    prog = []
    for i in range(4, -1, -1):
        d = today - timedelta(days=i); ds = d.strftime('%Y-%m-%d')
        pc = db.execute('SELECT COUNT(*) c FROM personal_tasks WHERE user_id=? AND is_completed=1 AND DATE(completed_at)=?', (uid, ds)).fetchone()['c']
        sc = db.execute('SELECT COUNT(*) c FROM task_submissions WHERE student_id=? AND DATE(submitted_at)=?', (uid, ds)).fetchone()['c']
        prog.append({'date': f"{d.day:02d}.{d.month:02d}", 'day': RU_DAYS[d.weekday()], 'value': pc + sc})
    db.close()
    return render_template('progress.html', completed=done_p + done_s, prog=json.dumps(prog))

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    db = get_db()
    if request.method == 'POST':
        av = request.form.get('avatar', 'av1')
        db.execute('UPDATE users SET avatar=? WHERE id=?', (av, session['user_id']))
        photo = _save_photo('photo', session['user_id'])
        if photo:
            db.execute('UPDATE users SET photo_path=? WHERE id=?', (photo, session['user_id']))
            session['user_photo'] = photo
        db.commit()
    u = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    parent_inv = db.execute(
        "SELECT token FROM invites WHERE type='parent' AND student_id=? ORDER BY created_at DESC LIMIT 1",
        (session['user_id'],)).fetchone()
    parent_link = f"{request.host_url.rstrip('/')}/join/{parent_inv['token']}" if parent_inv else None
    db.close()
    return render_template('profile.html', user=u, avatars=AVATAR_COLORS, parent_link=parent_link)

@app.route('/add_task', methods=['GET', 'POST'])
@login_required
def add_task():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        if title:
            db = get_db()
            db.execute(
                'INSERT INTO personal_tasks (user_id,title,description,task_date,task_time,reminder_type) VALUES (?,?,?,?,?,?)',
                (session['user_id'], title,
                 request.form.get('description', '').strip(),
                 request.form.get('task_date', '') or None,
                 request.form.get('task_time', '') or None,
                 request.form.get('reminder', 'none')))
            db.commit(); db.close()
        role = session.get('user_role', 'student')
        if role == 'teacher': return redirect(url_for('teacher_home'))
        if role == 'director': return redirect(url_for('director_dashboard'))
        return redirect(url_for('tasks'))
    return render_template('add_task.html')

# ─── PARENT ───────────────────────────────────────────────────────────────────

@app.route('/parent')
@role_required('parent')
def parent_dashboard():
    uid = session['user_id']
    db = get_db()
    students = list(db.execute(
        '''SELECT u.* FROM users u
           JOIN parent_students ps ON ps.student_id=u.id
           WHERE ps.parent_id=?''', (uid,)))
    sel_student_id = request.args.get('student_id', type=int)
    if not sel_student_id and students:
        sel_student_id = students[0]['id']
    student = None; school_tasks = []; personal_tasks = []; prog = []
    if sel_student_id:
        student = db.execute('SELECT * FROM users WHERE id=?', (sel_student_id,)).fetchone()
        if student:
            cls = student['class_name'] or ''
            cls_id = student['class_id']
            school_tasks = _student_school_tasks(db, sel_student_id, cls, cls_id)
            personal_tasks = list(db.execute(
                'SELECT * FROM personal_tasks WHERE user_id=? ORDER BY task_date', (sel_student_id,)))
            today = date.today()
            for i in range(6, -1, -1):
                d = today - timedelta(days=i); ds = d.strftime('%Y-%m-%d')
                pc = db.execute('SELECT COUNT(*) c FROM personal_tasks WHERE user_id=? AND is_completed=1 AND DATE(completed_at)=?', (sel_student_id, ds)).fetchone()['c']
                sc = db.execute('SELECT COUNT(*) c FROM task_submissions WHERE student_id=? AND DATE(submitted_at)=?', (sel_student_id, ds)).fetchone()['c']
                prog.append({'date': f"{d.day:02d}.{d.month:02d}", 'day': RU_DAYS[d.weekday()], 'value': pc + sc})
    db.close()
    return render_template('parent/dashboard.html',
        students=students, student=student, sel_student_id=sel_student_id,
        school_tasks=school_tasks, personal_tasks=personal_tasks,
        prog=json.dumps(prog), avatar_colors=AVATAR_COLORS)

@app.route('/student/parent-invite', methods=['POST'])
@login_required
def student_gen_parent_invite():
    token = secrets.token_urlsafe(8)
    db = get_db()
    db.execute('INSERT INTO invites (token,type,student_id,created_by) VALUES (?,?,?,?)',
               (token, 'parent', session['user_id'], session['user_id']))
    db.commit(); db.close()
    return redirect(url_for('profile'))

# ─── AI ───────────────────────────────────────────────────────────────────────

@app.route('/api/ai/plan', methods=['POST'])
@login_required
def ai_plan():
    uid = session['user_id']
    cls = session.get('user_class', '')
    cls_id = session.get('user_class_id')
    plan = _generate_all_tasks_plan(uid, cls_id, cls)
    db = get_db()
    db.execute('INSERT INTO ai_plans (user_id,task_title,plan_content,related_task_id) VALUES (?,?,?,?)',
               (uid, 'Общий план', plan, None))
    db.commit(); db.close()
    return jsonify({'success': True, 'plan': plan})

def _generate_all_tasks_plan(uid, cls_id, cls_name):
    db = get_db()
    personal = list(db.execute(
        "SELECT title,task_date,description FROM personal_tasks WHERE user_id=? AND is_completed=0 ORDER BY task_date LIMIT 30",
        (uid,)))
    school = _student_school_tasks(db, uid, cls_name, cls_id)
    db.close()

    task_lines = []
    for t in personal:
        line = f"• [Личная] {t['title']}"
        if t['task_date']: line += f" (до {t['task_date']})"
        if t['description']: line += f" — {t['description'][:100]}"
        task_lines.append(line)
    for t in school[:30]:
        line = f"• [Учёба] {t['title']}"
        if t.get('due_date'): line += f" (до {t['due_date']})"
        if t.get('description'): line += f" — {t['description'][:100]}"
        task_lines.append(line)

    if not task_lines:
        return "У вас пока нет активных задач для планирования."

    tasks_str = "\n".join(task_lines)
    today_str = date.today().strftime('%Y-%m-%d')
    key = os.environ.get('ANTHROPIC_API_KEY', '')

    if not key:
        return f"Добавьте ключ Anthropic в переменную окружения ANTHROPIC_API_KEY.\n\nВаши активные задачи:\n{tasks_str}"

    try:
        import anthropic
        prompt = (
            f"Ты личный помощник школьника. Сегодня {today_str}.\n\n"
            f"Все активные задачи ученика:\n{tasks_str}\n\n"
            f"Составь подробный план выполнения ВСЕХ этих задач. "
            f"Расставь приоритеты с учётом дедлайнов. "
            f"Укажи рекомендуемый порядок выполнения и примерное время на каждую задачу. "
            f"Ответ строго на русском языке, структурированный. Максимум 15 пунктов."
        )
        c = anthropic.Anthropic(api_key=key)
        msg = c.messages.create(model="claude-haiku-4-5-20251001", max_tokens=1000,
                                messages=[{"role": "user", "content": prompt}])
        return msg.content[0].text
    except Exception:
        return f"Ошибка при генерации плана. Проверьте API ключ.\n\nВаши задачи:\n{tasks_str}"

# ─── CONTEXT PROCESSOR ───────────────────────────────────────────────────────

@app.context_processor
def inject_globals():
    return dict(AVATAR_COLORS=AVATAR_COLORS)

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5000)
