# Credential Vault - Quick Start Guide

## What is it?

A secure, encrypted local storage for sensitive credentials (passwords, API keys, etc.) that:
- ✅ Never exposes credentials to the LLM
- ✅ Never includes credentials in generated scripts
- ✅ Encrypts data at rest using Fernet (AES-128)
- ✅ Easy to use via CLI or Python API

## Installation

```bash
cd backend
pip install cryptography
```

## Usage

### 1. Add Credentials (Interactive)

```bash
python credential_vault.py add
```

**Example:**
```
🔐 Add New Credentials
==================================================
Credential name (e.g., 'prod_login'): saucedemo_login

Enter credential fields (press Enter with empty name to finish):
  Field name (e.g., 'username', 'password'): username
  username: standard_user
  Field name (e.g., 'username', 'password'): password
  password: ********
  Field name (e.g., 'username', 'password'): 

✅ Stored credentials: saucedemo_login
```

### 2. List All Credentials

```bash
python credential_vault.py list
```

Output:
```
🔑 Stored Credentials:
  - saucedemo_login
  - api_keys
  - prod_db
```

### 3. Retrieve Credentials

```bash
python credential_vault.py get saucedemo_login
```

Output:
```
🔓 Credentials for 'saucedemo_login':
  username: standard_user
  password: ************
```

### 4. Delete Credentials

```bash
python credential_vault.py delete saucedemo_login
```

## Using in Tasks

### Old Way (Insecure):
```
Log in with:
- Username: standard_user
- Password: secret_sauce
```

### New Way (Secure):
```
Log in with credentials: @vault.saucedemo_login
```

The agent will:
1. Detect `@vault.saucedemo_login`
2. Retrieve from vault (NOT sent to LLM)
3. Use actual values at runtime
4. Generated script uses env vars

## Python API

```python
from credential_vault import CredentialVault

# Initialize and unlock
vault = CredentialVault()
vault.unlock()

# Store credentials
vault.store("my_app", {
    "username": "user@example.com",
    "password": "secret123",
    "api_key": "abc-def-ghi"
})

# Retrieve credentials
creds = vault.retrieve("my_app")
print(creds["username"])  # user@example.com

# List all keys
keys = vault.list_keys()  # ['my_app', 'other_app']

# Delete
vault.delete("my_app")
```

## Security Features

1. **Encryption**: Fernet (AES-128 CBC + HMAC)
2. **Key Storage**: Separate `.vault_key` file
3. **No Plaintext**: Credentials never stored unencrypted
4. **Masked Output**: Passwords hidden in CLI output

## Files Created

- `credentials.vault` - Encrypted credential storage
- `.vault_key` - Encryption key (KEEP SECURE!)

**⚠️ Important:** 
- Add `.vault_key` to `.gitignore`
- Backup `.vault_key` securely
- Loss of key = loss of all credentials

## Migration to Cloud KMS (Future)

When ready for production:
```python
# Easy migration path
vault = CredentialVault(backend="aws-kms")  # or "azure", "hashicorp"
```

All existing code works the same!
