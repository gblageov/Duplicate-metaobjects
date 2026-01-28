import os
import requests
import json
from dotenv import load_dotenv

load_dotenv()

SHOP_DOMAIN = os.getenv("SHOP_DOMAIN")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")

if not SHOP_DOMAIN or not ACCESS_TOKEN:
    print("Error: SHOP_DOMAIN and ACCESS_TOKEN must be set in .env file.")
    exit(1)

API_VERSION = "2024-01"
GRAPHQL_URL = f"https://{SHOP_DOMAIN}/admin/api/{API_VERSION}/graphql.json"

HEADERS = {
    "Content-Type": "application/json",
    "X-Shopify-Access-Token": ACCESS_TOKEN
}

def run_query(query, variables=None):
    try:
        response = requests.post(GRAPHQL_URL, json={'query': query, 'variables': variables}, headers=HEADERS)
        response.raise_for_status()
        result = response.json()
        
        if 'errors' in result:
            print(f"GraphQL Errors: {json.dumps(result['errors'], indent=2)}")
            return None
            
        return result
    except Exception as e:
        print(f"Request failed: {e}")
        return None

METAFIELD_DEFINITIONS_QUERY = """
query getMetafieldDefinitions($ownerType: MetafieldOwnerType!, $first: Int!, $after: String) {
  metafieldDefinitions(first: $first, after: $after, ownerType: $ownerType) {
    edges {
      node {
        namespace
        key
        name
        description
        type {
          name
          category
        }
        validations {
          name
          value
        }
      }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
"""

METAOBJECT_DEFINITIONS_QUERY = """
query getMetaobjectDefinitions($first: Int!, $after: String) {
  metaobjectDefinitions(first: $first, after: $after) {
    edges {
      node {
        id
        type
        name
        description
        fieldDefinitions {
          name
          key
          type {
            name
          }
          description
          validations {
            name
            value
          }
        }
      }
    }
    pageInfo {
      hasNextPage
      endCursor
    }
  }
}
"""

def fetch_metafield_definitions(owner_type):
    definitions = []
    has_next_page = True
    after_cursor = None
    
    print(f"Fetching Metafield Definitions for {owner_type}...")
    
    while has_next_page:
        result = run_query(METAFIELD_DEFINITIONS_QUERY, {
            "ownerType": owner_type,
            "first": 50,
            "after": after_cursor
        })
        
        if not result:
            break
            
        data = result.get("data", {}).get("metafieldDefinitions", {})
        edges = data.get("edges", [])
        
        for edge in edges:
            definitions.append(edge["node"])
            
        page_info = data.get("pageInfo", {})
        has_next_page = page_info.get("hasNextPage", False)
        after_cursor = page_info.get("endCursor")
        
    return definitions

def fetch_metaobject_definitions():
    definitions = []
    has_next_page = True
    after_cursor = None
    
    print("Fetching Metaobject Definitions...")
    
    while has_next_page:
        result = run_query(METAOBJECT_DEFINITIONS_QUERY, {
            "first": 50,
            "after": after_cursor
        })
        
        if not result:
            break
            
        data = result.get("data", {}).get("metaobjectDefinitions", {})
        edges = data.get("edges", [])
        
        for edge in edges:
            definitions.append(edge["node"])
            
        page_info = data.get("pageInfo", {})
        has_next_page = page_info.get("hasNextPage", False)
        after_cursor = page_info.get("endCursor")
        
    return definitions

def export_definitions():
    owner_types = ["PRODUCT", "COLLECTION", "CUSTOMER", "ORDER", "PRODUCTVARIANT"]
    all_metafields = {}
    
    for ot in owner_types:
        all_metafields[ot] = fetch_metafield_definitions(ot)
        
    all_metaobjects = fetch_metaobject_definitions()
    
    export_data = {
        "metafield_definitions": all_metafields,
        "metaobject_definitions": all_metaobjects
    }
    
    with open("definitions_export.json", "w", encoding="utf-8") as f:
        json.dump(export_data, f, indent=2, ensure_ascii=False)
        
    print("\nExport completed! Saved to definitions_export.json")

METAFIELD_DEFINITION_CREATE_MUTATION = """
mutation metafieldDefinitionCreate($definition: MetafieldDefinitionInput!) {
  metafieldDefinitionCreate(definition: $definition) {
    createdDefinition {
      id
      namespace
      key
    }
    userErrors {
      field
      message
    }
  }
}
"""

METAOBJECT_DEFINITION_CREATE_MUTATION = """
mutation metaobjectDefinitionCreate($definition: MetaobjectDefinitionCreateInput!) {
  metaobjectDefinitionCreate(definition: $definition) {
    metaobjectDefinition {
      id
      type
    }
    userErrors {
      field
      message
    }
  }
}
"""

def import_definitions():
    target_shop = os.getenv("TARGET_SHOP_DOMAIN")
    target_token = os.getenv("TARGET_ACCESS_TOKEN")

    if not target_shop or not target_token:
        print("Error: TARGET_SHOP_DOMAIN and TARGET_ACCESS_TOKEN must be set in .env file for import.")
        return

    target_url = f"https://{target_shop}/admin/api/{API_VERSION}/graphql.json"
    target_headers = {
        "Content-Type": "application/json",
        "X-Shopify-Access-Token": target_token
    }

    def run_target_query(query, variables=None):
        try:
            response = requests.post(target_url, json={'query': query, 'variables': variables}, headers=target_headers)
            response.raise_for_status()
            result = response.json()
            if 'errors' in result:
                print(f"GraphQL Errors: {json.dumps(result['errors'], indent=2)}")
                return None
            return result
        except Exception as e:
            print(f"Request failed: {e}")
            return None

    if not os.path.exists("definitions_export.json"):
        print("Error: definitions_export.json not found. Run 'export' first.")
        return

    with open("definitions_export.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    # 1. Import Metaobjects first (metafields might reference them)
    print("\nImporting Metaobject Definitions...")
    reserved_types = ["shopify--", "shopify-"]
    
    # Map: source_gid -> target_gid
    metaobject_gid_map = {}
    
    # First, let's map source GIDs to Types
    source_gid_to_type = {mo["id"]: mo["type"] for mo in data.get("metaobject_definitions", []) if "id" in mo}
    # Map: type -> target_gid
    type_to_target_gid = {}

    for mo_def in data.get("metaobject_definitions", []):
        mo_type = mo_def["type"]
        
        # Skip reserved types
        if any(mo_type.startswith(r) for r in reserved_types):
            print(f"  Skipping reserved metaobject type: {mo_type}")
            continue
            
        print(f"Creating Metaobject Definition: {mo_type}...")
        
        # Clean up definition for input
        input_def = {
            "type": mo_type,
            "name": mo_def["name"],
            "description": mo_def["description"],
            "fieldDefinitions": []
        }
        
        for fd in mo_def["fieldDefinitions"]:
            clean_fd = {
                "name": fd["name"],
                "key": fd["key"],
                "type": fd["type"]["name"],
                "description": fd["description"],
                "validations": fd["validations"]
            }
            input_def["fieldDefinitions"].append(clean_fd)

        result = run_target_query(METAOBJECT_DEFINITION_CREATE_MUTATION, {"definition": input_def})
        if result:
            res_data = result.get("data", {}).get("metaobjectDefinitionCreate", {})
            errors = res_data.get("userErrors", [])
            if errors:
                already_exists = any("taken" in err['message'].lower() or "already exists" in err['message'].lower() for err in errors)
                if already_exists:
                    print(f"  Already exists in target store.")
                    # Try to fetch existing ID? For now, we'll skip mapping if it fails.
                    # Ideally we should query the target store to get the ID of existing definitions.
                else:
                    for err in errors:
                        print(f"  Error: {err['field']} - {err['message']}")
            else:
                new_id = res_data.get('metaobjectDefinition', {}).get('id')
                print(f"  Successfully created: {new_id}")
                type_to_target_gid[mo_type] = new_id

    # 2. Import Metafields
    print("\nImporting Metafield Definitions...")
    reserved_namespaces = ["shopify", "shopify--"]
    
    for owner_type, defs in data.get("metafield_definitions", {}).items():
        print(f"Processing {owner_type}...")
        for mf_def in defs:
            ns = mf_def['namespace']
            
            # Skip reserved namespaces
            if any(ns == r or ns.startswith(r) for r in reserved_namespaces):
                print(f"  Skipping reserved namespace: {ns}.{mf_def['key']}")
                continue
                
            print(f"  Creating Metafield Definition: {ns}.{mf_def['key']}...")
            
            # Fix validations for metaobject references
            clean_validations = []
            for v in mf_def["validations"]:
                if v["name"] == "metaobject_definition_id":
                    old_gid = v["value"]
                    mo_type = source_gid_to_type.get(old_gid)
                    if mo_type and mo_type in type_to_target_gid:
                        v["value"] = type_to_target_gid[mo_type]
                        print(f"    Mapped metaobject GID for {mo_type}")
                    else:
                        print(f"    Warning: Could not map metaobject GID {old_gid}")
                clean_validations.append(v)

            input_def = {
                "ownerType": owner_type,
                "namespace": mf_def["namespace"],
                "key": mf_def["key"],
                "name": mf_def["name"],
                "description": mf_def["description"],
                "type": mf_def["type"]["name"],
                "validations": clean_validations
            }

            result = run_target_query(METAFIELD_DEFINITION_CREATE_MUTATION, {"definition": input_def})
            if result:
                res_data = result.get("data", {}).get("metafieldDefinitionCreate", {})
                errors = res_data.get("userErrors", [])
                if errors:
                    already_exists = any("Key is in use" in err['message'] for err in errors)
                    if already_exists:
                        print(f"    Already exists in target store.")
                    else:
                        for err in errors:
                            print(f"    Error: {err['field']} - {err['message']}")
                else:
                    print(f"    Successfully created: {res_data.get('createdDefinition', {}).get('id')}")

    print("\nImport process completed!")

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        if sys.argv[1] == "export":
            export_definitions()
        elif sys.argv[1] == "import":
            import_definitions()
        else:
            print("Usage: python migrator.py [export|import]")
    else:
        print("Usage: python migrator.py [export|import]")
