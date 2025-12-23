
import os
from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings

class EncryptionSettings(BaseSettings):
    """Loads the encryption key from environment variables."""
    # Generate a key using: from cryptography.fernet import Fernet; Fernet.generate_key().decode()
    ENCRYPTION_KEY: str

    class Config:
        env_file = ".env"

# Load settings once
try:
    settings = EncryptionSettings()
    fernet_instance = Fernet(settings.ENCRYPTION_KEY.encode())
except Exception as e:
    print(f"CRITICAL: Could not load ENCRYPTION_KEY. Encryption will fail. Error: {e}")
    # Create a dummy instance to avoid crashing the app on import
    fernet_instance = None

def encrypt_data(data: str) -> str:
    """Encrypts a string using the global Fernet instance."""
    if not fernet_instance:
        raise ValueError("Encryption key is not configured.")
    if not data:
        return ""
    return fernet_instance.encrypt(data.encode()).decode()

def decrypt_data(encrypted_data: str) -> str:
    """Decrypts a string using the global Fernet instance."""
    if not fernet_instance:
        raise ValueError("Encryption key is not configured.")
    if not encrypted_data:
        return ""
    return fernet_instance.decrypt(encrypted_data.encode()).decode()

# Example of generating a key:
if __name__ == "__main__":
    print("You can use the following key in your .env file:")
    print(f"ENCRYPTION_KEY={Fernet.generate_key().decode()}")
