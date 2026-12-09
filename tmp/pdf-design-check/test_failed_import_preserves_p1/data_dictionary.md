# Dictionnaire Olist

## Pièges vérifiés sur les données

- **Statuts observés.** `canceled` (1), `delivered` (1). Pour un chiffre d'affaires sur commandes livrées, filtrer `orders.order_status = 'delivered'`. Préciser si la mesure utilise le prix des articles, le port ou les paiements.
- **Dates de livraison.** 2 commandes sans date de livraison client, dont 1 au statut `delivered`. Pour un délai réel d'achat à livraison, filtrer les dates requises non NULL et calculer `julianday(order_delivered_customer_date) - julianday(order_purchase_timestamp)`.
- **Paiements.** 1 commandes ont plusieurs paiements. Regrouper les paiements par commande avant de les joindre aux articles ou aux avis.
- **Articles et vendeurs.** 0 commandes ont plusieurs articles et 0 ont plusieurs vendeurs. Pour compter des commandes, raisonner au grain commande. Au grain vendeur, préciser l'attribution des montants.
- **Avis.** 1 commandes ont plusieurs avis. Pour donner le même poids à chaque commande, agréger d'abord les notes par commande ou documenter la règle de sélection d'un avis.
- **Catégories.** Les valeurs source sont en portugais. 1 catégories nommées n'ont pas de traduction. Utiliser `products_en`, qui conserve aussi les produits dont la catégorie source est NULL.
- **Géolocalisation.** 1 préfixes postaux ont plusieurs lignes. Ramener la géolocalisation à un seul enregistrement par clé de jointure avant de joindre les clients ou les vendeurs.
- **Clients.** `customer_id` identifie le client associé à la commande. Compter `customer_unique_id` pour obtenir le nombre d'acheteurs distincts.

## Relations

Les clés étrangères SQLite sont listées pour chaque table. Les relations suivantes sont logiques et peuvent manquer de correspondance.

- `products.product_category_name` → `category_translation.product_category_name` (plusieurs produits par catégorie).
- `customers.customer_zip_code_prefix` et `sellers.seller_zip_code_prefix` → `geolocation.geolocation_zip_code_prefix` (plusieurs lignes par préfixe possible des deux côtés).

## Tables et vue

Les dates sont validées à l'import et stockées au format ISO `YYYY-MM-DD HH:MM:SS`, sans fuseau fourni. Les préfixes postaux restent du texte pour conserver les zéros initiaux. Les montants REAL sont en BRL. Arrondir les agrégats monétaires au centime lors de la présentation.

### `customers` (1 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `customer_id` | TEXT | non | 1 |  |
| `customer_unique_id` | TEXT | non |  |  |
| `customer_zip_code_prefix` | TEXT | non |  |  |
| `customer_city` | TEXT | non |  |  |
| `customer_state` | TEXT | non |  |  |

### `geolocation` (2 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `geolocation_id` | INTEGER | non | 1 |  |
| `geolocation_zip_code_prefix` | TEXT | non |  |  |
| `geolocation_lat` | REAL | non |  |  |
| `geolocation_lng` | REAL | non |  |  |
| `geolocation_city` | TEXT | non |  |  |
| `geolocation_state` | TEXT | non |  |  |

### `category_translation` (1 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `product_category_name` | TEXT | non | 1 |  |
| `product_category_name_english` | TEXT | non |  |  |

### `products` (2 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `product_id` | TEXT | non | 1 |  |
| `product_category_name` | TEXT | oui |  |  |
| `product_name_lenght` | INTEGER | oui |  |  |
| `product_description_lenght` | INTEGER | oui |  |  |
| `product_photos_qty` | INTEGER | oui |  |  |
| `product_weight_g` | INTEGER | oui |  |  |
| `product_length_cm` | INTEGER | oui |  |  |
| `product_height_cm` | INTEGER | oui |  |  |
| `product_width_cm` | INTEGER | oui |  |  |

### `sellers` (1 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `seller_id` | TEXT | non | 1 |  |
| `seller_zip_code_prefix` | TEXT | non |  |  |
| `seller_city` | TEXT | non |  |  |
| `seller_state` | TEXT | non |  |  |

### `orders` (2 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `order_id` | TEXT | non | 1 |  |
| `customer_id` | TEXT | non |  | `customers.customer_id` |
| `order_status` | TEXT | non |  |  |
| `order_purchase_timestamp` | DATETIME | non |  |  |
| `order_approved_at` | DATETIME | oui |  |  |
| `order_delivered_carrier_date` | DATETIME | oui |  |  |
| `order_delivered_customer_date` | DATETIME | oui |  |  |
| `order_estimated_delivery_date` | DATETIME | non |  |  |

### `order_items` (1 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `order_id` | TEXT | non | 1 | `orders.order_id` |
| `order_item_id` | INTEGER | non | 2 |  |
| `product_id` | TEXT | non |  | `products.product_id` |
| `seller_id` | TEXT | non |  | `sellers.seller_id` |
| `shipping_limit_date` | DATETIME | non |  |  |
| `price` | REAL | non |  |  |
| `freight_value` | REAL | non |  |  |

### `order_payments` (2 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `order_id` | TEXT | non | 1 | `orders.order_id` |
| `payment_sequential` | INTEGER | non | 2 |  |
| `payment_type` | TEXT | non |  |  |
| `payment_installments` | INTEGER | non |  |  |
| `payment_value` | REAL | non |  |  |

### `order_reviews` (3 lignes)

| Colonne | Type | NULL admis | Ordre dans la PK | Clé étrangère |
| --- | --- | --- | --- | --- |
| `review_id` | TEXT | non | 1 |  |
| `order_id` | TEXT | non | 2 | `orders.order_id` |
| `review_score` | INTEGER | non |  |  |
| `review_comment_title` | TEXT | oui |  |  |
| `review_comment_message` | TEXT | oui |  |  |
| `review_creation_date` | DATETIME | non |  |  |
| `review_answer_timestamp` | DATETIME | non |  |  |

`geolocation.geolocation_id` est une clé technique générée à l'import. Les orthographes `product_name_lenght` et `product_description_lenght` sont celles du CSV.

### `products_en` (vue)

Toutes les colonnes de `products` et `product_category_name_english` (TEXT, NULL admis), au même grain qu'un produit.
