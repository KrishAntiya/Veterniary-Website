-- Swastik Pharma database schema (SQL Server).
--
-- The database is the source of truth: there are no Django models or
-- migrations. Add or change tables here and run the script in SSMS
-- (or with sqlcmd) against the SwastikPharma database. Every CREATE is
-- guarded, so running it again on an existing database changes nothing.
--
-- Table names keep the names the site already uses (store_*, Users,
-- django_session), so existing data stays where it is.

-- ---------------------------------------------------------------- Users
IF OBJECT_ID(N'dbo.Users', N'U') IS NULL
CREATE TABLE dbo.Users (
    UserId          INT IDENTITY(1,1) PRIMARY KEY,
    FullName        NVARCHAR(100)  NOT NULL,
    Email           NVARCHAR(255)  NOT NULL UNIQUE,
    PasswordHash    NVARCHAR(255)  NOT NULL,   -- Django hasher format, e.g. argon2$...
    PhoneNumber     NVARCHAR(20)   NULL,
    IsActive        BIT            NOT NULL DEFAULT 1,
    is_admin        BIT            NOT NULL CONSTRAINT DF_Users_is_admin DEFAULT 0,  -- 1 = can open /manage/
    IsEmailVerified BIT            NOT NULL DEFAULT 0,
    CreatedAt       DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
    UpdatedAt       DATETIMEOFFSET NULL,
    LastLoginAt     DATETIMEOFFSET NULL
);
GO

-- Upgrade for databases created before is_admin existed (2026-11-28):
--   EXEC sp_rename 'dbo.Users.is_staff', 'is_admin', 'COLUMN';
--   ALTER TABLE dbo.Users DROP COLUMN is_superuser;
--   ALTER TABLE dbo.Users ADD CONSTRAINT DF_Users_is_admin DEFAULT 0 FOR is_admin;
-- Make someone an admin:
--   UPDATE dbo.Users SET is_admin = 1 WHERE Email = '<their email>';

-- ---------------------------------------------------------------- Categories
-- Product categories only (Pain Management, Liver Care, ...). Animals live
-- in store_animal. Split on 2026-11-29 by database/2026-11-29_split_animals.py.
IF OBJECT_ID(N'dbo.store_category', N'U') IS NULL
CREATE TABLE dbo.store_category (
    id     BIGINT IDENTITY(1,1) PRIMARY KEY,
    name   NVARCHAR(100) NOT NULL,
    slug   NVARCHAR(50)  NOT NULL UNIQUE,
    image  NVARCHAR(100) NULL               -- path under media/
);
GO

-- ---------------------------------------------------------------- Animals
-- The home page tiles (Cattle & Dairy, Dogs & Puppies, ...).
IF OBJECT_ID(N'dbo.store_animal', N'U') IS NULL
CREATE TABLE dbo.store_animal (
    id          BIGINT IDENTITY(1,1) PRIMARY KEY,
    name        NVARCHAR(100) NOT NULL,
    slug        NVARCHAR(50)  NOT NULL UNIQUE,   -- URL: /animal/<slug>/
    image       NVARCHAR(100) NULL,              -- path under media/, e.g. categories/Dog.png
    sort_order  INT           NOT NULL DEFAULT 0 -- lower comes first
);
GO

-- ---------------------------------------------------------------- Products
IF OBJECT_ID(N'dbo.store_product', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.store_product (
        id            BIGINT IDENTITY(1,1) PRIMARY KEY,
        category_id   BIGINT         NULL REFERENCES dbo.store_category(id),  -- NULL = no category
        name          NVARCHAR(200)  NOT NULL,
        slug          NVARCHAR(50)   NOT NULL UNIQUE,
        image         NVARCHAR(100)  NOT NULL DEFAULT '',  -- path under media/
        description   NVARCHAR(MAX)  NOT NULL DEFAULT '',
        price         NUMERIC(10,2)  NOT NULL,             -- selling price
        old_price     NUMERIC(10,2)  NULL,                 -- MRP; a deal when > price
        rating        NUMERIC(3,1)   NOT NULL DEFAULT 0,
        reviews_count INT            NOT NULL DEFAULT 0,
        is_featured   BIT            NOT NULL DEFAULT 0,
        is_bestseller BIT            NOT NULL DEFAULT 0,
        is_available  BIT            NOT NULL DEFAULT 1,
        created_at    DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    CREATE INDEX IX_store_product_category ON dbo.store_product(category_id);
END
GO

-- Which animals a product is for (a product can have several).
IF OBJECT_ID(N'dbo.store_product_animal', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.store_product_animal (
        product_id  BIGINT NOT NULL REFERENCES dbo.store_product(id),
        animal_id   BIGINT NOT NULL REFERENCES dbo.store_animal(id),
        PRIMARY KEY (product_id, animal_id)
    );
    CREATE INDEX IX_store_product_animal_animal ON dbo.store_product_animal(animal_id);
END
GO

-- ---------------------------------------------------------------- Carts
-- A cart belongs to a logged-in user (user_id) or to an anonymous visitor
-- (session_id = random token stored in that visitor's session).
IF OBJECT_ID(N'dbo.store_cart', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.store_cart (
        id          BIGINT IDENTITY(1,1) PRIMARY KEY,
        user_id     INT            NULL REFERENCES dbo.Users(UserId),
        session_id  NVARCHAR(255)  NULL,
        created_at  DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    CREATE UNIQUE INDEX UX_store_cart_user ON dbo.store_cart(user_id) WHERE user_id IS NOT NULL;
END
GO

IF OBJECT_ID(N'dbo.store_cartitem', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.store_cartitem (
        id          BIGINT IDENTITY(1,1) PRIMARY KEY,
        cart_id     BIGINT         NOT NULL REFERENCES dbo.store_cart(id),
        product_id  BIGINT         NOT NULL REFERENCES dbo.store_product(id),
        quantity    INT            NOT NULL DEFAULT 1,
        added_at    DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    CREATE INDEX IX_store_cartitem_cart ON dbo.store_cartitem(cart_id);
    CREATE INDEX IX_store_cartitem_product ON dbo.store_cartitem(product_id);
END
GO

-- ---------------------------------------------------------------- Addresses
-- Saved delivery addresses (profile page). Every query is scoped by user_id.
-- At most one row per user has is_default = 1 (kept by store/db.py).
IF OBJECT_ID(N'dbo.store_address', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.store_address (
        id          BIGINT IDENTITY(1,1) PRIMARY KEY,
        user_id     INT            NOT NULL REFERENCES dbo.Users(UserId),
        label       NVARCHAR(30)   NOT NULL DEFAULT 'Home',   -- Home, Shop, Farm, Other
        full_name   NVARCHAR(100)  NOT NULL,
        phone       NVARCHAR(20)   NOT NULL,
        line1       NVARCHAR(200)  NOT NULL,
        line2       NVARCHAR(200)  NULL,
        city        NVARCHAR(100)  NOT NULL,
        state       NVARCHAR(50)   NOT NULL,
        pincode     NVARCHAR(6)    NOT NULL,
        is_default  BIT            NOT NULL DEFAULT 0,
        created_at  DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    CREATE INDEX IX_store_address_user ON dbo.store_address(user_id);
END
GO

-- ---------------------------------------------------------------- Sessions
-- Used by store/session_backend.py (login and anonymous carts).
IF OBJECT_ID(N'dbo.django_session', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.django_session (
        session_key   NVARCHAR(40)   NOT NULL PRIMARY KEY,
        session_data  NVARCHAR(MAX)  NOT NULL,
        expire_date   DATETIMEOFFSET NOT NULL
    );
    CREATE INDEX IX_django_session_expire ON dbo.django_session(expire_date);
END
GO
