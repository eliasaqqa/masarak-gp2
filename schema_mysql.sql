-- Masarak MySQL 8 schema (generated from masarak/models.py)
-- Normally you do not need this file: `flask --app run init-db` creates the same tables.
SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS masarak CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE masarak;

CREATE TABLE page_cache (
	url_hash VARCHAR(64) NOT NULL, 
	url VARCHAR(500) NOT NULL, 
	status_code SMALLINT NOT NULL, 
	body TEXT(16000000), 
	fetched_at DATETIME NOT NULL, 
	PRIMARY KEY (url_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE places (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(30) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	name_ar VARCHAR(120) NOT NULL, 
	lat NUMERIC(9, 6) NOT NULL, 
	lng NUMERIC(9, 6) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE products (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	name_ar VARCHAR(120) NOT NULL, 
	unit VARCHAR(20) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE providers (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(40) NOT NULL, 
	category ENUM('restaurant','grocery_store','ride','hotel') NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	name_ar VARCHAR(120) NOT NULL, 
	source ENUM('scraped','openstreetmap','simulated_api','partner') NOT NULL, 
	is_visible BOOL NOT NULL, 
	rating NUMERIC(2, 1), 
	review_count INTEGER NOT NULL, 
	lat NUMERIC(9, 6), 
	lng NUMERIC(9, 6), 
	tint VARCHAR(7), 
	cuisine VARCHAR(60), 
	tags JSON, 
	delivery_fee NUMERIC(8, 2), 
	min_order NUMERIC(8, 2), 
	prep_minutes SMALLINT, 
	vehicle_class VARCHAR(30), 
	base_fare NUMERIC(8, 2), 
	per_km NUMERIC(8, 2), 
	per_minute NUMERIC(8, 2), 
	eta_minutes SMALLINT, 
	area VARCHAR(80), 
	price_night NUMERIC(10, 2), 
	free_cancellation BOOL, 
	breakfast BOOL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_provider_rating CHECK (rating IS NULL OR (rating >= 0 AND rating <= 5)), 
	UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_providers_category ON providers (category);
CREATE TABLE recommendation_models (
	code VARCHAR(10) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	is_live BOOL NOT NULL, 
	precision_at_10 NUMERIC(5, 4), 
	recall_at_10 NUMERIC(5, 4), 
	ndcg_at_10 NUMERIC(5, 4), 
	PRIMARY KEY (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE recommendation_weights (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	w_location NUMERIC(3, 2) NOT NULL, 
	w_price NUMERIC(3, 2) NOT NULL, 
	w_preference NUMERIC(3, 2) NOT NULL, 
	w_rating NUMERIC(3, 2) NOT NULL, 
	is_active BOOL NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_weights_sum CHECK (w_location + w_price + w_preference + w_rating = 1.00)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE scrape_sources (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	code VARCHAR(30) NOT NULL, 
	name VARCHAR(80) NOT NULL, 
	kind ENUM('restaurant','grocery') NOT NULL, 
	base_url VARCHAR(255) NOT NULL, 
	urls JSON NOT NULL, 
	listing_urls JSON NOT NULL, 
	terms_reviewed BOOL NOT NULL, 
	enabled BOOL NOT NULL, 
	live_search BOOL NOT NULL, 
	notes VARCHAR(500), 
	PRIMARY KEY (id), 
	CONSTRAINT ck_enabled_needs_review CHECK (enabled = 0 OR terms_reviewed = 1), 
	UNIQUE (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	full_name VARCHAR(120) NOT NULL, 
	email VARCHAR(160) NOT NULL, 
	phone VARCHAR(20), 
	password_hash VARCHAR(255) NOT NULL, 
	`role` ENUM('customer','provider_staff','admin') NOT NULL, 
	status ENUM('active','suspended') NOT NULL, 
	phone_verified BOOL NOT NULL, 
	failed_logins SMALLINT NOT NULL, 
	locked_until DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	UNIQUE (phone)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE audit_log (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	actor_id INTEGER, 
	action VARCHAR(60) NOT NULL, 
	entity VARCHAR(40) NOT NULL, 
	entity_id VARCHAR(60), 
	details JSON, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(actor_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_audit_log_created_at ON audit_log (created_at);
CREATE TABLE chat_messages (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	`role` ENUM('user','assistant') NOT NULL, 
	content TEXT NOT NULL, 
	payload JSON, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_chat_messages_user_id ON chat_messages (user_id);
CREATE TABLE menu_items (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	restaurant_id INTEGER NOT NULL, 
	dish_key VARCHAR(40) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	name_ar VARCHAR(120) NOT NULL, 
	description VARCHAR(255), 
	category VARCHAR(60) NOT NULL, 
	price NUMERIC(8, 2) NOT NULL, 
	is_available BOOL NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_menu_price CHECK (price > 0), 
	FOREIGN KEY(restaurant_id) REFERENCES providers (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_menu_items_dish_key ON menu_items (dish_key);
CREATE TABLE orders (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	number VARCHAR(20) NOT NULL, 
	user_id INTEGER NOT NULL, 
	provider_id INTEGER NOT NULL, 
	service ENUM('food','grocery','ride','hotel') NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	subtotal NUMERIC(10, 2) NOT NULL, 
	delivery_fee NUMERIC(10, 2) NOT NULL, 
	service_fee NUMERIC(10, 2) NOT NULL, 
	total NUMERIC(10, 2) NOT NULL, 
	address_place_id INTEGER, 
	address_note VARCHAR(255), 
	meta JSON, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_order_total CHECK (total = subtotal + delivery_fee + service_fee), 
	UNIQUE (number), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(provider_id) REFERENCES providers (id), 
	FOREIGN KEY(address_place_id) REFERENCES places (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_orders_user_id ON orders (user_id);
CREATE INDEX ix_orders_created_at ON orders (created_at);
CREATE TABLE payment_methods (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	type ENUM('mada','visa','mastercard') NOT NULL, 
	gateway_token VARCHAR(120) NOT NULL, 
	last4 VARCHAR(4) NOT NULL, 
	is_default BOOL NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE price_history (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	product_id INTEGER NOT NULL, 
	store_id INTEGER NOT NULL, 
	old_price NUMERIC(8, 2), 
	new_price NUMERIC(8, 2) NOT NULL, 
	changed_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE, 
	FOREIGN KEY(store_id) REFERENCES providers (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE scrape_runs (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	source_id INTEGER NOT NULL, 
	`trigger` ENUM('manual','live','schedule') NOT NULL, 
	query VARCHAR(120), 
	status ENUM('running','success','partial','failed','blocked') NOT NULL, 
	pages_total INTEGER NOT NULL, 
	pages_done INTEGER NOT NULL, 
	records INTEGER NOT NULL, 
	message TEXT, 
	started_at DATETIME NOT NULL, 
	finished_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(source_id) REFERENCES scrape_sources (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_scrape_runs_source_id ON scrape_runs (source_id);
CREATE TABLE store_prices (
	product_id INTEGER NOT NULL, 
	store_id INTEGER NOT NULL, 
	price NUMERIC(8, 2) NOT NULL, 
	source_url VARCHAR(500), 
	scraped_at DATETIME NOT NULL, 
	PRIMARY KEY (product_id, store_id), 
	CONSTRAINT ck_store_price CHECK (price > 0), 
	FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE, 
	FOREIGN KEY(store_id) REFERENCES providers (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE user_interactions (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	provider_id INTEGER, 
	event ENUM('view','click','add_to_cart','order','search') NOT NULL, 
	query VARCHAR(160), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(provider_id) REFERENCES providers (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_user_interactions_user_id ON user_interactions (user_id);
CREATE TABLE user_preferences (
	user_id INTEGER NOT NULL, 
	cuisines JSON NOT NULL, 
	budget ENUM('low','mid','high') NOT NULL, 
	home_place_id INTEGER, 
	personalised BOOL NOT NULL, 
	notifications BOOL NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(home_place_id) REFERENCES places (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE wallets (
	user_id INTEGER NOT NULL, 
	balance NUMERIC(12, 2) NOT NULL, 
	PRIMARY KEY (user_id), 
	CONSTRAINT ck_wallet_balance CHECK (balance >= 0), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE order_items (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	order_id BIGINT NOT NULL, 
	description VARCHAR(160) NOT NULL, 
	quantity SMALLINT NOT NULL, 
	unit_price NUMERIC(8, 2) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_item_qty CHECK (quantity > 0), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_order_items_order_id ON order_items (order_id);
CREATE TABLE order_status_history (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	order_id BIGINT NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	changed_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_order_status_history_order_id ON order_status_history (order_id);
CREATE TABLE payments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	reference VARCHAR(40) NOT NULL, 
	user_id INTEGER NOT NULL, 
	order_id BIGINT, 
	purpose ENUM('order','wallet_topup') NOT NULL, 
	method ENUM('mada','visa','mastercard','apple_pay','wallet') NOT NULL, 
	method_label VARCHAR(60) NOT NULL, 
	amount NUMERIC(10, 2) NOT NULL, 
	status ENUM('requires_3ds','approved','failed','refunded') NOT NULL, 
	three_ds BOOL NOT NULL, 
	gateway_txn_id VARCHAR(60), 
	pending_cart JSON, 
	failure_reason VARCHAR(255), 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_payment_amount CHECK (amount > 0), 
	UNIQUE (reference), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_payments_user_id ON payments (user_id);
CREATE TABLE scraped_items (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	run_id BIGINT NOT NULL, 
	source_id INTEGER NOT NULL, 
	kind ENUM('restaurant','grocery') NOT NULL, 
	vendor VARCHAR(160) NOT NULL, 
	name VARCHAR(255) NOT NULL, 
	category VARCHAR(120), 
	price NUMERIC(8, 2) NOT NULL, 
	currency VARCHAR(3) NOT NULL, 
	url VARCHAR(500) NOT NULL, 
	product_id INTEGER, 
	dish_key VARCHAR(40), 
	match_score NUMERIC(4, 3), 
	match_status ENUM('none','pending','same','different','auto') NOT NULL, 
	scraped_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_scraped_price CHECK (price > 0), 
	FOREIGN KEY(run_id) REFERENCES scrape_runs (id) ON DELETE CASCADE, 
	FOREIGN KEY(source_id) REFERENCES scrape_sources (id) ON DELETE CASCADE, 
	FOREIGN KEY(product_id) REFERENCES products (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_scraped_items_run_id ON scraped_items (run_id);
CREATE INDEX ix_scraped_name ON scraped_items (kind, scraped_at);
CREATE INDEX ix_scraped_items_scraped_at ON scraped_items (scraped_at);
CREATE TABLE wallet_transactions (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	type ENUM('topup','payment','refund','promotion') NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	balance_after NUMERIC(12, 2) NOT NULL, 
	description VARCHAR(160) NOT NULL, 
	payment_id INTEGER, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES wallets (user_id) ON DELETE CASCADE, 
	FOREIGN KEY(payment_id) REFERENCES payments (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_wallet_transactions_user_id ON wallet_transactions (user_id);
