# Database Schema Diagram

```mermaid
erDiagram
    USERS {
        int id PK
        string full_name
        string email UK
        string phone_number UK
        string hashed_password
        enum role
        boolean is_active
        boolean is_deleted
        string profile_image
        datetime created_at
        datetime updated_at
    }

    REFRESH_TOKENS {
        int id PK
        int user_id FK
        string token_hash
        datetime expires_at
        datetime revoked_at
        datetime created_at
    }

    CATEGORIES {
        int id PK
        string name UK
        text description
        enum status
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }

    PRODUCTS {
        int id PK
        string name
        text description
        int category_id FK
        numeric price
        string sku UK
        int stock_quantity
        enum status
        string product_image
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }

    INVENTORY {
        int id PK
        int product_id FK_UK
        int current_stock
        int minimum_stock_level
        int maximum_stock_level
        boolean is_deleted
        datetime created_at
        datetime last_updated_at
    }

    COUPONS {
        int id PK
        string code UK
        string description
        enum discount_type
        numeric discount_value
        numeric minimum_order_amount
        int usage_limit
        int used_count
        datetime valid_from
        datetime valid_until
        boolean is_active
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }

    ORDERS {
        int id PK
        string order_number UK
        int customer_id FK
        int coupon_id FK
        numeric discount_amount
        numeric total_amount
        enum status
        datetime order_date
        datetime confirmed_at
        datetime shipped_at
        datetime delivered_at
        datetime cancelled_at
        boolean is_deleted
    }

    ORDER_ITEMS {
        int id PK
        int order_id FK
        int product_id FK
        int quantity
        numeric unit_price
        numeric subtotal
    }

    PAYMENTS {
        int id PK
        int order_id FK_UK
        numeric amount
        enum payment_method
        enum status
        datetime payment_date
        datetime paid_at
        datetime refunded_at
        boolean is_deleted
    }

    REVIEWS {
        int id PK
        int product_id FK
        int customer_id FK
        int order_id FK
        int rating
        text review
        boolean is_deleted
        datetime created_at
        datetime updated_at
    }

    NOTIFICATIONS {
        int id PK
        int user_id FK
        enum notification_type
        string title
        text message
        int order_id FK
        int product_id FK
        boolean is_read
        boolean is_deleted
        datetime read_at
        datetime created_at
    }

    UPLOADED_FILES {
        int id PK
        enum upload_type
        string original_filename
        string stored_filename UK
        string file_path
        string file_url
        string content_type
        int file_size
        int uploaded_by_id FK
        int product_id FK
        int profile_user_id FK
        boolean is_deleted
        datetime created_at
    }

    USERS ||--o{ REFRESH_TOKENS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o{ REVIEWS : writes
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ UPLOADED_FILES : uploads
    USERS ||--o{ UPLOADED_FILES : profile_image_for

    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--|| INVENTORY : tracks
    PRODUCTS ||--o{ ORDER_ITEMS : ordered_as
    PRODUCTS ||--o{ REVIEWS : reviewed
    PRODUCTS ||--o{ NOTIFICATIONS : triggers
    PRODUCTS ||--o{ UPLOADED_FILES : has_images

    COUPONS ||--o{ ORDERS : discounts
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o| PAYMENTS : paid_by
    ORDERS ||--o{ REVIEWS : reviewed_after
    ORDERS ||--o{ NOTIFICATIONS : triggers
```

## Notes

- `users.role`: `admin`, `staff`, `customer`
- `categories.status`: `active`, `inactive`
- `products.status`: `active`, `inactive`, `out_of_stock`
- `orders.status`: `pending`, `confirmed`, `shipped`, `delivered`, `cancelled`
- `payments.payment_method`: `card`, `upi`, `net_banking`, `cash_on_delivery`
- `payments.status`: `pending`, `paid`, `failed`, `refunded`
- `coupons.discount_type`: `percentage`, `fixed`
- Soft delete is represented by `is_deleted` where present.
