import os

# Execution / HPC settings (values come from backend/.env, loaded by settings.py).
# Imported at the end of settings.py, like config/auth.py. The executors read them as settings.<NAME>.

# Where analysis jobs run: "localserver" (Celery on this machine) or "hpc" (SSH + SLURM).
# executors/factory.py picks the executor from this.
EXECUTOR_BACKEND = os.getenv("EXECUTOR_BACKEND", "localserver")

# --- only used when EXECUTOR_BACKEND = "hpc" ---

# SSH connection to the cluster (executors/hpc/connection.py)
HPC_HOST = os.getenv("HPC_HOST", "rocket.hpc.ut.ee")
HPC_USERNAME = os.getenv("HPC_USERNAME")
HPC_PRIVATE_KEY_PATH = os.getenv("HPC_PRIVATE_KEY_PATH", "~/.ssh/rocket_personal_private.key")

# Paths on the cluster
# project root (executors/hpc/job_manager.py derives input_data/ and output_data/ from it)
HPC_PROJECT_BASE = os.getenv("HPC_PROJECT_BASE", "/gpfs/helios/home/hamza/projects/analytics-hub")
# where uploaded files are copied (executors/hpc/file_manager.py)
HPC_INPUT_DATA_BASE = os.getenv(
    "HPC_INPUT_DATA_BASE", "/gpfs/helios/home/hamza/projects/analytics-hub/input_data/"
)
# SLURM batch script for the timepoint workflow (executors/hpc/job_manager.py)
HPC_DRC_TIMEPOINT_SBATCH = os.getenv(
    "HPC_DRC_TIMEPOINT_SBATCH", f"{HPC_PROJECT_BASE}/jobs/submit_drc.sh"
)
