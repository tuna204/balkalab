====================================================
  BALKA MEDICAL LABORATORY — FULL SYSTEM
====================================================

FOLDER STRUCTURE:
-----------------
balkalab/
├── app.py
├── balkalab.db              ← auto-created on first run
├── templates/
│   ├── lab.html             ← public website
│   ├── login.html           ← admin login
│   ├── sidebar.html         ← shared sidebar
│   ├── dashboard.html       ← main dashboard
│   ├── register.html        ← register patient + tests
│   ├── request_detail.html  ← view one request
│   ├── enter_results.html   ← lab tech enters results
│   ├── requests.html        ← all requests list
│   ├── patients.html        ← patient records
│   ├── online_bookings.html ← online bookings
│   ├── analytics.html       ← director analytics
│   └── admin.html           ← old admin (optional)
└── static/
    ├── logo.png             ← lab logo
    └── microscope.jpg       ← hero microscope image

INSTALL & RUN:
--------------
  pip install flask
  python app.py
  Open: http://127.0.0.1:5000

LOGIN CREDENTIALS:
------------------
  Director:     director  / director2026   (full access + analytics)
  Manager:      manager   / manager2026    (full access + analytics)
  Receptionist: reception / reception2026  (register patients, bookings)
  Technician:   techlab   / techlab2026    (enter test results)

DAILY WORKFLOW:
---------------
  1. Patient arrives → Receptionist opens /register
  2. Fill patient info + select referral source + select tests
  3. Enter amount paid → Submit → Request created
  4. Technician opens request → /results/<id> → enters results
  5. Director/Manager checks /dashboard for daily stats
  6. /analytics shows 30-day trends, top tests, revenue

ROUTES:
-------
  GET  /                     Public website
  POST /book                 Online booking submission
  GET  /login                Login page
  GET  /dashboard            Main dashboard
  GET  /register             Register new patient
  POST /register             Save patient + request
  GET  /request/<id>         View request detail
  GET  /results/<id>         Enter test results
  POST /results/<id>         Save results
  GET  /requests             All requests (filterable)
  GET  /patients             Patient records
  GET  /online-bookings      Manage online bookings
  GET  /analytics            Director analytics
  POST /payment/<id>         Update payment
  GET  /logout               Logout

⚠️  BEFORE GOING LIVE:
-----------------------
  - Change secret_key in app.py
  - Change all passwords in the init_db() seed section
  - Set debug=False in app.py
  - Update test prices in init_db() to match your real prices
====================================================
