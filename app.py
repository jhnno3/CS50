import os

from cs50 import SQL
from flask import Flask, flash, redirect, render_template, request, session
from flask_session import Session
from tempfile import mkdtemp
from werkzeug.security import check_password_hash, generate_password_hash

from helpers import apology, login_required, lookup, usd

# Configure application
app = Flask(__name__)

# Custom filter
app.jinja_env.filters["usd"] = usd

# Configure session to use filesystem (instead of signed cookies)
app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

# Configure CS50 Library to use SQLite database
db = SQL("sqlite:///finance.db")

# Make sure API key is set
if not os.environ.get("API_KEY"):
    raise RuntimeError("API_KEY not set")


@app.after_request
def after_request(response):
    """Ensure responses aren't cached"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/charge", methods=["GET", "POST"])
@login_required
def add_cash():
    """Add cash which user inputed"""
    if request.method == "POST":
        add = request.form.get("amount")
        cash = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
        new = float(add) + float(cash[0]["cash"])
        db.execute("UPDATE users SET cash = ? WHERE id = ?", new, session["user_id"])
        return redirect("/")
    else:
        return render_template("charge.html")
    

@app.route("/")
@login_required
def index():
    """Show portfolio of stocks"""

    # Update live stock price and its total = shares * price
    portfolio = db.execute("SELECT * FROM portfolio ORDER BY symbol")
    user = db.execute("SELECT cash FROM users WHERE id =  ?", session["user_id"])

    cash = user[0]["cash"]
    grand_total = cash

    for row in portfolio:

        stock = lookup(row["symbol"])
        total = float(stock["price"]) * float(row["shares"])
        grand_total += total

        db.execute("UPDATE portfolio SET price = ?, total = ? WHERE symbol = ?", float(stock["price"]), total, stock["symbol"])

    portfolio = db.execute("SELECT * FROM portfolio ORDER BY symbol")

    # grand_total = float(cash[0]["cash"]) + float(stock_total)
    return render_template("index.html", portfolio=portfolio, cash=cash, grand_total=grand_total)


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    """Buy shares of stock"""
    if request.method == "POST":

        # Check for blank input
        if not request.form.get("symbol"):
            return apology("Must provide a symbol", 400)
        elif not request.form.get("shares"):
            return apology("Must choose at least one share", 400)

        # Check for fractional, negative, and non-numeric shares
        if "." in request.form.get("shares") or "/" in request.form.get("shares") or "-" in request.form.get("shares"):
            return apology("Share must be an integer", 400)
        try:
            int(request.form.get("shares"))
        except ValueError:
            return apology("Share must be an integer", 400)

        # Check for valid symbol
        symbol = request.form.get("symbol")  # Get symbol of which the user purchased; CASE SENSITIVE

        if not lookup(symbol):
            return apology("Invalid symbol", 400)

        # Check for enough balance
        stock = lookup(symbol)

        cash = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
        cost = stock["price"] * int(request.form.get("shares"))

        if cash[0]["cash"] < cost:  # db.execute() returns list of dict so need to specify [0] to get the result
            return apology("Not enough cash", 400)

        # Purchase share and update user's cash
        cash[0]["cash"] -= float(cost)
        db.execute("UPDATE users SET cash = ? WHERE id = ?", cash[0]["cash"], session["user_id"])

        # Record all purchases into records table in the database`
        db.execute("INSERT INTO records (time, id, type, symbol, name, quantity, price, total) VALUES (CURRENT_TIMESTAMP, ?, 'buy', ?, ?, ?, ?, ?) ",
                   session["user_id"], stock["symbol"], stock["name"], int(request.form.get("shares")), stock["price"], cost)

        # Update 'portfolio' table
        records = db.execute("SELECT * FROM records WHERE id = ? ORDER BY symbol", session["user_id"])
        shares = 0

        for record in records:

            # Get dict of the portoflio of the stock that's bought
            current = db.execute("SELECT * FROM portfolio WHERE symbol = ?", stock["symbol"])

            share = db.execute("SELECT * FROM records WHERE id = ? ORDER BY time DESC",
                               session["user_id"])  # Get record of stock that has been just bought

            # Create row for the stock
            if len(current) == 0:

                total_initialize = float(record["quantity"]) * float(stock["price"])

                db.execute("INSERT INTO portfolio (symbol, name, shares, price, total) VALUES (?, ?, ?, ?, ?)",
                           stock["symbol"], stock["name"], share[0]["quantity"], float(stock["price"]), total_initialize)

                return redirect("/")

            if record["symbol"] == stock["symbol"]:
                shares += int(record["quantity"])

                total = float(shares) * float(stock["price"])

                db.execute("UPDATE portfolio SET shares = ?, price = ?, total = ? WHERE symbol = ?",
                           shares, float(stock["price"]), total, record["symbol"])

        return redirect("/")

    else:
        return render_template("buy.html")


@app.route("/history")
@login_required
def history():
    """Show history of transactions"""
    records = db.execute("SELECT * FROM records WHERE id = ? ORDER BY time", session["user_id"])

    return render_template("history.html", records=records)


@app.route("/login", methods=["GET", "POST"])
def login():
    """Log user in"""

    # Forget any user_id
    session.clear()

    # User reached route via POST (as by submitting a form via POST)
    if request.method == "POST":

        # Ensure username was submitted
        if not request.form.get("username"):
            return apology("must provide username", 403)

        # Ensure password was submitted
        elif not request.form.get("password"):
            return apology("must provide password", 403)

        # Query database for username
        rows = db.execute("SELECT * FROM users WHERE username = ?", request.form.get("username"))

        # Ensure username exists and password is correct
        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], request.form.get("password")):
            return apology("invalid username and/or password", 403)

        # Remember which user has logged in
        session["user_id"] = rows[0]["id"]

        # Redirect user to home page
        return redirect("/")

    # User reached route via GET (as by clicking a link or via redirect)
    else:
        return render_template("login.html")


@app.route("/logout")
def logout():
    """Log user out"""

    # Forget any user_id
    session.clear()

    # Redirect user to login form
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    """Get stock quote."""

    if request.method == "POST":

        # Check for valid symbol
        symbol = request.form.get("symbol")

        if not lookup(symbol):
            return apology("Invalid symbol", 400)

        quote = lookup(symbol)

        return render_template("quoted.html", quote=quote)

    else:
        return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register user"""
    if request.method == ("POST"):

        # Check for blank input
        if not request.form.get("username"):
            return apology("Must provide username", 400)
        elif not request.form.get("password"):
            return apology("Must provide password", 400)
        elif not request.form.get("confirmation"):
            return apology("Enter password confirmation", 400)

        # Check for valid username
        usernames = db.execute("SELECT username FROM users")
        username = request.form.get("username")

        for user_name in usernames:
            if username == user_name["username"]:
                return apology("Username is already taken", 400)

        # Check if password == confirmation
        password = request.form.get("password")
        confirmation = request.form.get("confirmation")

        if password != confirmation:
            return apology("Password does not match", 400)

        # Save username and password in db
        db.execute("INSERT INTO users (username, hash) VALUES(?, ?)", username,
                   generate_password_hash(password, method='pbkdf2:sha256', salt_length=8))

        # Log user in
        user_id = db.execute("SELECT id FROM users WHERE username = ?", username)
        session["user_id"] = user_id[0]["id"]

        # Redirect user to home page if regi.ster was successful
        return redirect("/")
    else:
        return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    """Sell shares of stock"""
    if request.method == "POST":

        # Check for empty input
        symbol = request.form.get("symbol")
        shares = int(request.form.get("shares"))
        share = -shares
        stock = lookup(symbol)
        total = float(stock["price"]) * shares

        if not symbol:
            return apology("Must select a symbol", 400)
        elif not share:
            return apology("Must enter a number", 400)

        # Check for fractional, negative, and non-numeric shares
        if "." in request.form.get("shares") or "/" in request.form.get("shares") or "-" in request.form.get("shares"):
            return apology("Share must be an integer", 400)
        try:
            int(request.form.get("shares"))
        except ValueError:
            return apology("Share must be an integer", 400)

        # Check for correct number of shares
        current_shares = db.execute("SELECT shares FROM portfolio WHERE symbol = ?", symbol)

        if shares > current_shares[0]["shares"]:
            return apology("Invalid number of shares", 400)

        # Record the stock that's been sold
        db.execute("INSERT INTO records (time, id, type, symbol, name, quantity, price, total) VALUES (CURRENT_TIMESTAMP, ?, 'sold', ?, ?, ?, ?, ?)",
                   session["user_id"], symbol, stock["name"], share, float(stock["price"]), total)

        # Update user's cash
        cash = db.execute("SELECT cash FROM users WHERE id = ?", session["user_id"])
        final_cash = cash[0]["cash"] + total
        db.execute("UPDATE users SET cash = ? WHERE id = ?", final_cash, session["user_id"])

        # Update number of shares for the corresponding symbol in 'portfolio'
        shares_initial = db.execute("SELECT shares FROM portfolio WHERE symbol = ?", symbol)
        shares = int(shares_initial[0]["shares"]) - shares
        db.execute("UPDATE portfolio SET shares = ? WHERE symbol = ?", shares, symbol)

        return redirect("/")

    else:
        symbols = db.execute("SELECT DISTINCT symbol FROM portfolio")
        return render_template("sell.html", symbols=symbols)
