INSERT INTO pickup_slots (store_id, starts_at, ends_at, capacity)
SELECT id, date_trunc('day', clock_timestamp()) + interval '2 days 3 hours',
    date_trunc('day', clock_timestamp()) + interval '2 days 4 hours', 20
FROM stores WHERE code = 'hcmc';

UPDATE inventory SET on_hand = 20
WHERE variant_id = (SELECT id FROM variants WHERE sku = 'TORI-WAHOO-RPM-CADENCE-SENSOR-1')
    AND store_id = (SELECT id FROM stores WHERE code = 'hcmc');

INSERT INTO delivery_localities (code) VALUES ('e2e-aftercare');
INSERT INTO delivery_coverage (locality, store_id, lead_days)
SELECT 'e2e-aftercare', id, 1 FROM stores WHERE code = 'hcmc';
INSERT INTO shipping_weight_bands (locality, max_weight_grams, fee_vnd)
VALUES ('e2e-aftercare', 10000, 50000);

INSERT INTO users (id, email, password_hash, role, store_id)
SELECT gen_random_uuid(), 'aftercare-staff@example.test',
    '$argon2id$v=19$m=65536,t=3,p=4$CvAhOa/QRDyaenesIEiV7Q$9Pqwf7rA2X8nv0DEl1wNjvpAry44v6VfgWBhpAfA0YQ', 'staff', id
FROM stores WHERE code = 'hcmc';

INSERT INTO users (id, email, password_hash, role)
SELECT gen_random_uuid(), 'delivery-admin@example.test', password_hash, 'admin'
FROM users WHERE email = 'aftercare-staff@example.test';

INSERT INTO workshop_days (store_id, day, intervals)
SELECT id, (clock_timestamp() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date + offset_days, '[[480,1020]]'
FROM stores CROSS JOIN generate_series(2, 5) AS days(offset_days) WHERE code = 'hcmc'
ON CONFLICT (store_id, day) DO NOTHING;

UPDATE discount_policy SET cap_bps = 10000 WHERE id = 1;
INSERT INTO discount_codes (code, kind, value, stackable, active, starts_at)
VALUES ('E2E-FREE', 'percent', 10000, true, true, '2000-01-01T00:00:00Z')
ON CONFLICT (code) DO NOTHING;
