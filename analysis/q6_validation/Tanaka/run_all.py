
import subprocess
import time
from datetime import datetime
import os

total_trials = 20
all_names = ["5d"]

MAX_JOBS = 30
CHECK_INTERVAL = 30

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SIM_ROOT = os.path.join(BASE_DIR, "sims")

def log(message):
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {message}", flush=True)


def get_my_job_count():
    username = os.environ["USER"]
    result = subprocess.run(
        ["squeue", "-u", username, "-h"],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        log("Error checking Slurm queue:")
        log(result.stderr)
        return None
    jobs = result.stdout.strip().splitlines()
    return len(jobs)


def submit_simulation(config_name, sim_number):
    sim_directory = os.path.join(
        SIM_ROOT,
        config_name,
        f"sim_{sim_number}"
    )

    if not os.path.isdir(sim_directory):
        log(f"ERROR: Directory does not exist: {sim_directory}")
        return False
    command = ["sbatch", "sb.water"]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        cwd=sim_directory
    )

    if result.returncode == 0:
        log(f"Submitted {config_name}/sim_{sim_number}")
        log(f"    {result.stdout.strip()}")
        return True
    else:
        log(f"ERROR submitting {config_name}/sim_{sim_number}")
        log(result.stderr.strip())
        return False


def main():
    log("=" * 50)
    log("Starting simulation job manager")
    log("=" * 50)
    log(f"Configurations: {all_names}")
    log(f"Trials per configuration: {total_trials}")
    log(f"Maximum jobs: {MAX_JOBS}")
    log(f"Check interval: {CHECK_INTERVAL} seconds")

    pending_sims = []
    for config_name in all_names:
        for sim_number in range(1, total_trials + 1):
            pending_sims.append((config_name, sim_number))
    total_sims = len(pending_sims)
    log(f"Total simulations: {total_sims}")
    submitted = 0
    while pending_sims:
        log("")
        log("Checking Slurm queue...")
        job_count = get_my_job_count()
        if job_count is None:
            log("Could not determine queue size.")
            log(f"Waiting {CHECK_INTERVAL} seconds...")
            time.sleep(CHECK_INTERVAL)
            continue

        log(f"Current jobs: {job_count}/{MAX_JOBS}")
        available_slots = MAX_JOBS - job_count
        if available_slots <= 0:
            log("Queue is full.")
            log(f"Waiting {CHECK_INTERVAL} seconds...")

        else:
            num_to_submit = min(available_slots,len(pending_sims))
            log(f"Submitting up {num_to_submit} simulations...")
            for _ in range(num_to_submit):
                config_name, sim_number = pending_sims[0]
                success = submit_simulation(config_name, sim_number)
                if success:
                    pending_sims.pop(0)
                    submitted += 1
                    log(f"Progress: {submitted}/{total_sims} submitted")
                else:
                    log("Submission failed. Will retry later.")
                    break
        time.sleep(CHECK_INTERVAL)

    log("")
    log("=" * 50)
    log("All simulations have been submitted!")
    log(f"Successfully submitted: {submitted}/{total_sims}")
    log("=" * 50)


if __name__ == "__main__":
    main()
