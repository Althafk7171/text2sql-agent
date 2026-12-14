DROP SCHEMA IF EXISTS messy CASCADE;
CREATE SCHEMA messy;

CREATE VIEW messy.t_ord AS SELECT
  order_id AS oid, customer_id AS cid, order_status AS st,
  order_purchase_timestamp AS ts1, order_approved_at AS ts2,
  order_delivered_carrier_date AS ts3, order_delivered_customer_date AS ts4,
  order_estimated_delivery_date AS ts5
FROM public.orders;

CREATE VIEW messy.t_cust AS SELECT
  customer_id AS cid, customer_unique_id AS uid, customer_zip_code_prefix AS zip,
  customer_city AS city, customer_state AS c_st
FROM public.customers;

CREATE VIEW messy.t_itm AS SELECT
  order_id AS oid, order_item_id AS seq, product_id AS pid, seller_id AS sid,
  shipping_limit_date AS dt, price AS amt, freight_value AS fv
FROM public.order_items;

CREATE VIEW messy.t_pay AS SELECT
  order_id AS oid, payment_sequential AS seq, payment_type AS ptype,
  payment_installments AS inst, payment_value AS val
FROM public.order_payments;

CREATE VIEW messy.t_rev AS SELECT
  review_id AS rid, order_id AS oid, review_score AS score,
  review_comment_title AS ttl, review_comment_message AS msg,
  review_creation_date AS cdt, review_answer_timestamp AS adt
FROM public.order_reviews;

CREATE VIEW messy.t_prod AS SELECT
  product_id AS pid, product_category_name AS cat, product_name_lenght AS nl,
  product_description_lenght AS dl, product_photos_qty AS ph,
  product_weight_g AS w, product_length_cm AS l, product_height_cm AS h,
  product_width_cm AS wd
FROM public.products;

CREATE VIEW messy.t_sel AS SELECT
  seller_id AS sid, seller_zip_code_prefix AS zip, seller_city AS city,
  seller_state AS s_st
FROM public.sellers;

CREATE VIEW messy.t_cat AS SELECT
  product_category_name AS cat, product_category_name_english AS cat_en
FROM public.category_translation;
