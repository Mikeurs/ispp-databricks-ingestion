"""
This module is used to save/load secrets via symmetric (secret key) encryption
SI Uses this key: https://bgne.secretservercloud.com/app/#/secrets/8821
Never keep this key in a repository in any form.
(A good location for it is ~/.fernet_key)
"""

import json
import os
from cryptography.fernet import Fernet


def f_key_get(filepath: str) -> Fernet:
    """Get encryption Key from file

    Args:
            filepath (str): The path where the Encryption Key file is stored

    Returns:
            Fernet: cryptography.fernet.Fernet stored in file
    """
    with open(os.path.expanduser(filepath), "r", encoding="utf8") as f:
        return Fernet(f.read())


def f_key_save(filepath: str, key: bytes) -> None:
    """Save encryption Key to file

    Args:
            filepath (str): The path where the Encryption Key file is to be stored
            key_obj (str): Fernet key
    """
    with open(os.path.expanduser(filepath), "wb") as f:
        f.write(key)


def save_secrets(secrets: dict, secrets_file: str, key_file: str) -> None:
    """Write secrets

    Args:
            secrets (dict): Secrets to write
            secrets_file (str): Filepath to write to (Warning: may overwrite)
            key_file (str): Filepath to fernet key file
    """
    fkey = f_key_get(key_file)
    with open(secrets_file, "wb") as f:
        f.write(fkey.encrypt(json.dumps(secrets).encode("utf-8")))


def get_secrets(secrets_file: str, key_file: str) -> dict:
    """Get secrets from secrets file (using key file)

    Args:
        secrets_file (str): path to secrets file
        key_file (str): path to fernet key file

    Returns:
        dict: unencrypted secrets
    """
    fkey = f_key_get(key_file)
    with open(secrets_file, "r", encoding="utf8") as f:
        return json.loads(fkey.decrypt(f.read()).decode("utf-8"))
