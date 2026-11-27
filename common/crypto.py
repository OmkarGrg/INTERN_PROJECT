from cryptography.fernet import Fernet
import hashlib
import hmac

def encrypt_value(value: str, encryption_key: str) -> str:
    """Encrypt a string value."""
    if not value:
        return ""

    key = encryption_key.encode("utf-8")
    encrypted = Fernet(key).encrypt(value.encode("utf-8"))

    return encrypted.decode("utf-8")


def decrypt_value(encrypted_value: str, encryption_key: str) -> str:
    """Decrypt an encrypted string value."""
    if not encrypted_value:
        return ""

    key = encryption_key.encode("utf-8")
    decrypted = Fernet(key).decrypt(encrypted_value.encode("utf-8"))

    return decrypted.decode("utf-8")

def generate_blind_index(value: str, hmac_key: str) -> str:
    """Generate a deterministic HMAC blind index."""
    if not value:
        return ""

    normalized_value = value.strip()

    return hmac.new(
        hmac_key.encode("utf-8"),
        normalized_value.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()