import os
import sqlite3
import pandas as pd
from flask import Flask, render_template, request, redirect, url_for, session, send_file

app = Flask(__name__)
app.secret_key = "support_system_final_2026"

# --- 1. DATABASE SETUP ---
def init_db():
    with sqlite3.connect("database.db") as conn:
        # Added 'role' column to prevent IndexError
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            username TEXT UNIQUE, 
            password TEXT, 
            role TEXT DEFAULT 'user')""")
        
        conn.execute("""CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            title TEXT, 
            description TEXT, 
            priority TEXT DEFAULT 'Low', 
            status TEXT DEFAULT 'Open', 
            user TEXT, 
            assigned_to TEXT DEFAULT 'admin')""")
        
        conn.execute("""CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            ticket_id INTEGER, 
            user TEXT, 
            comment TEXT)""")
        
        # Seed the Experts
        team = [
            ('admin', 'admin123', 'admin'),
            ('network_expert', 'net123', 'network_expert'),
            ('db_team', 'db123', 'db_team')
        ]
        for u, p, r in team:
            try: conn.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (u, p, r))
            except: pass
        conn.commit()

init_db()

# --- 2. YOUR SPECIFIC PRIORITY & ROUTING LOGIC ---
def ai_triage(description):
    d = description.lower()
    
    # Network & Server -> High Priority -> network_expert
    if any(word in d for word in ["network", "wifi", "internet", "router", "server"]):
        return "High", "network_expert"
    
    # Database -> High Priority -> db_team
    if any(word in d for word in ["database", "sql", "db", "query", "storage"]):
        return "High", "db_team"
    
    return "Low", "admin"

# --- 3. ROUTES ---

@app.route("/")
def home():
    return render_template("home.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u, p = request.form.get("username"), request.form.get("password")
        with sqlite3.connect("database.db") as conn:
            conn.row_factory = sqlite3.Row
            user = conn.execute("SELECT * FROM users WHERE username=? AND password=?", (u, p)).fetchone()
            if user:
                # Fixed: Properly accessing data to avoid IndexError
                session["user"] = user["username"]
                session["role"] = user["role"]
                return redirect(url_for("dashboard"))
    return render_template("login.html")

# Fix for "Not Found /register"
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        u, p = request.form.get("username"), request.form.get("password")
        with sqlite3.connect("database.db") as conn:
            try:
                conn.execute("INSERT INTO users (username, password) VALUES (?, ?)", (u, p))
                conn.commit()
                return redirect(url_for("login"))
            except: return "User already exists"
    return render_template("register.html")

@app.route("/dashboard")
def dashboard():
    if "user" not in session: return redirect(url_for("login"))
    u, role = session["user"], session["role"]
    
    with sqlite3.connect("database.db") as conn:
        conn.row_factory = sqlite3.Row
        
        # Get counts for the dashboard cards
        if role == "admin":
            open_count = conn.execute("SELECT COUNT(*) FROM tickets WHERE status='Open'").fetchone()[0]
            closed_count = conn.execute("SELECT COUNT(*) FROM tickets WHERE status='Closed'").fetchone()[0]
            tickets = conn.execute("SELECT * FROM tickets").fetchall()
        else:
            open_count = conn.execute("SELECT COUNT(*) FROM tickets WHERE user=? AND status='Open'", (u,)).fetchone()[0]
            closed_count = conn.execute("SELECT COUNT(*) FROM tickets WHERE user=? AND status='Closed'", (u,)).fetchone()[0]
            tickets = conn.execute("SELECT * FROM tickets WHERE user=? OR assigned_to=?", (u, u)).fetchall()
    
    # Pass open_count and closed_count to the template
    template = "dashboard.html" if role == "user" else "admin_dashboard.html"
    return render_template(template, tickets=tickets, open_count=open_count, closed_count=closed_count)

# Fix for "Method Not Allowed /create_ticket"
@app.route("/create_ticket", methods=["GET", "POST"])
def create_ticket():
    if request.method == "POST":
        t, d = request.form.get("title"), request.form.get("description")
        pri, assigned = ai_triage(d) # Apply specific rules
        with sqlite3.connect("database.db") as conn:
            conn.execute("INSERT INTO tickets (title, description, priority, user, assigned_to) VALUES (?, ?, ?, ?, ?)", 
                         (t, d, pri, session["user"], assigned))
            conn.commit()
        return redirect(url_for("dashboard"))
    return render_template("create_ticket.html")

@app.route("/ticket/<int:ticket_id>")
def ticket_detail(ticket_id):
    with sqlite3.connect("database.db") as conn:
        conn.row_factory = sqlite3.Row
        ticket = conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        comments = conn.execute("SELECT * FROM comments WHERE ticket_id=?", (ticket_id,)).fetchall()
    return render_template("ticket_detail.html", ticket=ticket, comments=comments)

# Fix for "Not Found /add_comment"
@app.route("/add_comment/<int:ticket_id>", methods=["POST"])
def add_comment(ticket_id):
    c = request.form.get("comment")
    with sqlite3.connect("database.db") as conn:
        conn.execute("INSERT INTO comments (ticket_id, user, comment) VALUES (?, ?, ?)", (ticket_id, session["user"], c))
        conn.commit()
    return redirect(url_for('ticket_detail', ticket_id=ticket_id))

# Fix for "Not Found /close_ticket"
@app.route("/close_ticket/<int:ticket_id>")
def close_ticket(ticket_id):
    with sqlite3.connect("database.db") as conn:
        conn.execute("UPDATE tickets SET status='Closed' WHERE id=?", (ticket_id,))
        conn.commit()
    return redirect(url_for("dashboard"))

# Fix for Excel/CSV Download
@app.route("/export_csv")
def export_csv():
    with sqlite3.connect("database.db") as conn:
        df = pd.read_sql_query("SELECT * FROM tickets", conn)
        if not os.path.exists('static'): os.makedirs('static')
        path = "static/report.csv"
        df.to_csv(path, index=False)
    return send_file(path, as_attachment=True)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

if __name__ == "__main__":
    app.run(debug=True)