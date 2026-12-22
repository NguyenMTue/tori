INSERT INTO users (id, email, password_hash, role)
VALUES (gen_random_uuid(), 'journal-admin@example.test',
    '$argon2id$v=19$m=65536,t=3,p=4$CvAhOa/QRDyaenesIEiV7Q$9Pqwf7rA2X8nv0DEl1wNjvpAry44v6VfgWBhpAfA0YQ', 'admin');

INSERT INTO products (slug, kind, category, lifecycle)
VALUES ('journal-test-product', 'accessory', 'journal-test', 'active');

INSERT INTO product_media (product_id, poster_path, angle_paths, version, rights_record, photo_reviewed_at)
SELECT id, '/pilot/city-poster-640.webp', '[]', 'journal-test', 'test fixture only', now()
FROM products WHERE slug = 'journal-test-product';
