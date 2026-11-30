# DehadiQ (Flask / Python version)

## Run
    pip install -r requirements.txt
    python app.py

Open http://127.0.0.1:5000 . The SQLite database (instance/dehadiq.db) is created automatically.
To reset all data, delete the instance folder.

## CNIC and phone authentication
- CNIC: 13 digits (35202-1234567-1), valid region digit, not a fake pattern, one account per CNIC.
  Real identity checking against NADRA needs official NADRA/Verisys access, which a student project cannot have.
- Phone: Pakistani mobile (0300-1234567, +92 300 1234567 ...), unique, verified by a 6-digit SMS code
  (valid 5 minutes, 5 attempts, resend after 30 seconds). Login is blocked until the phone is verified.
- No SMS gateway is connected, so the code is printed in the terminal and shown on screen (demo mode).
  For real SMS: call your provider's API inside send_sms() in app.py and run with DEV_SHOW_OTP=0.
- Login works with email or phone number.

## Files
app.py (routes, logic) | validators.py (CNIC/phone checks) | db.py + schema.sql (database) | templates/ | static/

## Deploy on Vercel
1. Push this folder to GitHub, then import it at vercel.com/new (Flask is detected automatically).
2. Add environment variables: SECRET_KEY (any long random text) and DEV_SHOW_OTP=1 (demo mode).
3. Deploy. Static files are served from public/static.
Note: on Vercel the SQLite database lives in /tmp, so data is temporary (fine for a demo).
For permanent data use a hosted database such as Neon or Supabase Postgres.
