CREATE TABLE IF NOT EXISTS restaurants (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  google_place_id TEXT
);

CREATE TABLE IF NOT EXISTS reviews (
  id SERIAL PRIMARY KEY,
  restaurant_id INT REFERENCES restaurants(id),
  rating INT,
  text TEXT,
  reviewer TEXT,
  created_at TIMESTAMP DEFAULT NOW(),
  urgency_level TEXT
);

CREATE TABLE IF NOT EXISTS tickets (
  id SERIAL PRIMARY KEY,
  review_id INT REFERENCES reviews(id),
  assigned_to TEXT,
  status TEXT DEFAULT 'open',
  sla_deadline TIMESTAMP,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS users (
  id SERIAL PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  restaurant_id INT NOT NULL REFERENCES restaurants(id),
  created_at TIMESTAMP DEFAULT NOW()
);
