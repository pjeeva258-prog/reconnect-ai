import os, re, secrets
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from database import get_db, init_db
from matching import rank_items, suggest_category, likely_duplicates

BASE = Path(__file__).resolve().parent
UPLOAD_DIR = BASE / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
for folder in (BASE / "database", UPLOAD_DIR, BASE / "static" / "css", BASE / "static" / "js"):
    folder.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("RECONNECT_SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
CATEGORIES = ["Books", "Electronics", "Furniture", "Clothing", "Bags", "Household", "Toys", "Other"]

@app.before_request
def prepare():
    init_db()
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)

@app.context_processor
def common():
    return {"current_user": current_user(), "csrf_token": session.get("csrf", "")}

def current_user():
    uid = session.get("user_id")
    if not uid: return None
    with get_db() as db:
        row = db.execute("SELECT id,name,email,role FROM users WHERE id=?", (uid,)).fetchone()
        return dict(row) if row else None

@app.before_request
def csrf_protect():
    if request.method == "POST":
        token = request.form.get("_csrf", "")
        if not token or not secrets.compare_digest(token, session.get("csrf", "")):
            abort(400, "Invalid form token. Refresh the page and try again.")

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

def role_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            user = current_user()
            if user["role"] not in roles: abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return deco

def allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def save_image(file):
    if not file or not file.filename: return None
    if not allowed_image(file.filename): raise ValueError("Image must be PNG, JPG, JPEG or WEBP.")
    ext = file.filename.rsplit(".", 1)[1].lower()
    name = secrets.token_hex(16) + "." + ext
    file.save(UPLOAD_DIR / name)
    return name

def item_dict(row): return dict(row)

@app.get("/")
def index():
    with get_db() as db:
        featured = db.execute("""SELECT i.*,u.name donor_name FROM items i JOIN users u ON u.id=i.user_id
          WHERE i.status='available' ORDER BY i.created_at DESC LIMIT 6""").fetchall()
        stats = {
          "items": db.execute("SELECT COUNT(*) FROM items WHERE status IN ('available','reserved','reused')").fetchone()[0],
          "reused": db.execute("SELECT COUNT(*) FROM items WHERE status='reused'").fetchone()[0],
          "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
          "requests": db.execute("SELECT COUNT(*) FROM requests WHERE status IN ('approved','completed')").fetchone()[0]
        }
    return render_template("index.html", featured=featured, stats=stats)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name, email = request.form.get("name","").strip(), request.form.get("email","").strip().lower()
        password, role = request.form.get("password",""), request.form.get("role","receiver")
        if len(name) < 2 or len(name) > 70 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid name and email address.", "danger")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
        elif role not in ("donor","receiver"):
            flash("Choose a valid account type.", "danger")
        else:
            try:
                with get_db() as db:
                    db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                               (name,email,generate_password_hash(password),"donor" if role=="donor" else "receiver"))
                flash("Account created. Please log in.", "success")
                return redirect(url_for("login"))
            except Exception:
                flash("That email may already be registered.", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        email, password = request.form.get("email","").strip().lower(), request.form.get("password","")
        with get_db() as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["csrf"] = secrets.token_urlsafe(24)
            flash("Welcome back.", "success")
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.", "danger")
    return render_template("login.html")

@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))

@app.get("/dashboard")
@login_required
def dashboard():
    user = current_user()
    with get_db() as db:
        if user["role"] == "admin": return redirect(url_for("admin"))
        if user["role"] == "donor":
            items = db.execute("SELECT * FROM items WHERE user_id=? ORDER BY id DESC",(user["id"],)).fetchall()
            requests = db.execute("""SELECT r.*,i.title,u.name requester_name FROM requests r
              JOIN items i ON i.id=r.item_id JOIN users u ON u.id=r.requester_id
              WHERE i.user_id=? ORDER BY r.id DESC""",(user["id"],)).fetchall()
        else:
            items = db.execute("""SELECT r.*,i.title,i.image,i.location,i.status item_status FROM requests r
              JOIN items i ON i.id=r.item_id WHERE r.requester_id=? ORDER BY r.id DESC""",(user["id"],)).fetchall()
            requests = []
    return render_template("dashboard.html", items=items, requests=requests)

@app.route("/donate", methods=["GET","POST"])
@role_required("donor")
def donate():
    if request.method == "POST":
        title, desc = request.form.get("title","").strip(), request.form.get("description","").strip()
        category, condition = request.form.get("category","Other"), request.form.get("condition","Good")
        location = request.form.get("location","").strip()
        if not (3 <= len(title) <= 100 and 10 <= len(desc) <= 1200 and 2 <= len(location) <= 100):
            flash("Check title (3–100), description (10–1200) and approximate location.", "danger")
        elif category not in CATEGORIES or condition not in ("Like new","Good","Used - good","Needs repair"):
            flash("Select valid category and condition.", "danger")
        else:
            with get_db() as db:
                existing = db.execute("SELECT * FROM items WHERE status='available'").fetchall()
                dups = likely_duplicates(title, desc, [dict(x) for x in existing])
                if dups and request.form.get("confirm_duplicate") != "yes":
                    flash("Potentially similar listing found. Review the items below; tick the confirmation box if yours is different.", "warning")
                    return render_template("donate.html", categories=CATEGORIES, duplicates=[(d,s) for d,s in dups[:3]], form=request.form)
                try: image = save_image(request.files.get("image"))
                except ValueError as e:
                    flash(str(e),"danger"); return render_template("donate.html",categories=CATEGORIES,duplicates=[],form=request.form)
                db.execute("""INSERT INTO items(user_id,title,description,category,condition,location,image)
                              VALUES(?,?,?,?,?,?,?)""",
                           (current_user()["id"],title,desc,category,condition,location,image))
            flash("Your item is now listed.", "success")
            return redirect(url_for("dashboard"))
    return render_template("donate.html", categories=CATEGORIES, duplicates=[], form={})

@app.route("/item/<int:item_id>")
def item_details(item_id):
    with get_db() as db:
        item = db.execute("""SELECT i.*,u.name donor_name FROM items i JOIN users u ON u.id=i.user_id
                             WHERE i.id=? AND i.status!='removed'""",(item_id,)).fetchone()
    if not item: abort(404)
    return render_template("item_details.html", item=item)

@app.route("/item/<int:item_id>/edit", methods=["GET","POST"])
@role_required("donor")
def edit_item(item_id):
    with get_db() as db:
        item = db.execute("SELECT * FROM items WHERE id=? AND user_id=?",(item_id,current_user()["id"])).fetchone()
        if not item: abort(404)
        if request.method == "POST":
            title, desc, location = request.form.get("title","").strip(), request.form.get("description","").strip(), request.form.get("location","").strip()
            category, condition = request.form.get("category","Other"), request.form.get("condition","Good")
            if not title or not desc or not location or category not in CATEGORIES:
                flash("Complete all required fields with valid values.","danger")
            else:
                db.execute("""UPDATE items SET title=?,description=?,category=?,condition=?,location=? WHERE id=?""",
                           (title,desc,category,condition,location,item_id))
                flash("Listing updated.","success"); return redirect(url_for("dashboard"))
    return render_template("donate.html",categories=CATEGORIES,duplicates=[],form=dict(item),editing=True)

@app.post("/item/<int:item_id>/delete")
@role_required("donor")
def delete_item(item_id):
    with get_db() as db:
        db.execute("UPDATE items SET status='removed' WHERE id=? AND user_id=?",(item_id,current_user()["id"]))
    flash("Listing removed.","success"); return redirect(url_for("dashboard"))

@app.get("/explore")
def explore():
    category, location, q = request.args.get("category",""), request.args.get("location","").strip(), request.args.get("q","").strip()
    sql = """SELECT i.*,u.name donor_name FROM items i JOIN users u ON u.id=i.user_id
             WHERE i.status='available'"""
    args=[]
    if category in CATEGORIES: sql += " AND i.category=?"; args.append(category)
    if location: sql += " AND lower(i.location) LIKE ?"; args.append("%"+location.lower()+"%")
    if q: sql += " AND (lower(i.title) LIKE ? OR lower(i.description) LIKE ?)"; args.extend(["%"+q.lower()+"%"]*2)
    sql += " ORDER BY i.created_at DESC"
    with get_db() as db: items=db.execute(sql,args).fetchall()
    return render_template("explore.html",items=items,categories=CATEGORIES,category=category,location=location,q=q)

@app.route("/request/<int:item_id>", methods=["POST"])
@role_required("receiver")
def request_item(item_id):
    message=request.form.get("message","").strip()[:500]
    with get_db() as db:
        item=db.execute("SELECT * FROM items WHERE id=? AND status='available'",(item_id,)).fetchone()
        if not item: flash("This item is no longer available.","warning")
        elif item["user_id"]==current_user()["id"]: flash("You cannot request your own listing.","warning")
        else:
            try:
                db.execute("INSERT INTO requests(item_id,requester_id,message) VALUES(?,?,?)",
                           (item_id,current_user()["id"],message))
                flash("Request sent to the donor.","success")
            except Exception: flash("You have already requested this item.","warning")
    return redirect(url_for("item_details",item_id=item_id))

@app.post("/request/<int:req_id>/<action>")
@role_required("donor")
def update_request(req_id, action):
    if action not in ("approve","reject"): abort(404)
    new_status="approved" if action=="approve" else "rejected"
    with get_db() as db:
        row=db.execute("""SELECT r.id,r.item_id,i.user_id FROM requests r JOIN items i ON i.id=r.item_id
                          WHERE r.id=?""",(req_id,)).fetchone()
        if not row or row["user_id"]!=current_user()["id"]: abort(403)
        if action=="approve":
            db.execute("UPDATE requests SET status='rejected' WHERE item_id=? AND id!=? AND status='pending'",(row["item_id"],req_id))
            db.execute("UPDATE items SET status='reserved' WHERE id=?",(row["item_id"],))
        db.execute("UPDATE requests SET status=? WHERE id=?",(new_status,req_id))
    flash("Request "+new_status+".","success"); return redirect(url_for("dashboard"))

@app.post("/request/<int:req_id>/complete")
@role_required("donor")
def complete_request(req_id):
    with get_db() as db:
        row=db.execute("""SELECT r.item_id,i.user_id FROM requests r JOIN items i ON i.id=r.item_id
                          WHERE r.id=? AND r.status='approved'""",(req_id,)).fetchone()
        if not row or row["user_id"]!=current_user()["id"]: abort(403)
        db.execute("UPDATE requests SET status='completed' WHERE id=?",(req_id,))
        db.execute("UPDATE items SET status='reused' WHERE id=?",(row["item_id"],))
    flash("Reuse marked as completed. Impact statistics updated.","success"); return redirect(url_for("dashboard"))

@app.route("/matches",methods=["GET","POST"])
@role_required("receiver")
def matches():
    query=request.values.get("q","").strip()
    with get_db() as db:
        items=[dict(x) for x in db.execute("""SELECT i.*,u.name donor_name FROM items i JOIN users u ON u.id=i.user_id
                                              WHERE i.status='available'""").fetchall()]
    ranked=rank_items(query,items) if query else []
    return render_template("matches.html",query=query,ranked=ranked)

@app.post("/report/<int:item_id>")
@login_required
def report_item(item_id):
    reason=request.form.get("reason","").strip()
    if len(reason)<5: flash("Please provide a short, clear reason (at least 5 characters).","danger")
    else:
        with get_db() as db:
            exists=db.execute("SELECT id FROM items WHERE id=? AND status!='removed'",(item_id,)).fetchone()
            if not exists: abort(404)
            db.execute("INSERT INTO reports(item_id,reporter_id,reason) VALUES(?,?,?)",(item_id,current_user()["id"],reason[:500]))
        flash("Report submitted for admin review.","success")
    return redirect(url_for("item_details",item_id=item_id))

@app.get("/admin")
@role_required("admin")
def admin():
    with get_db() as db:
        users=db.execute("SELECT id,name,email,role,created_at FROM users ORDER BY id DESC").fetchall()
        items=db.execute("""SELECT i.*,u.name donor_name FROM items i JOIN users u ON u.id=i.user_id
                            ORDER BY i.id DESC""").fetchall()
        requests=db.execute("""SELECT r.*,i.title,u.name requester_name FROM requests r JOIN items i ON i.id=r.item_id
                               JOIN users u ON u.id=r.requester_id ORDER BY r.id DESC""").fetchall()
        reports=db.execute("""SELECT rp.*,i.title,u.name reporter_name FROM reports rp JOIN items i ON i.id=rp.item_id
                              JOIN users u ON u.id=rp.reporter_id WHERE rp.status='open' ORDER BY rp.id DESC""").fetchall()
        stats={"users":len(users),"items":len(items),"requests":len(requests),
               "reused":db.execute("SELECT COUNT(*) FROM items WHERE status='reused'").fetchone()[0]}
    return render_template("admin.html",users=users,items=items,requests=requests,reports=reports,stats=stats)

@app.post("/admin/item/<int:item_id>/remove")
@role_required("admin")
def admin_remove(item_id):
    with get_db() as db: db.execute("UPDATE items SET status='removed' WHERE id=?",(item_id,))
    flash("Listing removed by admin.","success"); return redirect(url_for("admin"))

@app.post("/admin/report/<int:report_id>/close")
@role_required("admin")
def close_report(report_id):
    with get_db() as db: db.execute("UPDATE reports SET status='closed' WHERE id=?",(report_id,))
    flash("Report closed.","success"); return redirect(url_for("admin"))

@app.get("/impact")
def impact():
    with get_db() as db:
        stats={"items":db.execute("SELECT COUNT(*) FROM items WHERE status!='removed'").fetchone()[0],
               "reused":db.execute("SELECT COUNT(*) FROM items WHERE status='reused'").fetchone()[0],
               "users":db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
               "requests":db.execute("SELECT COUNT(*) FROM requests WHERE status IN ('approved','completed')").fetchone()[0]}
    return render_template("impact.html",stats=stats)

@app.errorhandler(400)
def bad_request(e): return render_template("error.html",code=400,message="The request could not be processed. Refresh and try again."),400
@app.errorhandler(403)
def forbidden(e): return render_template("error.html",code=403,message="You do not have permission to access this page."),403
@app.errorhandler(404)
def not_found(e): return render_template("error.html",code=404,message="The page or listing could not be found."),404
@app.errorhandler(413)
def too_large(e): return render_template("error.html",code=413,message="Image upload is too large. Maximum size is 5 MB."),413

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
