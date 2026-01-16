import json
import os
from cryptography.fernet import Fernet
from pathlib import Path
import getpass

class CredentialVault:
    def __init__(self, vault_file="credentials.vault", key_file=".vault_key"):
        self.vault_file = vault_file
        self.key_file = key_file
        self.cipher = None
        
    def _get_or_create_key(self):
        """Get existing key or create new one"""
        if os.path.exists(self.key_file):
            with open(self.key_file, 'rb') as f:
                return f.read()
        else:
            # Generate new key
            key = Fernet.generate_key()
            with open(self.key_file, 'wb') as f:
                f.write(key)
            print(f"⚠️  New encryption key created: {self.key_file}")
            print("⚠️  Keep this file secure! Loss = loss of all credentials")
            return key
    
    def unlock(self, password=None):
        """Unlock vault with password (for future use)"""
        key = self._get_or_create_key()
        self.cipher = Fernet(key)
        return True
    
    def _load_vault(self):
        """Load and decrypt vault"""
        if not os.path.exists(self.vault_file):
            return {}
        
        with open(self.vault_file, 'rb') as f:
            encrypted_data = f.read()
        
        if not encrypted_data:
            return {}
        
        decrypted_data = self.cipher.decrypt(encrypted_data)
        return json.loads(decrypted_data.decode())
    
    def _save_vault(self, data):
        """Encrypt and save vault"""
        json_data = json.dumps(data, indent=2).encode()
        encrypted_data = self.cipher.encrypt(json_data)
        
        with open(self.vault_file, 'wb') as f:
            f.write(encrypted_data)
    
    def store(self, key, credentials):
        """
        Store credentials under a key
        
        Args:
            key: Identifier (e.g., "prod_login", "api_keys")
            credentials: Dict of credential data
        """
        if not self.cipher:
            raise Exception("Vault not unlocked. Call unlock() first.")
        
        vault_data = self._load_vault()
        vault_data[key] = credentials
        self._save_vault(vault_data)
        print(f"✅ Stored credentials: {key}")
    
    def retrieve(self, key):
        """
        Retrieve credentials by key
        
        Args:
            key: Identifier
            
        Returns:
            Dict of credentials or None if not found
        """
        if not self.cipher:
            raise Exception("Vault not unlocked. Call unlock() first.")
        
        vault_data = self._load_vault()
        return vault_data.get(key)
    
    def list_keys(self):
        """List all credential keys in vault"""
        if not self.cipher:
            raise Exception("Vault not unlocked. Call unlock() first.")
        
        vault_data = self._load_vault()
        return list(vault_data.keys())
    
    def delete(self, key):
        """Delete credentials by key"""
        if not self.cipher:
            raise Exception("Vault not unlocked. Call unlock() first.")
        
        vault_data = self._load_vault()
        if key in vault_data:
            del vault_data[key]
            self._save_vault(vault_data)
            print(f"🗑️  Deleted credentials: {key}")
            return True
        return False
    
    def interactive_add(self):
        """Interactive CLI to add credentials"""
        print("\n🔐 Add New Credentials")
        print("=" * 50)
        
        key = input("Credential name (e.g., 'prod_login'): ").strip()
        if not key:
            print("❌ Invalid name")
            return
        
        credentials = {}
        print("\nEnter credential fields (press Enter with empty name to finish):")
        
        while True:
            field_name = input("  Field name (e.g., 'username', 'password'): ").strip()
            if not field_name:
                break
            
            # Use getpass for password fields
            if 'password' in field_name.lower() or 'secret' in field_name.lower():
                field_value = getpass.getpass(f"  {field_name}: ")
            else:
                field_value = input(f"  {field_name}: ")
            
            credentials[field_name] = field_value.strip()
        
        if credentials:
            self.store(key, credentials)
        else:
            print("❌ No credentials entered")


# CLI tool for managing vault
if __name__ == "__main__":
    import sys
    
    vault = CredentialVault()
    vault.unlock()
    
    if len(sys.argv) < 2:
        print("Credential Vault Manager")
        print("\nUsage:")
        print("  python credential_vault.py add              - Add credentials interactively")
        print("  python credential_vault.py list             - List all credential keys")
        print("  python credential_vault.py get <key>        - Get credentials")
        print("  python credential_vault.py delete <key>     - Delete credentials")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == "add":
        vault.interactive_add()
    
    elif command == "list":
        keys = vault.list_keys()
        if keys:
            print("\n🔑 Stored Credentials:")
            for key in keys:
                print(f"  - {key}")
        else:
            print("📭 Vault is empty")
    
    elif command == "get":
        if len(sys.argv) < 3:
            print("❌ Usage: python credential_vault.py get <key>")
            sys.exit(1)
        
        key = sys.argv[2]
        creds = vault.retrieve(key)
        if creds:
            print(f"\n🔓 Credentials for '{key}':")
            for field, value in creds.items():
                # Mask sensitive fields
                if 'password' in field.lower() or 'secret' in field.lower():
                    print(f"  {field}: {'*' * len(value)}")
                else:
                    print(f"  {field}: {value}")
        else:
            print(f"❌ Credentials not found: {key}")
    
    elif command == "delete":
        if len(sys.argv) < 3:
            print("❌ Usage: python credential_vault.py delete <key>")
            sys.exit(1)
        
        key = sys.argv[2]
        confirm = input(f"⚠️  Delete '{key}'? (yes/no): ")
        if confirm.lower() == 'yes':
            vault.delete(key)
        else:
            print("❌ Cancelled")
    
    else:
        print(f"❌ Unknown command: {command}")
