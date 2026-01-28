# Shopify Metafield & Metaobject Migrator

This tool exports Metafield and Metaobject definitions from a Shopify store and can import them into another store.

## Setup

1. Create a virtual environment:

   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. Install dependencies:

   ```bash
   pip install requests python-dotenv
   ```

3. Configure your `.env` file with source and target store credentials:

   ```env
   # Source Store (where you export FROM)
   SHOP_DOMAIN=source-shop.myshopify.com
   ACCESS_TOKEN=shpat_source_token

   # Target Store (where you import TO)
   TARGET_SHOP_DOMAIN=target-shop.myshopify.com
   TARGET_ACCESS_TOKEN=shpat_target_token
   ```

   **Note:** Make sure the Access Tokens have the required scopes:
   - `read_metaobject_definitions` (Source)
   - `write_metaobject_definitions`, `write_metaobjects`, `write_metafield_definitions` (Target)

## Usage

### Export Definitions

To fetch and save definitions from the source store:

```bash
python migrator.py export
```

This will create `definitions_export.json`.

### Import Definitions (Coming Soon)

To import definitions into a target store:

```bash
python migrator.py import
```

## Important clarifications about how it works:

- Skipping system settings: The script automatically skips definitions that belong to Shopify (in the shopify namespace), because the platform does not allow them to be created manually (they are standard for every new store).

- Definitions only: As agreed, the script transfers the structure (types, names, validations), but not the actual field values.

- Existing data: If the new store already contains a definition with the same name, the script simply skips it to avoid creating duplicates or errors.