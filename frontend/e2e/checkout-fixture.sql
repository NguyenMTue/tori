INSERT INTO pickup_slots (store_id, starts_at, ends_at, capacity)
SELECT id, date_trunc('day', clock_timestamp()) + interval '2 days 3 hours',
    date_trunc('day', clock_timestamp()) + interval '2 days 4 hours', 12
FROM stores WHERE code = 'hcmc';

INSERT INTO workshop_days (store_id, day, intervals)
SELECT id, (clock_timestamp() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date + 2, '[[480,1020]]'
FROM stores WHERE code = 'hcmc';

UPDATE inventory SET on_hand = 8
WHERE variant_id = (SELECT id FROM variants WHERE sku = 'TORI-E2E-CHECKOUT-1')
    AND store_id = (SELECT id FROM stores WHERE code = 'hcmc');

UPDATE discount_policy SET cap_bps = 10000 WHERE id = 1;
INSERT INTO discount_codes (code, kind, value, stackable, active, starts_at)
VALUES ('E2E-FREE', 'percent', 10000, true, true, '2000-01-01T00:00:00Z')
ON CONFLICT (code) DO NOTHING;
