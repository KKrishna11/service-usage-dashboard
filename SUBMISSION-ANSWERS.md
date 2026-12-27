# SafeAI take-home: the four submission answers

Paste these into the dashboard form once the repository is public.

**Repository link**
https://github.com/KKrishna11/service-usage-dashboard

**What did you build?**
A Flask API plus one page over the thirty-day export: three numbers across the top (latest-day error rate, window error rate, spend), a callout naming the service whose error rate rose most in the last three days, a daily error-rate chart, a service filter, a 7/14/30 day window, search, and a table of all eight services. It runs with `python3 app.py` after `pip install -r requirements.txt`. I finished the core and both stretches; nothing was left half-built.

**How did you use the coding agent?**
I used it to draft the first pass of the loader and the page, then changed most of the data handling by hand: the agent's first version summed duplicate (date, service) rows, which double-counted 588,035 phantom requests on 2026-10-19, so I replaced it with quarantine-by-volume and a test that pins the total. I also threw away its chart colouring, which coloured bars by rank, and made the thresholds absolute so the page says the same thing whatever window you pick.

**What would you change with more time?**
Put the data in SQLite behind the same API so a new day's file does not need a restart, and add per-service alert thresholds, because a 1% error rate means something different for payments-api than for media-resize.

**Attestation (his to tick)**
This is my own work, I can explain every part of it, and it holds no secrets and none of my employer's code.
