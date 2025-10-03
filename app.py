from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
from pathlib import Path
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR ,'bank.db')

app = Flask(__name__)
app.secret_key = "any_secret_key_here"

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.before_request
def init_db():
    conn = get_db()
    cur = conn.cursor()

    # users table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            fullname TEXT,
            email TEXT,
            phone TEXT
        )
    """)

    # accounts table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            acc_number TEXT UNIQUE,
            acc_name TEXT,
            acc_type TEXT,
            balance REAL DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # transactions table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            account_id INTEGER,
            type TEXT,
            amount REAL,
            status TEXT,
            from_account TEXT,
            to_account TEXT,
            note TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(account_id) REFERENCES accounts(id),
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # loans table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS loans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            status TEXT DEFAULT 'success',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()

# --- routes ---

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return render_template("index.html")

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]
        f = request.form["fullname"]
        conn = get_db(); cur = conn.cursor()
        try:
            cur.execute("INSERT INTO users (username,password,fullname) VALUES (?,?,?)",
                        (u, generate_password_hash(p), f))
            conn.commit()
            flash("Account created. Please login.")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Username already exists")
        finally:
            conn.close()
    return render_template("register.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE username=?",(u,))
        user = cur.fetchone()
        conn.close()
        if user and check_password_hash(user["password"],p):
            session["user_id"]=user["id"]
            session["username"]=user["username"]
            return redirect(url_for("dashboard"))
        flash("Invalid login")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))
@app.route("/profile", methods=["GET","POST"])
def profile():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE id=?", (session["user_id"],))
    user = cur.fetchone()

    if request.method == "POST":
        fullname = request.form["fullname"]
        email = request.form["email"]
        phone = request.form["phone"]

        cur.execute("UPDATE users SET fullname=?, email=?, phone=? WHERE id=?",
                    (fullname, email, phone, session["user_id"]))
        conn.commit()
        flash("Profile updated successfully!", "success")

    conn.close()
    return render_template("profile.html", user=user)
@app.route("/change_password", methods=["POST"])
def change_password():
    if "user_id" not in session:
        return redirect(url_for("login"))

    old = request.form["old_password"]
    new = request.form["new_password"]

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT password FROM users WHERE id=?", (session["user_id"],))
    user = cur.fetchone()

    if user and check_password_hash(user["password"], old):
        cur.execute("UPDATE users SET password=? WHERE id=?",
                    (generate_password_hash(new), session["user_id"]))
        conn.commit()
        flash("Password changed successfully!", "success")
    else:
        flash("Old password incorrect!", "danger")

    conn.close()
    return redirect(url_for("profile"))


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT * FROM accounts WHERE user_id=?",(session["user_id"],))
    accs=cur.fetchall()
    conn.close()
    return render_template("dashboard.html",accounts=accs)

@app.route("/account/new", methods=["GET","POST"])
def new_account():
    if "user_id" not in session:
        return redirect(url_for("login"))
    
    if request.method == "POST":
        acc_name = request.form["acc_name"]
        acc_number = request.form["acc_number"]
        acc_type = request.form["acc_type"]      # <- NEW: account type
        init = float(request.form.get("initial", 0))

        conn = get_db()
        cur = conn.cursor()
        try:
            # INSERT account with account type
            cur.execute("""
                INSERT INTO accounts (user_id, acc_number, acc_name, acc_type, balance)
                VALUES (?, ?, ?, ?, ?)
            """, (session["user_id"], acc_number, acc_name, acc_type, init))

            acc_id = cur.lastrowid

            # If initial deposit > 0, add transaction
            if init > 0:
                cur.execute("""
                    INSERT INTO transactions (account_id, type, amount, note)
                    VALUES (?, ?, ?, ?)
                """, (acc_id, "deposit", init, "Initial deposit"))

            conn.commit()
            flash("Account created successfully!", "success")
            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:
            flash("Account number already exists!", "danger")

        finally:
            conn.close()

    return render_template("account.html")

@app.route("/account/<int:acc_id>/delete")
def delete_account(acc_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    conn=get_db(); cur=conn.cursor()
    cur.execute("DELETE FROM accounts WHERE id=? AND user_id=?",(acc_id,session["user_id"]))
    conn.commit(); conn.close()
    flash("Account deleted")
    return redirect(url_for("dashboard"))

@app.route("/account/<int:acc_id>/transact", methods=["POST"])
def transact(acc_id):
    action=request.form["action"]
    amount=float(request.form["amount"])
    note=request.form.get("note","")
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT * FROM accounts WHERE id=?",(acc_id,))
    acc=cur.fetchone()
    if not acc: flash("Account not found"); return redirect(url_for("dashboard"))
    if action=="deposit":
        newbal=acc["balance"]+amount
        cur.execute("UPDATE accounts SET balance=? WHERE id=?",(newbal,acc_id))
        cur.execute("INSERT INTO transactions (account_id,type,amount,note) VALUES (?,?,?,?)",
                    (acc_id,"deposit",amount,note))
    elif action=="withdraw":
        if amount>acc["balance"]: flash("Insufficient"); conn.close(); return redirect(url_for("dashboard"))
        newbal=acc["balance"]-amount
        cur.execute("UPDATE accounts SET balance=? WHERE id=?",(newbal,acc_id))
        cur.execute("INSERT INTO transactions (account_id,type,amount,note) VALUES (?,?,?,?)",
                    (acc_id,"withdraw",amount,note))
    conn.commit(); conn.close()
    flash("Transaction success")
    return redirect(url_for("dashboard"))
# Deposit route
@app.route("/account/<int:acc_id>/deposit", methods=["GET", "POST"])
def deposit(acc_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM accounts WHERE id=? AND user_id=?", (acc_id, session["user_id"]))
    acc = cur.fetchone()
    if not acc:
        conn.close()
        flash("Account not found", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        amount = float(request.form.get("amount", 0))
        note = request.form.get("note", "Deposit")
        new_balance = acc["balance"] + amount

        cur.execute("UPDATE accounts SET balance=? WHERE id=?", (new_balance, acc_id))
        cur.execute("""
            INSERT INTO transactions (user_id, account_id, type, amount, status, note, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (session["user_id"], acc_id, "Deposit", amount, "Success", note, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        conn.commit()
        conn.close()
        flash("Deposit successful!", "success")
        return redirect(url_for("dashboard"))

    conn.close()
    return render_template("deposit.html", account=acc)


# Withdraw route
@app.route("/account/<int:acc_id>/withdraw", methods=["GET", "POST"])
def withdraw(acc_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT * FROM accounts WHERE id=? AND user_id=?", (acc_id, session["user_id"]))
    acc = cur.fetchone()
    if not acc:
        conn.close()
        flash("Account not found", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        amount = float(request.form.get("amount", 0))
        note = request.form.get("note", "Withdraw")
        if amount > acc["balance"]:
            flash("Insufficient balance!", "danger")
            conn.close()
            return redirect(url_for("withdraw", acc_id=acc_id))

        new_balance = acc["balance"] - amount
        cur.execute("UPDATE accounts SET balance=? WHERE id=?", (new_balance, acc_id))
        cur.execute("""
            INSERT INTO transactions (user_id, account_id, type, amount, status, note, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (session["user_id"], acc_id, "Withdraw", amount, "Success", note, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        conn.commit()
        conn.close()
        flash("Withdraw successful!", "success")
        return redirect(url_for("dashboard"))

    conn.close()
    return render_template("withdraw.html", account=acc)


@app.route("/transfer", methods=["GET", "POST"])
def transfer():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    cur = conn.cursor()

    if request.method == "POST":
        from_acc = request.form.get("from_account")
        to_acc = request.form.get("to_account")
        amount = float(request.form.get("amount"))

        # Check sender account
        cur.execute("SELECT * FROM accounts WHERE acc_number=? AND user_id=?", (from_acc, session["user_id"]))
        sender = cur.fetchone()
        if not sender:
            flash("Sender account not found!", "danger")
            conn.close()
            return redirect(url_for("transfer"))

        # Check receiver
        cur.execute("SELECT * FROM accounts WHERE acc_number=?", (to_acc,))
        receiver = cur.fetchone()
        if not receiver:
            flash("Receiver account not found!", "danger")
            conn.close()
            return redirect(url_for("transfer"))

        # Check balance
        if float(sender["balance"]) < amount:
            flash("Insufficient balance!", "danger")
            conn.close()
            return redirect(url_for("transfer"))

        # Update balances
        cur.execute("UPDATE accounts SET balance = balance - ? WHERE acc_number=?", (amount, from_acc))
        cur.execute("UPDATE accounts SET balance = balance + ? WHERE acc_number=?", (amount, to_acc))

        # Add transaction record
        note = f"Transfer from {from_acc} to {to_acc}"
        cur.execute("""
            INSERT INTO transactions (user_id, account_id, type, amount, status, from_account, to_account, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (session["user_id"], sender["id"], "Transfer", amount, "Success", from_acc, to_acc, note))

        conn.commit()
        conn.close()
        flash("Transfer successful!", "success")
        return redirect(url_for("transactions"))

    return render_template("transfer.html")

# ---------------- TRANSACTIONS ROUTE ---------------- #


@app.route("/transactions")
def transactions():
    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    cur = conn.cursor()

    # Join accounts to show acc_number + acc_name
    cur.execute("""
        SELECT t.id, t.from_account, t.to_account, t.amount, t.status, 
               t.note, t.timestamp, a.acc_number, a.acc_name
        FROM transactions t
        LEFT JOIN accounts a ON t.account_id = a.id
        WHERE t.user_id = ?
        ORDER BY t.id DESC
    """, (session["user_id"],))
    transactions = cur.fetchall()
    conn.close()

    return render_template("transactions.html", transactions=transactions)


# Loan Route
@app.route("/loan", methods=["GET", "POST"])
def loan():
    if "user_id" not in session:
        flash("Please login first", "danger")
        return redirect(url_for("login"))

    conn = get_db()
    cur = conn.cursor()

    if request.method == "POST":
        try:
            loan_amount = request.form["loan_amount"]
            loan_type = request.form["loan_type"]

            cur.execute("""
                INSERT INTO Loans (user_id, loan_type, amount, status, date)
                VALUES (?, ?, ?, ?, ?)
            """, (session["user_id"], loan_type, loan_amount, "pending", datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            
            conn.commit()
            flash("Loan request submitted successfully!", "success")
        except Exception as e:
            flash(f"Error: {e}", "danger")

    # Fetch Loan History
    cur.execute("SELECT * FROM Loans WHERE user_id = ? ORDER BY id DESC", (session["user_id"],))
    loans = cur.fetchall()
    conn.close()    

    return render_template("loan.html", loans=loans)
@app.route('/settings')
def settings():
    return render_template('settings.html')

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/security")
def security():
    return render_template("security.html")

@app.route("/help")
def help_page():
    return render_template("help.html")


if __name__=="__main__":
    app.run(debug=True,port=5005)
