"""Masarak data model (MySQL 8 / MariaDB 10.6+).

One `providers` table holds every provider type (restaurant, grocery store,
ride service, hotel) as described in the GP1 report; category-specific
columns are nullable. Money is DECIMAL(10,2).
"""
from datetime import datetime
from decimal import Decimal

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, Index, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()
BigId = db.BigInteger().with_variant(db.Integer, "sqlite")   # BIGINT AUTO_INCREMENT in MySQL

ROLES = ("customer", "provider_staff", "admin")
SERVICES = ("food", "grocery", "ride", "hotel")
PROVIDER_CATEGORIES = ("restaurant", "grocery_store", "ride", "hotel")
TIMELINES = {  # status, seconds after the order is placed (demo time is accelerated)
    "food": [("placed", 0), ("accepted", 20), ("preparing", 45), ("on_the_way", 120), ("delivered", 300)],
    "grocery": [("placed", 0), ("accepted", 30), ("preparing", 90), ("on_the_way", 180), ("delivered", 360)],
    "ride": [("confirmed", 0), ("driver_on_way", 1), ("arrived", 60), ("in_trip", 75), ("completed", 255)],
    "hotel": [("confirmed", 0)],
}
FINAL_STATES = ("delivered", "completed", "cancelled", "refunded", "failed")


def now():
    return datetime.utcnow()


class Place(db.Model):
    __tablename__ = "places"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    name_ar = db.Column(db.String(120), nullable=False)
    lat = db.Column(db.Numeric(9, 6), nullable=False)
    lng = db.Column(db.Numeric(9, 6), nullable=False)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False)
    phone = db.Column(db.String(20), unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum(*ROLES, name="user_role"), nullable=False, default="customer")
    status = db.Column(db.Enum("active", "suspended", name="account_status"), nullable=False, default="active")
    phone_verified = db.Column(db.Boolean, nullable=False, default=False)
    failed_logins = db.Column(db.SmallInteger, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    prefs = db.relationship("UserPreference", uselist=False, back_populates="user", cascade="all, delete-orphan")
    wallet = db.relationship("Wallet", uselist=False, back_populates="user", cascade="all, delete-orphan")

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    @property
    def first_name(self):
        return self.full_name.split()[0]

    @property
    def initials(self):
        return "".join(w[0] for w in self.full_name.split()[:2]).upper()


class UserPreference(db.Model):
    __tablename__ = "user_preferences"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    cuisines = db.Column(db.JSON, nullable=False, default=list)
    budget = db.Column(db.Enum("low", "mid", "high", name="budget_level"), nullable=False, default="mid")
    home_place_id = db.Column(db.Integer, db.ForeignKey("places.id"))
    personalised = db.Column(db.Boolean, nullable=False, default=True)
    notifications = db.Column(db.Boolean, nullable=False, default=True)
    user = db.relationship("User", back_populates="prefs")
    home = db.relationship("Place")


class Provider(db.Model):
    __tablename__ = "providers"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    category = db.Column(db.Enum(*PROVIDER_CATEGORIES, name="provider_category"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    name_ar = db.Column(db.String(120), nullable=False)
    source = db.Column(db.Enum("scraped", "openstreetmap", "simulated_api", "partner", name="data_source"), nullable=False)
    is_visible = db.Column(db.Boolean, nullable=False, default=True)
    rating = db.Column(db.Numeric(2, 1))
    review_count = db.Column(db.Integer, nullable=False, default=0)
    lat = db.Column(db.Numeric(9, 6))
    lng = db.Column(db.Numeric(9, 6))
    tint = db.Column(db.String(7), default="#E9D6B8")
    # restaurant / grocery
    cuisine = db.Column(db.String(60))
    tags = db.Column(db.JSON)
    delivery_fee = db.Column(db.Numeric(8, 2), default=0)
    min_order = db.Column(db.Numeric(8, 2), default=0)
    prep_minutes = db.Column(db.SmallInteger)
    # ride
    vehicle_class = db.Column(db.String(30))
    base_fare = db.Column(db.Numeric(8, 2))
    per_km = db.Column(db.Numeric(8, 2))
    per_minute = db.Column(db.Numeric(8, 2))
    eta_minutes = db.Column(db.SmallInteger)
    # hotel
    area = db.Column(db.String(80))
    price_night = db.Column(db.Numeric(10, 2))
    free_cancellation = db.Column(db.Boolean)
    breakfast = db.Column(db.Boolean)

    menu = db.relationship("MenuItem", back_populates="restaurant", cascade="all, delete-orphan", order_by="MenuItem.id")
    __table_args__ = (CheckConstraint("rating IS NULL OR (rating >= 0 AND rating <= 5)", name="ck_provider_rating"),)


class MenuItem(db.Model):
    __tablename__ = "menu_items"
    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(db.Integer, db.ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    dish_key = db.Column(db.String(40), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    name_ar = db.Column(db.String(120), nullable=False)
    description = db.Column(db.String(255))
    category = db.Column(db.String(60), nullable=False)
    price = db.Column(db.Numeric(8, 2), nullable=False)
    is_available = db.Column(db.Boolean, nullable=False, default=True)
    restaurant = db.relationship("Provider", back_populates="menu")
    __table_args__ = (CheckConstraint("price > 0", name="ck_menu_price"),)


class Product(db.Model):
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    name_ar = db.Column(db.String(120), nullable=False)
    unit = db.Column(db.String(20), nullable=False)
    prices = db.relationship("StorePrice", back_populates="product", cascade="all, delete-orphan")


class StorePrice(db.Model):
    __tablename__ = "store_prices"
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    store_id = db.Column(db.Integer, db.ForeignKey("providers.id", ondelete="CASCADE"), primary_key=True)
    price = db.Column(db.Numeric(8, 2), nullable=False)
    source_url = db.Column(db.String(500))
    scraped_at = db.Column(db.DateTime, nullable=False, default=now)
    product = db.relationship("Product", back_populates="prices")
    store = db.relationship("Provider")
    __table_args__ = (CheckConstraint("price > 0", name="ck_store_price"),)


class PriceHistory(db.Model):
    __tablename__ = "price_history"
    id = db.Column(BigId, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    store_id = db.Column(db.Integer, db.ForeignKey("providers.id", ondelete="CASCADE"), nullable=False)
    old_price = db.Column(db.Numeric(8, 2))
    new_price = db.Column(db.Numeric(8, 2), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=now)


class Order(db.Model):
    __tablename__ = "orders"
    id = db.Column(BigId, primary_key=True)
    number = db.Column(db.String(20), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    provider_id = db.Column(db.Integer, db.ForeignKey("providers.id"), nullable=False)
    service = db.Column(db.Enum(*SERVICES, name="service_type"), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    delivery_fee = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    service_fee = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    total = db.Column(db.Numeric(10, 2), nullable=False)
    address_place_id = db.Column(db.Integer, db.ForeignKey("places.id"))
    address_note = db.Column(db.String(255))
    meta = db.Column(db.JSON)                       # ride: from/to/km/driver · hotel: dates/nights/guests
    created_at = db.Column(db.DateTime, nullable=False, default=now, index=True)

    user = db.relationship("User")
    provider = db.relationship("Provider")
    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    history = db.relationship("OrderStatus", back_populates="order", cascade="all, delete-orphan", order_by="OrderStatus.changed_at")
    payments = db.relationship("Payment", back_populates="order")
    address = db.relationship("Place")
    __table_args__ = (CheckConstraint("total = subtotal + delivery_fee + service_fee", name="ck_order_total"),)

    def progress(self):
        """Current step of the order timeline; persists the final state once reached."""
        steps = [s for s, _ in TIMELINES[self.service]]
        if self.status in ("cancelled", "refunded", "failed"):
            return {"status": self.status, "step": -1, "steps": steps, "active": False, "fraction": 0, "leg": 0, "seconds_left": 0}
        sec = (now() - self.created_at).total_seconds()
        tl = TIMELINES[self.service]
        step = max(i for i, (_, t) in enumerate(tl) if sec >= t)
        last = tl[-1][1]
        fraction = 0 if self.service == "ride" and sec < 75 else min(1, (sec - (75 if self.service == "ride" else 0)) / max(1, last - (75 if self.service == "ride" else 0)))
        status = tl[step][0]
        if self.service == "hotel":
            active = datetime.fromisoformat(self.meta["check_out"]) > now()
        else:
            active = step < len(tl) - 1
        on_way = dict(tl).get("on_the_way")
        leg = max(0.0, min(1.0, (sec - on_way) / (last - on_way))) if on_way is not None else max(0.0, fraction)
        return {"status": status, "step": step, "steps": steps, "active": active, "fraction": max(0, fraction),
                "leg": leg, "seconds_left": max(0, int(last - sec))}


class OrderItem(db.Model):
    __tablename__ = "order_items"
    id = db.Column(BigId, primary_key=True)
    order_id = db.Column(db.BigInteger, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    description = db.Column(db.String(160), nullable=False)
    quantity = db.Column(db.SmallInteger, nullable=False)
    unit_price = db.Column(db.Numeric(8, 2), nullable=False)
    order = db.relationship("Order", back_populates="items")
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_item_qty"),)

    @property
    def line_total(self):
        return self.unit_price * self.quantity


class OrderStatus(db.Model):
    __tablename__ = "order_status_history"
    id = db.Column(BigId, primary_key=True)
    order_id = db.Column(db.BigInteger, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False)
    changed_at = db.Column(db.DateTime, nullable=False, default=now)
    order = db.relationship("Order", back_populates="history")


class PaymentMethod(db.Model):
    __tablename__ = "payment_methods"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type = db.Column(db.Enum("mada", "visa", "mastercard", name="card_type"), nullable=False)
    gateway_token = db.Column(db.String(120), nullable=False)   # gateway token only, never the card number
    last4 = db.Column(db.String(4), nullable=False)
    is_default = db.Column(db.Boolean, nullable=False, default=False)

    @property
    def label(self):
        return f"{'mada' if self.type == 'mada' else self.type.title()} •••• {self.last4}"


class Payment(db.Model):
    __tablename__ = "payments"
    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(40), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    order_id = db.Column(db.BigInteger, db.ForeignKey("orders.id"))
    purpose = db.Column(db.Enum("order", "wallet_topup", name="payment_purpose"), nullable=False)
    method = db.Column(db.Enum("mada", "visa", "mastercard", "apple_pay", "wallet", name="payment_type"), nullable=False)
    method_label = db.Column(db.String(60), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    status = db.Column(db.Enum("requires_3ds", "approved", "failed", "refunded", name="payment_status"), nullable=False)
    three_ds = db.Column(db.Boolean, nullable=False, default=False)
    gateway_txn_id = db.Column(db.String(60))
    pending_cart = db.Column(db.JSON)          # cart snapshot until 3-D Secure succeeds
    failure_reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    order = db.relationship("Order", back_populates="payments")
    __table_args__ = (CheckConstraint("amount > 0", name="ck_payment_amount"),)


class Wallet(db.Model):
    __tablename__ = "wallets"
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    balance = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0"))
    user = db.relationship("User", back_populates="wallet")
    txns = db.relationship("WalletTxn", order_by="desc(WalletTxn.created_at)", cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("balance >= 0", name="ck_wallet_balance"),)


class WalletTxn(db.Model):
    __tablename__ = "wallet_transactions"
    id = db.Column(BigId, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("wallets.user_id", ondelete="CASCADE"), nullable=False, index=True)
    type = db.Column(db.Enum("topup", "payment", "refund", "promotion", name="wallet_txn_type"), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    balance_after = db.Column(db.Numeric(12, 2), nullable=False)
    description = db.Column(db.String(160), nullable=False)
    payment_id = db.Column(db.Integer, db.ForeignKey("payments.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=now)


class RecommendationWeights(db.Model):
    __tablename__ = "recommendation_weights"
    id = db.Column(db.Integer, primary_key=True)
    w_location = db.Column(db.Numeric(3, 2), nullable=False)
    w_price = db.Column(db.Numeric(3, 2), nullable=False)
    w_preference = db.Column(db.Numeric(3, 2), nullable=False)
    w_rating = db.Column(db.Numeric(3, 2), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    __table_args__ = (CheckConstraint("w_location + w_price + w_preference + w_rating = 1.00", name="ck_weights_sum"),)


class RecommendationModel(db.Model):
    __tablename__ = "recommendation_models"
    code = db.Column(db.String(10), primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    is_live = db.Column(db.Boolean, nullable=False, default=False)
    precision_at_10 = db.Column(db.Numeric(5, 4))
    recall_at_10 = db.Column(db.Numeric(5, 4))
    ndcg_at_10 = db.Column(db.Numeric(5, 4))


class Interaction(db.Model):
    __tablename__ = "user_interactions"
    id = db.Column(BigId, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider_id = db.Column(db.Integer, db.ForeignKey("providers.id", ondelete="CASCADE"))
    event = db.Column(db.Enum("view", "click", "add_to_cart", "order", "search", name="interaction_event"), nullable=False)
    search_query = db.Column("query", db.String(160))
    created_at = db.Column(db.DateTime, nullable=False, default=now)


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"
    id = db.Column(BigId, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = db.Column(db.Enum("user", "assistant", name="chat_role"), nullable=False)
    content = db.Column(db.Text, nullable=False)
    payload = db.Column(db.JSON)          # list rows and action buttons of an assistant reply
    created_at = db.Column(db.DateTime, nullable=False, default=now)


# --------------------------------------------------------------------------
# Web scraping
# --------------------------------------------------------------------------
class ScrapeSource(db.Model):
    __tablename__ = "scrape_sources"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(30), unique=True, nullable=False)        # hungerstation, ninja
    name = db.Column(db.String(80), nullable=False)
    kind = db.Column(db.Enum("restaurant", "grocery", name="scrape_kind"), nullable=False)
    base_url = db.Column(db.String(255), nullable=False)
    urls = db.Column(db.JSON, nullable=False, default=list)              # pages to read (restaurant / category pages)
    listing_urls = db.Column(db.JSON, nullable=False, default=list)      # pages to discover more pages from
    terms_reviewed = db.Column(db.Boolean, nullable=False, default=False)
    enabled = db.Column(db.Boolean, nullable=False, default=False)
    live_search = db.Column(db.Boolean, nullable=False, default=True)
    notes = db.Column(db.String(500))
    __table_args__ = (CheckConstraint("enabled = 0 OR terms_reviewed = 1", name="ck_enabled_needs_review"),)


class ScrapeRun(db.Model):
    __tablename__ = "scrape_runs"
    id = db.Column(BigId, primary_key=True)
    source_id = db.Column(db.Integer, db.ForeignKey("scrape_sources.id", ondelete="CASCADE"), nullable=False, index=True)
    trigger = db.Column(db.Enum("manual", "live", "schedule", name="run_trigger"), nullable=False)
    search_query = db.Column("query", db.String(120))
    status = db.Column(db.Enum("running", "success", "partial", "failed", "blocked", name="run_status"), nullable=False, default="running")
    pages_total = db.Column(db.Integer, nullable=False, default=0)
    pages_done = db.Column(db.Integer, nullable=False, default=0)
    records = db.Column(db.Integer, nullable=False, default=0)
    message = db.Column(db.Text)
    started_at = db.Column(db.DateTime, nullable=False, default=now)
    finished_at = db.Column(db.DateTime)
    source = db.relationship("ScrapeSource")


class ScrapedItem(db.Model):
    __tablename__ = "scraped_items"
    id = db.Column(BigId, primary_key=True)
    run_id = db.Column(db.BigInteger, db.ForeignKey("scrape_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id = db.Column(db.Integer, db.ForeignKey("scrape_sources.id", ondelete="CASCADE"), nullable=False)
    kind = db.Column(db.Enum("restaurant", "grocery", name="scraped_kind"), nullable=False)
    vendor = db.Column(db.String(160), nullable=False)          # restaurant or store name on the source
    name = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(120))
    price = db.Column(db.Numeric(8, 2), nullable=False)
    currency = db.Column(db.String(3), nullable=False, default="SAR")
    url = db.Column(db.String(500), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"))     # matched catalogue product
    dish_key = db.Column(db.String(40))                                   # matched dish (kabsa, mandi…)
    match_score = db.Column(db.Numeric(4, 3))
    match_status = db.Column(db.Enum("none", "pending", "same", "different", "auto", name="match_status"), nullable=False, default="none")
    scraped_at = db.Column(db.DateTime, nullable=False, default=now, index=True)
    source = db.relationship("ScrapeSource")
    product = db.relationship("Product")
    __table_args__ = (Index("ix_scraped_name", "kind", "scraped_at"), CheckConstraint("price > 0", name="ck_scraped_price"))


class PageCache(db.Model):
    """Raw HTML cache: the same page is never fetched twice within the cache window."""
    __tablename__ = "page_cache"
    url_hash = db.Column(db.String(64), primary_key=True)
    url = db.Column(db.String(500), nullable=False)
    status_code = db.Column(db.SmallInteger, nullable=False)
    body = db.Column(db.Text(16_000_000))
    fetched_at = db.Column(db.DateTime, nullable=False, default=now)


class AuditLog(db.Model):
    __tablename__ = "audit_log"
    id = db.Column(BigId, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    action = db.Column(db.String(60), nullable=False)
    entity = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.String(60))
    details = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, nullable=False, default=now, index=True)
    actor = db.relationship("User")


__all__ = [n for n in dir() if n[0].isupper()] + ["db", "now", "TIMELINES", "FINAL_STATES"]
_ = UniqueConstraint  # kept for students adding composite unique keys
