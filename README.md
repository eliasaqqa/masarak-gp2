# Masarak — Python + MySQL

Masarak is a Saudi super-app for rides, food, grocery and hotels. It has a customer website and an admin dashboard, and it can scrape prices in real time from **HungerStation** (restaurants) and **Ninja** (grocery).

- **Back end:** Flask 3, SQLAlchemy 2, MySQL 8 (MariaDB 10.6+ also works) through PyMySQL
- **Front end:** server-rendered Jinja pages, one CSS file and one JS file. It uses a white theme and is responsive from 360 px to desktop.
- **Scraping:** requests, BeautifulSoup and RapidFuzz. It obeys robots.txt, waits between requests on each host, and caches pages in MySQL.

## 1. Run it

### Option A: Docker (simplest)
```bash
docker compose up --build
```
Then open http://localhost:5000. MySQL 8 starts with the app, and the tables and demo data are created automatically.

### Option B: your own MySQL
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
Create the database (MySQL shell as root):
```sql
CREATE DATABASE masarak CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'masarak'@'%' IDENTIFIED BY 'masarak';
GRANT ALL ON masarak.* TO 'masarak'@'%';
```
Then:
```bash
cp .env.example .env              # edit DATABASE_URL / SECRET_KEY if needed
flask --app run init-db           # create the 24 tables
flask --app run seed              # demo data + 14 days of orders
python run.py                     # http://127.0.0.1:5000
```
`schema_mysql.sql` has the same schema as plain SQL, for reports or phpMyAdmin. You don't need it to run the app.

### Demo accounts
| Role | Login | Password |
|---|---|---|
| Customer | sara@example.com | masarak123 |
| Admin | admin@masarak.sa | admin123 |

**Sandbox codes**
- SMS code: `123456`
- 3-D Secure bank code: `1234`
- A suspended customer for testing: `noura@example.com`

## 2. What's inside

| Customer website | Admin dashboard (`/admin`) |
|---|---|
| Login / register / SMS OTP (lockout after 5 tries) | Overview: orders per day, revenue, service mix |
| Home with search, active orders, recommendations | Users: suspend, change role |
| **Food**: one dish compared across restaurants, plus **live HungerStation prices** | Providers: show/hide |
| Restaurant menu, cart, checkout | Orders & payments: filter, refund |
| **Grocery**: basket compared across stores, plus **live Ninja prices** | **Web scraping**: sources, runs, test a page, review product matches |
| Rides (fare by distance, peak surcharge), hotels | AI: recommendation weights and live model |
| Checkout with card + 3-D Secure, Apple Pay, wallet | Audit log of every admin action |
| Live order tracking on a map, cancel and refund | |
| Wallet, AI assistant (Arabic + English), profile | |

**Code layout**
```
masarak/
  models.py            all MySQL tables (SQLAlchemy)
  services/            catalog (search, comparisons, rides), commerce (cart, payments, orders), assistant
  scraping/            http.py (polite client), parsers.py, matcher.py, adapters.py, service.py
  views/               auth, customer, admin, api blueprints
  templates/  static/  pages, style.css, app.js
tests/                 15 pytest tests (flows + scraper)
```

## 3. Web scraping (HungerStation and Ninja)

**How a run works**
1. The admin lists page URLs for a source on **Admin → Web scraping**.
2. The scraper reads the site's `robots.txt` first:
   - If robots.txt disallows the page, or the server returns an error, nothing is fetched.
   - If robots.txt is missing (404), crawling is allowed (RFC 9309).
3. Pages are fetched one at a time. The scraper waits at least 3 s on each host (or the site's crawl-delay, if longer), sends an identifying User-Agent, and caches pages for 10 minutes.
4. Each page is parsed in this order:
   1. Embedded JSON (`__NEXT_DATA__`)
   2. JSON-LD (`schema.org Product/Offer`)
   3. Visible "name + price" text (SR / SAR / ر.س, including Arabic digits)
5. Matching and storage:
   - **Restaurants:** dishes are tagged as kabsa, mandi, shawarma and so on (English and Arabic) and shown on the Food page.
   - **Grocery:** products are matched to the Masarak catalogue with RapidFuzz. A score of 90+ is applied automatically, 70–90 waits for admin review, and the match updates the store's prices.

**Real time:** when a customer opens Food or Grocery, or searches on them, the app starts a background run for that query and the page polls `/api/live/runs` until the results arrive. A nightly crawl can be turned on with `SCRAPER_SCHEDULE_ENABLED=1`, or you can call `flask --app run scrape [hungerstation|ninja] [--query kabsa]` from cron.

**Switching a source on.** Both sources ship **switched off**. A source can only be switched on after the admin ticks "I reviewed the terms of use and robots.txt". The database enforces this with a CHECK constraint.

**Important limits (please read)**
- **Check the terms first.** Read each site's terms of use and robots.txt before switching it on. If either forbids automated access to a page, that page will not be scraped. Use this for the academic project only, at low volume, and never put scraped data behind a login or sell it.
- **HungerStation:** public restaurant pages (e.g. `hungerstation.com/sa-en/restaurant/riyadh/...`) show item names and prices in the page. Three Riyadh restaurant URLs are pre-filled as examples.
- **Ninja:** Ninja sells mainly through its mobile app, and no public web catalogue was found. The adapter only reads public web pages the admin adds, after you confirm the domain. **Private app APIs are not used**, and you should not try to reverse-engineer them.
- **Markup changes:** sites change their HTML. If a run returns 0 items, use **"Test one page"** on the admin page to see which parser matched, then adjust `scraping/parsers.py`.
- **Not tested against the live sites:** the parsers were tested with saved sample pages. Run a real test from a machine with internet access.

## 4. Tests
```bash
pytest                                                    # SQLite in memory
TEST_DATABASE_URL="mysql+pymysql://masarak:masarak@127.0.0.1:3306/masarak_test?charset=utf8mb4" pytest   # real MySQL
```
The tests cover:
- CSRF, login and OTP, and the admin guard
- A food order with 3-D Secure (total SAR 115.00)
- Wallet payment followed by cancel and refund
- Grocery comparison totals
- Live search with a disabled source, a robots.txt block, and a successful scrape run
- The parsers and matchers
