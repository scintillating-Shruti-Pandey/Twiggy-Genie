"""Initial, frozen PostgreSQL schema.

Revision ID: 0001_initial
Revises:
"""
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade() -> None:
    """Create the reviewed initial schema."""
    op.execute('CREATE TABLE oauth_clients (\n\tid VARCHAR(128) NOT NULL, \n\tclient_name VARCHAR(240) NOT NULL, \n\tmetadata_json JSONB NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id)\n)')

    op.execute('CREATE TABLE restaurants (\n\tid VARCHAR(8) NOT NULL, \n\tname VARCHAR(240) NOT NULL, \n\tcity VARCHAR(100) NOT NULL, \n\tcuisine VARCHAR(120), \n\tdescription TEXT, \n\tlatitude NUMERIC(9, 6), \n\tlongitude NUMERIC(9, 6), \n\tis_open BOOLEAN NOT NULL, \n\topen_hours VARCHAR(240), \n\trating NUMERIC(3, 2), \n\tPRIMARY KEY (id)\n)')

    op.execute('CREATE INDEX ix_restaurants_city ON restaurants (city)')

    op.execute('CREATE INDEX ix_restaurants_cuisine ON restaurants (cuisine)')

    op.execute('CREATE TABLE users (\n\tid UUID NOT NULL, \n\temail VARCHAR(320), \n\tpassword_hash VARCHAR(512), \n\tis_active BOOLEAN DEFAULT true NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tUNIQUE (email)\n)')

    op.execute('CREATE TABLE addresses (\n\tid UUID NOT NULL, \n\tuser_id UUID NOT NULL, \n\tlabel VARCHAR(80), \n\taddress_text TEXT NOT NULL, \n\tcity VARCHAR(100) NOT NULL, \n\tlatitude NUMERIC(9, 6), \n\tlongitude NUMERIC(9, 6), \n\tis_default BOOLEAN DEFAULT false NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT ck_addresses_latitude CHECK (latitude IS NULL OR latitude BETWEEN -90 AND 90), \n\tCONSTRAINT ck_addresses_longitude CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE\n)')

    op.execute('CREATE INDEX ix_addresses_user_id ON addresses (user_id)')

    op.execute('CREATE UNIQUE INDEX uq_addresses_one_default_per_user ON addresses (user_id) WHERE is_default')

    op.execute('CREATE TABLE carts (\n\tid UUID NOT NULL, \n\tuser_id UUID NOT NULL, \n\trestaurant_id VARCHAR(8), \n\tversion INTEGER DEFAULT 0 NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_carts_id_user UNIQUE (id, user_id), \n\tCONSTRAINT ck_carts_version CHECK (version >= 0), \n\tUNIQUE (user_id), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, \n\tFOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT\n)')

    op.execute("CREATE TABLE dishes (\n\tid VARCHAR(8) NOT NULL, \n\trestaurant_id VARCHAR(8) NOT NULL, \n\tname VARCHAR(240) NOT NULL, \n\tdescription TEXT, \n\tdiet_class VARCHAR(16) NOT NULL, \n\tjain_friendly BOOLEAN NOT NULL, \n\tspice_level INTEGER NOT NULL, \n\tprice NUMERIC(10, 2) NOT NULL, \n\tprep_minutes INTEGER NOT NULL, \n\trating NUMERIC(3, 2), \n\tPRIMARY KEY (id), \n\tCONSTRAINT uq_dishes_id_restaurant UNIQUE (id, restaurant_id), \n\tCONSTRAINT ck_dishes_diet_class CHECK (diet_class IN ('veg', 'egg', 'nonveg')), \n\tCONSTRAINT ck_dishes_spice_level CHECK (spice_level BETWEEN 0 AND 5), \n\tCONSTRAINT ck_dishes_price CHECK (price >= 0), \n\tCONSTRAINT ck_dishes_prep CHECK (prep_minutes >= 0), \n\tFOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT\n)")

    op.execute('CREATE TABLE oauth_access_tokens (\n\ttoken_hash VARCHAR(64) NOT NULL, \n\tclient_id VARCHAR(128) NOT NULL, \n\tuser_id UUID NOT NULL, \n\taudience TEXT NOT NULL, \n\tscopes TEXT NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\trevoked_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (token_hash), \n\tFOREIGN KEY(client_id) REFERENCES oauth_clients (id) ON DELETE CASCADE, \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE\n)')

    op.execute('CREATE INDEX ix_oauth_access_tokens_user_id ON oauth_access_tokens (user_id)')

    op.execute('CREATE TABLE oauth_authorization_codes (\n\tcode_hash VARCHAR(64) NOT NULL, \n\tclient_id VARCHAR(128) NOT NULL, \n\tuser_id UUID NOT NULL, \n\tredirect_uri TEXT NOT NULL, \n\tresource TEXT NOT NULL, \n\tcode_challenge VARCHAR(128) NOT NULL, \n\tscopes TEXT NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tconsumed_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (code_hash), \n\tFOREIGN KEY(client_id) REFERENCES oauth_clients (id) ON DELETE CASCADE, \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE\n)')

    op.execute('CREATE INDEX ix_oauth_authorization_codes_user_id ON oauth_authorization_codes (user_id)')

    op.execute('CREATE TABLE oauth_redirect_uris (\n\tclient_id VARCHAR(128) NOT NULL, \n\tredirect_uri TEXT NOT NULL, \n\tPRIMARY KEY (client_id, redirect_uri), \n\tFOREIGN KEY(client_id) REFERENCES oauth_clients (id) ON DELETE CASCADE\n)')

    op.execute("CREATE TABLE orders (\n\tid UUID NOT NULL, \n\tuser_id UUID NOT NULL, \n\tstatus VARCHAR(24) NOT NULL, \n\trestaurant_id VARCHAR(8) NOT NULL, \n\trestaurant_name VARCHAR(240) NOT NULL, \n\taddress_snapshot TEXT NOT NULL, \n\tsubtotal NUMERIC(12, 2) NOT NULL, \n\ttotal NUMERIC(12, 2) NOT NULL, \n\teta_minutes INTEGER NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT ck_orders_status CHECK (status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')), \n\tCONSTRAINT ck_orders_totals CHECK (subtotal >= 0 AND total >= subtotal), \n\tCONSTRAINT ck_orders_eta CHECK (eta_minutes >= 0), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT, \n\tFOREIGN KEY(restaurant_id) REFERENCES restaurants (id) ON DELETE RESTRICT\n)")

    op.execute('CREATE INDEX ix_orders_user_id ON orders (user_id)')

    op.execute("CREATE TABLE user_profiles (\n\tuser_id UUID NOT NULL, \n\tdiet VARCHAR(16) NOT NULL, \n\tcity VARCHAR(100) NOT NULL, \n\tdefault_budget NUMERIC(10, 2), \n\tPRIMARY KEY (user_id), \n\tCONSTRAINT ck_user_profiles_diet CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')), \n\tCONSTRAINT ck_user_profiles_budget CHECK (default_budget IS NULL OR default_budget >= 0), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE\n)")

    op.execute('CREATE TABLE web_sessions (\n\tsession_hash VARCHAR(64) NOT NULL, \n\tuser_id UUID NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\trevoked_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (session_hash), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE\n)')

    op.execute('CREATE INDEX ix_web_sessions_user_id ON web_sessions (user_id)')

    op.execute('CREATE TABLE cart_items (\n\tcart_id UUID NOT NULL, \n\tdish_id VARCHAR(8) NOT NULL, \n\trestaurant_id VARCHAR(8) NOT NULL, \n\tquantity INTEGER NOT NULL, \n\tPRIMARY KEY (cart_id), \n\tCONSTRAINT fk_cart_items_dish_restaurant FOREIGN KEY(dish_id, restaurant_id) REFERENCES dishes (id, restaurant_id) ON DELETE RESTRICT, \n\tCONSTRAINT uq_cart_items_cart_dish UNIQUE (cart_id, dish_id), \n\tCONSTRAINT ck_cart_items_quantity CHECK (quantity > 0), \n\tFOREIGN KEY(cart_id) REFERENCES carts (id) ON DELETE CASCADE\n)')

    op.execute('CREATE TABLE dish_allergens (\n\tdish_id VARCHAR(8) NOT NULL, \n\tallergen VARCHAR(64) NOT NULL, \n\tPRIMARY KEY (dish_id, allergen), \n\tFOREIGN KEY(dish_id) REFERENCES dishes (id) ON DELETE CASCADE\n)')

    op.execute('CREATE TABLE order_confirmations (\n\tid UUID NOT NULL, \n\tuser_id UUID NOT NULL, \n\tcart_id UUID NOT NULL, \n\ttoken_hash VARCHAR(64) NOT NULL, \n\tcart_version INTEGER NOT NULL, \n\tcart_hash VARCHAR(64) NOT NULL, \n\ttotal NUMERIC(12, 2) NOT NULL, \n\tadditional_confirmation_required BOOLEAN DEFAULT false NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tconsumed_at TIMESTAMP WITH TIME ZONE, \n\tinvalidated_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_order_confirmations_cart_owner FOREIGN KEY(cart_id, user_id) REFERENCES carts (id, user_id) ON DELETE CASCADE, \n\tCONSTRAINT uq_order_confirmations_id_user UNIQUE (id, user_id), \n\tCONSTRAINT ck_order_confirmations_values CHECK (cart_version >= 0 AND total >= 0), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, \n\tFOREIGN KEY(cart_id) REFERENCES carts (id) ON DELETE CASCADE, \n\tUNIQUE (token_hash)\n)')

    op.execute('CREATE INDEX ix_order_confirmations_expiry ON order_confirmations (expires_at)')

    op.execute('CREATE INDEX ix_order_confirmations_user_id ON order_confirmations (user_id)')

    op.execute('CREATE TABLE order_items (\n\tid UUID NOT NULL, \n\torder_id UUID NOT NULL, \n\tsource_dish_id VARCHAR(8) NOT NULL, \n\tdish_name VARCHAR(240) NOT NULL, \n\tunit_price NUMERIC(10, 2) NOT NULL, \n\tquantity INTEGER NOT NULL, \n\tline_total NUMERIC(12, 2) NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT ck_order_items_values CHECK (unit_price >= 0 AND quantity > 0 AND line_total >= 0), \n\tFOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE\n)')

    op.execute('CREATE INDEX ix_order_items_order_id ON order_items (order_id)')

    op.execute('CREATE TABLE order_status_history (\n\tid UUID NOT NULL, \n\torder_id UUID NOT NULL, \n\tfrom_status VARCHAR(24), \n\tto_status VARCHAR(24) NOT NULL, \n\tactor VARCHAR(40) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tFOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE\n)')

    op.execute('CREATE INDEX ix_order_status_history_order_id ON order_status_history (order_id)')

    op.execute('CREATE TABLE user_allergens (\n\tuser_id UUID NOT NULL, \n\tallergen VARCHAR(64) NOT NULL, \n\tPRIMARY KEY (user_id, allergen), \n\tFOREIGN KEY(user_id) REFERENCES user_profiles (user_id) ON DELETE CASCADE\n)')

    op.execute('CREATE TABLE high_value_confirmations (\n\tid UUID NOT NULL, \n\tpreview_id UUID NOT NULL, \n\tuser_id UUID NOT NULL, \n\ttoken_hash VARCHAR(64) NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tconsumed_at TIMESTAMP WITH TIME ZONE, \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_high_value_preview_owner FOREIGN KEY(preview_id, user_id) REFERENCES order_confirmations (id, user_id) ON DELETE CASCADE, \n\tUNIQUE (preview_id), \n\tFOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, \n\tUNIQUE (token_hash)\n)')

    op.execute('CREATE INDEX ix_high_value_confirmations_user_id ON high_value_confirmations (user_id)')

def downgrade() -> None:
    """Drop the initial schema in reverse dependency order."""
    op.execute('DROP INDEX ix_high_value_confirmations_user_id')

    op.execute('DROP TABLE high_value_confirmations')

    op.execute('DROP TABLE user_allergens')

    op.execute('DROP INDEX ix_order_status_history_order_id')

    op.execute('DROP TABLE order_status_history')

    op.execute('DROP INDEX ix_order_items_order_id')

    op.execute('DROP TABLE order_items')

    op.execute('DROP INDEX ix_order_confirmations_user_id')

    op.execute('DROP INDEX ix_order_confirmations_expiry')

    op.execute('DROP TABLE order_confirmations')

    op.execute('DROP TABLE dish_allergens')

    op.execute('DROP TABLE cart_items')

    op.execute('DROP INDEX ix_web_sessions_user_id')

    op.execute('DROP TABLE web_sessions')

    op.execute('DROP TABLE user_profiles')

    op.execute('DROP INDEX ix_orders_user_id')

    op.execute('DROP TABLE orders')

    op.execute('DROP TABLE oauth_redirect_uris')

    op.execute('DROP INDEX ix_oauth_authorization_codes_user_id')

    op.execute('DROP TABLE oauth_authorization_codes')

    op.execute('DROP INDEX ix_oauth_access_tokens_user_id')

    op.execute('DROP TABLE oauth_access_tokens')

    op.execute('DROP TABLE dishes')

    op.execute('DROP TABLE carts')

    op.execute('DROP INDEX uq_addresses_one_default_per_user')

    op.execute('DROP INDEX ix_addresses_user_id')

    op.execute('DROP TABLE addresses')

    op.execute('DROP TABLE users')

    op.execute('DROP INDEX ix_restaurants_cuisine')

    op.execute('DROP INDEX ix_restaurants_city')

    op.execute('DROP TABLE restaurants')

    op.execute('DROP TABLE oauth_clients')
