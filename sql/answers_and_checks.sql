-- DuckDB SQL evidence queries.
-- Required staging tables:
-- raw_orders: exact source orders.csv before cleaning
-- clean_orders: cleaned DELIVERED rows with created_ist, city_clean, is_night,
--   since_launch, net_revenue, rider_cost, packaging_cost, store_id, date_ist
-- clean_refunds: cleaned REFUNDED rows with original_created_ist,
--   original_city, original_is_night, original_since_launch
-- experiment_user_level: one row per assigned customer, including zero orders
-- experiment_weekly: week_start, experiment_group, night_orders, assigned_users
-- The Python pipeline creates these outputs and is canonical for mixed-timezone parsing.

-- Q1. Delivered orders after cleaning, all 16 weeks.
SELECT COUNT(*) AS delivered_orders FROM clean_orders;

-- Q2. Net GMV by city since launch; refund amount is negative in source.
WITH gross AS (
 SELECT city_clean AS city, SUM(gmv) AS delivered_gmv
 FROM clean_orders WHERE since_launch GROUP BY city_clean
), refunds AS (
 SELECT original_city AS city, SUM(ABS(gmv)) AS refunded_gmv
 FROM clean_refunds WHERE original_since_launch GROUP BY original_city
)
SELECT gross.city, gross.delivered_gmv-COALESCE(refunds.refunded_gmv,0) AS net_gmv
FROM gross LEFT JOIN refunds USING(city) ORDER BY net_gmv DESC;

-- Q3. Share of orders that are night orders since launch.
SELECT 100.0*COUNT(*) FILTER (WHERE is_night)/COUNT(*) AS night_share_pct
FROM clean_orders WHERE since_launch;

-- Q4. Average GMV/AOV for night and day.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS time_band,
       AVG(gmv) AS aov_inr
FROM clean_orders WHERE since_launch GROUP BY time_band;

-- Q5. On-time delivery percentage by night/day.
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS time_band,
       100.0*AVG(CASE WHEN delivered_minutes<=promised_minutes THEN 1.0 ELSE 0.0 END) AS on_time_pct
FROM clean_orders WHERE since_launch GROUP BY time_band;

-- Q6. Contribution margin/order. Fixed store cost is all night-enabled
-- store-nights, including zero-order store-nights, and is subtracted once.
WITH night AS (
 SELECT SUM(net_revenue-rider_cost-packaging_cost) AS cm_before_store,
        COUNT(*) AS orders FROM clean_orders WHERE since_launch AND is_night
), day AS (
 SELECT AVG(net_revenue-rider_cost-packaging_cost) AS cm_per_order
 FROM clean_orders WHERE since_launch AND NOT is_night
), fixed AS (
 SELECT COUNT(*)*56*2300.0 AS total_fixed_cost
 FROM stores WHERE night_enabled
)
SELECT 'night' AS time_band,(night.cm_before_store-fixed.total_fixed_cost)/night.orders AS cm_per_order
FROM night CROSS JOIN fixed
UNION ALL
SELECT 'day',day.cm_per_order FROM day;

-- Q7. City with the most negative night contribution margin/order.
WITH city_cost AS (
 SELECT city_clean AS city, COUNT(*) AS night_orders,
        SUM(net_revenue-rider_cost-packaging_cost) AS cm_before_store
 FROM clean_orders WHERE since_launch AND is_night GROUP BY city_clean
), store_fixed AS (
 SELECT city, COUNT(*)*56*2300.0 AS fixed_cost
 FROM stores WHERE night_enabled GROUP BY city
)
SELECT c.city,(c.cm_before_store-COALESCE(s.fixed_cost,0))/c.night_orders AS night_cm_per_order
FROM city_cost c LEFT JOIN store_fixed s USING(city)
ORDER BY night_cm_per_order ASC LIMIT 1;

-- Q8. Night repeat rate among customers with at least one night order.
WITH customer_nights AS (
 SELECT customer_id,COUNT(*) AS night_orders FROM clean_orders
 WHERE since_launch AND is_night GROUP BY customer_id
)
SELECT 100.0*COUNT(*) FILTER (WHERE night_orders>=2)/COUNT(*) AS repeat_rate_pct
FROM customer_nights;

-- Q9. Refund rate attributed to original order's night/day band.
WITH g AS (
 SELECT is_night,SUM(gmv) AS gross_gmv FROM clean_orders
 WHERE since_launch GROUP BY is_night
), r AS (
 SELECT original_is_night AS is_night,SUM(ABS(gmv)) AS refunded_gmv
 FROM clean_refunds WHERE original_since_launch GROUP BY original_is_night
)
SELECT CASE WHEN g.is_night THEN 'night' ELSE 'day' END AS time_band,
       100.0*COALESCE(r.refunded_gmv,0)/g.gross_gmv AS refund_rate_pct
FROM g LEFT JOIN r USING(is_night);

-- Q10. Duplicate order rows removed. Run against raw source before dedup.
SELECT COUNT(*) AS duplicate_order_rows_removed
FROM (SELECT order_id,ROW_NUMBER() OVER(PARTITION BY order_id ORDER BY order_id) AS rn
      FROM raw_orders) x WHERE rn>1;

-- Q11. Raw timestamps with UTC Z suffix. Run against raw source.
SELECT COUNT(*) AS utc_stamped_rows FROM raw_orders
WHERE RIGHT(created_at,1)='Z';

-- Q12. Night orders per assigned user, retaining assigned users with zero orders.
SELECT experiment_group,COUNT(*) AS assigned_users,SUM(night_orders) AS night_orders,
       AVG(night_orders) AS night_orders_per_assigned_user
FROM experiment_user_level GROUP BY experiment_group;

-- Weekly trend for novelty/fade check.
SELECT week_start,experiment_group,night_orders/assigned_users AS night_orders_per_assigned_user
FROM experiment_weekly ORDER BY week_start,experiment_group;
