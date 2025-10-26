from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import random
from datetime import datetime, timedelta
import logging

app = Flask(__name__, template_folder='template')
app.secret_key = 'your-secret-key-12345'  # Unique and secure key
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(hours=1)

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

# MySQL configuration
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'Anshuman05@27',  # Replace with your MySQL password
    'database': 'railway_db'
}

# Helper functions
def get_db_connection():
    try:
        return mysql.connector.connect(**db_config)
    except mysql.connector.Error as e:
        logger.error(f"Database connection error: {e}")
        # Retry with database creation check if database not found
        if "Unknown database" in str(e):
            try:
                conn = mysql.connector.connect(
                    host='localhost',
                    user='root',
                    password='Anshuman05@27'
                )
                cursor = conn.cursor(buffered=True)
                cursor.execute('CREATE DATABASE IF NOT EXISTS railway_db')
                conn.commit()
                cursor.close()
                conn.close()
                return mysql.connector.connect(**db_config)
            except mysql.connector.Error as e2:
                logger.error(f"Database creation error: {e2}")
                raise
        raise

def hash_password(password):
    return generate_password_hash(password)

def check_hashed_password(password, hashed):
    return check_password_hash(hashed, password)

def is_train_running(train_days, date_str):
    try:
        date = datetime.strptime(date_str, '%Y-%m-%d')
        day = date.strftime('%a')
        days_list = train_days.split(',')
        return 'Daily' in days_list or day in [d.strip() for d in days_list]
    except ValueError:
        logger.error(f"Invalid date format: {date_str}")
        return False

def get_availability_status(train_id, seat_type):
    conn = get_db_connection()
    cursor = conn.cursor(buffered=True)
    cursor.execute('SELECT available_seats, rac_seats, waitlist_seats FROM coaches WHERE train_id = %s AND seat_type = %s', (train_id, seat_type))
    result = cursor.fetchone()
    cursor.close()
    conn.close()
    if not result:
        return "Waitlist", 0
    seats, rac_seats, waitlist_seats = result
    if seats > 0:
        return "Available", seats
    elif rac_seats > 0:
        return "RAC", rac_seats
    else:
        return "Waitlist", waitlist_seats

def assign_seat_and_coach(train_id, seat_type, berth_preference):
    conn = get_db_connection()
    cursor = conn.cursor(buffered=True)
    cursor.execute('SELECT id, available_seats, rac_seats, waitlist_seats FROM coaches WHERE train_id = %s AND seat_type = %s', (train_id, seat_type))
    coach = cursor.fetchone()
    if not coach:
        cursor.close()
        conn.close()
        return None, None, berth_preference, "Waitlist", random.randint(1, 50)

    coach_id, seats, rac_seats, waitlist_seats = coach
    if seats > 0:
        cursor.execute('UPDATE coaches SET available_seats = available_seats - 1 WHERE id = %s', (coach_id,))
        status = "Confirmed"
        coach_num = random.choice(['S1', 'S2', 'A1', 'A2', 'B1'])
        seat_num = random.randint(1, seats)
        berth_types = ['Lower', 'Upper', 'Middle', 'Side Lower', 'Side Upper']
        berth = berth_preference if berth_preference != 'No Preference' else random.choice(berth_types)
        waitlist_num = None
    elif rac_seats > 0:
        cursor.execute('UPDATE coaches SET rac_seats = rac_seats - 1 WHERE id = %s', (coach_id,))
        status = "RAC"
        coach_num = random.choice(['S1', 'S2', 'A1', 'A2', 'B1'])
        seat_num = random.randint(1, rac_seats)
        berth_types = ['Side Lower', 'Side Upper']
        berth = berth_preference if berth_preference != 'No Preference' else random.choice(berth_types)
        waitlist_num = None
    else:
        cursor.execute('UPDATE coaches SET waitlist_seats = waitlist_seats - 1 WHERE id = %s', (coach_id,))
        status = "Waitlist"
        coach_num = None
        seat_num = None
        berth = berth_preference if berth_preference else 'No Preference'
        waitlist_num = waitlist_seats
    conn.commit()
    cursor.close()
    conn.close()
    return coach_num, seat_num, berth, status, waitlist_num

def generate_pnr():
    return ''.join(random.choices('0123456789', k=10))

def validate_user(username):
    if not username:
        return False
    conn = get_db_connection()
    cursor = conn.cursor(buffered=True)
    cursor.execute('SELECT username FROM users WHERE username = %s', (username,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()
    return user is not None

# Routes
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True)
        cursor.execute('SELECT password_hash FROM users WHERE username = %s', (username,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        if user and check_hashed_password(password, user[0]):
            session['username'] = username
            logger.info(f"User {username} logged in successfully")
            flash('Login successful!', 'success')
            next_url = request.args.get('next') or url_for('home')
            return redirect(next_url)
        else:
            logger.warning(f"Failed login attempt for username: {username}")
            flash('Invalid username or password', 'error')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        email = request.form['email']
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True)
        cursor.execute('SELECT username FROM users WHERE username = %s', (username,))
        if cursor.fetchone():
            flash('Username already exists', 'error')
        else:
            hashed_pw = hash_password(password)
            try:
                cursor.execute('INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)', (username, email, hashed_pw))
                conn.commit()
                logger.info(f"User {username} registered successfully")
                flash('Registration successful! Please log in.', 'success')
                return redirect(url_for('login'))
            except mysql.connector.Error as e:
                logger.error(f"Registration error for {username}: {e}")
                # Retry once if initial insert fails due to connection issue
                try:
                    conn.close()
                    conn = get_db_connection()
                    cursor = conn.cursor(buffered=True)
                    cursor.execute('INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s)', (username, email, hashed_pw))
                    conn.commit()
                    logger.info(f"User {username} registered successfully after retry")
                    flash('Registration successful! Please log in.', 'success')
                    return redirect(url_for('login'))
                except mysql.connector.Error as e2:
                    logger.error(f"Registration retry failed for {username}: {e2}")
                    flash('Registration failed due to database error', 'error')
        cursor.close()
        conn.close()
    return render_template('register.html')

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email']
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True)
        cursor.execute('SELECT username FROM users WHERE email = %s', (email,))
        if cursor.fetchone():
            logger.info(f"Password reset requested for email: {email}")
            flash('Password reset link sent to your email (simulated).', 'success')
            cursor.close()
            conn.close()
            return redirect(url_for('login'))
        flash('Email not found', 'error')
        cursor.close()
        conn.close()
    return render_template('forgot_password.html')

@app.route('/logout')
def logout():
    username = session.get('username')
    session.pop('username', None)
    logger.info(f"User {username} logged out")
    flash('Logged out successfully', 'success')
    return redirect(url_for('home'))

@app.route('/dashboard')
def dashboard():
    if 'username' not in session or not validate_user(session['username']):
        logger.warning(f"Invalid or missing session for dashboard access: {session.get('username')}")
        flash('Please log in to view dashboard', 'error')
        return redirect(url_for('login'))
    conn = get_db_connection()
    cursor = conn.cursor(buffered=True, dictionary=True)
    cursor.execute('''
        SELECT b.*, t.name, t.from_station, t.to_station 
        FROM bookings b 
        JOIN trains t ON b.train_id = t.id 
        WHERE b.username = %s
        ORDER BY b.travel_date DESC
    ''', (session['username'],))
    bookings = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('dashboard.html', bookings=bookings)

@app.route('/pnr_enquiry', methods=['GET', 'POST'])
def pnr_enquiry():
    booking = None
    if request.method == 'POST':
        pnr = request.form['pnr']
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True, dictionary=True)
        cursor.execute('''
            SELECT b.*, t.name, t.from_station, t.to_station 
            FROM bookings b 
            JOIN trains t ON b.train_id = t.id 
            WHERE b.pnr = %s
        ''', (pnr,))
        booking = cursor.fetchone()
        cursor.close()
        conn.close()
        if not booking:
            logger.warning(f"Invalid PNR enquiry: {pnr}")
            flash('Invalid PNR number', 'error')
    return render_template('pnr_enquiry.html', booking=booking)

@app.route('/', methods=['GET', 'POST'])
def home():
    search_results = None
    alternative_trains = None
    from_station = to_station = travel_date = seat_type = quota = None
    
    if request.method == 'POST':
        from_station = request.form['from_station'].strip().lower()
        to_station = request.form['to_station'].strip().lower()
        travel_date = request.form['travel_date']
        seat_type = request.form.get('seat_type', 'Any')
        quota = request.form.get('quota', 'General')
        
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True, dictionary=True)
        cursor.execute('SELECT * FROM trains')
        trains_list = cursor.fetchall()
        search_results = []
        for train in trains_list:
            if (from_station in train['from_station'].lower() and to_station in train['to_station'].lower() and is_train_running(train['days'], travel_date)):
                status, seats = get_availability_status(train['id'], seat_type if seat_type != 'Any' else 'Sleeper')
                search_results.append({
                    'train': train,
                    'status': status,
                    'seats': seats
                })
        
        if not search_results:
            alternative_trains = []
            for train in trains_list:
                if from_station in train['from_station'].lower() and to_station in train['to_station'].lower():
                    try:
                        selected_date = datetime.strptime(travel_date, '%Y-%m-%d')
                        alt_dates = []
                        for i in range(1, 8):
                            check_date = selected_date + timedelta(days=i)
                            if is_train_running(train['days'], check_date.strftime('%Y-%m-%d')):
                                alt_dates.append(check_date.strftime('%Y-%m-%d'))
                        if alt_dates:
                            status, seats = get_availability_status(train['id'], seat_type if seat_type != 'Any' else 'Sleeper')
                            alternative_trains.append({
                                'train': train,
                                'alt_dates': alt_dates[:3],
                                'status': status,
                                'seats': seats
                            })
                    except ValueError:
                        continue
        cursor.close()
        conn.close()

    return render_template('home.html', 
                           trains=search_results, 
                           alternative_trains=alternative_trains,
                           from_station=from_station,
                           to_station=to_station,
                           travel_date=travel_date,
                           seat_type=seat_type,
                           quota=quota)

@app.route('/book/<int:train_id>', methods=['GET', 'POST'])
def book(train_id):
    if 'username' not in session or not validate_user(session['username']):
        logger.warning(f"Invalid or missing session for booking: {session.get('username')}")
        flash('Please log in to book a ticket', 'error')
        return redirect(url_for('login', next=request.url))
    
    conn = get_db_connection()
    cursor = conn.cursor(buffered=True, dictionary=True)
    cursor.execute('SELECT * FROM trains WHERE id = %s', (train_id,))
    train = cursor.fetchone()
    cursor.close()
    conn.close()
    if not train:
        logger.error(f"Train not found: {train_id}")
        return "Train not found", 404

    seat_type = request.args.get('seat_type', 'Sleeper')
    quota = request.args.get('quota', 'General')
    travel_date = request.args.get('travel_date', datetime.now().strftime('%Y-%m-%d'))

    if request.method == 'POST':
        passenger_name = request.form['name']
        age = int(request.form['age'])
        seat_type = request.form['seat']
        quota = request.form['quota']
        berth_preference = request.form.get('berth_preference', 'No Preference')
        
        logger.info(f"Booking attempt by {session['username']} for train {train_id}, seat_type: {seat_type}, quota: {quota}, berth: {berth_preference}")
        
        coach_num, seat_num, berth, status, waitlist_num = assign_seat_and_coach(train_id, seat_type, berth_preference)
        if status == "Waitlist" and not waitlist_num:
            logger.warning(f"No seats available for train {train_id}, seat_type: {seat_type}")
            flash('No seats available', 'error')
            return redirect(url_for('home'))
        
        pnr = generate_pnr()
        conn = get_db_connection()
        cursor = conn.cursor(buffered=True)
        try:
            cursor.execute('''
                INSERT INTO bookings (username, train_id, passenger_name, age, seat_type, quota, berth_preference, coach, seat_number, waitlist_number, status, pnr, travel_date)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ''', (session['username'], train_id, passenger_name, age, seat_type, quota, berth, coach_num, seat_num, waitlist_num, status, pnr, travel_date))
            conn.commit()
            logger.info(f"Booking successful: PNR {pnr}, Status: {status}")
        except mysql.connector.Error as e:
            logger.error(f"Booking error for PNR {pnr}: {e}")
            flash('Booking failed due to database error', 'error')
            cursor.close()
            conn.close()
            return redirect(url_for('home'))
        cursor.close()
        conn.close()
        
        return redirect(url_for('pay', 
                                train_id=train_id, 
                                name=passenger_name, 
                                seat=seat_type, 
                                age=age,
                                quota=quota,
                                berth_preference=berth,
                                coach=coach_num,
                                seat_num=seat_num,
                                waitlist_num=waitlist_num,
                                status=status,
                                pnr=pnr,
                                travel_date=travel_date))

    return render_template('booking.html', 
                           train=train, 
                           seat_type=seat_type, 
                           quota=quota, 
                           travel_date=travel_date)

@app.route('/pay', methods=['GET', 'POST'])
def pay():
    if 'username' not in session or not validate_user(session['username']):
        logger.warning(f"Invalid or missing session for payment: {session.get('username')}")
        flash('Please log in to proceed with payment', 'error')
        return redirect(url_for('login', next=request.url))
    
    train_id = int(request.values.get('train_id'))
    name = request.values.get('name')
    seat = request.values.get('seat')
    quota = request.values.get('quota', 'General')
    berth_preference = request.values.get('berth_preference', 'No Preference')
    coach = request.values.get('coach', '')
    seat_num = request.values.get('seat_num', 0)
    waitlist_num = request.values.get('waitlist_num')
    status = request.values.get('status', 'Confirmed')
    pnr = request.values.get('pnr', '')
    travel_date = request.values.get('travel_date', '')

    conn = get_db_connection()
    cursor = conn.cursor(buffered=True, dictionary=True)
    cursor.execute('SELECT * FROM trains WHERE id = %s', (train_id,))
    train = cursor.fetchone()
    cursor.close()
    conn.close()

    if seat == "First Class":
        base_fare = 3500
    elif seat == "AC 2 Tier":
        base_fare = 2500
    elif seat == "AC 3 Tier":
        base_fare = 2000
    else:
        base_fare = 1500
    surcharge = 750 if quota == 'Tatkal' else 0 
    gst = 100
    txn_fee = 50
    amount = base_fare + surcharge + gst + txn_fee 

    if request.method == 'POST':
        payment_success = random.random() < 0.90
        if payment_success:
            logger.info(f"Payment successful for PNR {pnr}")
            flash('Payment successful! Booking confirmed.', 'success')
            return redirect(url_for('confirmation', 
                                    train_id=train_id, 
                                    name=name, 
                                    seat=seat, 
                                    quota=quota, 
                                    coach=coach, 
                                    seat_num=seat_num,
                                    waitlist_num=waitlist_num,
                                    status=status,
                                    pnr=pnr, 
                                    travel_date=travel_date))
        else:
            conn = get_db_connection()
            cursor = conn.cursor(buffered=True)
            cursor.execute('SELECT status, seat_type, train_id FROM bookings WHERE pnr = %s', (pnr,))
            booking = cursor.fetchone()
            if booking:
                b_status, b_seat_type, b_train_id = booking
                if b_status == "Confirmed":
                    cursor.execute('UPDATE coaches SET available_seats = available_seats + 1 WHERE train_id = %s AND seat_type = %s', (b_train_id, b_seat_type))
                elif b_status == "RAC":
                    cursor.execute('UPDATE coaches SET rac_seats = rac_seats + 1 WHERE train_id = %s AND seat_type = %s', (b_train_id, b_seat_type))
                else:
                    cursor.execute('UPDATE coaches SET waitlist_seats = waitlist_seats + 1 WHERE train_id = %s AND seat_type = %s', (b_train_id, b_seat_type))
                cursor.execute('DELETE FROM bookings WHERE pnr = %s', (pnr,))
                conn.commit()
            cursor.close()
            conn.close()
            logger.warning(f"Payment failed for PNR {pnr}, booking cancelled")
            flash('Payment failed. Booking cancelled.', 'error')
            return redirect(url_for('confirmation', train_id=train_id, name=name, seat=seat, status='failure'))

    return render_template('payment.html', 
                           train=train, 
                           name=name, 
                           seat=seat, 
                           amount=amount,
                           quota=quota, 
                           berth_preference=berth_preference)

@app.route('/confirmation')
def confirmation():
    train_id = int(request.args.get('train_id', 1))
    name = request.args.get('name')
    seat = request.args.get('seat')
    quota = request.args.get('quota')
    coach = request.args.get('coach', '')
    seat_num = request.args.get('seat_num', 0)
    waitlist_num = request.args.get('waitlist_num')
    status = request.args.get('status', 'Confirmed')
    pnr = request.args.get('pnr', generate_pnr())
    travel_date = request.args.get('travel_date', '')

    conn = get_db_connection()
    cursor = conn.cursor(buffered=True, dictionary=True)
    cursor.execute('SELECT * FROM trains WHERE id = %s', (train_id,))
    train = cursor.fetchone()
    cursor.close()
    conn.close()
    
    return render_template('confirmation.html', 
                           name=name, 
                           seat=seat, 
                           train=train, 
                           status=status,
                           quota=quota,
                           pnr=pnr,        
                           coach=coach,    
                           seat_num=seat_num,
                           waitlist_num=waitlist_num,
                           travel_date=travel_date)

if __name__ == '__main__':
    app.run(debug=True)
