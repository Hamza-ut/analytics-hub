import os
import logging
import paramiko
from django.conf import settings

logger = logging.getLogger(__name__)


def get_hpc_client():
    """
    Initializes and returns an authenticated Paramiko SSHClient connected to Rocket.
    """
    # values (and their defaults) come from config/hpc.py
    hpc_host = settings.HPC_HOST
    hpc_username = settings.HPC_USERNAME
    private_key_path = os.path.expanduser(settings.HPC_PRIVATE_KEY_PATH)

    logger.debug(
        f"Attempting HPC connection with Username: {hpc_username} | Key: {private_key_path}"
    )

    if not hpc_username or not os.path.exists(private_key_path):
        logger.critical(
            "HPC credentials or private key file are missing from the server environment!"
        )
        raise ValueError(
            "CRITICAL: HPC_USERNAME or a valid HPC_PRIVATE_KEY_PATH file is missing!"
        )

    client = paramiko.SSHClient()
    client.load_system_host_keys()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        client.connect(hpc_host, username=hpc_username, key_filename=private_key_path, timeout=30)
        logger.info("Successfully established SSH handshake with Rocket cluster.")
        return client
    except Exception as e:
        logger.error(f"Failed to establish SSH handshake with Rocket cluster: {str(e)}")
        raise e


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.DEBUG, format="%(asctime)s - %(levelname)s - %(message)s"
    )
    logging.getLogger("paramiko").setLevel(logging.WARNING)
    get_hpc_client()
